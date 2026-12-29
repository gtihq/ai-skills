# Integration

Apply this workflow only when the user asks to wire a validated provider into GTI infrastructure.

## Provider checklist

1. Store the API key in HashiCorp Vault under `secret/services/<provider>` with metadata such as email, signup date, quota, and expiry. Never commit keys.
2. Add the provider to Bifrost config with the correct base URL, model IDs, and free-tier limits.
3. Add a topology provider card so the AI tab shows the provider and limits.
4. If the offer is temporary, configure automatic key deletion in the quota guard with the provider's expiry time.
5. Update `docs/SERVICES.md`, `docs/SECRETS.md`, and any relevant topology or provider docs.
6. Add or update Grafana alerts and dashboards if the provider is monitored.
7. Verify with a live Bifrost request, a topology page check, and a quota-guard dry run.
8. Push only to GitHub `origin` unless the user says otherwise. Forgejo is a mirror.

## Bifrost and quota-guard notes

- Use the existing patterns in the infrastructure repository's Bifrost Terraform stack.
- For temporary keys, the quota guard must know the deletion timestamp and must delete the key after expiry.
- Keep model IDs exact. Do not invent a model ID from a post screenshot.
- If the provider returns malformed usage or cost metadata, record the issue and decide whether to keep it in Bifrost.

## Signup steps for pending items

When signup is gated, write exact steps for the user:

1. Provider signup URL.
2. Email to use: the approved signup email from the user's private instructions (never hardcode it in the repository).
3. Whether GitHub, phone, payment method, or captcha is required.
4. Where to create the API key.
5. Where to paste the key (Vault path, never chat if avoidable).
6. Expected limits and expiry.
7. Automatic deletion date to configure.
