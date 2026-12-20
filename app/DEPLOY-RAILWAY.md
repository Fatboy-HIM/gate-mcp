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
