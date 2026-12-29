<div align="center">

# Gigabrain

> Searches and answers without invented data

**Installs a local guard that sends back to the model whatever it made up in a search or in an answer.**

[![Format](https://img.shields.io/badge/format-SKILL.md-green.svg)](#overview)
[![Node](https://img.shields.io/badge/node-18%2B-blue.svg)](#requirements)
[![Agents](https://img.shields.io/badge/agents-10%20supported-8A63D2.svg)](#installation)
[![Platforms](https://img.shields.io/badge/platform-macOS%20%7C%20Linux%20%7C%20Windows-lightgrey.svg)](#requirements)
[![License](https://img.shields.io/badge/license-not%20declared-lightgrey.svg)](#license)

[Quick Start](#quick-start) • [Usage](#usage) • [Reference](#reference) • [Troubleshooting](#troubleshooting)

</div>

---

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [Usage](#usage)
- [How It Works](#how-it-works)
- [Reference](#reference)
- [Output](#output)
- [Troubleshooting](#troubleshooting)
- [Limitations](#limitations)
- [License](#license)

## Overview

Asked for a cheap gym, a model often searches for a brand nobody named, adds a price ceiling, and then writes opening hours no page showed. Gigabrain checks the search before it runs and the answer before you read it, against what you wrote and what the web returned.

The skill drives the [Gigabrain package](../../packages/gigabrain/README.md).

| Check | When | Needs the judge | Agents |
|-------|------|-----------------|--------|
| Numbers in a search query | Before a search runs | No | Claude Code, Gemini CLI, OpenCode, Cline, Kilo Code |
| Names of places, shops, brands and products in a search query | Before a search runs | Yes | Claude Code, Gemini CLI |
| Facts and links of the final answer | At the end of a turn that searched | Yes | Claude Code, Gemini CLI |
| Unfamiliar slang, releases and options | When a message arrives | Yes | Claude Code, Gemini CLI |

The judge is a second model, off until you configure it. With it on, each short message you write, your messages and the web results of a turn that searched, and each final answer of such a turn are sent to the provider of that model. Do not turn it on for work that must not reach that provider.

```text
  your message ----> unfamiliar term? ----> the model is told to search it
        |
        v
  search query ----> number or name with no source? ----> refused, search again
        |
        v
  final answer ----> fact or link with no source? ------> written again, once
```

| This skill does | This skill does not |
|-----------------|---------------------|
| Refuse a search with an invented number or name | Prove that an answer is true |
| Send back an answer with a fact no source shows | Check answers of turns without a search |
| Keep the details you did give | Send anything anywhere without a judge configured |
| Show a dry run and remove only its own entries | Cover agents without an adapter |

## Features

- **Numbers without a model:** "4 mil", "4k" and "4.000" read as 4000.
- **A judge for the rest:** names, answer facts, links and unfamiliar terms, with fallback models.
- **Project scope by default:** user scope needs an explicit request.
- **Dry run and backups:** every settings file is backed up before a change.
- **Fails open:** an internal error or a silent judge never blocks the agent.

## Requirements

| Dependency | Version | Purpose | Auto-installed |
|------------|---------|---------|----------------|
| Node.js | 18 or newer | Runs the hook, the plugins and the installer | No |
| Gigabrain package | Bundled in this repository | The rule and adapters this skill drives | With the skill install |

## Installation

Install this skill into a project with the CLI in [packages/cli](../../packages/cli/README.md):

```bash
node packages/cli install --harness claude --skill gigabrain --dest /path/to/your/project
```

```powershell
node packages/cli install --harness claude --skill gigabrain --dest C:\path\to\your\project
```

The same skill folder installs into all ten agents:

| Agent | Id | Project folder | User folder |
|-------|----|----------------|-------------|
| Cursor / Cursor CLI | `cursor` | `.cursor/skills` | `~/.cursor/skills` |
| Claude / Claude Code | `claude` | `.claude/skills` | `~/.claude/skills` |
| Antigravity | `antigravity` | `.agents/skills` | `~/.gemini/antigravity/skills` |
| OpenCode | `opencode` | `.opencode/skills` | `~/.config/opencode/skills` |
| Cline | `cline` | `.cline/skills` | `~/.cline/skills` |
| Kilo Code | `kilo` | `.kilocode/skills` | `~/.kilocode/skills` |
| Kiro | `kiro` | `.kiro/skills` | `~/.kiro/skills` |
| Codex | `codex` | `.agents/skills` | `~/.agents/skills` |
| GitHub Copilot | `copilot` | `.github/skills` | `~/.copilot/skills` |
| Muse Code | `muse` | `.agents/skills` | `~/.agents/skills` |

The install writes the absolute package path into `scripts/gigabrain.root` inside the installed skill. Copy by hand instead:

```bash
mkdir -p /path/to/your/project/.claude/skills
cp -r skills/gigabrain /path/to/your/project/.claude/skills/
```

```powershell
New-Item -ItemType Directory -Force C:\path\to\your\project\.claude\skills | Out-Null
Copy-Item -Recurse skills\gigabrain C:\path\to\your\project\.claude\skills\
```

## Quick Start

```text
Install Gigabrain here, you keep inventing price limits in your searches.
```

The skill shows what would change, installs the guard for this project, verifies it and asks you to restart the session.

## Usage

| Input | Required | Description |
|-------|----------|-------------|
| Intent | Yes | Install, check or remove |
| Agents | No | `claude`, `gemini`, `opencode`, `cline`, `kilo`; defaults to the current one |
| Scope | No | `project` by default, `user` when you ask |
| Project path | No | Defaults to the current directory |

### Examples

```text
Is Gigabrain installed here?
```

```text
Remove Gigabrain from this project.
```

## How It Works

```text
  1. locate the package
  2. status
  3. dry run
  4. install
  5. verify with a sample query
  6. restart the session
```

## Reference

```bash
node packages/gigabrain/bin/gigabrain.mjs install --agent claude --scope project --dest <dir> --dry-run
node packages/gigabrain/bin/gigabrain.mjs status --dest <dir>
node packages/gigabrain/bin/gigabrain.mjs test "<query>" --said "<what the user wrote>"
```

| Command | Purpose | Key flags |
|---------|---------|-----------|
| `install` | Refresh the shared copy and add the hook or plugin entry | `--agent`, `--scope`, `--dest`, `--dry-run` |
| `uninstall` | Remove only Gigabrain entries | `--agent`, `--scope`, `--dest`, `--dry-run` |
| `status` | Show what is installed | `--agent`, `--scope`, `--dest` |
| `test` | Print `allowed` or the number refusal for one query | `--said` |
| `judge` | Turn the second model on or off | `--model`, `--opencode`, `--url`, `--key-env`, `--off` |

## Output

A refused search returns a message like this to the model:

```text
Search not run. The query has 150, which the user never said and no result showed. Search again without it.
```

| Section | Contents |
|---------|----------|
| Refused details | The numbers, names, facts or links with no source |
| Instruction | Search again, or write the answer again |

## Troubleshooting

<details>
<summary><strong>Searches are never refused</strong></summary>

The session started before the install, so the guard has no record to compare with. Restart the session. In OpenCode, an MCP search server also needs `"codemode": false`.

</details>

<details>
<summary><strong>A number I did give was refused</strong></summary>

The guard reads digits, "mil" and "k". A number written out in words is not read. Write it in digits.

</details>

## Limitations

- A source can be wrong, and a real value used the wrong way passes.
- The judge is a model: it can miss an invention or flag a sound statement.
- An answer is checked only after a turn that searched, and revised once.
- A number written out in words passes the query check.
- OpenCode, Cline and Kilo Code only get the number check on search queries.
- The judge adds one call per message, per search and per searched answer, and made test runs about four times slower.
- A better final answer has not been measured: the number check on searches is the only part with a measured gain.

## License

No license has been declared for this skill yet. See the [root License section](../../README.md#license).
