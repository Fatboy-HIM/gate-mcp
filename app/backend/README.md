# Cee Ledger backend

Django 5.2 LTS + Django REST framework. The tax arithmetic lives in `taxengine/`, a pure
Python package with no Django imports. It uses `Decimal` only and rejects floats.

## Run it

```bash
cd app/backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver        # http://127.0.0.1:8000, dev settings
```

## Test it

```bash
cd app/backend && python -m pytest
```

The suite covers the engine (including NRS Information Circular 2026/21 illustrations 2 and 3),
database constraints, the audit hash chain, the sign-off, lock and reopen flow, CSRF and login throttling.

## Check a deployment

```bash
CEELEDGER_ENV=prod CEELEDGER_SECRET_KEY=... CEELEDGER_ALLOWED_HOSTS=ledger.example.com \
  python manage.py check --deploy
```

Production settings refuse to start without a secret key and allowed hosts.

| Variable | Purpose |
| --- | --- |
| `CEELEDGER_ENV` | `dev` (default) or `prod` |
| `CEELEDGER_SECRET_KEY` | Required in prod |
| `CEELEDGER_ALLOWED_HOSTS` | Comma-separated, required in prod |
| `CEELEDGER_TRUSTED_ORIGINS` | Comma-separated CSRF origins (https URLs) |
| `CEELEDGER_DB` | SQLite path (default `db.sqlite3`) |
| `CEELEDGER_SSL_REDIRECT` | `1` (default) or `0` in prod |
| `CEELEDGER_BEHIND_PROXY` | `1` to trust `X-Forwarded-Proto` |
| `CEELEDGER_FIELD_KEYS` | Comma-separated Fernet keys that encrypt sensitive fields (the tax identification number). The first key encrypts; the rest only decrypt, so you can rotate. Required in prod. Generate one with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `CEELEDGER_EMAIL_*` | SMTP settings for verification codes and notices. Without them prod cannot send email. |
| `CEELEDGER_SMS_BACKEND` | `disabled` (prod default: phone numbers cannot be verified), `console` (dev: prints codes) or the name of a provider backend once one is chosen. No provider is connected yet. |
| `CEELEDGER_SECURITY_GATE` | `1` (default) holds people at a setup screen until their role's checks are done. |
| `CEELEDGER_REQUIRE_MFA` / `CEELEDGER_REQUIRE_PHONE` | Whether accountants must use two-factor sign-in and a verified phone number. |
| `CEELEDGER_REQUIRE_MFA_FOR_STAFF` | `1` (default): staff tools and rate loads need two-factor sign-in on the staff account. |
| `CEELEDGER_SECURITY_LOG_DAYS` | Days of sign-in history to keep (366 by default, matching the privacy notice). |
| `CEELEDGER_DATA_REQUEST_REPLY_DAYS` | Our target for answering a request about personal data (30 by default). |

In production, also run `python manage.py createcachetable` once (the sign-in limits use the database cache) and schedule
`python manage.py prune_security_events` daily to drop security records older than 12 months. Also schedule
`breach_status` daily (it exits with status 1 when a breach report is overdue) and `retention_report` monthly.
How staff erase a person, keep the breach record and place legal holds: `docs/compliance-controls.md`.

## Security and privacy design

- Sign-in is two steps when two-factor is on: password, then a six-digit authenticator code or a one-time recovery code.
- Approving, reopening, exporting, inviting and changing two-factor ask for the password again (valid for ten minutes).
- Sessions end after 30 idle minutes or 8 hours. Wrong passwords lock a username for 15 minutes after 10 tries.
- The accountant area is a separate set of endpoints. An owner receives 403 on them, and accountant notes are never written to the workspace audit trail.
- Privacy research and what is still open: `docs/research/phase5/ndpc-privacy-requirements.md`.

## Design rules worth knowing

- Money is stored as integer minor units. The engine rounds once per disposal, to the kobo.
- A disposal with no purchase to draw on is reported as missing cost, never given zero cost.
- Maker and checker must be different people (a database constraint). A locked pack needs an approver.
- The audit log is append-only and hash-chained. Edits and deleted rows are detected.
- Approval is bound to a fingerprint of the books. If the books change, the approval is stale.
- Connectors are read-only. There is no code path that trades, withdraws or transfers.

## Not settled

See `docs/research/phase5/nrs-virtual-asset-guidelines.md`. The main open points:
the circular's effective date, how fees are treated (`deduct_fees` is off by default), the source
of the NAFEM/CBN daily rates, and whether the certified NTA/NTAA 2025 text changes any rule.
Have a Nigerian tax professional review the rule set before filing use.
