# Busha - connect with a Busha Business secret API key

Status: **fixture_tested** (built from the official docs and OpenAPI spec and tested against doc-shaped fixtures; **not yet verified live** with a real key).

## Read this first: who can use it

Busha's API is part of **Busha Business**. Live keys need a business account that passed KYB (sandbox accounts are verified automatically). The docs describe no way for a personal-only Busha account to create a secret key. If that is you, download your statements/CSV from the Busha app and import them as files.

## What CeeLedger imports

| CeeLedger kind | Busha data | Notes |
| --- | --- | --- |
| `convert` | **Transfers** that include a conversion (`GET /v1/transfers`): buys, sells, conversions, sells paid out to a bank | NGN (or other fiat) is the quote asset, the crypto is the base asset, `side` from buy/sell. Price is computed as quote / base. Fees from the transfer's `fees`. Refunded/not-delivered transfers are `failed`. |
| `deposit` / `fiat_deposit` | Ledger rows `deposits`, `receives` (`GET /v1/transactions`) | Bank deposits keep sender account name and bank. |
| `withdrawal` / `fiat_withdrawal` | Ledger rows `withdrawals`, `sends` | Bank payouts keep the destination account name and bank. |
| `reward` | `rewards`, `savings.interests` | |
| `transfer` | `savings`, `savings.deposit`, `savings.withdrawals` | Movements between your balance and savings. |
| `trade` | Exchange fills (`GET /v1/exchange/fills`) | Order-book executions, with fee and market (`USDT-NGN`). Needs the `exchange:read` or `api:read` scope. Busha's docs say the fills read can serve example data when order placement is unavailable. |

**Bank reconciliation:** `payment_reference` is, in order, the payout narration, the bank **session id** (NIBSS session) of the bank leg, or the Busha reference (quote reference for transfers, transaction reference for ledger rows). Match deposits and payouts to your bank statement by amount + account name + time, plus the session id when your bank shows it.

Not imported: ledger rows of type `buys`/`sells`/`converts` (they are the ledger side of the transfers above and would double count), bills/airtime/vouchers (`utilities`), loans, cards (`card_fees`), perps, earn plans, payment links/requests, customer profiles.

> Open point: we could not verify from the docs that every conversion made in the Busha app (not through the API) appears in `/v1/transfers`. After your first sync, compare the conversion count with your app statement; tell us if some are missing.

## Create the key

From Busha's quick start / "Generate API Keys" guide:

1. Log in to the Busha Business dashboard (`https://dash.busha.io`; enable 2FA first, it is required for token creation).
2. In the side bar open **Settings**, then **Developer tools > API Tokens**.
3. Click **Add New Token**.
4. Name the token and **select the permissions**. Tick only the read permissions: `api:read` (or `transactions:read`, `transfers:read`, `balances:read` and, for fills, `exchange:read`).
5. Enter the 6-digit 2FA code. The key is shown **once**; copy it.

> Open point: the docs say the quick-start token is created "with full permissions" and list scope names only in the OpenAPI spec, not as dashboard labels. The exact wording of the checkboxes may differ; pick read-only options only.

### Permissions and IP allow-listing

* Needed: `api:read`, or the four read scopes above. Do **not** grant any write/transfer permission.
* The API never reports a token's scopes, so `verify` cannot prove a key is read-only; it always prints a warning. CeeLedger sends only `GET` requests (enforced by tests).
* No IP allow-list setting is documented for Busha tokens.

## Check it

```
export CEELEDGER_BUSHA_API_KEY='...'
export CEELEDGER_BUSHA_ENVIRONMENT='production'    # optional; or sandbox
export CEELEDGER_BUSHA_PROFILE_ID=''               # optional: act on a customer profile (X-BU-PROFILE-ID)
python -m ceeledger_sources verify busha
```

(Run `python -m ceeledger_sources guide busha` for the exact variable names.) `verify` calls `GET /v1/balances` once. You should see `OK` plus the read-only warning.

```
python -m ceeledger_sources sync busha --since 2025-12-01 --out busha.jsonl
```

## History limits and speed

* Transfers and transactions are requested by UTC date range (`start_date`/`end_date`), oldest first, 100 per page, following `pagination.next_cursor`. No history cap is documented.
* Fills are requested with `from`/`to`, 200 per page.
* Rate limit: 100 requests per minute unless a response header says otherwise. CeeLedger spaces calls 0.7 s apart and retries on 429/5xx.
* Base URL: production `https://api.busha.io` (per the OpenAPI spec). One guide still shows `https://api.busha.co`; if `ping` fails, set the base URL to that one. Sandbox: `https://api.sandbox.busha.so`.

## Troubleshooting

| What you see | Meaning | Fix |
| --- | --- | --- |
| HTTP 401 `unauthorized` | Wrong key, or the token lacks the scope for that data kind | Re-copy the key; add the missing read scope. A 401 on only one kind (e.g. `trade`) means that scope is missing. |
| `ping` fails | Wrong host for your account | Try the other production host or sandbox. |
| No events but the account is active | Sandbox environment, or you used a customer-less key | Check `environment`; set `profile_id` if you act on a customer profile. |
| Conversion missing | Possible gap between app and transfers API (see open point) | Compare with the app statement; use the CSV import for the gap. |
| 400 `profile_rejected` | Business verification was rejected (view-only) | Reads still work; contact Busha. |
| 429 | Over 100 requests/minute | Re-run after a minute. |
| 503 `service_unavailable` | Busha outage | Retry later. |

## Security notes

* The key goes only in the `Authorization: Bearer` header, never in URLs or logs. Never put it in front-end code or Git.
* If it leaks, regenerate it in **Developer tools > API Tokens**.
* Raw records contain bank account numbers, names and addresses. CeeLedger drops raw data unless you pass `--raw`.
