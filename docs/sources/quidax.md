# Quidax - connect with an API key

Status: **fixture_tested** (built from the official docs and tested against doc-shaped fixtures; **not yet verified live** with a real key).

## What CeeLedger imports

| CeeLedger kind | Quidax data | Notes |
| --- | --- | --- |
| `trade` | Completed orders (`done`, and the filled part of `partially_filled_before_cancelled`) | Side, market, executed quantity and average price. NGN is the quote asset on `*ngn` markets. **Fees are not in the order record**, so trade fee is empty. |
| `deposit` / `fiat_deposit` | Accepted crypto deposits and NGN/GHS deposits | One query per wallet you hold, in windows of at most 170 days. |
| `withdrawal` / `fiat_withdrawal` | Completed withdrawals, including internal transfers to other Quidax users | For internal transfers the recipient e-mail is kept only in the raw record, not in `address`. |
| `convert` | Completed Instant Swaps (the "swap" feature) | NGN is always put on the quote side (buy USDT with NGN = `buy`). Unconfirmed, expired or failed quotations are ignored. |

Not imported: P2P (Quidax has none in the API), staking/earn rewards, loans, Ramp on/off-ramp transactions, sub-account deposits made by other users.

## Create the key

Quidax's own guide (docs.quidax.io, "Getting your developer key") says:

1. Log in at Quidax and click your **username** in the navigation bar, then the **user icon**.
2. Open the **API management** tab.
3. Optionally enter an **IP address** (see below), enter your **authentication code** and click **Create**.
4. Copy the **API key** shown. Treat it like a password.

> Open points we could not verify: the docs call this a "merchant account". We could not confirm whether every personal account sees **API management**. If you do not see it, contact Quidax support; until then use CSV import.

### Permissions: there are none to tick

Quidax's API documentation describes **no permission scopes**. A Quidax key is a single secret with no "read-only" option, so you **cannot** create a key that is limited to reading. That is a Quidax limitation, not something CeeLedger can fix.

What to do about it:

* **Restrict the key to one IP address** (step 3). Use the IP of the machine or server that runs CeeLedger.
* CeeLedger only sends `GET` requests (list wallets, orders, deposits, withdrawals, swaps, and your account profile). It never places orders, confirms swap quotations, or creates withdrawals. The tests enforce this.
* After the import is done, go back to **API management** and **delete the key**. Create a new one for the next sync.
* Never put the key in a chat, e-mail or shared document.

## Check it

```
export CEELEDGER_QUIDAX_API_KEY='...'          # optional: CEELEDGER_QUIDAX_USER_ID for a sub-account
python -m ceeledger_sources verify quidax
```

You should see `OK` plus a warning that CeeLedger cannot prove the key is read-only. That warning is expected for Quidax.

Then import (example, last 12 months):

```
python -m ceeledger_sources sync quidax --since 2025-12-01 --out quidax.jsonl
```

Optional setting `CEELEDGER_QUIDAX_MARKETS=btcngn,usdtngn` limits the order import to those markets. Set it only if the order import fails with a 400 saying a market is required (Quidax's reference lists `market` as a parameter and does not say whether it can be omitted).

## History limits and speed

* Deposits and withdrawals: Quidax rejects a date range over **180 days**, so CeeLedger asks for 170-day windows from your start date. Longer histories simply need more calls.
* No overall history cap is documented. Orders and swaps have no documented date filter, so every page is read and filtered locally.
* Rate limit: **300 requests per minute**. CeeLedger spaces calls 0.25 s apart and retries on HTTP 429/5xx. Quidax signals throttling with **HTTP 444**; CeeLedger reports that as a rate-limit error for that data kind and keeps the others.

## Troubleshooting

| What you see | Meaning | Fix |
| --- | --- | --- |
| HTTP 401 `E0107` "Invalid api key" | Wrong, deleted or disabled key | Copy the key again or create a new one. |
| HTTP 401 `E0107` "ip not allowed" | The key is restricted to another IP | Edit the key's IP or run CeeLedger from the allowed IP. |
| HTTP 401 `E0107` "api access blocked" | Quidax blocked API access on the account | Contact Quidax support. |
| HTTP 404 `E0104` "Sub-account with ID ... doesn't exist" | Wrong `USER_ID` | Leave `USER_ID` empty (uses `me`). |
| HTTP 400 `110112` "date range cannot exceed 180 days" | Should not occur (CeeLedger windows to 170 days) | Report it with the date range. |
| HTTP 400 `110112` "Invalid currency" / "Invalid state" | Quidax removed a value we use | Report it; the connector filters on `state=done`/`accepted`. |
| HTTP 400 on `/orders` mentioning market | Orders endpoint needs a market | Set `CEELEDGER_QUIDAX_MARKETS`. |
| HTTP 444 / 429 | More than 300 requests a minute | Wait a minute and re-run; partial results from other kinds are kept. |
| HTTP 5xx `E0000` | Quidax outage | Retry later. |
| An error even though HTTP was 200 | Quidax can put `status: "error"` in a 200 body | Shown as the error message; retry. |
| Missing fees on trades | Order records carry no fee | Take fees from your Quidax statement or enter them manually. |

## Security notes

* The key is sent only as an `Authorization: Bearer` header to `https://openapi.quidax.io`. It is never put in a URL or log line.
* If you suspect the key leaked, delete it in **API management** immediately.
* Your Quidax e-mail and name appear in the raw records returned by Quidax. CeeLedger drops the raw record unless you pass `--raw`.
