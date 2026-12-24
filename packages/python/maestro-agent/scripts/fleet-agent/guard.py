"""
The guard: one lint or typecheck per worktree, all of them stopped below a memory floor, and optionally no
whole-package lint. It only touches processes whose command line matches this fleet's worktree pattern.
"""
import os
import pathlib
import re
import signal

import core

LINT = re.compile(r"node_modules/(?:\.bin/)?(eslint|tsc)\b|node_modules/typescript/bin/(tsc)\b")


def processes():
    """
    Lists the machine's processes with their full command line.

    :returns: [(pid, command line)], empty off Linux.
    """
    out = []
    for entry in pathlib.Path("/proc").glob("[0-9]*"):
        try:
            cmd = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace").strip()
        except OSError:
            continue
        if cmd:
            out.append((int(entry.name), cmd))
    return out


def victims(procs, guard, available_mb):
    """
    Chooses which lint and typecheck processes to stop.

    Keeps the oldest (lowest pid) eslint and tsc per worktree, stops all of them below the memory floor, and
    stops whole-package `eslint .` runs when the project forbids them.

    :param procs: [(pid, command line)].
    :param guard: The `guard` settings.
    :param available_mb: Available memory, or None when unknown.
    :returns: [(pid, reason)].
    """
    pattern = guard.get("worktree_regex")
    if not pattern:
        return []
    tree = re.compile(pattern)
    seen, chosen = set(), []
    for pid, cmd in sorted(procs):
        m, w = LINT.search(cmd), tree.search(cmd)
        if not (m and w):
            continue
        kind = m[1] or m[2]
        if available_mb is not None and available_mb < guard["min_free_mb"]:
            chosen.append((pid, f"low memory {available_mb}MB"))
        elif not guard.get("whole_package_lint", True) and kind == "eslint" and re.search(r"eslint \.(\s|$)", cmd):
            chosen.append((pid, "whole-package lint"))
        elif (w[0], kind) in seen:
            chosen.append((pid, f"extra {kind}"))
        else:
            seen.add((w[0], kind))
    return chosen


def loop(config, stop):
    """
    Runs the guard every interval until stopped.

    :param config: Agent settings.
    :param stop: threading.Event that ends the loop.
    """
    guard = config["guard"]
    while not stop.wait(guard["interval"]):
        for pid, reason in victims(processes(), guard, core.meminfo().get("available_mb")):
            try:
                os.kill(pid, signal.SIGTERM)
                print(f"[guard] stopped {pid}: {reason}", flush=True)
            except OSError:
                pass
