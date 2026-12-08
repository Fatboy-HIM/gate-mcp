# Connect Gate.io to CeeLedger (read-only)

CeeLedger reads your Gate.io history with a **read-only APIv4 key**. It cannot trade, move or withdraw money,
and the connector contains no code for any of those actions.

Status: `fixture_tested`. The connector is tested offline against response shapes and the signature examples
copied from Gate's official API docs. It has **not** yet been run against a live Gate account.

## What CeeLedger imports

| What | Gate data | Notes |
| --- | --- | --- |
| Spot trades | `GET /spot/my_trades` | Buy/sell, price, amount, fee and fee currency. Includes unified-account and margin spot fills as Gate returns them. |
| Crypto deposits | `GET /wallet/deposits` | Coin, amount, chain, address, tx hash, status. |
| Crypto withdrawals | `GET /wallet/withdrawals` | Amount, fee, chain, address, tx hash, status. |
| P2P orders (partial) | `POST /p2p/merchant/transaction/get_completed_transaction_list` | See "P2P" below. This is a read-only history query, sent as POST because Gate takes its filter as a JSON body. |

Not imported: futures, delivery, options, earn/staking, Gate Pay, flash swap/OTC, fiat deposits and withdrawals,
margin loans, sub-account transfers. Use Gate's own exports for those.

## Set up a read-only API key

Gate's docs say you create keys on the website under **account management > APIv4 keys**
(direct link: <https://www.gate.com/myaccount/apiv4keys>). Button names on that page can change; the steps below
follow the permission model in Gate's docs.

1. Log in to Gate.io on the website (not the app) and open **APIv4 keys**
   (<https://www.gate.com/myaccount/apiv4keys>).
2. Create a new key. Give it a name such as `CeeLedger read-only`.
3. Set permissions per product (each can be disabled, read-only or read-write):
   * **Spot/Margin: Read-only** (tick this).
   * **Wallet: Read-only** (tick this; it covers deposit and withdrawal records).
   * **Perpetual contract, Delivery contract, Withdrawal and everything else: Disabled.**
   * **Never choose Read-write on anything.** Read-write lets a leaked key place orders or move funds.
4. IP whitelist: see the advice below.
5. Complete Gate's security confirmation and copy the **Key** and the **Secret** immediately. The secret is shown
   once. If you lose it, delete the key and create a new one.

Changes to a key (permissions, IP list) can take up to 5 minutes to take effect, per Gate's docs.
A sub-account needs its own key; one key only sees one account.

### IP restriction advice

* Gate lets you attach an IP whitelist of up to 20 single IPv4 addresses (no ranges). If no whitelist is set, Gate
  does not check the client IP.
* Best: whitelist the fixed public IP of the machine that runs CeeLedger. A leaked read-only key then cannot be
  used from elsewhere.
* If your IP changes often, either leave the whitelist empty (read-only key; weigh the privacy risk) or use a
  fixed server IP. If you whitelist and later sync from another IP you will see `IP_FORBIDDEN`.

## Paste the credentials

| Field | Environment variable | Required |
| --- | --- | --- |
| API key | `CEELEDGER_GATE_API_KEY` | yes |
| API secret | `CEELEDGER_GATE_API_SECRET` | yes |
| P2P fiat currencies | `CEELEDGER_GATE_P2P_FIAT` | no, default `NGN` (comma-separated) |
| P2P crypto currencies | `CEELEDGER_GATE_P2P_CRYPTO` | no, default `USDT,USDC,BTC,ETH` (comma-separated) |

```
export CEELEDGER_GATE_API_KEY=...
export CEELEDGER_GATE_API_SECRET=...
python -m ceeledger_sources ping gate       # public check: can this machine reach Gate at all?
python -m ceeledger_sources verify gate     # checks the key and its permissions
python -m ceeledger_sources sync gate --since 2025-01-01 --out gate.jsonl
```

`verify` reads Gate's key list (`GET /account/main_keys`), finds your key by its masked prefix, and prints the
permissions. If it prints `RISKY key rights found`, delete that key and create a new read-only one. If Gate will
not show the permission list (for example a sub-account key), `verify` says so and you must check in the APIv4 page
that every permission is Read-only.

## History limits

* Spot trades, deposits and withdrawals: Gate allows at most **30 days per request**. CeeLedger walks 29-day
  windows, so long histories take several calls. Gate's docs state no overall retention depth for these endpoints.
* Spot trade time filters apply to the **order end time**. A fill from an order that finished after your sync end
  date is picked up by the next sync. Gate caps paging at 100,000 rows per query; CeeLedger stops with an error
  if a 29-day window ever exceeds that.
* Gate's time fields for trades are seconds with a millisecond field; CeeLedger uses the millisecond field.
* Withdrawal status `DONE` is treated as completed. Gate says a withdrawal is only truly complete when its
  `block_number` is above 0, so check pending-looking on-chain items against the chain if something looks early.

## P2P (partial)

Gate documents P2P history only inside its **P2P Merchant API**. The order-history query needs one
crypto/fiat pair per request (CeeLedger loops over `NGN` x `USDT, USDC, BTC, ETH` by default, in 89-day windows)
and returns buy/sell, price, amounts, counterparty nickname, payment type and order number. Gate's docs do **not**
say whether ordinary (non-merchant) accounts or read-only keys may call it, and no public error text is documented
for that case. If it fails, the P2P kind shows an error and trades/deposits/withdrawals still import. In that case
use Gate's own P2P order export. P2P rows for coins outside your crypto list will be missed; add them to
`CEELEDGER_GATE_P2P_CRYPTO`.

## Region notes

The API docs list no blocked countries. Gate's data centre is AWS Japan. Gate's US entity (Gate.US) has its own
docs and API host `https://api.gate.us`; if your account is a Gate.US account, tell CeeLedger to use that host as
the base URL.

## Troubleshooting

| You see | Meaning (Gate docs) | What to do |
| --- | --- | --- |
| `INVALID_KEY` | The API key is wrong or deleted. | Re-copy the key; create a new one if unsure. |
| `INVALID_SIGNATURE` | The secret is wrong, or has stray characters. | Re-paste the **secret**; no spaces or line breaks. |
| `IP_FORBIDDEN` | Request IP is not in the key's whitelist. | Add this machine's public IP (wait up to 5 minutes) or clear the whitelist. |
| `REQUEST_EXPIRED` | The `Timestamp` header differs from Gate's clock by more than 60 s. | Fix this computer's clock (turn on automatic time). |
| `MISSING_REQUIRED_HEADER`, `INVALID_CREDENTIALS` | Authentication headers missing or malformed. | Re-enter key and secret. |
| `ACCOUNT_LOCKED` | The account is locked. | Resolve it with Gate support. |
| `FORBIDDEN` | The account/key has no permission for that call. | Check Spot/Margin and Wallet are set to Read-only (not Disabled). |
| `READ_ONLY` | "API key is read-only" returned by Gate for a write. | Should never occur; CeeLedger sends no writes. Report it. |
| `TOO_MANY_REQUESTS` / HTTP 429 | Over the documented 200 requests per 10 s per endpoint. | CeeLedger backs off automatically; retry in a minute. |
| P2P shows an error, other kinds import | The P2P Merchant API refused this key/account. | Use Gate's P2P export. |
| Trades missing near the end date | Filters use order end time. | Sync again later or extend the end date. |

## Security notes

* Use a **read-only** key. Never enable Read-write or Withdrawal for CeeLedger.
* Treat the key and the secret as sensitive. The secret is used only to compute HMAC-SHA512 signatures locally;
  it is never logged and never sent to Gate (only the signature is).
* The connector sends HTTP GET requests to the endpoints above, plus one POST for the P2P history query. Writes
  are refused in code before any network call.
* Delete the key in **APIv4 keys** when you stop using CeeLedger.

Last checked against Gate's official docs (<https://www.gate.com/docs/developers/apiv4/en/>) on 2026-12-08.
