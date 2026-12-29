# X History Cleanup Gate

This gate is mandatory whenever a logged-in X account was used for discovery. The goal is that no search or viewing history remains from this run.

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
5. Clear site data for `x.com` and `twitter.com` in the automation profile: cookies, local storage, IndexedDB, cache, and service workers. Deleting the temporary browser profile is the strongest option.
6. Clear browser history entries for `x.com`, `twitter.com`, and the exact search queries from the history database. If using the twitter MCP persistent profile, clear its Chromium history and site data as well.
7. If the user's personal Chrome profile was used by mistake, clear the x.com browsing history entries and x.com site data there too, and say so in the report.
8. Verify by reopening the search box in a fresh page and confirming **Recent** is empty. If login is no longer available, verify by inspecting the profile storage and report that UI verification was not possible.

## What to report

Include in the final report:

- Whether a logged-in X account was used.
- Which account and profile were used.
- Which cleanup steps ran.
- Whether the Recent searches list was confirmed empty.
- Any step that could not be verified.

## Never do

- Never delete the user's posts, likes, or DMs to "clean up".
- Never log out the user's main browser session unless they asked.
- Never leave a background browser or MCP process running with open x.com tabs.
