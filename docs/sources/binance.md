# Connect Binance to CeeLedger (read-only)

CeeLedger reads your Binance history with a **read-only API key**. It cannot trade, move or withdraw money,
and the connector contains no code for any of those actions.

Status: `fixture_tested`. The connector is tested offline against response shapes copied from Binance's
official API docs. It has **not** yet been run against a live Binance account.

## What CeeLedger imports

| What | Binance data | Notes |
| --- | --- | --- |
| Spot trades | `GET /api/v3/myTrades` | Buy/sell, price, quantity, fee and fee asset. |
| P2P (C2C) orders | `GET /sapi/v1/c2c/orderMatch/listUserOrderHistory` | BUY and SELL, fiat (for example NGN), unit price, total, counterparty nickname, payment method, order number, status. |
| Crypto deposits | `GET /sapi/v1/capital/deposit/hisrec` | Coin, amount, network, address, tx hash. |
| Crypto withdrawals | `GET /sapi/v1/capital/withdraw/history` | Amount, network fee, address, tx hash. |
| Fiat deposits and withdrawals | `GET /sapi/v1/fiat/orders` | Only Binance's own fiat rails (for example EUR or BRL bank transfer). NGN P2P is under P2P above, not here. |
| Convert (instant swaps) | `GET /sapi/v1/convert/tradeFlow` | From/to asset, amounts, rate. |

Not imported yet: Earn/staking rewards, dust conversion, margin, futures, card purchases, Binance Pay.
Anything not listed has to come from Binance's own exports.

P2P tip for bank matching: each P2P event carries the **order number** and the counterparty nickname, which
CeeLedger uses to match the bank credit or debit on your statement. The time recorded is the order **creation**
time, which can be a few minutes before the bank transfer.

## Set up a read-only API key

You need, before Binance lets you create any key: two-factor authentication (2FA) on, identity verification
done, and at least one deposit of any amount in your Spot account. This comes from Binance's own help article,
[How to Create API Keys on Binance](https://www.binance.com/en/support/faq/detail/360002502072).

On the website:

1. Log in to Binance and go to **Profile** then **Account**.
2. Open **API Management**
   (direct link: <https://www.binance.com/en/my/settings/api-management>) and click **Create API**.
3. Choose **System-generated** (HMAC) as the key type. This is the type CeeLedger uses.
   (Self-generated Ed25519/RSA keys are not supported by this connector.)
4. Enter a label, for example `CeeLedger read-only`.
5. Confirm with your 2FA device or passkey. The key is created. Copy the **API Key** and the **Secret Key**
   now: the secret is shown only once.
6. Review the key's permissions (see the next section). Leave only **Enable Reading** on.

On the Binance app: **More** then **Others** then **API Management** then **Create API**, and follow the same
steps. If the **More** button is missing from the home screen, Binance's help article explains how to add it.

### Permissions to tick and NOT tick

| Permission | Tick? |
| --- | --- |
| **Enable Reading** | **Yes. This is the only one you need.** |
| Enable Spot & Margin Trading | **No** |
| Enable Withdrawals | **No** |
| Enable Internal Transfer / Universal Transfer | **No** |
| Enable Margin, Enable Futures, Enable Vanilla Options, Portfolio Margin | **No** |
| Enable FIX API trading | **No** |

CeeLedger's `verify` command checks these flags and **refuses to sync** with a key that can trade or withdraw.

### IP restriction advice

* Binance only lets a key that has **no IP restriction** use **reading** permission. That is enough for CeeLedger,
  but the key then works from any IP if it leaks.
* Better: restrict the key to the public IP address of the machine that runs CeeLedger
  (use the "trusted IPs" restriction on the key's edit page, IPv4). If your home or office IP changes often,
  restrict to a fixed server IP instead, or accept the unrestricted read-only key.
* If you restrict the IP and later sync from a different IP, you will see error `-2015`.

## Paste the credentials

CeeLedger reads credentials from environment variables (it never takes them on the command line):

| Field | Environment variable | Required |
| --- | --- | --- |
| API key | `CEELEDGER_BINANCE_API_KEY` | yes |
| Secret key | `CEELEDGER_BINANCE_API_SECRET` | yes |
| Spot symbols | `CEELEDGER_BINANCE_SYMBOLS` | no. Comma-separated pairs, for example `BTCUSDT,ETHUSDT,BNBUSDT`. |

If a variable is not set and you are at a terminal, CeeLedger prompts for it (the secret is not echoed).

```
export CEELEDGER_BINANCE_API_KEY=...
export CEELEDGER_BINANCE_API_SECRET=...
python -m ceeledger_sources ping binance      # public check: can this machine reach Binance at all?
python -m ceeledger_sources verify binance    # checks the key and its permissions
python -m ceeledger_sources sync binance --since 2025-01-01 --out binance.jsonl
```

`verify` prints `OK` and lists the permissions it found. If it prints `RISKY key rights found`, delete that key in
Binance and create a new read-only one.

## History limits and how spot trades are found

* **Spot trades are per trading pair.** Binance's `myTrades` endpoint needs a symbol. CeeLedger finds the
  pairs to scan from (a) assets you currently hold, and (b) assets that appear in your deposits, withdrawals,
  Convert, fiat and P2P records inside the sync period. It then scans every Binance pair whose base asset is one
  of those. A pair you traded fully out of, in an asset you no longer hold and never moved on-chain or via
  Convert/P2P during the period, **can be missed**. Fix: list those pairs in `CEELEDGER_BINANCE_SYMBOLS`
  (when set, only those pairs are scanned). Pairs Binance has since delisted may not be found at all.
* More than 300 candidate pairs are scanned in the first 300 only, and the sync coverage note says so.
* Deposits and withdrawals are read in windows under 90 days (Binance's documented default window).
* P2P/C2C is read in 30-day windows. The docs page we read does not state how far back Binance serves P2P
  history; other sources suggest roughly six months. For older P2P orders, use Binance's own order export.
* Fiat orders and Convert are read in 30-day windows (a conservative choice; the docs pages read did not state
  a maximum). The fiat endpoint is heavy on Binance's rate limit, so fiat sync is slow by design.
* Binance does not document a general retention depth for deposits or withdrawals on the pages read.
  Always compare the first imported date with your own records.

## Region notes

Binance refuses some regions and many cloud or VPN addresses (HTTP 451 or 403). The US is served by Binance.US,
a separate service this connector does not support. Run the sync from a location where you can open
binance.com normally. `python -m ceeledger_sources ping binance` tells you quickly.

## Troubleshooting

| You see | Meaning (Binance docs) | What to do |
| --- | --- | --- |
| `-2015` "Invalid API-key, IP, or permissions for action" | Wrong key, IP not on the key's allow-list, or a missing permission. | Re-copy the key, check the IP restriction against the machine's current public IP, and confirm **Enable Reading** is on. |
| `-2014` "API-key format invalid" | The key string is malformed. | Re-paste it without spaces or line breaks. |
| `-1021` timestamp outside recvWindow | This computer's clock is off. | CeeLedger retries once using Binance's server time. If it still fails, fix the system clock (enable automatic time). |
| `-1022` invalid signature | The secret is wrong or has stray characters. | Re-paste the **secret** key exactly. |
| `-1003` / HTTP `429` | Too many requests. | CeeLedger backs off automatically. Wait a minute and retry; sync fewer kinds at once. |
| HTTP `418` | Your IP was automatically banned for continuing after 429s. Bans last from 2 minutes up to 3 days. | Stop. Retry after the time shown in the error. |
| HTTP `451` or `403` | Region or firewall (WAF) block. | Use an allowed location and a normal IP. See region notes. |
| `-1002` "Unauthorized" | The key is not allowed to use this endpoint. | Check permissions and IP restriction. |
| A kind (for example `fiat_deposit`) shows an error but others import | Each data kind is fetched separately. Fiat/Convert may be unavailable for your account or key. | The other kinds are still imported. Check that the account has completed verification and uses the service. |
| Spot trades missing for a pair | The pair was not auto-detected. | Add it to `CEELEDGER_BINANCE_SYMBOLS`. |

## Security notes

* Use a **read-only** key. Never enable trading or withdrawal for CeeLedger.
* Treat both the API key and the secret as sensitive. Binance's docs say to revoke all keys and contact support
  if you notice unusual activity.
* The secret is used only to compute request signatures locally. It is never written to logs or error
  messages, and it is never sent to Binance itself (only the signature is).
* The connector only sends HTTP GET requests, only to the history and permission endpoints listed above.
* Delete the key in Binance **API Management** when you stop using CeeLedger.
