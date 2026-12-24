"""
maestro-agent: the node service of Maestro's fleet mode.

It runs natively on each worker machine, next to the Paseo daemon, and gives the fleet conductor one HTTP
API over the private network instead of a shell over SSH. Every request needs the join token as a Bearer
token. Endpoints:

- GET  /v1/node[?label=k=v]                      capacity and Paseo state
- POST /v1/paseo                                 one allowed Paseo CLI call
- POST /v1/tasks                                 prepare a worktree and start an agent, in one step
- POST /v1/accept                                auto-accept for existing agents
- GET  /v1/worktree?dir=&base=[&drop=]           a worktree's progress
- POST /v1/review-material                       write the task and the diff for the council
- POST /v1/checks, GET /v1/checks/<id>[?full=1]  detached project checks
- POST /v1/reviews, GET /v1/reviews/<id>[?full=1] detached council reviews
- GET  /v1/bundle?dir=&branch=                   one branch as a git bundle

Usage: python3 agent.py serve | token | node [--config <file>]
"""
import argparse
import hmac
import json
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import core
import guard
import jobs
import work


class Handler(BaseHTTPRequestHandler):
    """
    The agent's HTTP API. `config` and `token` are set on the class by serve().
    """

    config = None
    token = ""

    def log_message(self, fmt, *args):
        """
        Logs one request line; the token is in a header and never logged.
        """
        print(f"[http] {self.address_string()} {fmt % args}", flush=True)

    def reply(self, status, body):
        """
        Sends a JSON response, or raw bytes as a download.

        :param status: HTTP status.
        :param body: JSON-serializable object, or bytes.
        """
        raw = isinstance(body, bytes)
        data = body if raw else json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/octet-stream" if raw else "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def authorized(self):
        """
        Checks the Bearer token in constant time.

        :returns: True when the request carries the join token.
        """
        given = self.headers.get("Authorization", "")
        return bool(self.token) and hmac.compare_digest(given.encode(), f"Bearer {self.token}".encode())

    def body(self):
        """
        Reads a JSON object body of at most 8 MiB.

        :returns: The parsed object, or None when it is missing, too large, or not a JSON object.
        """
        size = int(self.headers.get("Content-Length") or 0)
        if not 0 < size <= 8 * 2**20:
            return None
        try:
            data = json.loads(self.rfile.read(size))
        except ValueError:
            return None
        return data if isinstance(data, dict) else None

    def do_GET(self):
        """
        Serves the read endpoints.
        """
        if not self.authorized():
            return self.reply(401, {"error": "unauthorized"})
        url = urllib.parse.urlsplit(self.path)
        q = {k: v[-1] for k, v in urllib.parse.parse_qs(url.query).items()}
        path, cfg = url.path, self.config
        if path == "/v1/node":
            return self.reply(200, core.node_info(cfg, q.get("label")))
        if path == "/v1/worktree":
            drop = [x for x in q.get("drop", "").split(",") if x]
            return self.reply(*work.progress(cfg, q.get("dir"), q.get("base") or "origin/main", drop))
        if path == "/v1/bundle":
            return self.reply(*work.bundle(cfg, q.get("dir"), q.get("branch")))
        for kind in jobs.KINDS:
            if path.startswith(f"/v1/{kind}/"):
                return self.reply(200, jobs.state(cfg, kind, path.rsplit("/", 1)[1], full=q.get("full") == "1"))
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        """
        Serves the endpoints that act.
        """
        if not self.authorized():
            return self.reply(401, {"error": "unauthorized"})
        body, cfg = self.body(), self.config
        if body is None:
            return self.reply(400, {"error": "a JSON object body is required"})
        if self.path == "/v1/paseo":
            reason = core.paseo_allowed(body.get("args"))
            if reason:
                return self.reply(403, {"error": reason})
            stdin = body.get("stdin") if isinstance(body.get("stdin"), str) else None
            code, out, err = core.paseo(cfg, body["args"], stdin, min(int(body.get("timeout") or 180), 600))
            return self.reply(200, {"exit": code, "stdout": out, "stderr": err})
        if self.path == "/v1/tasks":
            return self.reply(*work.start_task(cfg, body))
        if self.path == "/v1/accept":
            agents, script = body.get("agents"), body.get("script")
            if not (isinstance(agents, list) and agents and all(isinstance(a, str) for a in agents) and isinstance(script, str)):
                return self.reply(400, {"error": "agents and script are required"})
            ok, output = work.accept(cfg, agents, script)
            return self.reply(200, {"ok": ok, "output": output})
        if self.path == "/v1/review-material":
            return self.reply(*work.review_material(cfg, body))
        if self.path == "/v1/checks":
            return self.reply(*jobs.start_check(cfg, body))
        if self.path == "/v1/reviews":
            return self.reply(*jobs.start_review(cfg, body))
        self.reply(404, {"error": "not found"})


def serve(config):
    """
    Starts the guard and the HTTP API, and runs until interrupted.

    :param config: Agent settings.
    """
    Handler.config = config
    Handler.token = core.read_token(config, create=True)
    host, _, port = config["listen"].rpartition(":")
    stop = threading.Event()
    if config["guard"].get("worktree_regex"):
        threading.Thread(target=guard.loop, args=(config, stop), daemon=True).start()
    server = ThreadingHTTPServer((host, int(port)), Handler)
    print(f"[agent] maestro-agent {core.VERSION} on {config['listen']}", flush=True)
    try:
        server.serve_forever()
    finally:
        stop.set()


def main(argv=None):
    """
    Command line entry point.

    :param argv: Arguments, sys.argv[1:] by default.
    :returns: Process exit code.
    """
    parser = argparse.ArgumentParser(description="maestro-agent: the node service of Maestro's fleet mode")
    parser.add_argument("command", choices=["serve", "token", "node"])
    parser.add_argument("--config", default=str(core.CONFIG))
    args = parser.parse_args(argv)
    config = core.load_config(args.config)
    if args.command == "serve":
        serve(config)
    elif args.command == "token":
        # Prints the join token for the conductor's settings; it is created on first use
        print(core.read_token(config, create=True))
    else:
        print(json.dumps(core.node_info(config), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
