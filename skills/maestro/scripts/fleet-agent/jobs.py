"""
Detached jobs: project checks and council reviews.

A job runs in its own session with its output in a file, so it survives a dropped connection and a restart
of the agent. A second start of a job id that is still running returns the running job.
"""
import json
import os
import pathlib
import re
import shlex
import subprocess
import time

import core

JOB_ID = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")
KINDS = ("checks", "reviews")
# The whole output is returned on request, up to this size; the conductor reads every line of a check report
FULL_LIMIT = 4 * 2**20


def folder(config, kind, job):
    """
    Folder of one job.

    :param config: Agent settings.
    :param kind: "checks" or "reviews".
    :param job: Job id.
    :returns: Path under the state folder.
    """
    return pathlib.Path(config["state_dir"]) / kind / job


def alive(pid):
    """
    Tells whether a process id still runs.

    :param pid: Process id.
    :returns: True when the process exists.
    """
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False


def model_seen(text):
    """
    Finds the model named in OpenCode JSON events.

    This is the model OpenCode requested. A gateway name can route to another model behind it, so this does
    not prove which model answered; the conductor asks the gateway for that.

    :param text: Job output.
    :returns: "provider/model" or "model" from the last event that names one, or None.
    """
    found = None
    for m in re.finditer(r'"providerID"\s*:\s*"([^"]+)"[^{}]*?"modelID"\s*:\s*"([^"]+)"|"modelID"\s*:\s*"([^"]+)"', text):
        found = f"{m[1]}/{m[2]}" if m[1] else m[3]
    return found


def state(config, kind, job, full=False, tail=60):
    """
    Reads a job's state from its folder.

    :param config: Agent settings.
    :param kind: "checks" or "reviews".
    :param job: Job id.
    :param full: Return the whole output instead of the last lines.
    :param tail: Lines returned when full is false.
    :returns: {"state": "missing" | "running" | "done" | "died", ...} with the exit code, the RESULT line, and the
        output; reviews also carry the model that answered.
    """
    if kind not in KINDS or not JOB_ID.match(job or ""):
        return {"id": job, "state": "missing"}
    where = folder(config, kind, job)
    if not where.exists():
        return {"id": job, "state": "missing"}
    log = where / "output.log"
    text = log.read_bytes()[-FULL_LIMIT:].decode("utf-8", "replace") if log.exists() else ""
    lines = text.splitlines()
    out = {
        "id": job,
        "result": next((line for line in reversed(lines) if line.startswith("RESULT ")), None),
        "output": text if full else "\n".join(lines[-tail:]),
    }
    if kind == "reviews":
        out["model"] = model_seen(text)
    if (where / "result.json").exists():
        try:
            code = json.loads((where / "result.json").read_text(encoding="utf-8"))["exit"]
        except (ValueError, KeyError):
            code = None
        out.update(state="done", exit=code, timed_out=code == 124)
        return out
    pid_file = where / "pid"
    pid = int(pid_file.read_text(encoding="utf-8")) if pid_file.exists() else 0
    out["state"] = "running" if pid and alive(pid) else "died"
    return out


def start(config, kind, job, cwd, command, env=None, stdin=None, timeout=3600):
    """
    Starts a detached job unless the same job id is still running.

    :param config: Agent settings.
    :param kind: "checks" or "reviews".
    :param job: Job id.
    :param cwd: Worktree to run in; must be under a work root.
    :param command: Shell command line, already quoted.
    :param env: Extra variables, UPPER_CASE names to strings.
    :param stdin: Optional text for standard input.
    :param timeout: Seconds before the job is stopped (exit code 124).
    :returns: (HTTP status, response object).
    """
    if not (isinstance(job, str) and JOB_ID.match(job)):
        return 400, {"error": "id must match " + JOB_ID.pattern}
    if not core.inside_roots(config, cwd) or not os.path.isdir(cwd):
        return 403, {"error": "cwd is not under a work root"}
    extra = env or {}
    if not isinstance(extra, dict) or not all(isinstance(k, str) and ENV_NAME.match(k) and isinstance(v, str) for k, v in extra.items()):
        return 400, {"error": "env must map UPPER_CASE names to strings"}
    current = state(config, kind, job)
    if current["state"] == "running":
        return 200, current
    where = folder(config, kind, job)
    where.mkdir(parents=True, exist_ok=True)
    for name in ("result.json", "output.log", "stdin.txt"):
        (where / name).unlink(missing_ok=True)
    source = "/dev/null"
    if stdin is not None:
        (where / "stdin.txt").write_text(stdin, encoding="utf-8")
        source = str(where / "stdin.txt")
    # The wrapper records the exit code even when the agent restarts while the job runs
    q = shlex.quote
    wrapper = (f"timeout {int(timeout)} bash -c {q(command)} < {q(source)} > {q(str(where / 'output.log'))} 2>&1; "
               f"echo \"{{\\\"exit\\\": $?}}\" > {q(str(where / 'result.json'))}")
    full = core.env_with_paseo(config, {**extra, "LOCK": config["lock"], "JOB_DIR": str(where)})
    proc = subprocess.Popen(["bash", "-c", wrapper], cwd=cwd, env=full, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    (where / "pid").write_text(str(proc.pid), encoding="utf-8")
    (where / "meta.json").write_text(json.dumps({"cwd": cwd, "started": time.time()}), encoding="utf-8")
    return 202, {"id": job, "state": "running", "pid": proc.pid}


def start_check(config, body):
    """
    Starts a project check: the project's verify script, run with bash in the worktree.

    :param config: Agent settings.
    :param body: {"id", "cwd", "script", optional "base", optional "env", optional "timeout"}.
    :returns: (HTTP status, response object).
    """
    script, job, env = body.get("script"), body.get("id"), body.get("env") or {}
    if not isinstance(script, str) or not script.strip():
        return 400, {"error": "script is required"}
    if not (isinstance(job, str) and JOB_ID.match(job)):
        return 400, {"error": "id must match " + JOB_ID.pattern}
    if not isinstance(env, dict):
        return 400, {"error": "env must map UPPER_CASE names to strings"}
    current = state(config, "checks", job)
    if current["state"] == "running":
        return 200, current
    where = folder(config, "checks", job)
    where.mkdir(parents=True, exist_ok=True)
    (where / "check.sh").write_text(script, encoding="utf-8")
    command = f"bash {shlex.quote(str(where / 'check.sh'))}"
    return start(config, "checks", job, body.get("cwd"), command, {**env, "BASE": body.get("base") or ""},
                 timeout=min(int(body.get("timeout") or 3600), 4 * 3600))


def start_review(config, body):
    """
    Starts a council review: `opencode run` in the worktree with a read-only configuration.

    :param config: Agent settings.
    :param body: {"id", "cwd", "model", "prompt", optional "title" or "session", optional "config" (the
        OPENCODE_CONFIG_CONTENT object), optional "flags" (extra `opencode run` options), optional "timeout"}.
    :returns: (HTTP status, response object).
    """
    model, prompt, flags = body.get("model"), body.get("prompt"), body.get("flags") or []
    if not (isinstance(model, str) and model and isinstance(prompt, str) and prompt):
        return 400, {"error": "model and prompt are required"}
    if not isinstance(flags, list) or not all(isinstance(f, str) and f.startswith("-") for f in flags):
        return 400, {"error": "flags must be a list of options"}
    argv = ["opencode", "run", *flags]
    if isinstance(body.get("session"), str) and body["session"]:
        argv += ["--session", body["session"]]
    elif isinstance(body.get("title"), str) and body["title"]:
        argv += ["--title", body["title"]]
    argv += ["-m", model]
    # The prompt goes in through standard input and the command line reads it back, as the conductor did over SSH
    command = " ".join(shlex.quote(a) for a in argv) + ' "$(cat)"'
    env = {"OPENCODE_CONFIG_CONTENT": json.dumps(body["config"])} if isinstance(body.get("config"), dict) else {}
    return start(config, "reviews", body.get("id"), body.get("cwd"), command, env, stdin=prompt,
                 timeout=min(int(body.get("timeout") or 930), 3600))
