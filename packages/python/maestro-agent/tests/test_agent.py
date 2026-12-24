"""
Tests for maestro-agent: settings, the Paseo allow list, the guard, jobs, task work, and the HTTP API.

The POSIX tests put fake `paseo`, `node`, and `opencode` programs on PATH and use a real git repository.
"""
import http.client
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts" / "fleet-agent"))
import agent  # noqa: E402
import core  # noqa: E402
import guard  # noqa: E402
import jobs  # noqa: E402
import work  # noqa: E402

POSIX = os.name == "posix"

FAKE_PASEO = r'''#!/usr/bin/env python3
import json, os, subprocess, sys
state = os.path.join(os.environ["FAKE_STATE"], "workspaces.json")
items = json.load(open(state)) if os.path.exists(state) else []
a = sys.argv[1:]
def opt(name):
    return a[a.index(name) + 1] if name in a else None
open(os.path.join(os.environ["FAKE_STATE"], "calls.log"), "a").write(" ".join(a) + "\n")
if a[:2] == ["workspace", "create"]:
    path, branch, base = opt("--path"), opt("--new-branch"), opt("--base")
    slug = opt("--worktree-slug") or branch.replace("/", "-")
    folder = os.path.join(os.environ["FAKE_WORKTREES"], slug)
    if os.environ.get("FAKE_WRONG_BRANCH"):
        branch = slug
    subprocess.run(["git", "-C", path, "worktree", "add", "-q", "-b", branch, folder, base], check=True)
    wid = "wks_%d" % (len(items) + 1)
    items.append({"workspaceId": wid, "cwd": folder})
    json.dump(items, open(state, "w"))
    print(json.dumps({"workspaceId": wid}))
elif a[:2] == ["workspace", "ls"]:
    print(json.dumps(items))
elif a[:1] == ["run"]:
    print(json.dumps({"agentId": "A1"}))
elif a[:1] == ["ls"]:
    print(json.dumps([{"status": "running"}]))
elif a[:1] == ["send"]:
    sys.stdout.write(sys.stdin.read()); sys.stderr.write("args:" + " ".join(a)); sys.exit(7)
'''

FAKE_NODE = '#!/bin/sh\ncat > /dev/null\n[ "$FAKE_ACCEPT" = ok ] && echo on || { echo off; exit 1; }\n'

FAKE_OPENCODE = '#!/bin/sh\necho \'{"type":"step","providerID":"bifrost","modelID":"flint-v1.1"}\'\necho "prompt:$*"\necho "config:$OPENCODE_CONFIG_CONTENT"\n'


def settings(**changes):
    """
    Builds agent settings in a throwaway folder whose work root is `work/`.

    :param changes: Keys to override.
    :returns: (settings, temporary folder).
    """
    tmp = pathlib.Path(tempfile.mkdtemp())
    (tmp / "work").mkdir()
    data = {
        "listen": "127.0.0.1:0",
        "token_file": str(tmp / "token"),
        "state_dir": str(tmp / "state"),
        "work_roots": [str(tmp / "work")],
        **changes,
    }
    (tmp / "agent.json").write_text(json.dumps(data), encoding="utf-8")
    return core.load_config(tmp / "agent.json"), tmp


def fakes(tmp, accept="ok"):
    """
    Puts the fake programs first on PATH.

    :param tmp: Test folder.
    :param accept: "ok" makes the fake node report auto-accept as on.
    :returns: The previous PATH, to restore.
    """
    bin_dir = tmp / "bin"
    bin_dir.mkdir(exist_ok=True)
    for name, text in (("paseo", FAKE_PASEO), ("node", FAKE_NODE), ("opencode", FAKE_OPENCODE)):
        (bin_dir / name).write_text(text)
        os.chmod(bin_dir / name, 0o755)
    previous = os.environ["PATH"]
    os.environ.update(PATH=str(bin_dir) + os.pathsep + previous, FAKE_STATE=str(tmp), FAKE_WORKTREES=str(tmp / "work" / "trees"),
                      FAKE_ACCEPT=accept)
    os.environ.pop("FAKE_WRONG_BRANCH", None)
    return previous


def repo(tmp):
    """
    Creates a clone with one commit on main and an `origin` remote.

    :param tmp: Test folder.
    :returns: The clone folder.
    """
    origin, clone = tmp / "origin.git", tmp / "work" / "clone"
    run = lambda *a, cwd=None: subprocess.run(a, cwd=cwd, check=True, capture_output=True)
    run("git", "init", "-q", "--bare", "-b", "main", str(origin))
    run("git", "clone", "-q", str(origin), str(clone))
    for key, value in (("user.email", "t@t"), ("user.name", "t")):
        run("git", "config", key, value, cwd=clone)
    (clone / "a.txt").write_text("a\n")
    run("git", "add", ".", cwd=clone)
    run("git", "commit", "-qm", "first", cwd=clone)
    run("git", "push", "-q", "origin", "main", cwd=clone)
    return clone


class Settings(unittest.TestCase):
    """
    Defaults, the join token, and work roots.
    """

    def test_defaults_fill_missing_guard_keys(self):
        """
        A partial guard keeps the default floor.
        """
        config, _ = settings(guard={"worktree_regex": "/demo-"})
        self.assertEqual((config["guard"]["min_free_mb"], config["guard"]["worktree_regex"]), (1500, "/demo-"))

    def test_token_is_created_once(self):
        """
        The token is random, stable, and missing without create.
        """
        config, _ = settings()
        with self.assertRaises(FileNotFoundError):
            core.read_token(config)
        first = core.read_token(config, create=True)
        self.assertGreaterEqual(len(first), 32)
        self.assertEqual(core.read_token(config), first)

    def test_work_roots(self):
        """
        Only folders at or below a work root are allowed.
        """
        config, tmp = settings()
        self.assertTrue(core.inside_roots(config, str(tmp / "work" / "x")))
        self.assertFalse(core.inside_roots(config, str(tmp)))
        self.assertFalse(core.inside_roots(config, str(tmp / "work") + "-other"))
        self.assertFalse(core.inside_roots(config, None))

    def test_meminfo_in_megabytes(self):
        """
        Kilobytes from /proc/meminfo become megabytes.
        """
        info = core.meminfo("MemTotal:  8000000 kB\nMemAvailable:  2048000 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n")
        self.assertEqual((info["available_mb"], info["swap_total_mb"]), (2000, 0))


class PaseoAllowList(unittest.TestCase):
    """
    Which Paseo calls the conductor may make.
    """

    def test_allowed_and_refused(self):
        """
        Agent and workspace calls pass; daemon changes, host switches, and non-lists do not.
        """
        for args in (["ls", "--json"], ["run", "hi"], ["workspace", "create"], ["permit", "ls"], ["agent", "stop", "a"]):
            self.assertIsNone(core.paseo_allowed(args), args)
        for args in (["daemon", "stop"], ["workspace", "setup", "w"], ["permit", "allow", "a"], ["ls", "--host", "x"],
                     ["ls", "--home=/x"], "ls", [], [1]):
            self.assertIsNotNone(core.paseo_allowed(args), args)


class Guard(unittest.TestCase):
    """
    Which lint processes the guard stops.
    """

    GUARD = {
        "worktree_regex": r"/demo-[a-z0-9-]+/",
        "min_free_mb": 1500,
        "whole_package_lint": True,
    }

    def test_keeps_the_oldest_per_worktree_and_kind(self):
        """
        A second eslint in the same worktree goes; tsc, other worktrees, and other projects stay.
        """
        procs = [
            (10, "node /w/demo-a/node_modules/.bin/eslint src/x.ts"),
            (11, "node /w/demo-a/node_modules/.bin/eslint src/y.ts"),
            (12, "node /w/demo-a/node_modules/typescript/bin/tsc --noEmit"),
            (13, "node /w/demo-b/node_modules/.bin/eslint src/z.ts"),
            (14, "node /w/other-a/node_modules/.bin/eslint ."),
        ]
        self.assertEqual(guard.victims(procs, self.GUARD, 5000), [(11, "extra eslint")])

    def test_low_memory_and_whole_package(self):
        """
        Below the floor every matching lint stops; `eslint .` stops only when forbidden; no pattern, no victims.
        """
        procs = [(10, "node /w/demo-a/node_modules/.bin/eslint . --max-warnings=0"), (20, "node /w/other/node_modules/.bin/eslint b")]
        self.assertEqual([p for p, _ in guard.victims(procs, self.GUARD, 900)], [10])
        self.assertEqual(guard.victims(procs, self.GUARD, 5000), [])
        self.assertEqual(guard.victims(procs, {**self.GUARD, "whole_package_lint": False}, 5000), [(10, "whole-package lint")])
        self.assertEqual(guard.victims(procs, {**self.GUARD, "worktree_regex": None}, 100), [])

    def test_model_seen(self):
        """
        The answering model is read from OpenCode events, the last one winning.
        """
        text = '{"providerID":"bifrost","modelID":"a"}\n{"x":1}\n{"modelID":"b"}'
        self.assertEqual(jobs.model_seen(text), "b")
        self.assertIsNone(jobs.model_seen("plain text"))


@unittest.skipUnless(POSIX, "jobs and task work run bash, git, and fake programs; the agent runs on Linux")
class Work(unittest.TestCase):
    """
    Jobs and task work against a real git repository.
    """

    def setUp(self):
        """
        Fresh settings, fakes, and a clone.
        """
        self.config, self.tmp = settings()
        self.path = fakes(self.tmp)
        self.clone = repo(self.tmp)

    def tearDown(self):
        """
        Restores PATH.
        """
        os.environ["PATH"] = self.path

    def wait(self, kind, job):
        """
        Waits up to 10 seconds for a job to finish.

        :returns: The final state, with the whole output.
        """
        for _ in range(100):
            found = jobs.state(self.config, kind, job, full=True)
            if found["state"] != "running":
                return found
            time.sleep(0.1)
        self.fail("job did not finish")

    def start(self, **changes):
        """
        Starts the demo task.

        :returns: (status, body).
        """
        body = {"clone": str(self.clone), "name": "demo", "branch": "task/demo", "base": "origin/main", "slug": "p-demo",
                "model": "bifrost/x", "prompt": "do it", "labels": {"project": "p"}, "config": {"model": "bifrost/x"},
                "setup": "touch .ready", "auto_accept": "export default 1", **changes}
        return work.start_task(self.config, body)

    def test_check_job_env_result_and_full_output(self):
        """
        The script sees BASE, LOCK, and extra variables; the exit code, RESULT line, and every line are kept.
        """
        script = 'echo "base=$BASE lock=$LOCK x=$X"; for i in $(seq 100); do echo "ok $i"; done; echo "RESULT checks-pass"; exit 3'
        status, _ = jobs.start_check(self.config, {"id": "t1", "cwd": str(self.clone), "script": script, "base": "main", "env": {"X": "1"}})
        self.assertEqual(status, 202)
        found = self.wait("checks", "t1")
        self.assertEqual((found["state"], found["exit"], found["result"]), ("done", 3, "RESULT checks-pass"))
        self.assertIn("base=main lock=/tmp/gti-heavy.lock x=1", found["output"])
        self.assertIn("ok 1\n", found["output"])
        self.assertEqual(len(jobs.state(self.config, "checks", "t1")["output"].splitlines()), 60)

    def test_running_job_is_reused_and_bad_requests_refused(self):
        """
        A running job is returned instead of started again; folders outside the roots, bad ids, and env are refused.
        """
        jobs.start_check(self.config, {"id": "slow", "cwd": str(self.clone), "script": "sleep 2"})
        status, body = jobs.start_check(self.config, {"id": "slow", "cwd": str(self.clone), "script": "sleep 2"})
        self.assertEqual((status, body["state"]), (200, "running"))
        self.assertEqual(jobs.start_check(self.config, {"id": "a", "cwd": str(self.tmp), "script": "true"})[0], 403)
        self.assertEqual(jobs.start_check(self.config, {"id": "../a", "cwd": str(self.clone), "script": "true"})[0], 400)
        self.assertEqual(jobs.start_check(self.config, {"id": "a", "cwd": str(self.clone), "script": "true", "env": {"x": "1"}})[0], 400)

    def test_review_job_reports_the_answering_model(self):
        """
        A review runs opencode with the prompt, the read-only config, and a title, and reports the real model.
        """
        body = {"id": "r1", "cwd": str(self.clone), "model": "bifrost/gwci/ci/free", "prompt": "review it", "title": "t",
                "config": {"permission": "read"}, "flags": ["--standalone"]}
        self.assertEqual(jobs.start_review(self.config, body)[0], 202)
        found = self.wait("reviews", "r1")
        self.assertEqual((found["exit"], found["model"]), (0, "bifrost/flint-v1.1"))
        self.assertIn("prompt:run --standalone --title t -m bifrost/gwci/ci/free review it", found["output"])
        self.assertIn('config:{"permission": "read"}', found["output"])

    def test_start_task_in_one_step(self):
        """
        The task gets a worktree on its branch, setup, an excluded opencode.json, an agent, and auto-accept.
        """
        status, body = self.start()
        self.assertEqual(status, 200, body)
        folder = pathlib.Path(body["dir"])
        self.assertEqual((body["agent"], body["workspace"]), ("A1", "wks_1"))
        self.assertTrue((folder / ".ready").exists())
        self.assertEqual(json.loads((folder / "opencode.json").read_text()), {"model": "bifrost/x"})
        self.assertEqual(subprocess.run(["git", "-C", str(folder), "status", "--porcelain"], capture_output=True, text=True).stdout.strip(), "?? .ready")
        calls = (self.tmp / "calls.log").read_text()
        self.assertIn("run --no-wait --json --title demo --provider opencode/bifrost/x --mode build --workspace wks_1 --label project=p do it", calls)
        # Resume on the same workspace
        status, again = self.start(workspace="wks_1")
        self.assertEqual((status, again["dir"]), (200, body["dir"]))

    def test_start_task_refuses_a_workspace_on_another_branch(self):
        """
        A workspace that Paseo put on another branch is archived, and no agent starts.
        """
        os.environ["FAKE_WRONG_BRANCH"] = "1"
        status, body = self.start()
        self.assertEqual(status, 409, body)
        calls = (self.tmp / "calls.log").read_text()
        self.assertIn("workspace archive wks_1", calls)
        self.assertNotIn("\nrun ", calls)

    def test_start_task_discards_the_agent_without_auto_accept(self):
        """
        When auto-accept does not stick, the agent is stopped and archived.
        """
        os.environ["FAKE_ACCEPT"] = "no"
        status, body = self.start()
        self.assertEqual(status, 502, body)
        calls = (self.tmp / "calls.log").read_text()
        self.assertIn("agent stop A1", calls)
        self.assertIn("archive A1", calls)

    def test_progress_review_material_and_bundle(self):
        """
        Progress follows commits and uncommitted work; the review files and the bundle come from the branch.
        """
        _, body = self.start()
        folder = body["dir"]
        status, before = work.progress(self.config, folder, "origin/main")
        self.assertEqual((status, before["ahead"], before["finished"]), (200, 0, False))
        pathlib.Path(folder, "package-lock.json").write_text("{}")
        pathlib.Path(folder, "b.txt").write_text("b\n")
        subprocess.run(["git", "-C", folder, "add", "b.txt"], check=True)
        subprocess.run(["git", "-C", folder, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "b"], check=True)
        pathlib.Path(folder, ".ready").unlink()
        _, after = work.progress(self.config, folder, "origin/main", ["package-lock.json"])
        self.assertEqual((after["ahead"], after["finished"]), (1, True))
        self.assertNotEqual(after["hash"], before["hash"])
        self.assertFalse(pathlib.Path(folder, "package-lock.json").exists())
        status, material = work.review_material(self.config, {"dir": folder, "base": "origin/main", "task": "the task", "exclude": ["yarn.lock"]})
        self.assertEqual(status, 200)
        self.assertIn("+b", pathlib.Path(folder, ".reference", "review.diff").read_text())
        self.assertEqual(len(material["sha1"]), 40)
        status, data = work.bundle(self.config, folder, "task/demo")
        self.assertEqual(status, 200)
        self.assertTrue(data.startswith(b"# v2 git bundle") or data.startswith(b"# v3 git bundle"))
        self.assertEqual(work.bundle(self.config, str(self.tmp), "task/demo")[0], 403)


@unittest.skipUnless(POSIX, "the fake paseo is a script; the agent runs on Linux")
class Http(unittest.TestCase):
    """
    The HTTP API end to end on a loopback port.
    """

    def setUp(self):
        """
        Starts the API on a free port with the fakes on PATH.
        """
        self.config, self.tmp = settings()
        self.path = fakes(self.tmp)
        agent.Handler.config = self.config
        agent.Handler.token = core.read_token(self.config, create=True)
        self.server = agent.ThreadingHTTPServer(("127.0.0.1", 0), agent.Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        """
        Stops the server and restores PATH.
        """
        self.server.shutdown()
        os.environ["PATH"] = self.path

    def call(self, method, path, body=None, token=True):
        """
        Sends one request.

        :returns: (status, parsed JSON body).
        """
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=10)
        headers = {"Authorization": f"Bearer {agent.Handler.token}"} if token else {}
        data = json.dumps(body).encode() if body is not None else None
        conn.request(method, path, body=data, headers=headers)
        r = conn.getresponse()
        try:
            return r.status, json.loads(r.read() or b"{}")
        finally:
            conn.close()

    def test_token_required_and_unknown_paths(self):
        """
        Requests without the token are refused, and unknown paths answer 404.
        """
        self.assertEqual(self.call("GET", "/v1/node", token=False)[0], 401)
        self.assertEqual(self.call("GET", "/v1/nothing")[0], 404)

    def test_node_and_paseo(self):
        """
        /v1/node counts running agents; /v1/paseo returns the exit code and both streams, and refuses other calls.
        """
        status, body = self.call("GET", "/v1/node?label=project%3Ddemo")
        self.assertEqual((status, body["paseo"]["running"]), (200, 1))
        status, body = self.call("POST", "/v1/paseo", {"args": ["send", "a1"], "stdin": "hello", "timeout": 30})
        self.assertEqual((status, body["exit"], body["stdout"]), (200, 7, "hello"))
        self.assertIn("args:send a1", body["stderr"])
        self.assertEqual(self.call("POST", "/v1/paseo", {"args": ["daemon", "stop"]})[0], 403)

    def test_accept(self):
        """
        /v1/accept reports whether auto-accept stayed on.
        """
        status, body = self.call("POST", "/v1/accept", {"agents": ["A1"], "script": "x"})
        self.assertEqual((status, body["ok"]), (200, True))
        self.assertEqual(self.call("POST", "/v1/accept", {"agents": "A1"})[0], 400)


if __name__ == "__main__":
    unittest.main()
