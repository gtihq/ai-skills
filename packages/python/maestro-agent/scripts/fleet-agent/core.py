"""
Settings, capacity, and process helpers shared by the maestro-agent modules.
"""
import json
import os
import pathlib
import re
import secrets
import shutil
import socket
import subprocess

VERSION = "0.2.0"
CONFIG = pathlib.Path(os.environ.get("MAESTRO_AGENT_CONFIG") or pathlib.Path.home() / ".config/maestro-agent/agent.json")

DEFAULTS = {
    "listen": "127.0.0.1:7810",
    "token_file": "~/.config/maestro-agent/token",
    "state_dir": "~/.local/state/maestro-agent",
    "paseo_home": None,
    "lock": "/tmp/gti-heavy.lock",
    "work_roots": [],
    "disks": ["/"],
    "guard": {
        "interval": 60,
        "worktree_regex": None,
        "min_free_mb": 1500,
        "whole_package_lint": True,
    },
}

# Paseo subcommands the conductor may call. Anything that changes the daemon itself stays out.
PASEO_ALLOWED = {
    "ls": None,
    "run": None,
    "send": None,
    "inspect": None,
    "logs": None,
    "stop": None,
    "archive": None,
    "agent": {"stop"},
    "workspace": {"ls", "create", "archive"},
    "permit": {"ls"},
    "provider": {"ls", "models"},
}


# region Settings


def load_config(path=CONFIG):
    """
    Reads the agent settings and fills in the defaults.

    :param path: JSON settings file; a missing file means every default.
    :returns: The settings, with `guard` merged key by key and paths expanded.
    """
    path = pathlib.Path(path)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    config = {**DEFAULTS, **data, "guard": {**DEFAULTS["guard"], **data.get("guard", {})}}
    for key in ("token_file", "state_dir"):
        config[key] = os.path.expanduser(config[key])
    config["work_roots"] = [os.path.realpath(os.path.expanduser(r)) for r in config["work_roots"]]
    return config


def read_token(config, create=False):
    """
    Reads the join token, creating a random one with owner-only permissions when asked.

    The token gives the same power as a shell on this machine (check jobs run any bash), so keep it like an
    SSH key: one per machine, in the secret store, never in an image or the infrastructure repository.

    :param config: Agent settings.
    :param create: Create the file when it does not exist.
    :returns: The token text.
    :raises FileNotFoundError: When the file is missing and create is false.
    """
    path = pathlib.Path(config["token_file"])
    if not path.exists() and create:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_urlsafe(32) + "\n", encoding="utf-8")
        os.chmod(path, 0o600)
    return path.read_text(encoding="utf-8").strip()


def inside_roots(config, folder):
    """
    Tells whether a folder is one of the allowed work roots or below one.

    :param config: Agent settings.
    :param folder: Folder a request wants to work in.
    :returns: True when its real path is under a work root.
    """
    if not isinstance(folder, str) or not folder:
        return False
    real = os.path.realpath(folder)
    return any(real == root or real.startswith(root + os.sep) for root in config["work_roots"])


# endregion

# region Processes


def env_with_paseo(config, extra=None):
    """
    Builds the environment for child processes: ~/.local/bin on PATH and this machine's PASEO_HOME.

    :param config: Agent settings.
    :param extra: Optional variables to add.
    :returns: Environment mapping.
    """
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([os.path.expanduser("~/.local/bin"), os.path.expanduser("~/.opencode/bin"), env.get("PATH", "")])
    if config.get("paseo_home"):
        env["PASEO_HOME"] = os.path.expanduser(config["paseo_home"])
    env.update(extra or {})
    return env


def run(config, argv, cwd=None, stdin=None, timeout=180, env=None):
    """
    Runs one program without a shell.

    :param config: Agent settings.
    :param argv: Program and arguments; the program is looked up on the agent's PATH.
    :param cwd: Working folder.
    :param stdin: Optional text for standard input.
    :param timeout: Seconds before the call is abandoned.
    :param env: Extra environment variables.
    :returns: (exit code, standard output, standard error); 127 when the program is missing, 124 on timeout.
    """
    full = env_with_paseo(config, env)
    binary = shutil.which(argv[0], path=full["PATH"])
    if not binary:
        return 127, "", f"{argv[0]} not found"
    try:
        r = subprocess.run([binary, *argv[1:]], cwd=cwd, input=stdin, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, env=full)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return 124, "", f"{argv[0]} timed out after {timeout}s"


def paseo_allowed(args):
    """
    Checks one Paseo call against the allowed subcommands.

    :param args: Argument list after `paseo`.
    :returns: None when allowed, otherwise the reason.
    """
    if not isinstance(args, list) or not args or not all(isinstance(a, str) for a in args):
        return "args must be a non-empty list of strings"
    if args[0] not in PASEO_ALLOWED:
        return f"paseo {args[0]} is not allowed"
    subs = PASEO_ALLOWED[args[0]]
    if subs is not None and (len(args) < 2 or args[1] not in subs):
        return f"paseo {args[0]} {args[1] if len(args) > 1 else ''} is not allowed".strip()
    if any(a in ("--host", "--home") or a.startswith(("--host=", "--home=")) for a in args):
        return "--host and --home are set by the agent"
    return None


def paseo(config, args, stdin=None, timeout=180):
    """
    Runs the local Paseo CLI with this machine's Paseo home.

    :param config: Agent settings.
    :param args: Argument list after `paseo`.
    :param stdin: Optional text for standard input.
    :param timeout: Seconds before the call is abandoned.
    :returns: (exit code, standard output, standard error).
    """
    return run(config, ["paseo", *args], stdin=stdin, timeout=timeout)


def paseo_json(config, args, timeout=120):
    """
    Runs a Paseo listing that prints JSON.

    :param config: Agent settings.
    :param args: Argument list after `paseo`, with --json.
    :param timeout: Seconds before the call is abandoned.
    :returns: The parsed value, or None when Paseo failed or printed something else.
    """
    code, out, _ = paseo(config, args, timeout=timeout)
    try:
        return json.loads(out) if code == 0 else None
    except ValueError:
        return None


# endregion

# region Capacity


def meminfo(text=None):
    """
    Reads available memory and swap from /proc/meminfo.

    :param text: File content, for tests; read from /proc when omitted.
    :returns: Megabytes of total and available memory and of total and free swap, or {} off Linux.
    """
    if text is None:
        try:
            text = pathlib.Path("/proc/meminfo").read_text(encoding="utf-8")
        except OSError:
            return {}
    values = {m[1]: int(m[2]) // 1024 for m in re.finditer(r"^(\w+):\s+(\d+)", text, re.M)}
    return {
        "total_mb": values.get("MemTotal"),
        "available_mb": values.get("MemAvailable"),
        "swap_total_mb": values.get("SwapTotal"),
        "swap_free_mb": values.get("SwapFree"),
    }


def node_info(config, label=None):
    """
    Describes the machine for the conductor's scheduler.

    :param config: Agent settings.
    :param label: Optional Paseo label, such as project=covil, to count that project's running agents.
    :returns: Host name, version, memory, disks, load, CPU count, and Paseo state.
    """
    disks = {}
    for path in config["disks"]:
        try:
            usage = shutil.disk_usage(path)
            disks[path] = {"free_mb": usage.free // 2**20, "total_mb": usage.total // 2**20}
        except OSError as err:
            disks[path] = {"error": str(err)}
    agents = paseo_json(config, ["ls", "-g", "--json"] + (["--label", label] if label else []))
    return {
        "host": socket.gethostname(),
        "version": VERSION,
        "memory": meminfo(),
        "disks": disks,
        "cpus": os.cpu_count(),
        "load": list(os.getloadavg()) if hasattr(os, "getloadavg") else None,
        "paseo": {
            "ok": agents is not None,
            "running": sum(1 for a in agents or [] if a.get("status") in ("running", "initializing")),
        },
    }


# endregion
