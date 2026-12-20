# Deploy Cee Ledger on Railway (test deployment)

Cee Ledger is its own Railway service, separate from the Gate MCP service. One container serves the web app and the
API. The database is Railway PostgreSQL.

## Steps

1. **Project.** In Railway, open the project that holds your Gate MCP service (or make a new project).
2. **Database.** New → Database → Add PostgreSQL. Name it `Postgres` (the default).
3. **Service.** New → GitHub Repo → `Fatboy-HIM/gate-mcp`. Open the new service → Settings:
   - Source → Branch: `claude/fervent-ritchie-6dxhoq`
   - Source → Root Directory: `app`
   - The Dockerfile is found on its own (`app/railway.json`). Leave the start command empty.
4. **Variables** (service → Variables → Raw Editor), then paste:
   ```
   CEELEDGER_ENV=production
   CEELEDGER_BEHIND_PROXY=1
   DATABASE_URL=${{Postgres.DATABASE_URL}}
   CEELEDGER_SECRET_KEY=<64+ random characters>
   CEELEDGER_FIELD_KEYS=<a Fernet key>
   CEELEDGER_ALLOW_DEMO=1
   ```
   - Secret key: any random string of 50+ characters. Railway can make one: use `${{ secret(64) }}` as the value.
   - Fernet key (exactly 44 characters, ending in `=`): run
     `python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
     (needs `pip install cryptography`), or ask Claude to make one for a throwaway test.
     Keep it: if it is lost, encrypted phone numbers and authenticator secrets cannot be read.
   - `CEELEDGER_ALLOW_DEMO=1` loads invented sample books on the first start only. Remove it before real use.
5. **Public address.** Service → Settings → Networking → Generate Domain. The app picks the domain up by itself
   (`RAILWAY_PUBLIC_DOMAIN`); no host or CSRF settings are needed.
6. **Deploy**, then open Deployments → View logs. Near the top of the first start you will see
   `DEMO LOGINS (shown once)` with the owner and accountant passwords and the accountant's authenticator secret.
   Copy them now; they are not shown again.
7. Open the domain. Sign in as `jessie` (owner). For `adaeze` (accountant), add the authenticator secret to an
   authenticator app (Google Authenticator, Authy, Microsoft Authenticator) and enter the six-digit code.

## Notes

- Production cannot send email or text messages yet (no SMTP or SMS provider connected). The demo users are marked as
  verified so you can get in. A **new** user you invite cannot finish the email check, so test with the two demo users.
- Redeploys keep your data (it lives in Postgres). To start over, delete the Postgres data or the database service.
- Keep real client records out of this test deployment. The tax rules are a prototype.
- Sessions end after 30 idle minutes, by design.
- `python manage.py check --deploy` reports a missing email server as an error until SMTP is set
  (`CEELEDGER_EMAIL_HOST`, `_USER`, `_PASSWORD`). It does not stop the app from starting.

## Putting Cloudflare in front (recommended)

Railway gives you a public address. Cloudflare in front adds a web application firewall, bot filtering and rate limiting before traffic reaches the app. Cloudflare's own guidance for a login page is the model used here.

1. Add your domain to Cloudflare, point a proxied (orange cloud) CNAME at the Railway address, and add the domain as a custom domain on the Railway service.
2. In Railway variables set `CEELEDGER_PROXY_HOPS=2` (Cloudflare, then Railway) and add the domain to `CEELEDGER_ALLOWED_HOSTS` and `CEELEDGER_TRUSTED_ORIGINS` (`https://your.domain`). Without Cloudflare leave the hops at 1. This number decides which address the sign-in limit and the security log record, so get it right.
3. Cloudflare SSL/TLS mode: Full (strict). Turn on Always Use HTTPS. The app sends its own HSTS header.
4. Rate limiting rules (Cloudflare's credential-stuffing example): on `POST /api/auth/login/` count by IP when the response code is 401 or 403; 4 per minute then Managed Challenge, and 10 per 10 minutes then Managed Challenge. The app already limits 10 attempts a minute per address and locks a username after 10 wrong passwords in 15 minutes, so these rules are a second layer, not the only one.
5. Turn on the managed WAF rules and Bot Fight Mode. Do not cache `/api/`.
6. Optional: Cloudflare Access in front of the whole site for a private beta.

## Security settings added in this release

| Variable | Meaning |
| --- | --- |
| `CEELEDGER_PROXY_HOPS` | Proxies in front of the app (Railway 1, Cloudflare plus Railway 2) |
| `CEELEDGER_SECRET_KEY_FALLBACKS` | Old secret keys, comma separated, so rotating the key does not sign everyone out |
| `CEELEDGER_RATE_USER`, `CEELEDGER_RATE_ADDRESS` | Request ceilings per signed-in user and per address (default 300/min and 600/min) |

Passwords are now 15 characters or more. Existing accounts keep working until they next change their password. Run `python manage.py check --deploy` before each release.
