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
