# Connect Bitget to CeeLedger

CeeLedger reads your Bitget history with a **read-only API key**. The connector only makes GET (look-up) requests. It cannot place orders, transfer or withdraw.

Status: `fixture_tested` (built from Bitget's official classic v2 API docs and tested offline; not yet verified against a live account).

## What is imported

| Data | Imported? | Notes |
|---|---|---|
| Spot trades (fills) | Yes | Last 90 days only (Bitget limit). |
| Deposits (on-chain and internal) | Yes | |
| Withdrawals (on-chain and internal) | Yes | |
| P2P orders | **Only for verified P2P merchants** | See "P2P on Bitget". Normal P2P users use the CSV export. |
| Futures, margin, Earn, convert | No | Not covered yet. |

**Account type.** This connector uses Bitget's *classic account* v2 API. If you have upgraded to a **Unified Trading Account (UTA)**, Bitget uses a different v3 API that is not supported yet; tell CeeLedger support if verification returns empty history.

## Create a read-only API key

1. Log in at bitget.com on a computer.
2. Open your profile (personal centre) and click **API Management** (direct link: https://www.bitget.com/account/newapi).
3. Click **Create API** (some versions say **Create New API**).
4. Enter a **Note**, e.g. `CeeLedger read-only`.
5. Enter a **Passphrase** (API password). Write it down. **Bitget cannot recover it and it cannot be changed**; if lost you must delete the key and make a new one. CeeLedger needs the API key, the secret **and** this passphrase.
6. **Permission**: choose **Read-only**.
   - Do **NOT** tick Trade, Transfer or Withdraw.
   - Tick read-only permissions for what you need: spot/assets (history), wallet, and, only if you are a verified P2P merchant, P2P.
7. **IP whitelist**: bind the CeeLedger server IP address (shown in CeeLedger's Bitget screen). Bitget recommends binding an IP for every key and no more than 10 addresses per key.
8. Complete the email/phone/Google verification codes and confirm.
9. Copy the **API key**, **Secret key** and your **Passphrase**. The secret key is shown once.

## Connect it

1. In CeeLedger choose **Add source > Bitget** and paste the three values.
2. Or test from the command line: `python -m ceeledger_sources verify bitget` (see `python -m ceeledger_sources verify --help` for how credentials are supplied).
3. A good result says `Key accepted` and lists no risky permissions. CeeLedger reads the key's permission codes. Anything that can write (`stow`, `wtow`, `wwow`, `coow`, `p2p` ...) is reported as risky; delete that key and create a Read-only one.

## History limits

- **Spot fills: 90 days maximum.** Bitget's API refuses older data: export older orders from the website at https://www.bitget.com/asset/export/downOrders and upload the file.
- Deposit and withdrawal records: fetched in 30-day slices; Bitget's docs state no lookback limit for these.
- P2P orders (merchants): fetched in 89-day slices.
- Bitget allows about 10 requests per second per account for these calls; CeeLedger paces itself.

## P2P on Bitget (important for Nigerian traders)

Bitget's P2P order API (`GET /api/v2/p2p/orderList`) is part of the **merchant** API. Bitget's announcement says: *"The P2P API is available exclusively to verified P2P merchants."* A normal buyer/seller key cannot read P2P orders.

- **Verified merchant:** tick the P2P read permission, and CeeLedger imports order number, coin, amount (USDT), naira amount, price and payment method name.
- **Everyone else:** export your P2P orders from the Bitget website/app (look under **P2P > Orders** for a download/export option; menu names may vary) and upload the CSV in CeeLedger. The API will answer with a permission error and CeeLedger tells you this.
- A P2P read-only key is one thing; a P2P **read/write** key can mark orders as paid and edit adverts. CeeLedger flags that as risky.

## Troubleshooting

| What you see | Meaning | Fix |
|---|---|---|
| `40006` Invalid ACCESS_KEY | API key typed wrongly or deleted | Re-copy the key |
| `40012` apikey/password is incorrect | Key and passphrase do not match | Re-enter the passphrase exactly; if lost, create a new key |
| `40037` Apikey does not exist | Key deleted | Create a new key |
| `40009` sign signature error | Secret key wrong or has spaces | Re-paste the secret key |
| `40008` / `40010` timestamp expired / timed out | This computer's clock is off by more than 30 seconds | Turn on automatic time sync |
| `40011` / `40036` passphrase empty / error | Passphrase missing or wrong | Enter the passphrase |
| `40014` Incorrect permissions | The key does not have the read permission this data needs (including P2P for non-merchants) | Add the read permission, or create a new Read-only key; for P2P use the CSV export |
| `40018` Invalid IP / `40038` IP not in whitelist | The server's IP is not on the key's whitelist | Add the CeeLedger IP at Bitget |
| `40013` User status is abnormal | Account restricted | Contact Bitget support |
| HTTP 429 | Too many requests | CeeLedger waits and retries automatically |
| No trades older than 90 days | Bitget API limit | Upload the website export |

## Security notes

- Use **Read-only** keys only and bind an IP address.
- The passphrase and secret key are as sensitive as your password. Never paste them into chat, email or screenshots. CeeLedger stores them encrypted and never logs them.
- To disconnect, delete the API key in Bitget **API Management**.
- If you suspect a leak, delete the key at once and create a new one.

Official references: Bitget classic REST API (https://www.bitget.com/docs/classic/rest-api), classic error codes (https://www.bitget.com/docs/classic/error-code/restapi).
