<div align="center">

# Gigabrain

> Stop searches that carry details you never said

**Installs a local guard that refuses a web search with a number neither you nor any tool result showed.**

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

Asked for a cheap dermatologist, a model often searches "dermatologist up to 150", a ceiling nobody gave, and then filters the results by it. Gigabrain runs before every search and compares the numbers in the query with what you wrote, what tools returned and today's date. A number found in none of them stops the search, and the model is told which one, so it searches again without it.

The skill drives the [Gigabrain package](../../packages/gigabrain/README.md). The package has adapters for Claude Code, OpenCode, Cline, Kilo Code and Gemini CLI.

```text
  model wants to search
          |
          v
  numbers in the query  <---  your messages, tool results, today
          |
     all known? -- yes --> the search runs
          |
          no
          v
  refused, with the reason --> the model searches again
```

| This skill does | This skill does not |
|-----------------|---------------------|
| Refuse a search with an unknown number | Catch an invented name, place or brand |
| Keep the numbers you did give | Check the final answer |
| Show a dry run before writing | Use a second model or add instructions to the context |
| Remove only its own entries | Cover agents without an adapter |

## Features

- **One rule:** numbers only, with "4 mil", "4k" and "4.000" read as 4000.
- **Project scope by default:** user scope needs an explicit request.
- **Dry run and backups:** every settings file is backed up before a change.
- **Fails open:** an internal error never blocks the agent.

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
| `test` | Print `allowed` or the refusal for one query | `--said` |

## Output

A refused search returns this to the model:

```text
Search not run. The query has 150, which the user never said and no result showed. Search again without it.
```

| Section | Contents |
|---------|----------|
| Refused numbers | The numbers with no source |
| Instruction | Search again without them |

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

- Numbers only; invented names, places and brands pass.
- A number written out in words passes, including one a model rewrites after a refusal.
- A real number used the wrong way passes, since appearing anywhere is enough.
- Only tools whose name contains `search` and that take a `query` string are checked.
- Cline and Kilo Code refused a search in a smoke test and were not measured.
- Claude Code and Gemini CLI were measured with a search tool from an MCP server, not with their built-in web search.

## License

No license has been declared for this skill yet. See the [root License section](../../README.md#license).
