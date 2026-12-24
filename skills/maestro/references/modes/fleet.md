# Fleet mode: a coordinator on its own machine

In a normal run, Maestro and its workers live on the machine the user is on, and the run ends when the chat ends. That stays the default. Fleet mode is an option for the rare project whose queue should keep moving when the user's computer is off. It works like a small k3s for coding agents: a control plane (`maestro-fleet`) runs on an always-on coordinator machine, a node service (`maestro-agent`) runs on every worker machine next to Paseo, the full checks run as detached jobs on a checks machine, and the chat only sets it up, watches it, and reports.

Run it only when the user asks for it by name: "fleet mode", "modo frota", `/maestro fleet`, or "orchestrate the machines with the coordinator outside". Never choose it yourself. When a request would clearly benefit (a long queue that must run overnight on other machines), say so in one line and run a normal run.

## What Maestro does and does not do here

| Maestro does | Maestro does not |
|---|---|
| Find the machines and give each one a role | Write a conductor or a node service of its own |
| Turn the plan into the project folder the conductor reads | Run the coordinator inside the chat |
| Install the conductor and the node services, with permission | Start a second coordinator for the same project |
| Read the coordinator's ledger, watch it, and report | Do a task, or approve one that the council did not approve |

## The two parts and where they live

| Part | Ships as | Runs on | Source in this skill |
|---|---|---|---|
| `maestro-fleet`, the conductor | Docker image `ghcr.io/gtihq/maestro-fleet`, or a systemd user unit | The coordinator machine | `<skill-dir>/scripts/fleet/` (`fleet.py`, `council.py`, `auto-accept.mjs`) |
| `maestro-agent`, the node service | A native systemd user unit, never a container | Every worker and checks machine | `<skill-dir>/scripts/fleet-agent/agent.py` |

The node service is native because it must reach the machine itself: the Paseo daemon listens only on `127.0.0.1`, and the checks need the machine's git, runtimes, worktrees, and Docker. A container could only do that with host networking and the Docker socket, which hands it the whole machine.

The user's infrastructure repository keeps only configuration: one project folder per project (`project.json`, `prs.txt`, `tasks.py`, `rules.md`, `review.md`, `verify.sh`), each machine's agent settings, which secrets live where, and the compose file or unit that runs a pinned image version. Never copy the engine into the infrastructure repository. The commands, the project folder format, and the settings are in the packages' own docs, `scripts/fleet/` and `scripts/fleet-agent/` here, and the `maestro-fleet` and `maestro-agent` package READMEs in the gti-skills repository.

## Roles

| Role | What it needs | What runs there |
|---|---|---|
| Coordinator | Always on, a stable network, little memory | The conductor service only (for example `paseo-fleet@<project>`) |
| Workers | Paseo with the providers, enough free memory per agent | Paseo agents, one worktree each, capped per machine |
| Checks | Free disk, Docker if the project's tests need it, the project's runtimes | The full lint, types, and test suites, detached from any SSH session |

- **Never put the coordinator on a machine that drops or sleeps.** A worker that drops loses one turn; a coordinator that drops stops every task. A worker can also hold the checks when it has the room.
- **One coordinator per project.** Before starting one, check that none is running anywhere: the service, an old script, or a coordinator in another chat.
- **The checks need disk.** CI runners, Docker images, and test databases often share the same disk; measure free space first, and keep caches on the larger disk.

## Steps

1. **Read the engine's help.** Run `python3 <skill-dir>/scripts/fleet/fleet.py --help` and `python3 <skill-dir>/scripts/fleet-agent/agent.py --help`, and find the user's infrastructure repository and any existing project folders for this project. A behavior the project needs that the engine lacks is a pending item for the engine, not something Maestro builds into the run.
2. **Find the machines.** Refresh `~/.gti/maestro/hosts.json` as in the adapters guide (Paseo hosts, SSH aliases the user named). For each machine, read memory, swap, free disk on each mount, CPU count, uptime, Paseo version, and the providers it can launch. Ask the user only for what you cannot measure, such as a machine known to drop.
3. **Give each machine a role,** as in the table above, and record the choice and the reason in `decisions.jsonl`. Set a cap of agents per worker machine from its free memory, and a memory floor below which no new agent starts.
4. **Write the project folder** in the infrastructure repository from the plan: the brief of every task, the dependencies, the rules every worker gets, what the reviewers must know, the check script, and the project settings (base branch, hosts and their lanes, reviewer models, `votes`, `quotas`, `auto_accept`). With `auto_accept` on, each new Paseo agent approves its own permission prompts; turn it off when the user wants agents to pause. Use free models only unless the user said otherwise, and probe each lane once to read the model it really answers with, so a model never votes on its own work.
5. **Install the node service** on each worker and checks machine, as in its unit and example settings: bind it to the private network address, set `work_roots`, `disks`, `paseo_home`, and the guard pattern for this fleet's worktrees, and read its join token with `agent.py token`. Confirm with `agent.py node`.
6. **Preflight.** Confirm on each machine: the project clone, the deploy key or forge access the conductor needs, the runtimes, the checks' containers, the time zone and locale the tests expect, and the heavy-command lock (see the rules below). Run the check script once on a clean branch.
7. **Start it, with permission.** Installing the services, pulling the image on the coordinator, giving a machine the user's credentials, and pushing the project folder are gated actions. Ask for each one in an interactive run; in autonomous mode list them as pending. Once allowed, start the conductor (`docker compose up -d` with the project's settings, or `systemctl --user enable --now maestro-fleet@<project>`) and confirm with `fleet.py <project> ls` that it picked up the queue.
8. **Watch.** Read the conductor's ledger (`journal.jsonl` and the state file under its state folder) instead of polling agents. Mirror each task into `workers.jsonl` with its `host`, so the central shows it, and add an audit line for each merge, park, and error. Read a task's log with `fleet.py <project> log <task>`. A watcher loop over SSH must reconnect by itself.
9. **React.** A stuck or parked task goes back to its agent through `fleet.py <project> send` or `resume`, never by editing its branch. A problem in the engine itself is a change to the packages in gti-skills, never a private copy on a machine.
10. **Finish.** When the queue is empty or the user stops it, stop the service, write the report from the ledger (merged, parked, open, and the pull requests), and leave the machines as you found them apart from what the user approved.

## Rules for shared machines

Worker and checks machines are often shared with other projects and other coordinators.

- **Heavy commands take turns** with `flock -w 90 /tmp/gti-heavy.lock <command>`, one at a time. The wait limit matters: when an agent's tool times out, a command without it stays in line and the agent starts another copy.
- **Agents lint only the files they changed.** A whole-package lint holds the lock for minutes and blocks the other projects; the full checks run on the checks machine.
- **Cap agents per machine and keep a memory floor.** Many machines have no swap, and parallel lints can each take gigabytes. A guard timer that stops duplicate lints is cheaper than an out-of-memory crash that takes down the other services on the machine.
- **Never touch another project's processes, services, containers, worktrees, or labels.** Stop only what this project started. Before restarting a shared machine, tell the other project's coordinator or session.
- **Never delete outside the task's worktree,** not even in `/tmp`. When the disk is full, the agent stops and reports.
- **Commit hooks always run,** and no agent merges its own work.

## Lessons from running it

- **Restarts must be safe.** The coordinator saves each task's phase, reuses an agent or a check job that is still running for the same commit, and never repeats a review of the same change.
- **A slow lane gets a fresh agent.** After a turn times out or hits a quota, the next turn starts a new agent on the next free model and gives it the brief again, not only "continue".
- **Detached checks survive dropped connections.** Start them with `setsid nohup` on the checks machine and poll a result file, rather than holding an SSH session for an hour.
- **Servers run in UTC and in English.** Set the time zone the tests expect in the service, and the browser locale in the test run, or date and text tests fail for no reason in the code.
- **Measure before blaming the code.** A full disk, a CI job on the same machine, or a dropped network looks like a test failure. Read the error before sending a fix to the author.
