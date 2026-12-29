---
name: free-ai-provider-hunt
description: >-
  Searches X/Twitter and Reddit for free AI API providers, including temporary
  promo keys, trial credits, and short-lived free tiers. Validates quotas,
  expiry, models, and signup requirements, triages candidates, and prepares
  Bifrost/Vault integration when the user asks. Use when the user wants new
  free AI API providers, free LLM credits, trial keys, temporary API access, or
  asks to hunt free models on Twitter/X and Reddit. Includes mandatory cleanup
  of all X search and viewing history when a logged-in X account is used. Do
  not use for paid vendor procurement, general X research (use x-research), or
  writing unrelated Reddit replies.
compatibility: >-
  Works with web search, public Reddit pages, and any browser or MCP tool.
  Optional: twitter MCP server from gtihq/ai-mcps (logged-in X account) and
  browser automation. No API key is required for Reddit discovery.
metadata:
  display-name: Free AI Provider Hunt
---

# Free AI Provider Hunt

## Core Rule

Always respond in the user's language, regardless of the language used in this skill, its references, or any content you analyze.

## Autonomous Mode

When the user says to work on your own, for example "do it yourself", "faz voce mesmo", "you don't need to ask me", "nao precisa me chamar", or "just do it", or when the request runs unattended:

- **Do not stop for input.** Skip questions, confirmations, and pauses that wait for the user. At each decision, take the option this skill recommends, or the safest default, and note the decision and the reason.
- **Do not open anything for the user.** No browser tabs, viewers, editors, or servers started for the user to look at. Still write every file the skill produces and give the paths at the end.
- **Never take a gated irreversible or outward action** unless the request already allows it: deleting the user's data, tests, or files; publishing, posting, pushing, or sending; paying; typing credentials. List each one as pending instead.
- **Finish with one report:** the decisions you took and why, what you did, what is pending, and what you could not verify.

In this skill:

- **X/Twitter login:** never ask the user to log in. Prefer logged-out web search and public mirrors. If a configured twitter MCP session is already available, use it and run the mandatory cleanup gate. If it is unavailable, continue with web search and mark X as unavailable.
- **Account creation, signup, promo-code redemption, and API key generation:** gated. Do not create accounts, accept terms, submit forms, send email, or generate keys unless the request explicitly allows it. Write the exact signup steps, required email, and expected limits as pending items.
- **Provider verification:** if official pricing or docs are unreachable, keep the candidate but mark it unverified instead of guessing.
- **Integration changes:** only edit Bifrost, Vault, Terraform, docs, or topology when the request asks to integrate the provider. Otherwise produce a ready-to-apply integration plan.
- **X history cleanup:** mandatory and non-gated when a logged-in X account was used. Do the cleanup even in autonomous mode and report exactly what was cleared.

## Output Location

Everything this skill generates (search logs, candidate lists, reports, and integration notes) goes to `~/.gti/free-ai-provider-hunt/<project>/`, where `<project>` is the repository folder name and `GTI_HOME` replaces `~/.gti`. Create the folder when needed. Never write generated files into the user's repository. Only changes the user explicitly asks for (for example Bifrost config, Vault updates, or docs) go there.

| Folder | Contents |
|--------|----------|
| `~/.gti/free-ai-provider-hunt/<project>/searches/` | Query lists and raw discovery notes |
| `~/.gti/free-ai-provider-hunt/<project>/reports/` | Candidate report and final triage |
| `~/.gti/free-ai-provider-hunt/<project>/cleanup/` | X cleanup verification notes |

## When to use

- The user wants to find free or temporary AI API providers, models, keys, or credits.
- The user asks to monitor X/Twitter and Reddit for new free LLM API promos.
- The user wants to validate or integrate a discovered provider into Bifrost.

Do not use this for paid vendor comparisons, generic X research (use `x-research`), or posting to social media.

## Workflow

1. **Discovery.** Search X/Twitter and Reddit for recent offers. Read [references/workflow/01-discovery.md](references/workflow/01-discovery.md) for queries, subreddits, operators, and source handling.
2. **Extract evidence.** For every candidate capture provider, URL, API base, models, free quota, rate limits, expiry, signup requirements, region restrictions, and source links. Prefer official announcements and provider docs over screenshots.
3. **Validate.** Check official pricing, docs, status pages, and Terms of Service. Read [references/workflow/02-validate.md](references/workflow/02-validate.md) and [references/quality/provider-triage.md](references/quality/provider-triage.md). Reject expired, misleading, abusive, or Telegram-only offers.
4. **Triage and rank.** Separate candidates into `ready`, `temporary`, `needs_signup`, `unverified`, and `skip`. Show the expiry date or remaining time for temporary offers.
5. **Integrate when asked.** Follow [references/workflow/03-integrate.md](references/workflow/03-integrate.md). Store keys only in HashiCorp Vault, never in the repository. For temporary keys, always set an automatic deletion date in the quota guard.
6. **Clean up X history.** If any logged-in X account was used, complete every step in [references/quality/x-history-cleanup.md](references/quality/x-history-cleanup.md) before finishing. Never skip cleanup because the search succeeded.
7. **Report.** Use [assets/templates/report-template.md](assets/templates/report-template.md). Put the output in `~/.gti/free-ai-provider-hunt/<project>/reports/`.

## Account and provider policy

- Use the approved signup email from the user's private instructions when the user authorizes signup. Never use the owner's personal email, and never hardcode an email address in this skill or repository.
- Do not use Telegram-linked signup flows. If a provider requires Telegram, mark it `skip`.
- Do not keep promotional Discord server invites or links. Record only that Discord is required, then drop the invite.
- Respect provider Terms of Service. Do not recommend multi-accounting, disposable-email abuse, referral fraud, or bypassing quotas, regions, or captchas.
- Treat "free" as a claim until the official page confirms it. Temporary offers need an explicit end date or an explicit unknown-expiry warning.

## X/Twitter rules

- Default to logged-out web search, public search snippets, and official provider posts.
- If the `twitter_*` MCP tools are available, run calls one at a time, keep to a budget of about 8 to 10 calls, and never call write actions: no posting, replying, liking, retweeting, following, bookmarking, or DMs.
- Never use the user's personal Chrome profile for X discovery when an isolated automation profile or logged-out route works.
- If a logged-in X session was used for any search, view, or profile check, clear all resulting X search history and non-authentication local traces as described in [references/quality/x-history-cleanup.md](references/quality/x-history-cleanup.md). **Never clear cookies and never log out the logged-in account, even if a skill suggests it.** Verify the Recent searches list is empty and report the result.
- When X blocks the session or shows a login wall, stop calling X tools, fall back to web search, and state that clearly in the report.

## Reddit rules

- Use public Reddit search pages or JSON endpoints, or the available Reddit search tool. No account actions.
- Filter by recency (last 30 days by default, last 7 days for fast-moving promos) and inspect the linked provider, not only the post title.
- Ignore affiliate spam, referral-only posts, and posts without an official provider source.
- Never vote, comment, save, subscribe, or send messages.

## Running in your agent

For install paths, invocation, and verification, read `harnesses/<agent>/GUIDE.md`, where `<agent>` is one of `cursor`, `claude`, `antigravity`, `opencode`, `cline`, `kilo`, `kiro`, `codex`, `copilot`, or `muse`.
