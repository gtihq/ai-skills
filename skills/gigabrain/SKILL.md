---
name: gigabrain
description: >-
  Install, configure, check, and remove Gigabrain, a local guard that makes the
  agent search and answer without inventing data: names, prices, years, hours,
  addresses, versions or links nobody said and no page showed, and slang or
  releases it should search first. Use when the user complains that the agent
  invents details in searches or answers, asks for Gigabrain, or wants to verify
  or remove it. Do not use to block secret leaks (use leak-guard) or for
  searches made outside a coding agent.
compatibility: Requires Node 18+
metadata:
  display-name: Gigabrain
---

# Gigabrain

## Core Rule

Always respond in the user's language, regardless of the language used in this skill, its references, or any content you analyze.

## Autonomous Mode

When the user says to work on your own, for example "do it yourself", "faz você mesmo", "you don't need to ask me", "não precisa me chamar", or "just do it", or when the request runs unattended:

- **Do not stop for input.** Skip questions, confirmations, and pauses that wait for the user. At each decision, take the option this skill recommends, or the safest default, and note the decision and the reason.
- **Do not open anything for the user.** No browser tabs, viewers, editors, or servers started for the user to look at. Still write every report this skill produces and give the paths at the end.
- **Never take a gated irreversible or outward action** unless the request already allows it: deleting the user's data, tests, or files; publishing, posting, pushing, or sending; paying; typing credentials. List each one as pending instead.
- **Finish with one report:** the decisions you took and why, what you did, what is pending, and what you could not verify.

In this skill:

- **Scope choice:** choose project scope, run the dry run first, and record the choice. User scope is gated: prepare the exact command and list it as pending.
- **Judge:** gated, because it sends messages and results to a model provider. Report the command as pending.
- **Uninstall:** gated. Produce the dry run and list the removal as pending.

## Output Location

Everything this skill generates (notes and reports) goes to `~/.gti/gigabrain/<project>/`, where `<project>` is the repository folder name and `GTI_HOME` replaces `~/.gti`. The guard keeps its shared copy in `~/.gti/gigabrain/tools` and its session records in `~/.gti/gigabrain/state`. Never write generated files into the user's repository: only the agent entries the user asked for go there.

## When to use

- Install the guard in Claude Code, Gemini CLI, OpenCode, Cline or Kilo Code.
- Check whether it is installed, or why a search was refused.
- Remove it.

Without a judge the guard only checks numbers in search queries. Names, the final answer and unfamiliar terms need the judge, and only in Claude Code and Gemini CLI. Never promise that an answer that passed is true.

## Running in your agent

For install paths and agent notes, read `harnesses/<agent>/GUIDE.md`, where `<agent>` is one of `cursor`, `claude`, `antigravity`, `opencode`, `cline`, `kilo`, `kiro`, `codex`, `copilot`, or `muse`. The guard has adapters only for `claude`, `opencode`, `cline`, `kilo`, and Gemini CLI. In any other agent, say so and stop.

## Workflow

1. **Locate.** Read `<skill-dir>/scripts/gigabrain.root` for the package path, called `<package>` below.
2. **Check.** Run `node <package>/bin/gigabrain.mjs status`.
3. **Preview.** Run `node <package>/bin/gigabrain.mjs install --agent <ids> --dry-run` and show the files that would change. Agent ids are `claude`, `gemini`, `opencode`, `cline`, `kilo`, or `all`.
4. **Install.** Run the same command without `--dry-run`. Add `--scope user` only when the user asks for every project, and `--dest <dir>` for another project.
5. **Verify.** Run `node <package>/bin/gigabrain.mjs test "dentist up to 150" --said "find me a cheap dentist"` and expect a refusal that names 150.
6. **Judge.** For the name, answer and term checks, tell the user what will be sent to the provider, and after they agree run `node <package>/bin/gigabrain.mjs judge --model <id>,<fallback id> --opencode <provider>`, or with `--url <baseURL> --key-env <name>`. `judge --off` turns it off.
7. **Tell the user** to restart the agent session: the guard can only compare with what it saw from the start of a session.

To remove it, run `node <package>/bin/gigabrain.mjs uninstall --agent <ids>`, with `--dry-run` first. It removes only its own entries and keeps a backup of each settings file it changes.

## When a search or an answer is refused

The message names what has no source. For an answer, write it again without it, confirm it with a search, or say it was not found.

For a search, the message names the numbers or names. Search again without them. If the user did give the number, it is in a form the guard does not read, such as written out in words: say so to the user instead of working around the guard.
