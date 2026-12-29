# Discovery

## Goal

Find recent, publicly announced free or temporary AI API offers on X/Twitter and Reddit, with enough evidence to validate each candidate.

## Source order

1. Official provider announcements and status pages.
2. Provider pricing and documentation pages.
3. X/Twitter posts from the provider or credible developers.
4. Reddit threads that link to the official offer.
5. Newsletters, GitHub lists, and aggregator blog posts, only as leads.

## X/Twitter queries

Use web search first. If the `twitter_*` MCP tools are configured, run one query at a time and keep the total to about 8 to 10 calls.

Operators that work in X web search:

```text
("free API" OR "free tier" OR "free credits" OR "trial key" OR "temporary key" OR "promo code") (LLM OR "AI API" OR "OpenAI-compatible" OR "API key") (expires OR limited OR launch OR giveaway) -filter:replies min_faves:5 since:2026-11-01
```

```text
("free LLM" OR "free models" OR "free inference" OR "free API") (announcement OR launch OR "available now") url:github.com OR url:docs.
```

```text
(from:OpenRouterAI OR from:TogetherAI OR from:GroqInc OR from:FireworksAI OR from:DeepInfra OR from:Cerebras OR from:SambaNova OR from:MistralAI OR from:AI21Labs OR from:NebiusAI OR from:novita_ai) (free OR free tier OR credits)
```

Adjust `since:` to the requested window. Treat the official account list as examples, not an allowlist.

For each promising result, capture the post URL, author, date, provider URL, and the exact free-limit claim. Do not rely on an image alone.

## Reddit queries

Search public Reddit with recent sorting. Useful routes:

```text
https://www.reddit.com/search.json?q=free%20AI%20API&sort=new&t=month&limit=50
https://www.reddit.com/search.json?q=free%20LLM%20credits&sort=new&t=month&limit=50
https://www.reddit.com/search.json?q=free%20API%20key&sort=new&t=month&limit=50
https://old.reddit.com/r/LocalLLaMA/search?q=free%20api&restrict_sr=on&sort=new&t=month
```

Subreddits to check:

- `r/LocalLLaMA`
- `r/LLMDevs`
- `r/ArtificialInteligence`
- `r/ChatGPTCoding`
- `r/SideProject`
- `r/selfhosted`

Also search for temporary and promo signals:

```text
("free until" OR "expires" OR "trial" OR "coupon" OR "promo" OR "giveaway" OR "hackathon credits") (LLM OR "AI API")
```

Capture the post URL, author, date, linked provider URL, and claimed quota.

## What to look for

- New providers offering OpenAI-compatible endpoints.
- Free tiers with model names, daily or monthly token caps, and rate limits.
- Temporary launch promos, hackathon credits, referral-free giveaways, or beta keys.
- Free models hosted by aggregators or inference platforms.
- Exposed or leaked keys: do not use them. Mark as abuse and skip.

## Discovery output

Write raw notes to `~/.gti/free-ai-provider-hunt/<project>/searches/` with query, date, source URLs, and short excerpts. Do not paste full articles or threads.
