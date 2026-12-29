<div align="center">

# Free AI Provider Hunt

> Find free and temporary AI API providers on X/Twitter and Reddit, without leaving tracks

**Searches X/Twitter and Reddit for free AI API offers, validates quotas and expiry, triages candidates, and prepares Bifrost integration while clearing all X search history created during the hunt.**

[![Format](https://img.shields.io/badge/format-SKILL.md-green.svg)](#overview)
[![Agents](https://img.shields.io/badge/agents-10%20supported-8A63D2.svg)](#installation)
[![Platforms](https://img.shields.io/badge/platform-macOS%20%7C%20Linux%20%7C%20Windows-lightgrey.svg)](#requirements)
[![License](https://img.shields.io/badge/license-not%20declared-lightgrey.svg)](#license)

[Quick Start](#quick-start) | [Usage](#usage) | [Reference](#reference) | [Troubleshooting](#troubleshooting)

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
- [Security](#security)
- [Troubleshooting](#troubleshooting)
- [Limitations](#limitations)
- [License](#license)

## Overview

Free AI API offers appear on X/Twitter and Reddit faster than any pricing page tracks them, but most posts are stale, vague, or require a signup the user did not authorize. The skill turns those posts into a verified candidate list and, when asked, into a Bifrost integration plan.

It also solves the privacy problem of researching while logged in to X. Whenever a logged-in X account is used, the skill runs a mandatory cleanup gate that clears recent searches, X site data, and browser history entries for the run.

| This skill does | This skill does not |
|-----------------|---------------------|
| Search X/Twitter and Reddit for free or temporary AI API offers | Post, comment, vote, follow, or send messages |
| Validate quotas, models, expiry, and signup requirements | Create accounts or keys without authorization |
| Rank candidates and prepare Bifrost/Vault integration | Commit API keys to a repository |
| Clear all X search and viewing history after using a logged-in account | Bypass captchas, quotas, or provider terms |

## Features

- **Dual-source discovery:** X/Twitter queries and public Reddit searches with recency filters.
- **Evidence first:** official docs and pricing pages outrank social posts.
- **Temporary-aware:** captures expiry timestamps and flags temporary keys for automatic deletion.
- **Policy checks:** enforces the approved signup email, rejects Telegram-only flows, and drops promotional Discord links.
- **Integration workflow:** Vault paths, Bifrost config, topology cards, docs, and alerts.
- **Mandatory X cleanup:** clears Recent searches, non-authentication x.com site data, browser history entries when accessible, and verifies the result. Never clears cookies or logs out the account.
- **Structured report:** a ready-to-fill candidate table and pending action list.

## Requirements

| Dependency | Version | Purpose | Auto-installed |
|------------|---------|---------|:--------------:|
| Web search or browser access | Any | Finding posts and provider pages | No |
| Public Reddit access | Any | Searching subreddits and threads | No |
| `twitter` MCP server (optional) | twitter-mcp in gtihq/ai-mcps | Logged-in X search with history cleanup | No |
| Python | 3.10+ | Optional twitter-mcp runtime | No |

The skill works without a Twitter account. Logged-out web search is the default path.

## Installation

From the repository root, install the skill into any supported agent:

```bash
node packages/cli install --harness claude --skill free-ai-provider-hunt
```

The same command works in PowerShell. Use `--scope user` for every project and `--dry-run` to preview.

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

Each agent has a short guide in `skills/free-ai-provider-hunt/harnesses/<id>/GUIDE.md`.

## Quick Start

```text
Find free AI API providers mentioned on X and Reddit this week and rank them.
```

The agent searches both sources, validates each candidate against official pages, writes a report to `~/.gti/free-ai-provider-hunt/<project>/reports/`, and cleans up X history if a logged-in account was used.

## Usage

### Input

| Input | Required | Example |
|-------|:--------:|---------|
| Topic or goal | Yes | "Free OpenAI-compatible endpoints with at least 1M tokens/day" |
| Time window | No | "last 7 days" or "this month" |
| Integration target | No | "prepare for Bifrost" or "just report candidates" |

### Examples

```text
Hunt free or temporary LLM API providers on X and Reddit, then prepare the best three for Bifrost.
```

```text
Check Reddit and X for AI API promos expiring this month and list what I still need to sign up for.
```

## How It Works

1. **Discover:** run recency-filtered queries on X/Twitter and public Reddit.
2. **Extract:** capture provider, API base, models, limits, expiry, signup requirements, and evidence links.
3. **Validate:** check official docs, pricing, status, and terms; assign `ready`, `temporary`, `needs_signup`, `unverified`, or `skip`.
4. **Integrate (if asked):** store keys in Vault, update Bifrost, topology, docs, alerts, and automatic key deletion.
5. **Clean up X:** clear Recent searches, X site data, browser history entries for x.com, and verify.
6. **Report:** write the candidate table, pending signup steps, and cleanup log.

## Reference

| File | Purpose |
|------|---------|
| [references/workflow/01-discovery.md](references/workflow/01-discovery.md) | X and Reddit queries, source order, and capture format |
| [references/workflow/02-validate.md](references/workflow/02-validate.md) | Evidence fields, status labels, and safety checks |
| [references/workflow/03-integrate.md](references/workflow/03-integrate.md) | Vault, Bifrost, topology, docs, and expiry deletion |
| [references/quality/provider-triage.md](references/quality/provider-triage.md) | Ranking rules and skip list |
| [references/quality/x-history-cleanup.md](references/quality/x-history-cleanup.md) | Mandatory X cleanup gate |
| [assets/templates/report-template.md](assets/templates/report-template.md) | Report template |

## Output

Everything generated by the skill goes to `~/.gti/free-ai-provider-hunt/<project>/`:

| Folder | Contents |
|--------|----------|
| `searches/` | Query notes and source links |
| `reports/` | Candidate report and triage |
| `cleanup/` | X cleanup and verification notes |

## Security

- Store provider keys only in HashiCorp Vault, never in the repository or chat.
- Use the approved signup email from private instructions for authorized signups; never use the owner's personal email, and never hardcode an email address in the repository.
- Reject Telegram-only signup flows and do not keep promotional Discord invites.
- Never use leaked or shared API keys.
- Never post, vote, comment, follow, or message on X or Reddit.
- Always run the X cleanup gate after using a logged-in X account.

## Troubleshooting

| Problem | Action |
|---------|--------|
| X shows a login wall or rate limit | Stop X calls, use web search, and say X was unavailable |
| X cleanup cannot be verified in the UI | Clear profile storage and report that UI verification was not possible |
| Reddit search returns blocked errors | Use `old.reddit.com` or web search with `site:reddit.com` |
| Official docs are unreachable | Keep the lead as `unverified` and list the check as pending |
| Provider requires Telegram | Mark `skip` and do not sign up |

## Limitations

- Social posts can be outdated or misleading; official validation is required.
- Some providers change free tiers without notice.
- The skill does not create accounts or keys in autonomous mode without explicit authorization.
- X history cleanup covers the run's profile and account; clearing unrelated personal history is out of scope.

## License

Not declared.
