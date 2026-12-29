# Provider Triage

Score each candidate on five axes:

| Axis | Good | Bad |
|------|------|-----|
| Legitimacy | Official domain, docs, status page | Short link, no docs, leaked key |
| Usable now | Key available or simple signup | Waitlist, Telegram, invite-only |
| Free value | Documented tokens/requests per day | Vague "generous limits" |
| Longevity | Ongoing free tier or distant expiry | Expires in hours with no notice |
| Integration fit | OpenAI-compatible, stable base URL | Custom protocol, aggressive region locks |

## Ranking order

1. `ready` providers with ongoing free tiers.
2. `temporary` providers with more than 72 hours left.
3. `needs_signup` providers with a short, safe signup.
4. `unverified` leads that need a manual check.

## Immediate skip list

- Telegram-only signup.
- Offers requiring a shared or leaked key.
- Offers asking for crypto wallet secrets or unrelated KYC.
- Multi-account or referral farming.
- Promotions that clearly violate the provider's ToS.
- Expired promos presented as current.
- Providers with no official page or no way to confirm limits.

## Expiry handling

- Use ISO 8601 timestamps with timezone, for example `2027-01-09T00:00:00Z`.
- When only a date is known, state the timezone assumption.
- When expiry is unknown, mark `unknown expiry` and do not call it permanent.
- For temporary keys, configure automatic deletion with a safety margin before or at expiry.
