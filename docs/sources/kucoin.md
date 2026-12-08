# Connect KuCoin to CeeLedger (read-only)

CeeLedger reads your KuCoin history with a **General (read-only) API key**. It cannot trade, move or withdraw
money, and the connector contains no code for any of those actions.

Status: `fixture_tested`. The connector is tested offline against example responses from KuCoin's official API
docs. It has **not** yet been run against a live KuCoin account.

## What CeeLedger imports

| What | KuCoin data | Notes |
| --- | --- | --- |
| Spot trades | `GET /api/v1/fills` and `GET /api/v1/hf/fills` | Needs a trading pair (symbol) per query, see "How spot trades are found". |
| Crypto deposits | `GET /api/v1/deposits` | Coin, amount, chain, address, tx hash, status; internal transfers have no tx hash. |
| Crypto withdrawals | `GET /api/v1/withdrawals` | Amount, fee, chain, address, tx hash, status. |

Not imported:

* **P2P.** KuCoin's API docs list no user P2P order-history endpoint. Use KuCoin's own P2P order export.
* **Convert history.** The endpoint needs the **Spot** (trading) permission, which would make the key able to
  trade. CeeLedger will not ask for that. Use KuCoin's export.
* Margin and futures fills, earn/staking rewards, fiat purchases, transfers between your own accounts.

## Set up a read-only API key

KuCoin's docs say you create keys on the website at <https://www.kucoin.com/account/api>
(Profile > **API Management**). Menu labels may differ slightly in the app, so use the website.

1. Log in to KuCoin on the website and open **API Management** (<https://www.kucoin.com/account/api>).
2. Click to create an API. Enter a name such as `CeeLedger read-only`.
3. **Set an API passphrase** and remember it. The passphrase is chosen by you, and KuCoin cannot show it again.
4. Permissions: tick **General** only. **Do NOT tick** Spot Trading, Margin Trading, Futures Trading, Earn,
   Transfer (withdrawal), Universal/Inner Transfer or any other box.
5. IP restriction: see the advice below.
6. Confirm with 2FA. Copy the **Key**, the **Secret** and the **API key version** shown on the API Management page
   (newer keys are version 3). The secret is shown once; the passphrase you typed is the third item.

### IP restriction advice

* Best: bind the key to the fixed public IP of the machine that runs CeeLedger, so a leaked read-only key is
  useless elsewhere. If you bind an IP and later sync from another one you will get error `400006`.
* If your IP changes often, you can leave the key unbound (read-only); weigh the risk. `verify` warns when no IP
  is bound.
* Keys can have an expiry; `verify` shows it so you can renew in time.

## Paste the credentials

| Field | Environment variable | Required |
| --- | --- | --- |
| API key | `CEELEDGER_KUCOIN_API_KEY` | yes |
| API secret | `CEELEDGER_KUCOIN_API_SECRET` | yes |
| Passphrase | `CEELEDGER_KUCOIN_PASSPHRASE` | yes |
| Key version | `CEELEDGER_KUCOIN_KEY_VERSION` | no, default `3` |
| Spot symbols | `CEELEDGER_KUCOIN_SYMBOLS` | no, comma-separated pairs like `BTC-USDT,USDT-NGN` |

```
export CEELEDGER_KUCOIN_API_KEY=...
export CEELEDGER_KUCOIN_API_SECRET=...
export CEELEDGER_KUCOIN_PASSPHRASE=...
python -m ceeledger_sources ping kucoin       # public check: can this machine reach KuCoin at all?
python -m ceeledger_sources verify kucoin     # checks the key and its permissions
python -m ceeledger_sources sync kucoin --since 2025-01-01 --out kucoin.jsonl
```

`verify` lists the permissions KuCoin reports for the key (`GET /api/v1/user/api-key`). If it prints
`RISKY key rights found`, delete that key and create a new General-only one. It also warns if the key version
differs from `key_version`, if the key is a sub-account key, if it has an expiry, or if no IP is bound.

## How spot trades are found, and history limits

* **KuCoin's fills endpoints require a symbol**, so CeeLedger must know which pairs you traded.
  If `CEELEDGER_KUCOIN_SYMBOLS` is set, only those pairs are scanned (fast, exact). If not, CeeLedger scans
  your account ledger (KuCoin allows 24 hours per ledger query, up to 1 year back) and looks for trade rows.
  This is **best effort**: the docs do not show the exact layout of the trade row's `context`, so if the pair
  cannot be read, CeeLedger guesses `COIN-USDT` and `COIN-USDC` for the coins seen in your trades. Pairs quoted in
  other coins (for example `ETH-BTC`, `USDT-NGN`) can be missed. **Set the symbols list if you can.**
* Fills are read in windows of at most 7 days (KuCoin's limit per query). The recent-only `hf` endpoint is also
  read for the last 7 days; trades returned by both are de-duplicated by trade id. KuCoin's docs do not state how
  far back the older `/api/v1/fills` endpoint goes.
* Margin and isolated-margin fills are not imported.
* Deposits and withdrawals: KuCoin's docs do not state a maximum time window or retention for these two
  endpoints. CeeLedger uses 30-day windows. The docs mark `currency` as required, but their own example sends it
  empty; CeeLedger sends it empty, meaning all coins. If KuCoin rejects that (`400100`), please report it.
* The withdrawal list example in the docs shows no record id. When none is present CeeLedger builds a stable id from
  the chain tx id or a hash of the record fields, so re-syncing never duplicates.

## Region notes

The API docs list no blocked countries. KuCoin operates separate regional sites (the key info shows `siteType`:
global, turkey, australia, europe or thailand). Australian users send `X-SITE-TYPE: australia` on public calls,
and trading some tokens from unsupported regions returns error `400500`. KuCoin's access policy for specific
countries (for example the US) is set by its terms of service, not by the API docs, so this guide cannot confirm it.
`python -m ceeledger_sources ping kucoin` tells you quickly whether this machine can reach the API.

## Troubleshooting

| You see | Meaning (KuCoin docs) | What to do |
| --- | --- | --- |
| `400001` | One of KC-API-KEY / SIGN / TIMESTAMP / PASSPHRASE missing. | Check all three credentials are set. |
| `400002` | KC-API-TIMESTAMP invalid (also: request outside the receive window). | Fix this computer's clock (automatic time / NTP). |
| `400003` | KC-API-KEY does not exist. | Re-copy the key; create a new one if unsure. |
| `400004` | KC-API-PASSPHRASE error. | Re-enter the passphrase you typed when creating the key. If forgotten, create a new key. |
| `400005` | Signature error. | Re-paste the **secret** with no spaces; confirm the key version setting. |
| `400006` | Requested IP is not on the API whitelist. | Add this machine's public IP in API Management or remove the binding. |
| `400007` | Access denied. | The key lacks the **General** permission; create a new key with it. |
| `400100` | Parameter error. | Report it; include the endpoint named in the message. |
| `429000` / HTTP 429 | Rate limit (quota is per rate-limit pool, per 30 s, by VIP level). | CeeLedger backs off automatically; retry in a minute. |
| HTTP 403 | "Forbidden or too many requests". | Check IP binding and permissions, then retry later. |
| Trades missing for a pair | The pair was not discovered. | Add it to `CEELEDGER_KUCOIN_SYMBOLS`. |
| A kind shows an error but others import | Each kind is fetched separately. | The others are still imported. |

## Security notes

* Use a **General-only** key. Never enable Spot, Margin, Futures, Earn, Transfer or Withdrawal for CeeLedger.
* The key, the secret and the passphrase are all sensitive. The secret is used only to compute HMAC-SHA256
  signatures locally (the passphrase is sent only in its HMAC-signed form, as KuCoin's docs require); none of
  them is written to logs or error messages.
* The connector only sends HTTP GET requests, only to the endpoints above. Writes are refused in code before any
  network call.
* Delete the key in **API Management** when you stop using CeeLedger.

Last checked against KuCoin's official docs (<https://www.kucoin.com/docs-new/authentication>) on 2026-12-08.
