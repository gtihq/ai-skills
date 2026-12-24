# Maestro agent

The node service of Maestro's fleet mode: it runs on each worker machine and gives the conductor one small, authenticated API instead of a shell.

## Overview

[Maestro fleet](../maestro-fleet/README.md) is the control plane; this package is the part that lives on every machine that does the work, like the agent next to a k3s server. It runs natively as a systemd user service, not in a container, because it has to reach the machine itself: the Paseo daemon listens only on `127.0.0.1`, and the checks use the machine's git, runtimes, worktrees, and Docker. [Maestro](../../../skills/maestro/README.md) installs it in fleet mode, and `node packages/cli build` copies `scripts/fleet-agent/` into the skill.

It uses only the Python standard library. Every request carries the join token as a Bearer token; bind it to the private network address (Tailscale or NetBird), never to a public one.

```text
  maestro-fleet ──HTTP + token over the tailnet──> maestro-agent ──> paseo CLI (127.0.0.1 daemon)
                                                        ├──> check jobs: bash verify script in a worktree, detached
                                                        └──> guard: one lint per worktree, memory floor
```

| Endpoint | What it does |
|----------|--------------|
| `GET /v1/node[?label=project=<name>]` | Host name, memory and swap, free disk per configured path, load, CPU count, and whether Paseo answers, with the running agents for the label |
| `POST /v1/paseo` | One Paseo CLI call: `{"args": [...], "stdin": "...", "timeout": 180}` (at most 600 s). Returns `exit`, `stdout`, and `stderr` apart. Only agent, workspace, permit listing, and provider listing subcommands are allowed, and `--host` and `--home` are refused |
| `POST /v1/tasks` | Starts a task in one step: fetches the clone, creates the Paseo workspace on the task branch (or reuses `workspace` to resume), refuses and archives a workspace that landed on another branch, runs `setup`, writes `config` as `opencode.json` and keeps it out of git, makes local `opencode serve` instances forget the folder, runs the agent with `labels`, and turns auto-accept on with the `auto_accept` script. Returns `agent`, `dir`, and `workspace`; an agent whose auto-accept did not stick is stopped and archived |
| `POST /v1/accept` | `{"agents": [...], "script": "<auto-accept.mjs>"}`: turns auto-accept on for existing agents and returns whether it stayed on |
| `GET /v1/worktree?dir=&base=[&drop=a,b]` | `head`, commits `ahead` of the base, `clean`, `finished` (commits and nothing uncommitted), and a `hash` of HEAD, the diff, and the untracked files. `drop` deletes untracked files first, such as a stray `package-lock.json` |
| `POST /v1/review-material` | `{"dir", "base", "task", "exclude"}`: writes `.reference/review-task.md` and `.reference/review.diff` (the base...HEAD diff without the excluded paths) and returns the diff's `sha1` |
| `POST /v1/checks`, `GET /v1/checks/<id>[?full=1]` | A detached check: `{"id", "cwd", "script", "base", "env", "timeout"}`. The worktree must be under a work root; the script runs with bash with `BASE`, `LOCK`, and `JOB_DIR` set. A running job with the same id is returned instead of started twice. The state is `missing`, `running`, `done` with the exit code, or `died`, with the `RESULT` line and the last 60 lines, or every line with `full=1` |
| `POST /v1/reviews`, `GET /v1/reviews/<id>[?full=1]` | A detached council review: `opencode run` in the worktree with `config` as `OPENCODE_CONFIG_CONTENT`, a `title` or `session`, extra `flags`, the `model`, and the `prompt` through standard input, for up to `timeout` seconds (930 by default). The state also carries the `model` named in OpenCode's JSON events when the flags ask for them. That is the model OpenCode requested, not necessarily the one a gateway routed to, so it cannot tell model families apart; ask the gateway itself for that |
| `GET /v1/bundle?dir=&branch=` | One branch as a git bundle, so the conductor fetches it without SSH |

The join token gives the same power as a shell on the machine, because checks run any bash they receive. Keep it like an SSH key: one per machine, in the secret store, never in an image or in the infrastructure repository.

## Run

On each worker machine:

```bash
mkdir -p ~/maestro-agent ~/.config/maestro-agent ~/.config/systemd/user
cp scripts/fleet-agent/agent.py ~/maestro-agent/
cp deploy/agent.example.json ~/.config/maestro-agent/agent.json   # then set listen, work_roots, disks, guard
cp deploy/maestro-agent.service ~/.config/systemd/user/
python3 ~/maestro-agent/agent.py token                            # creates the join token; give it to the conductor
systemctl --user daemon-reload && systemctl --user enable --now maestro-agent
loginctl enable-linger "$USER"
```

`python3 agent.py node` prints the same capacity report without starting the server.

| Setting | Default | Meaning |
|---------|---------|---------|
| `listen` | `127.0.0.1:7810` | Address and port; use the machine's private network address |
| `token_file` | `~/.config/maestro-agent/token` | Join token, created with owner-only permissions on first use |
| `state_dir` | `~/.local/state/maestro-agent` | Check jobs: script, output, exit code |
| `paseo_home` | Unset | `PASEO_HOME` for machines that keep Paseo state elsewhere, such as `/data/paseo` |
| `lock` | `/tmp/gti-heavy.lock` | Heavy-command lock passed to checks as `LOCK` |
| `work_roots` | None | Folders under which checks may run, usually the Paseo worktrees folder |
| `disks` | `["/"]` | Paths whose free space the node report includes |
| `guard.worktree_regex` | Unset (guard off) | Pattern that marks this fleet's worktrees in a command line; other processes are never touched |
| `guard.min_free_mb` | `1500` | Below this much available memory, every matching lint and typecheck stops |
| `guard.whole_package_lint` | `true` | `false` stops `eslint .` runs, so agents lint only the files they changed |

The unit uses `KillMode=process`: restarting the agent leaves running checks alone, and their result file is still written.

## Layout

| Path | Responsibility |
|------|----------------|
| `scripts/fleet-agent/agent.py` | The HTTP API and the CLI: `serve`, `token`, `node` |
| `scripts/fleet-agent/core.py` | Settings, the join token, work roots, running programs, the Paseo allow list, and capacity |
| `scripts/fleet-agent/jobs.py` | Detached check and review jobs |
| `scripts/fleet-agent/work.py` | Starting a task, auto-accept, worktree progress, review material, and branch bundles |
| `scripts/fleet-agent/guard.py` | The lint and memory guard |
| `deploy/maestro-agent.service` | systemd user unit |
| `deploy/agent.example.json` | Example settings |
| `tests/` | Settings, allow list, guard, jobs, task work on a real git repository, and the HTTP API, with fake Paseo, Node, and OpenCode programs (Linux) |
