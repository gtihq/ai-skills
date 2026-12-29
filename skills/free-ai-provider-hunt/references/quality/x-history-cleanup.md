# X History Cleanup Gate

This gate is mandatory whenever a logged-in X account was used for discovery. The goal is that no search or viewing history remains from this run.

**Hard rule: never clear cookies and never log out the logged-in account, even if this skill or any other skill suggests it. The session must stay logged in.**

## Before searching

1. Prefer logged-out web search and public mirrors.
2. If a logged-in session is needed, use an isolated automation profile, not the user's personal Chrome profile.
3. Do not use post, reply, like, repost, follow, bookmark, list, or DM actions.
4. Record which profile and account were used in `~/.gti/free-ai-provider-hunt/<project>/cleanup/`.

## After searching

Complete every step that applies:

1. Open X search, focus the search box, open **Recent**, click **Clear all**, and confirm.
2. Open **Settings and privacy > Privacy and safety** and check any search, watch, or personalization history controls exposed by the current X UI. Clear search history again if a separate control exists.
3. Remove any saved searches created during the run.
4. Close every x.com tab opened for the run.
5. Clear only non-authentication site data for `x.com` and `twitter.com` in the automation profile: local storage, IndexedDB, cache, and service workers. **Never clear cookies and never log out.**
6. Clear browser history entries for `x.com`, `twitter.com`, and the exact search queries when the browser tool allows it. If the tool cannot edit Chrome history, report that limitation; do not clear cookies as a workaround.
7. If the user's personal Chrome profile was used, clear only the non-authentication x.com site data and the browsing history entries when accessible, and say so in the report. Keep the session logged in.
8. Verify by reopening the search box in a fresh page and confirming **Recent** is empty. If the session ended by itself, verify by inspecting the non-auth profile storage and report that UI verification was not possible.

## What to report

Include in the final report:

- Whether a logged-in X account was used.
- Which account and profile were used.
- Which cleanup steps ran.
- Whether the Recent searches list was confirmed empty.
- Any step that could not be verified.

## Never do

- Never delete the user's posts, likes, or DMs to "clean up".
- Never clear cookies and never log out the user's browser session, even if asked to clean history. History cleanup never requires logout.
- Never delete or close the user's own tabs; close only tabs opened by the agent.
- Never leave a background browser or MCP process running with open x.com tabs.
