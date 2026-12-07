# Luno - connect with a read-only API key

Status: **fixture_tested** (built from the official OpenAPI docs and doc-shaped fixtures; **not yet verified live**).

## What CeeLedger imports

| CeeLedger kind | Luno data | Permission it needs |
| --- | --- | --- |
| `trade` | Your own filled trades per market (`GET /api/1/listtrades`) | View orders |
| `deposit`, `withdrawal` | Confirmed on-chain transfers per crypto wallet (`GET /api/exchange/1/transfers`), with the transaction id | View transfers |
| `fiat_deposit`, `fiat_withdrawal` | Confirmed bank transfers / card payments per fiat wallet, including **NGN** | View transfers |
| (wallet list) | `GET /api/1/balance` to find your wallets, including empty ones | View balance |

Luno's own symbol `XBT` is shown as `BTC`. Buy or sell is taken from **your own order type**, not the "taker" flag.

Not imported (use Luno's CSV statement for these): staking/savings/earn rewards and interest, instant Convert, moves between your own wallets, fees that are booked as separate ledger rows, and anything on the streaming API. Transfers between your own Luno wallets are not included.

## Create a read-only key (exact path from Luno's help article)

Do this on **luno.com in a browser**; the app only redirects you there.

1. Sign in. Click your **initials icon** (top right on web, top left in the app) to open the **Account Hub**, then **Security**.
2. Choose **API keys**.
3. Select **CREATE API KEY**.
4. Give the key a name, choose **Read-only access** and **leave both checkboxes unchecked** (the two optional boxes are "Restrict IP address" and "Set expiry date", see below). Select **NEXT**.
5. Copy the **Key ID** and the **Key secret** now. **Luno shows the secret only once.**
6. Select **CREATE API KEY**, then approve the push notification or e-mail Luno sends to authorise it.

### What to tick / not tick

| Permission | Tick? |
| --- | --- |
| Read-only access set (View balance, transactions, addresses, orders, withdrawals, beneficiaries, transfers, staking) | **Yes** (this is the preset) |
| Trading access set | **No**. It adds *Create orders* and Luno's help page warns it lets the holder trade, send crypto and withdraw to a bank. |
| Custom: Send to any address, Create orders, Create withdrawals, Create transfers, Create addresses, Debit/Credit accounts, Create/delete beneficiaries, Create staking, Update profile | **Never** |
| Custom (if you prefer minimal): View balance, View orders, View transfers | Enough for everything CeeLedger imports |

### Optional limits

* **Restrict IP address**: tick it and enter the machine or server that runs CeeLedger. Luno then rejects the key from anywhere else.
* **Set expiry date**: a good choice for a one-off import; the key stops working on that date.

## Check it

```
export CEELEDGER_LUNO_API_KEY_ID='...'
export CEELEDGER_LUNO_API_KEY_SECRET='...'
python -m ceeledger_sources verify luno
```

`OK` means Luno accepted the key for `GET /api/1/balance`. **Luno's API cannot tell CeeLedger which permissions a key has**, so the check prints a warning asking you to confirm in **Security > API keys** that only read permissions are set. CeeLedger cannot catch a key that was created with trading rights, so please check.

Import (example):

```
python -m ceeledger_sources sync luno --since 2024-01-01 --out luno.jsonl
```

Optional `CEELEDGER_LUNO_PAIRS=XBTNGN,ETHNGN,USDTNGN` limits trades to those markets. By default CeeLedger tries every market where you hold both wallets.

## History limits

* No history cap is documented for trades or transfers, but trade data "may lag the latest" by a short time.
* `listtrades` returns up to 1000 rows per call, paged by sequence number; transfers up to 1000 per call, newest first.
* Rate limit: **300 calls per minute** (HTTP 429 beyond that). CeeLedger spaces calls 0.25 s apart and backs off on 429.
* NGN: Luno lists NGN as a currency and `NGN_EFT` as a bank-transfer method in the API docs. Whether NGN trading and bank transfers are active for your account is something only Luno can confirm; if you have no NGN wallet, there is nothing to import for it.

## Troubleshooting

| What you see | Meaning | Fix |
| --- | --- | --- |
| HTTP 401 / `ErrApiKeyRevoked` | Key deleted, expired or wrong secret | Create a new key; paste Key ID and secret again. |
| HTTP 401 on a brand-new key | You did not approve Luno's authorisation e-mail/notification | Approve it, then retry. |
| HTTP 403 / `ErrInsufficientPerms` | Key lacks "View transfers"/"View orders" etc. | Recreate with **Read-only access**. |
| HTTP 403 on every call | Request not over HTTPS, or IP restriction | Use the allowed IP. |
| HTTP 429 / `ErrTooManyRequests` | Over 300 calls a minute | Wait a minute; re-run. |
| `ErrInvalidMarketPair` / `ErrMarketNotAllowed` | A market is not available to your account | Set `CEELEDGER_LUNO_PAIRS` to the markets you really used. |
| `ErrInvalidArguments` | Luno rejected a parameter | Report it with the command you ran. |
| `ErrUnderMaintenance` / `ErrServiceUnavailable` | Luno side | Retry later. |
| Staking rewards or Convert trades missing | Not in the API import | Download the CSV statement: **Portfolio > an asset under Balances > Download statement > CSV**, once per asset. |
| Bank transfers missing | Fiat wallet has no confirmed transfers in range | Check dates; use the CSV statement for that wallet. |

## Security notes

* The key is sent only as HTTP Basic auth to `https://api.luno.com`. It is never put in a URL or log line.
* Delete the key from **Security > API keys** when you stop using CeeLedger, or if you suspect it leaked.
* Luno's key screen shows the secret once; keep it in a password manager, not in chat.
