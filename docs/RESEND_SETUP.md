# Resend email setup

This is the operator checklist for CampusMatch account email and email digests.
The code lives on `origin/main` (`backend/campusmatch/api/email.py`). It is
enabled only when both server-side values are set:

- `RESEND_API_KEY`
- `RESEND_FROM_EMAIL` (a sender on a domain verified in Resend)

If only one is set, `Settings.__post_init__` refuses to start. If neither is
set, readiness reports `email_available: false` and email endpoints return 503.
Never put the key in the web build, Vercel, git, logs, or test output.

## Current production state (2026-11-25)

- API and worker run `6fb53a6` on Northflank. The API deployment completed after
  migration `0006_email_accounts` was applied to the production database.
- `/v1/health/ready` returns 200 with `email_available: false`.
- Email registration returns 503, not 422. The signup form disables itself and
  explains that email is unavailable.
- `adibains.me` has no Resend DKIM/SPF records. Its DNS is Namecheap BasicDNS:
  `dns1.registrar-servers.com`, `dns2.registrar-servers.com`. The root domain
  already has Namecheap email-forwarding MX and SPF records; Resend uses the
  `send` subdomain and `resend._domainkey`, so those do not conflict.
- The configured Resend key is a send-only key for the account whose owner is
  `bains.studios15@gmail.com`. It cannot send from `adibains.me` yet, and the
  sandbox sender can deliver only to that owner address.

## 1. Verify a sending domain in Resend

1. Open <https://resend.com/domains> and add `adibains.me`.
2. Choose a region (the default `us-east-1` is fine).
3. Resend displays the DNS records. They are normally:
   - `send` MX `10 feedback-smtp.<region>.amazonses.com`
   - `send` TXT `v=spf1 include:amazonses.com ~all`
   - `resend._domainkey` TXT `p=...` (the DKIM value Resend shows)
4. In Namecheap: Domain List -> `adibains.me` -> Advanced DNS -> Add New Record.
   Add the exact host/type/value Resend shows. Use `send` and
   `resend._domainkey` as the hosts; Namecheap appends `adibains.me`.
5. Wait for Resend to mark the domain **Verified**. DNS can take minutes to
   propagate. Do not continue until the dashboard shows verified.

## 2. Set the server-side values on Northflank

Set both values on **both** the `campusmatch-api` and `campusmatch-worker`
services. They share the backend image; the worker sends email digests.

```text
RESEND_API_KEY=<the send-only key>
RESEND_FROM_EMAIL=CampusMatch <noreply@campusmatch.adibains.me>
```

The verified domain is the subdomain `campusmatch.adibains.me`, not the root.
If the key is restricted to a different domain, create a new send-only key in
Resend for `campusmatch.adibains.me`, or update the key's domain restriction.
A 403 `This API key is not authorized to send emails from ...` means the key
and the sender domain do not match.

Do not add these values to Vercel. The frontend only reads
`/v1/health/ready` to decide whether to enable email.

## 3. Verify

```bash
curl -sS https://campusmatch.adibains.me/v1/health/ready
# expect "email_available": true
```

Then:

1. Register a real address at `/signup/`.
2. Confirm the verification link arrives and opens `/verify-email/?token=...`.
3. Sign out and sign in with the email and password.
4. Request a password reset and confirm all old browser sessions are revoked.
5. Enable email alerts in `/alerts/`, run the digest worker twice for the same
   day, and confirm only one email is sent. Follow the unsubscribe link and
   confirm delivery stops.

## Troubleshooting

- **503 `Email delivery is not configured in this deployment`** — one or both
  values are missing on that service. Set both, then restart the service.
- **422 `Enter a valid username and password`** — the API is older than the web
  build. Deploy `origin/main` and run migration `0006`.
- **202 but no email** — `deliver_token` logs `email_delivery_failed` and still
  returns 202. Check the API logs. The usual cause is an unverified sender
  domain, a key/domain mismatch, or the sandbox sender being used for a
  non-owner recipient.
- **`You can only send testing emails to your own email address`** — the sender
  is `onboarding@resend.dev`. Verify a domain and change the sender.
- **`This API key is not authorized to send emails from ...`** — the key's
  domain restriction does not include the sender domain. Create or update the
  key in Resend.
- **Migration readiness 503** — the current production API requires Alembic revision `0006`. The merged data-truth branch requires `0009`; apply `0007`–`0009` before deploying it.
  Run `python -m campusmatch.cli migrate` before deploying the API.
