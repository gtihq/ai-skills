# Gigabrain

Makes agents search and answer without inventing what the user never said and no source shows.

## Overview

Gigabrain owns the checks, one adapter per supported agent and the installer. It is used by the [Gigabrain skill](../../skills/gigabrain/README.md). Asked for a cheap gym, a model often searches for a brand nobody named, adds a price ceiling or a year, and then writes opening hours and addresses no page showed. Gigabrain sends each of these back to the model before it reaches you.

| Check | When | Needs the judge | Agents |
|-------|------|-----------------|--------|
| Numbers in a search query | Before a search runs | No | Claude Code, Gemini CLI, OpenCode, Cline, Kilo Code |
| Names of places, shops, brands and products in a search query | Before a search runs | Yes | Claude Code, Gemini CLI |
| Facts and links of the final answer | At the end of a turn that searched | Yes | Claude Code, Gemini CLI |
| Unfamiliar slang, releases and options | When a message arrives | Yes | Claude Code, Gemini CLI |

A number is accepted when it appears in your messages (where "4 mil", "4k" and "4.000" read as 4000), in a tool result or in today's date. A refused answer is revised once. Every check fails open: without a record of the session, on an internal error or when the judge does not answer, the agent goes on.

The judge is a second model, off until you configure it. With it on, each short message you write, your messages and the web results of a turn that searched, and each final answer of such a turn are sent to the provider of that model. Do not turn it on for work that must not reach that provider.

It does not prove an answer true: a source can be wrong, a real value can be used the wrong way, and the judge can miss an invention or flag a sound statement. A number written out in words passes the query check.

What was measured, with DeepSeek V4 Flash:

- **Numbers in searches:** searches without an invented number went from 17-33% to 91-100% in OpenCode, Claude Code and Gemini CLI.
- **Final answers:** no gain measured. On 8 requests for facts the results did not hold, in Claude Code, the answers that completed had no unsupported number or link either way (6 without Gigabrain, 5 with it), because the model already said what was missing.
- **Cost:** the runs with the judge took about four times as long, and the free lanes rate limited it often.
- **Judge errors:** it refused a supported link and reasonable queries. Both were adjusted, the answer run was not repeated, and its verdicts on brand names still vary.

The details are in the `ask-path` research of the GTI research repository.

## Run

From the repository root:

```bash
node packages/gigabrain/bin/gigabrain.mjs install --agent claude --dry-run
node packages/gigabrain/bin/gigabrain.mjs install --agent claude,opencode --scope user
node packages/gigabrain/bin/gigabrain.mjs status
node packages/gigabrain/bin/gigabrain.mjs uninstall --agent claude
node packages/gigabrain/bin/gigabrain.mjs test "dentist up to 150" --said "find me a cheap dentist"
node packages/gigabrain/bin/gigabrain.mjs judge --model <id>,<fallback id> --opencode <provider>
node packages/gigabrain/bin/gigabrain.mjs judge --off
```

From this folder, replace `node packages/gigabrain/bin/gigabrain.mjs` with `node bin/gigabrain.mjs`.

## Layout

| Path | Responsibility |
|------|----------------|
| `bin/gigabrain.mjs` | Command line: `install`, `uninstall`, `status`, `test`, `judge` |
| `bin/gigabrain-hook.mjs` | Command hook for Claude Code and Gemini CLI |
| `src/core.mjs` | The number rule |
| `src/judge.mjs` | The second model: configuration, call and fallback |
| `src/review.mjs` | The query, answer and term checks |
| `src/install.mjs` | Settings merge, plugin files, backups and the shared copy |
| `plugins/` | OpenCode, Cline and Kilo plugins |
| `tests/` | `node:test` suites for the rule, the hook and the installer |

## Scripts

| Command | Action |
|---------|--------|
| `npm test` | Run the tests |

## Environment

| Variable | Default | Purpose |
|----------|---------|---------|
| `GTI_HOME` | `~/.gti` | Root of the shared copy (`gigabrain/tools`) and of the session records (`gigabrain/state`) |
| `GIGABRAIN_LOG` | Unset | File that receives one JSON line per refused query or answer |

The judge is configured in `<GTI_HOME or ~/.gti>/gigabrain/config.json`, written by the `judge` command. `--opencode <provider>` reuses the address and key of an OpenCode provider, so no key is copied; `--url <baseURL> --key-env <name>` reads the key from an environment variable. The address must speak the OpenAI chat completions API.

`install` copies the package to `<GTI_HOME or ~/.gti>/gigabrain/tools`, and every agent entry points there. That is an absolute path of one machine, so do not commit the files it writes: a Claude Code project install goes to `.claude/settings.local.json` for that reason. Session records hold what the user wrote and what tools returned, as plain text on this machine, and are removed when the session ends.

OpenCode needs `"codemode": false` on an MCP search server, otherwise the call never reaches the plugin.

## Testing

```bash
cd packages/gigabrain && npm test
```

The tests cover the number rule, the three judge checks with a fake judge, the command hook, the settings merge and removal, the dry run and the Kilo plugin file.

See [../../README.md](../../README.md) for the full repository.
