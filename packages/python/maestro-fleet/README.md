# Maestro fleet

The conductor of Maestro's fleet mode: it runs a project's task queue with Paseo agents on other machines, without a PC.

## Overview

This package owns the fleet engine. For each task it opens a worktree, a branch, and a Paseo agent on a worker machine, waits for the agent to stop, runs the project's checks, asks a council of free models to vote, and lands the branch through a pull request when enough of them approve. It keeps its state on disk, so a restart continues where it stopped. [Maestro](../../../skills/maestro/README.md) sets it up in fleet mode, and `node packages/cli build` copies `scripts/fleet/` into the skill.

It holds no project and no machine. Each project is a folder of settings that lives in the user's infrastructure repository and is mounted or pointed to with `FLEET_PROJECTS`. It uses only the Python standard library, plus `git` and `ssh`.

```text
  infrastructure repo                 coordinator machine                    worker machines
  projects/<name>/ ──mounted──> maestro-fleet (image or systemd unit) ──ssh──> Paseo agents, checks
                                    │ state volume: <name>.json, journal.jsonl
                                    └── council: free models vote on each branch
```

| Command | What it does |
|---------|--------------|
| `ls` | Shows the open tasks and how many have landed |
| `fill` | Starts ready tasks in every free slot |
| `pump [seconds]` | Waits for an agent to stop, checks its branch, and marks it for review |
| `verify <task>...` | Runs the checks again |
| `send <task> [text]` | Sends review notes to the agent |
| `resume <task> --model <provider/model>` | Replaces a stopped agent in the same worktree |
| `land <task> --summary <text>` | Publishes the branch, opens the pull request, and merges it |
| `review <task>` | Asks the council and prints the votes, without acting on them |
| `run` | The conductor: the whole cycle without a person |
| `log <task> [lines]` | Shows the end of the agent's log |

Only one conductor may run for a project. Stop the service before using `fill`, `pump`, `send`, `resume`, or `land` by hand; `ls` and `log` are always safe.

## Run

With Docker, from the folder that holds `compose.yaml` (copied from `deploy/compose.yaml`):

```bash
PROJECT=<name> FLEET_CONFIG=/path/to/infra/projects FLEET_REPO_DIR=/path/to/clone docker compose up -d
docker compose logs -f fleet
```

Without Docker, copy `scripts/fleet/` to `~/maestro-fleet`, write `~/.config/maestro-fleet/<name>.env` with `FLEET_PROJECTS`, `FLEET_REPO`, and `PATH`, install `deploy/conductor.service` as a systemd user unit, and turn on user lingering:

```bash
systemctl --user enable --now maestro-fleet@<name>
tail -f ~/.local/state/paseo-fleet/<name>-reports/journal.jsonl
```

Build the image from this folder with `docker build -f deploy/Dockerfile -t maestro-fleet .`.

| Variable | Default | Meaning |
|----------|---------|---------|
| `FLEET_PROJECTS` | `projects/` next to `fleet.py`; `/config/projects` in the image | Folder that holds one folder per project |
| `FLEET_STATE` | `~/.local/state/paseo-fleet`; `/state` in the image | State file and reports, including `journal.jsonl` |
| `FLEET_REPO` | The current folder; `/repo` in the image | A clone of the project, used to read tasks and land branches |
| `FLEET_LOCAL` | Unset | Name of a host to run commands on directly instead of over SSH. Leave it unset in a container, where the machine is reached by SSH |

## Project folder

| File | Content |
|------|---------|
| `project.json` | Base branch, `publish` (`tag` or a pull request through `gh`), commit trailer, `council` (reviewer models in order), optional `votes` (default `{"approve": 2, "reject": 2}`), optional `quotas` (group name and the model prefixes that share one allowance), optional `auto_accept` (default `true`), optional `first`, and `hosts`. A host has `ssh`, `dir` (a clone), `agents` (limit), `min_free_mb`, optional `env`, `setup`, `fallback`, and `lanes` with a model and its limit |
| `prs.txt` | One line per task: name, branch, and pull request title |
| `tasks.py` | Receives the checkout path and prints `{name: {"brief": "...", "deps": []}}` |
| `rules.md` | Text placed before every task |
| `review.md` | Optional. What the council must know about this project |
| `verify.sh` | Runs in the worktree with `BASE` and `LOCK` set, and prints one `RESULT` line |
| `landed.py` | Optional. Runs before the commit with the checkout path and the task name |

`tests/fixtures/projects/sample/` is a complete minimal example.

Rules every project follows:

- **Free models only,** each lane probed once for the model it really answers with, so no model votes on its own work.
- **No vote is not approval.** The author's model family never votes, an empty answer does not count, and without enough voters the branch waits.
- **Heavy commands take turns** with `flock -w 90 /tmp/gti-heavy.lock <command>`, and agents lint only the files they changed.
- **One worktree has one agent,** and commit hooks always run.
- **Auto-accept is a project setting.** With `auto_accept` on, each new agent approves its own permission prompts; `auto-accept.mjs` turns it on through the Paseo client and checks it stayed on.

## Layout

| Path | Responsibility |
|------|----------------|
| `scripts/fleet/fleet.py` | The engine and its CLI: tasks, slots, agents, checks, landing, and the conductor loop |
| `scripts/fleet/council.py` | The council: parallel reviews, votes per project, quotas, verdict parsing, and fix rounds |
| `scripts/fleet/auto-accept.mjs` | Turns auto-accept on for Paseo agents through the Paseo CLI's own client, run on the agents' host |
| `deploy/Dockerfile` | The conductor image: Python, git, ssh, and gh; no project, no key |
| `deploy/compose.yaml` | One conductor per project, with the project folders, the clone, the state volume, and the SSH folder mounted |
| `deploy/conductor.service` | systemd user unit for a native install |
| `tests/` | Engine cases run against the sample project |
