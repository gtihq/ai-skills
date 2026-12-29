# Validation

For every lead, open the official provider page and fill the candidate record.

## Must-have fields

| Field | Evidence |
|-------|----------|
| Provider | Official name and domain |
| API base URL | From official docs |
| API compatibility | OpenAI-compatible, Anthropic-style, native, or other |
| Models | Exact model IDs if documented |
| Free quota | Daily/monthly tokens, requests, or credits |
| Rate limits | RPM, RPD, concurrency, or explicit unknown |
| Expiry | Exact date/time and timezone, or "unknown" |
| Signup requirements | Email, GitHub, phone, payment method, region, captcha |
| Terms constraints | Personal use, commercial use, no resale, age limits |
| Source | Official announcement plus X/Reddit lead |

## Checks

1. Open the official pricing page, docs, and status page.
2. Confirm the free offer is current, not an old post.
3. Check whether the offer is automatic or needs a promo code.
4. Check region and network requirements. Do not recommend VPN evasion.
5. Check whether Telegram or Discord is mandatory.
6. Check whether the provider requires a credit card, even for a free tier.
7. Read the acceptable-use and multi-account rules.
8. Test the endpoint only when a key already exists and the user allowed testing.
9. Record the source date and the date you verified it.

## Status labels

- `ready`: verified, usable now, no gated signup needed.
- `temporary`: verified, usable now, has a known or likely near-term expiry.
- `needs_signup`: verified offer, but requires an account, key, or user action.
- `unverified`: plausible lead, but official docs could not be checked.
- `skip`: expired, misleading, abusive, Telegram-only, requires unknown payment, or violates policy.

## Red flags

- No official pricing or docs page.
- "Unlimited" without rate limits in writing.
- Requests for root access, wallet seed phrases, or unusual KYC data.
- Promises of free GPT/Claude access through undocumented proxies.
- Leaked keys or shared credentials.
- Mandatory Telegram onboarding or crypto-only signup.
- A short link that hides the provider domain.

## Safety

Never enter real credentials on a page reached from a shortened or unverified link. Never reuse the owner's personal email. Use the approved signup email only when the user authorizes the signup, and never store that address in this skill or repository.
