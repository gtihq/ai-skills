# Gigabrain

Refuses a web search that carries a number the user never said and no tool returned, and tells the model why.

## Overview

Gigabrain owns the rule, one adapter per supported agent and the installer. It is used by the [Gigabrain skill](../../skills/gigabrain/README.md). A number in a search query is accepted when it appears in the user's messages (where "4 mil", "4k" and "4.000" read as 4000), in an earlier tool result, or in today's date. It uses no second model and adds no instructions to the context.

It does not catch an invented name, place or brand, a number invented in the final answer, a real number used the wrong way, or a number written out in words: after a refusal a model can rewrite "150" as "one hundred and fifty", and it passes. It only judges tools whose name contains `search` and that take a `query` string. It fails open: without a record of the session, or on an internal error, the call runs.

| Agent | Adapter | Measured |
|-------|---------|----------|
| Claude Code | Command hook | Yes |
| Gemini CLI | Command hook | Yes |
| OpenCode 2 | Plugin | Yes |
| Cline | Plugin | No, one smoke test |
| Kilo Code | Plugin | No, one smoke test |

The measurements and their limits are in the `ask-path` research of the GTI research repository. In short, with DeepSeek V4 Flash and 24 prompts, searches without an invented number went from 25% to 95% in OpenCode, 17% to 95% in Claude Code and 33% to 91% in Gemini CLI. Claude Code and Gemini CLI were measured with a search tool from an MCP server, not with their built-in web search.

## Run

From the repository root:

```bash
node packages/gigabrain/bin/gigabrain.mjs install --agent claude --dry-run
node packages/gigabrain/bin/gigabrain.mjs install --agent claude,opencode --scope user
node packages/gigabrain/bin/gigabrain.mjs status
node packages/gigabrain/bin/gigabrain.mjs uninstall --agent claude
node packages/gigabrain/bin/gigabrain.mjs test "dentist up to 150" --said "find me a cheap dentist"
```

From this folder, replace `node packages/gigabrain/bin/gigabrain.mjs` with `node bin/gigabrain.mjs`.

## Layout

| Path | Responsibility |
|------|----------------|
| `bin/gigabrain.mjs` | Command line: `install`, `uninstall`, `status`, `test` |
| `bin/gigabrain-hook.mjs` | Command hook for Claude Code and Gemini CLI |
| `src/core.mjs` | The rule |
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
| `GIGABRAIN_LOG` | Unset | File that receives one JSON line per refused query |

`install` copies the package to `<GTI_HOME or ~/.gti>/gigabrain/tools`, and every agent entry points there. That is an absolute path of one machine, so do not commit the files it writes: a Claude Code project install goes to `.claude/settings.local.json` for that reason. Session records hold what the user wrote and what tools returned, as plain text on this machine, and are removed when the session ends.

OpenCode needs `"codemode": false` on an MCP search server, otherwise the call never reaches the plugin.

## Testing

```bash
cd packages/gigabrain && npm test
```

The tests cover the rule, the command hook, the settings merge and removal, the dry run and the Kilo plugin file.

See [../../README.md](../../README.md) for the full repository.
