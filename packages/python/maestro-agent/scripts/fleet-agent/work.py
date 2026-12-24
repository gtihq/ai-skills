"""
Task work on the machine: start a task in one step, auto-accept, worktree progress, review material, and
branch bundles for landing.
"""
import hashlib
import json
import os
import pathlib
import re
import subprocess
import urllib.parse
import urllib.request

import core

NAME = re.compile(r"^[A-Za-z0-9._/-]{1,120}$")


def git(config, folder, *args, timeout=300):
    """
    Runs git in a folder.

    :param config: Agent settings.
    :param folder: Repository or worktree.
    :param args: git arguments.
    :param timeout: Seconds before the call is abandoned.
    :returns: (exit code, standard output, standard error).
    """
    return core.run(config, ["git", "-C", folder, *args], timeout=timeout)


def worktree_of(config, clone, branch):
    """
    Finds the worktree that has a branch checked out.

    :param config: Agent settings.
    :param clone: The project clone.
    :param branch: Branch name without refs/heads/.
    :returns: The worktree folder, or None.
    """
    _, out, _ = git(config, clone, "worktree", "list", "--porcelain")
    folder = None
    for line in out.splitlines():
        if line.startswith("worktree "):
            folder = line[9:]
        elif line == f"branch refs/heads/{branch}":
            return folder
    return None


def workspace_dir(config, workspace):
    """
    Reads a Paseo workspace's folder.

    :param config: Agent settings.
    :param workspace: Workspace id.
    :returns: Its folder, or None when Paseo does not list it.
    """
    items = core.paseo_json(config, ["workspace", "ls", "--json"]) or []
    items = items if isinstance(items, list) else items.get("workspaces", [])
    return next((w.get("cwd") for w in items if w.get("workspaceId") == workspace), None)


def dispose_opencode(folder):
    """
    Asks every local `opencode serve` to forget a folder, so it reads the folder's new opencode.json.

    OpenCode keeps the first configuration it read for a folder; without this, a new model is "not found".

    :param folder: Worktree folder.
    :returns: Number of servers asked.
    """
    try:
        listing = subprocess.run(["ps", "ax", "-o", "args"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return 0
    ports = set(re.findall(r"opencode serve\b.*?--port[ =](\d+)", listing))
    for port in ports:
        url = f"http://127.0.0.1:{port}/instance/dispose?directory={urllib.parse.quote(folder, safe='')}"
        try:
            urllib.request.urlopen(urllib.request.Request(url, method="POST"), timeout=10).read()
        except OSError:
            pass
    return len(ports)


def accept(config, agents, script, cwd=None):
    """
    Turns auto-accept on for Paseo agents with the conductor's script, which reads the value back.

    :param config: Agent settings.
    :param agents: Agent ids.
    :param script: The auto-accept module source (the conductor's auto-accept.mjs).
    :param cwd: Folder to run node in.
    :returns: (True when every agent kept auto-accept on, the script's output).
    """
    code, out, err = core.run(config, ["node", "--input-type=module", "-", *agents], cwd=cwd, stdin=script, timeout=120)
    return code == 0, (out + err)[-2000:]


def start_task(config, body):
    """
    Prepares a task's worktree and starts its Paseo agent, in one step.

    It fetches the clone, creates the workspace on a new branch (or reuses the given one to resume), checks
    that the workspace really is on that branch, runs the host's setup command, writes opencode.json and keeps
    it out of git, makes local OpenCode servers forget the folder, runs the agent, and turns auto-accept on
    when a script is given. When auto-accept does not stick the agent is stopped and archived.

    :param config: Agent settings.
    :param body: {"clone", "name", "branch", "base", "prompt", "model", optional "workspace", "provider"
        (default opencode), "mode" (default build), "title", "slug", "labels", "setup", "config", "auto_accept"
        (the auto-accept.mjs source)}.
    :returns: (HTTP status, {"agent", "dir", "workspace"} or {"error", ...}).
    """
    clone, branch, prompt, model = body.get("clone"), body.get("branch"), body.get("prompt"), body.get("model")
    if not (isinstance(branch, str) and NAME.match(branch) and isinstance(prompt, str) and prompt and isinstance(model, str) and model):
        return 400, {"error": "branch, prompt, and model are required"}
    if not core.inside_roots(config, clone) or not os.path.isdir(clone):
        return 403, {"error": "clone is not under a work root"}
    name = body.get("name") or branch.rsplit("/", 1)[-1]
    title = body.get("title") or name
    workspace = body.get("workspace")
    git(config, clone, "fetch", "-q", "origin")
    if workspace:
        folder = workspace_dir(config, workspace)
        if not folder:
            return 404, {"error": f"workspace {workspace} not found"}
    else:
        args = ["workspace", "create", "--json", "--isolation", "worktree", "--path", clone, "--title", title,
                "--mode", "branch-off", "--new-branch", branch, "--base", body.get("base") or "origin/main"]
        if body.get("slug"):
            args += ["--worktree-slug", body["slug"]]
        code, out, err = core.paseo(config, args, timeout=300)
        found = re.search(r"wks_\w+", out)
        if not found:
            return 502, {"error": "workspace create failed", "output": (out + err)[-600:]}
        workspace = found[0]
        folder = workspace_dir(config, workspace)
    # Paseo gives a second workspace a "-1" folder on another branch; an agent there works without the task's files
    if not folder or os.path.realpath(worktree_of(config, clone, branch) or "") != os.path.realpath(folder):
        if not body.get("workspace"):
            core.paseo(config, ["workspace", "archive", workspace])
        return 409, {"error": f"workspace {workspace} is not on {branch}", "dir": folder}
    if not core.inside_roots(config, folder):
        return 403, {"error": "the worktree is not under a work root", "dir": folder}
    if isinstance(body.get("setup"), str) and body["setup"].strip():
        code, out, err = core.run(config, ["bash", "-c", body["setup"]], cwd=folder, timeout=600)
        if code:
            return 502, {"error": "setup failed", "output": (out + err)[-600:], "dir": folder, "workspace": workspace}
    if isinstance(body.get("config"), dict):
        pathlib.Path(folder, "opencode.json").write_text(json.dumps(body["config"]), encoding="utf-8")
        _, common, _ = git(config, folder, "rev-parse", "--git-common-dir")
        exclude = pathlib.Path(folder, common.strip(), "info", "exclude")
        exclude.parent.mkdir(parents=True, exist_ok=True)
        lines = exclude.read_text(encoding="utf-8").splitlines() if exclude.exists() else []
        if "/opencode.json" not in lines:
            exclude.write_text("\n".join(lines + ["/opencode.json"]) + "\n", encoding="utf-8")
        dispose_opencode(folder)
    labels = body.get("labels") or {}
    args = ["run", "--no-wait", "--json", "--title", title, "--provider", f"{body.get('provider') or 'opencode'}/{model}",
            "--mode", body.get("mode") or "build", "--workspace", workspace]
    for key, value in labels.items():
        args += ["--label", f"{key}={value}"]
    code, out, err = core.paseo(config, args + [prompt], timeout=180)
    agent = re.search(r'"(?:agentId|id)":\s*"([^"]+)"', out)
    if code or not agent:
        return 502, {"error": "paseo run failed", "output": (out + err)[-600:], "dir": folder, "workspace": workspace}
    if isinstance(body.get("auto_accept"), str) and body["auto_accept"].strip():
        ok, output = accept(config, [agent[1]], body["auto_accept"], folder)
        if not ok:
            # Without auto-accept the agent stops at its first permission prompt, and nobody is there to answer
            core.paseo(config, ["agent", "stop", agent[1]])
            core.paseo(config, ["archive", agent[1]])
            return 502, {"error": "auto-accept did not turn on; the agent was discarded", "output": output,
                         "dir": folder, "workspace": workspace}
    return 200, {"agent": agent[1], "dir": folder, "workspace": workspace}


def progress(config, folder, base, drop=()):
    """
    Reads a worktree's progress for the conductor.

    :param config: Agent settings.
    :param folder: Worktree under a work root.
    :param base: Base ref, such as origin/main.
    :param drop: Untracked files to delete first, a per-project habit such as package-lock.json.
    :returns: (HTTP status, {"head", "ahead", "clean", "finished", "hash"}). The hash covers HEAD, the uncommitted
        diff, and the untracked files, so it changes whenever the agent did anything.
    """
    if not core.inside_roots(config, folder) or not os.path.isdir(folder):
        return 403, {"error": "dir is not under a work root"}
    for name in drop:
        path = pathlib.Path(folder, name)
        if NAME.match(name) and ".." not in name and path.is_file() and git(config, folder, "ls-files", "--error-unmatch", name)[0]:
            path.unlink()
    _, head, _ = git(config, folder, "rev-parse", "HEAD")
    _, ahead, _ = git(config, folder, "rev-list", "--count", f"{base}..HEAD")
    _, status, _ = git(config, folder, "status", "--porcelain")
    _, diff, _ = git(config, folder, "diff", "HEAD")
    _, untracked, _ = git(config, folder, "ls-files", "--others", "--exclude-standard")
    count = int(ahead.strip() or 0) if ahead.strip().isdigit() else 0
    digest = hashlib.sha1((head + diff + untracked).encode("utf-8", "replace")).hexdigest()
    return 200, {"head": head.strip(), "ahead": count, "clean": not status.strip(),
                 "finished": count > 0 and not status.strip(), "hash": digest}


def review_material(config, body):
    """
    Writes what the council reads into the worktree: the task and the whole change.

    :param config: Agent settings.
    :param body: {"dir", "base", "task", optional "exclude" (paths left out of the diff, such as yarn.lock)}.
    :returns: (HTTP status, {"sha1"} of the diff).
    """
    folder, base, task = body.get("dir"), body.get("base"), body.get("task")
    if not core.inside_roots(config, folder) or not os.path.isdir(folder):
        return 403, {"error": "dir is not under a work root"}
    if not (isinstance(base, str) and NAME.match(base) and isinstance(task, str)):
        return 400, {"error": "base and task are required"}
    exclude = [f":!{x}" for x in body.get("exclude") or [] if isinstance(x, str) and NAME.match(x)]
    code, diff, err = git(config, folder, "diff", f"{base}...HEAD", "--", ".", *exclude)
    if code:
        return 502, {"error": "git diff failed", "output": err[-600:]}
    ref = pathlib.Path(folder, ".reference")
    ref.mkdir(exist_ok=True)
    (ref / "review-task.md").write_text(task, encoding="utf-8")
    (ref / "review.diff").write_text(diff, encoding="utf-8")
    return 200, {"sha1": hashlib.sha1(diff.encode("utf-8", "replace")).hexdigest()}


def bundle(config, folder, branch):
    """
    Packs one branch as a git bundle, so the conductor can fetch it without SSH.

    :param config: Agent settings.
    :param folder: Worktree or clone under a work root.
    :param branch: Branch name.
    :returns: (HTTP status, bundle bytes or an error object).
    """
    if not core.inside_roots(config, folder) or not os.path.isdir(folder):
        return 403, {"error": "dir is not under a work root"}
    if not (isinstance(branch, str) and NAME.match(branch)):
        return 400, {"error": "branch is required"}
    try:
        r = subprocess.run(["git", "-C", folder, "bundle", "create", "-", f"refs/heads/{branch}"],
                           capture_output=True, timeout=300, env=core.env_with_paseo(config))
    except subprocess.TimeoutExpired:
        return 504, {"error": "git bundle timed out"}
    if r.returncode:
        return 502, {"error": "git bundle failed", "output": r.stderr.decode("utf-8", "replace")[-600:]}
    return 200, r.stdout
