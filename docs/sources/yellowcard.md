# Yellow Card (business Payments API)

Status: **fixture_tested** (built from Yellow Card's official API docs; never run against a live account).

> **Read this first.** Yellow Card's public API is a **business payment-rail API** (the "Treasury Portal" for
> partners). It is not a retail trading API. A key can only read the *business account's own* sends, receives,
> custody transactions and conversions. If you only use the consumer Yellow Card app to buy/sell crypto, there
> is no API for that history: export the statement from the app and import it as CSV instead (see the end of
> this guide).

## What is imported

| CeeLedger kind | Yellow Card source | Notes |
| --- | --- | --- |
| `fiat_deposit` | Receives (`GET /business/receives/`) | Local fiat collected from a payer (for example NGN bank transfer in). `base` = local currency amount, `quote` = USD amount, fees in USD. |
| `fiat_withdrawal` | Sends (`GET /business/sends/`) | Local fiat payouts (for example NGN to a bank account). Same field layout as receives. |
| `deposit` / `withdrawal` / `transfer` | Custody transactions (`GET /business/transactions`) | Stablecoin vault receives/sends with tx hash, address and network. Vault-to-vault moves (`INTERNAL`) become `transfer`. |
| `convert` | Conversions (`GET /business/conversions`) | USD balance <-> stablecoin conversions. |

Bank reconciliation fields (`payment_reference`):

* Receives: the `reference` code that the payer must put in the bank transfer narration.
* Sends: the payout `memo` if you set one, otherwise the provider `sessionId` (the bank settlement session
  reference), otherwise your own `sequenceId`.
* The counterparty, bank name (`payment_method`, for example "Bank Transfer (First Bank of Nigeria)") and
  the destination account number (`address`) are filled where Yellow Card returns them.

Amounts: Yellow Card reports `amount` in **USD** and `convertedAmount` in the local currency, with `rate` =
local currency per 1 USD. CeeLedger stores the local amount as the base and USD as the quote; the original
record (including `rate`) is kept in `raw`. Event time is the record's `createdAt`.

## Before you start

* You need a **Yellow Card business/partner account** with Treasury Portal access. Yellow Card onboards
  partners by invitation (email with a temporary password, mandatory 2FA). Contact
  `paymentsapi@yellowcard.io` if you do not have access. An individual app account cannot create API keys.
* You need a **static IP address** for production. Yellow Card requires IP whitelisting.

## Get your API key (read-only)

Official source: <https://docs.yellowcard.engineering/docs/getting-started-1>.

1. Sign in to the **Yellow Card Treasury Portal** (set your password and enable 2FA on first login).
2. Open **API Keys** in the portal.
3. Click **Create New**.
4. For permissions, tick **API read only**. Do **not** tick *API write* (it allows creating payment requests,
   collection requests and settlements). CeeLedger never needs it.
5. Save the **API key** and the **API secret**. Treat the secret like a password: it is shown once.
6. Whitelist your server's IP address in the portal. Add **both your IPv4 and IPv6 addresses**; requests can
   come from either. (Whitelisting is self-service on the dashboard.)
7. Use a **production** key for real history. Sandbox keys only work on `https://sandbox.api.yellowcard.io`.

Yellow Card also recommends separate keys per service, periodic rotation, and revoking unused keys.

## Verify the key

Set the credentials as environment variables (or type them when prompted; the secret is not echoed):

```bash
export CEELEDGER_YELLOWCARD_API_KEY="your-api-key"
export CEELEDGER_YELLOWCARD_API_SECRET="your-api-secret"
# only for sandbox keys:
# export CEELEDGER_YELLOWCARD_ENVIRONMENT=sandbox

python -m ceeledger_sources verify yellowcard
python -m ceeledger_sources sync yellowcard --since 2026-01-01 --out yellowcard.jsonl
```

`verify` makes one signed read-only call (`GET /business/account`, your balances). **Limitation:** Yellow Card
does not tell an API key what rights it has, so CeeLedger cannot detect an *API write* tick. The check always
prints a warning asking you to confirm in the portal that the key is read-only.

## History limits and behaviour

* Sends and receives are listed per **date window**. If no dates are sent Yellow Card returns only the last 24
  hours, so CeeLedger always sends both `startDate` and `endDate` and walks your range in 30-day windows,
  100 records per page, oldest first.
* Yellow Card documents no maximum history depth and no rate limit in the pages we could read. CeeLedger
  retries `429`/`5xx` with back-off.
* Records that have not reached a final state are imported as `pending`. Only `complete` is `completed`;
  `failed`, `expired`, `denied` and `rejected` are `failed`; `cancelled` and `refunded` are `cancelled`.
* Custody (vault) and conversion endpoints only return data if your partner account has those products
  enabled. If not, that kind reports an error and the other kinds still import.
* **Not available through the API:** retail app trades, P2P orders, card transactions, and anything outside
  your business account.

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `HTTP 401 ... invalid apiKey signature combination` | Wrong key/secret, sandbox key used on production (or the reverse), key revoked/expired, or the clock is more than 5 minutes off | Re-check both values, set `CEELEDGER_YELLOWCARD_ENVIRONMENT=sandbox` only for sandbox keys, sync your system clock |
| 401 even with a correct key | Your IP is not whitelisted (Yellow Card returns the same generic error) | Add both IPv4 and IPv6 egress addresses in the Treasury Portal |
| `HTTP 403` | Key lacks API read, or IP blocked | Create a new key with API read |
| `fiat_deposit` / `fiat_withdrawal` empty | Wrong date range, or no activity in the window; Yellow Card defaults to 24h only if dates are missing | Run `sync --since <earlier date>` |
| `deposit`/`withdrawal`/`convert` report an error but sends/receives work | Custody or conversion product not enabled on your partner account | Ignore, or ask Yellow Card to enable it |
| Duplicate-looking rows | A payment and its refund are separate records | Match them by `sequenceId` in `raw` |
| `429` | Too many requests | CeeLedger backs off and retries automatically |

## Security notes

* Use a **read-only** key, a dedicated key for CeeLedger, and rotate it periodically.
* The API secret is used only on your machine to compute an HMAC signature. It is never sent over the network,
  logged, or accepted as a command-line argument.
* Never use production keys with AI tool integrations or MCP clients; they often store config in plain text
  (Yellow Card's own warning).
* This connector only issues `GET` requests. It never creates, accepts, denies, cancels or refunds a payment or
  collection.

## If you only use the Yellow Card consumer app

There is no user API for app trades. In the app, open your transaction history, export or request a statement
(wording and availability depend on the app version; this has not been verified here) and import the CSV. Your
bank statement shows the NGN leg of any Yellow Card payout or deposit.

Official references: <https://docs.yellowcard.engineering/docs/authentication-api>,
<https://docs.yellowcard.engineering/docs/environments-api>,
<https://docs.yellowcard.engineering/docs/list-collections-guide-api>.
