# Remitano - connect with an API key (partial)

Status: **fixture_tested** (built from Remitano's published Swagger documents and tested against fixtures shaped from them; **not verified live**; the signing scheme comes from Remitano's own PHP client, not the docs site).

## What CeeLedger imports

| CeeLedger kind | Remitano data | Notes |
| --- | --- | --- |
| `p2p_order` | Completed trades from `GET /api/v2/trades?trade_status=completed` | Trade `ref` (also used as payment reference), coin and amount, fiat currency (e.g. NGN) and amount, price, creation time. |

What Remitano's trade list **does not** give us, so these stay empty: counterparty, payment method, fee, completion time. The **side** (buy or sell) is inferred from asking for `trade_type=buy` and `trade_type=sell` separately; this assumes the filter is from your point of view (the docs do not say). If a trade appears under both filters its side is left empty rather than guessed: fix those by hand.

Only trades with a status that clearly means finished (`completed`, `released`) become `completed`. Cancelled trades are skipped; unknown or disputed statuses become `pending` and are not counted. Remitano does not list its status values, so if you see missing trades, the status text in the raw record is the first thing to check.

Not imported: deposits, withdrawals, wallet or fiat history (the documented history endpoints are public market feeds, not yours), offers, Pamo token trades.

## Create the key

Remitano's PHP client README says to create the key at <https://remitano.com/settings/api_key> (sign in first). The page is behind a login, so we could not check what it offers. Therefore:

1. Sign in to Remitano and open **Settings > API key** (<https://remitano.com/settings/api_key>).
2. Create a key. Copy the **API key** and **API secret** immediately.
3. **If the page offers permissions or an IP allow-list:** tick read/view only, never withdraw or trade, and restrict to the IP of the machine running CeeLedger. *We could not verify that these options exist.*
4. You do **not** need the Authenticator secret (that is only for 2FA-protected actions like withdrawals). Never give CeeLedger that.

## Check it

```
export CEELEDGER_REMITANO_API_KEY='...'
export CEELEDGER_REMITANO_API_SECRET='...'
python -m ceeledger_sources verify remitano
python -m ceeledger_sources sync remitano --since 2025-01-01 --out remitano.jsonl
```

`verify` makes one signed `GET /api/v2/trades` for today. It cannot tell what rights the key has, so it prints a reminder.

## Limits

* No paging or history cap is documented. CeeLedger reads 7-day windows (two calls each: buy and sell) at most 2 calls a second.
* Dates are sent as ISO-8601 UTC timestamps. The docs only say the parameters are strings, so if `verify` works but a sync returns nothing, tell us: the format may differ.
* The API base path is ambiguous in the Swagger file (`basePath /api/v2` with paths starting `/v2/...`); CeeLedger calls `https://api.remitano.com/api/v2/trades`. Remitano's v1 trade list is marked deprecated "use v3" but no v3 spec exists.

## Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| `AuthError` (401/403) | Wrong key/secret, or the signature was rejected. Our signing follows Remitano's PHP client (HMAC-SHA1 `APIAuth`); check your machine clock (the `Date` header is signed) and that the key is active. |
| Zero trades | Date-parameter format not accepted, or status text unrecognised. Keep the `raw` record and report it. |
| Sides blank | Trade appeared under both buy and sell filters; set by hand. |
| Counterparty / payment method empty | Not available from Remitano's API. Add them from a Remitano export or your bank narration. |

## Security notes

* Secret and signature only in the `Authorization` header; never in a URL or log.
* CeeLedger sends only GET requests. It cannot release, cancel, dispute or mark a trade as paid, create offers, or withdraw (tests enforce this).
* Delete the key in Remitano settings when you stop syncing.
