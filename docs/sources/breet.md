# Breet - connect with an App ID and App Secret (business / partner accounts)

Status: **fixture_tested** (built from the official docs and tested against doc-shaped fixtures; **not yet verified live** with a real key).

## Read this first: who can use it

Breet's API belongs to **Breet Business / the partner dashboard** (`partners.breet.io`), which needs a business sign-up and KYB. A person who only uses the consumer Breet app **cannot** create an App ID or App Secret. If that is you, export your history from the app (CSV / statements) and import it as a file. Everything below is for people who do have partner API access.

## What CeeLedger imports

| CeeLedger kind | Breet data | Notes |
| --- | --- | --- |
| `convert` | Crypto deposits to your Breet wallet addresses (`GET /trades/transactions`) | Crypto received (`cryptoReceived`, symbol from `/trades/assets`) converted to NGN/GHS/USD. `quote_qty` is the credited amount (`amount`), fee is `feeAmount`. `flagged` deposits are imported as `pending`, `deleted` as `failed`. |
| `fiat_withdrawal` | Bank payouts in NGN/GHS (`GET /payments/withdrawals`) | Bank name and account name are kept; the **bank narration** (`meta.narration`) goes to `payment_reference` for bank reconciliation. Auto-settlement payouts are included. Account numbers stay only in the raw record. |
| `withdrawal` | Stablecoin and BTC/LTC/DOGE/BCH withdrawals | Address, network, tx hash. Your own `externalId` goes to `payment_reference`. |

Not imported: on-ramp/conversion calls (`/payments/convert`, `/payments/swap-currency`, `/payments/fiat-to-usd`) have no history endpoint of their own in the docs, webhook delivery logs, wallet-address lists, balances.

## Create the credentials

From Breet's quickstart:

1. Log in to the Breet API dashboard (`https://partners.breet.io`). No access? Breet asks you to book a call via breet.io/business.
2. Open the **Developer** page and the **Integration** tab.
3. Create or copy your **App ID** and **App Secret (API Secret Key)**.
4. Decide the environment: `production` (real data) or `sandbox` (test data).

### Permissions: there are none to tick

Breet documents **no scopes**. The App Secret can also create withdrawals, change settings and so on. CeeLedger sends only `GET` requests (the tests enforce it), but you cannot make the key read-only. Therefore:

* Ask Breet to **IP-allow-list** your integration (the FAQ says IP whitelisting is supported and encouraged) and use the IP of the machine that runs CeeLedger.
* If the secret ever leaks, **regenerate the App Secret** in the dashboard; the old one is invalidated immediately.
* Never paste it into chat, e-mail or a shared document.

## Check it

```
export CEELEDGER_BREET_APP_ID='...'
export CEELEDGER_BREET_APP_SECRET='...'
export CEELEDGER_BREET_ENVIRONMENT='production'     # optional; or sandbox
python -m ceeledger_sources verify breet
```

(Use the same variable names your CeeLedger setup uses for other sources; run `python -m ceeledger_sources guide breet` to see them.) You should see `OK`, the merchant reference as the account label, and a warning that the key can withdraw. That warning is expected.

```
python -m ceeledger_sources sync breet --since 2025-12-01 --out breet.jsonl
```

## History limits and speed

* The list endpoints have **no date filter**, so CeeLedger reads every page (100 per page) and filters by date locally. No history cap is documented.
* Rate limit: 500 requests per minute per route. CeeLedger spaces calls 0.15 s apart and retries on 429/5xx using `Retry-After`.
* Webhooks are retained by Breet for 7 days only; CeeLedger does not use them.

## Reconciling payouts with your bank

`payment_reference` on a `fiat_withdrawal` is the narration Breet sends to the bank. Breet's default narration can be generic (the docs example is "Breet payout account"), so the bank-matching engine should also rely on amount, account name and time. If you set a custom narration on your payouts, it shows up here.

## Troubleshooting

| What you see | Meaning | Fix |
| --- | --- | --- |
| HTTP 401 | Missing/wrong App ID, App Secret or `X-Breet-Env` | Copy the values again; check the environment matches where the key was made. |
| HTTP 403 `access is forbidden` | Account lacks permission or IP not allow-listed | Contact Breet; check the IP allow-list. |
| `ok` but no events | Sandbox environment, or a date range with no activity | Check `environment`; widen `--since`. |
| Deposits show an asset like `TRX` for a test coin | Sandbox assets | Normal in sandbox. |
| 429 | Over 500 requests/minute on a route | Wait for `Retry-After`; other kinds are kept. |
| 500 `something went wrong!` | Breet outage | Retry later. |
| Payout amount looks 50 lower than expected | The withdrawal fee (default NGN 50) was deducted | See `fee_qty`; Breet's `withdrawalFeeBearer` setting decides who pays. |
| Deposit amount differs from crypto x rate | Breet fee and markup are applied | `fee_qty` holds the fee; see the raw record. |

## Security notes

* Credentials go only in request headers to `https://api.breet.io`. They are never put in URLs or log lines.
* `GET /users/fetch-integration` (used by `verify`) returns your **webhook secret**. CeeLedger reads only the merchant reference and discards the rest; it is not stored in events.
* Raw records contain bank account numbers and names. CeeLedger drops raw data unless you pass `--raw`.
