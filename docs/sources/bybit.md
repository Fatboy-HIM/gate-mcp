# Connect Bybit to CeeLedger

CeeLedger reads your Bybit history with a **read-only API key**. It can never trade, move or withdraw your money: the connector only makes data-lookup requests, and CeeLedger refuses to run any order, transfer or withdrawal call.

Status: `fixture_tested` (built from Bybit's official v5 docs and tested offline; not yet verified against a live account).

## What is imported

| Data | Imported? | Notes |
|---|---|---|
| Spot trades (fills) | Yes | Spot only. Futures/options fills are not imported. |
| On-chain deposits | Yes | Internal Bybit-to-Bybit deposits are not imported yet. |
| On-chain and off-chain withdrawals | Yes | Needs the **main account's** key; sub-account keys cannot read withdrawals. |
| P2P orders | **Only for P2P advertisers** | See "P2P on Bybit" below. Normal P2P users use the CSV export. |
| Convert, Earn, fiat card, margin/loan | No | Not covered yet. |

## Create a read-only API key

You must use the Bybit **website** (the mobile app cannot create keys). New accounts may be blocked from creating keys for the first 48 hours.

1. Log in at bybit.com on a computer.
2. Open **API Management**: https://www.bybit.com/app/user/api-management (or click the profile icon at the top right, then **API**).
3. Click **Create New Key**.
4. Choose **System-generated API Keys** (HMAC). CeeLedger does not use RSA keys.
5. Give the key a name such as `CeeLedger read-only`.
6. For **API Key Permissions** choose **Read-Only**. Do not choose Read-Write.
7. Tick only the read access you need:
   - Spot / Unified Trading (for trade history)
   - Wallet / Assets (for deposit and withdrawal records)
   - P2P, only if you are an approved P2P advertiser
   
   The exact checkbox labels change from time to time and could not be confirmed from Bybit's public docs. Whatever the labels, the key must show **Read-Only**.
8. Do **NOT** tick: Withdrawal, Account Transfer, Sub-account Transfer, Orders/Trade write access, Earn, Card, or anything that lets the key act. A Read-Only key should not be able to do these, but leave them unticked anyway.
9. **IP restriction**: choose the option that restricts the key to specific IP addresses and enter the CeeLedger server's IP address (shown in CeeLedger's Bybit screen). Bybit's API reports an expiry date only for keys with no IP bound, so an unrestricted key may stop working after a set number of days. (The exact wording of this option could not be confirmed from Bybit's public docs.)
10. Enter your 2FA code and confirm. Copy the **API key** and **API secret** immediately. The secret is shown once.

## Connect it

1. In CeeLedger choose **Add source > Bybit** and paste the API key and secret.
2. To test from the command line: `python -m ceeledger_sources verify bybit` (see `python -m ceeledger_sources verify --help` for how credentials are supplied).
3. A good result says `Key accepted` and lists no risky permissions. If it lists risky permissions (for example `read_write_key` or `Wallet:Withdraw`), delete that key at Bybit and create a Read-Only one.

## History limits

- Spot trades: fetched in 7-day slices, as Bybit allows. Bybit's docs give no lookback limit for this call; very old history is untested.
- Deposits and withdrawals: fetched in 29-day slices (Bybit's limit is under 30 days per call).
- P2P orders: Bybit only returns the last **180 days**, and only to advertisers.
- Bybit allows 100 deposit-record calls per minute; CeeLedger paces itself, so a multi-year first import takes a few minutes.

## P2P on Bybit (important for Nigerian traders)

Bybit's P2P API (`/v5/p2p/order/simplifyList`) is documented as **"only accessible by General Advertisers or above. Users without a P2P advertiser status cannot access the P2P API."**

- If you are a P2P **advertiser** and your key has P2P access, CeeLedger imports your P2P orders (amount in USDT, naira amount, price, counterparty nickname, order number).
- If you are a normal P2P buyer/seller (most people), the API will refuse the request and CeeLedger will show a message. Use the **P2P order CSV export** instead: in the Bybit website or app open **P2P > Orders > Completed** and use the download/export option, then upload the file in CeeLedger. (Menu names may differ by app version.)
- Not imported even for advertisers: the payment method (OPay, bank, etc.). That needs one extra call per order and is not enabled. The Bybit order number is stored as the payment reference so it can be matched with your bank narration.
- Bybit's P2P list is a **POST** request, but it only *reads* orders. It is the only non-GET request this connector can make, and it is hard-coded to that single path.

## Troubleshooting

| What you see | Meaning | Fix |
|---|---|---|
| `Bybit 10003` API key is invalid | Wrong key, key deleted/expired, or you used a testnet key on mainnet (or a regional site key on `api.bybit.com`) | Re-copy the key; check which Bybit site you registered on (EU, UAE, etc.) and set the matching host |
| `Bybit 10004` Error sign | Secret is wrong or has stray spaces | Re-paste the secret; if lost, create a new key |
| `Bybit 10002` request time outside window | This computer's clock is wrong | Turn on automatic time sync (NTP) |
| `Bybit 10005` Permission denied | The key lacks the permission for that data (for example wallet read) | Edit the key at Bybit and tick the missing read permission, or create a new key |
| `Bybit 10010` Unmatched IP | The server's IP is not on the key's IP list | Add the CeeLedger IP at Bybit, or remove the restriction (not recommended) |
| `Bybit 10006` Too many visits | Rate limit hit | Wait a minute and retry; CeeLedger backs off automatically |
| HTTP 403 | Bybit blocks US and mainland-China IP addresses, or the IP was temporarily banned for too many requests (10 minutes) | Run CeeLedger from an allowed region; wait 10 minutes |
| `Bybit 10009` service restricted | Bybit is unavailable for your region | Contact Bybit support |
| `P2P ... only available to P2P advertisers` | Your account is not a P2P advertiser | Import the P2P CSV export instead |
| No withdrawals returned for a sub-account | Bybit only returns withdrawals to the main account's key | Create the key on the main account |

## Security notes

- Use **Read-Only** keys only. If CeeLedger reports a risky permission, delete the key at Bybit and make a new one.
- Always bind the key to the CeeLedger IP address.
- Never share your API secret, in chat, email or screenshots. CeeLedger stores it encrypted and never writes it to logs.
- To disconnect, delete the key in Bybit **API Management**. That revokes access immediately.
- Bybit sends a new key's secret only once. If you lose it, delete the key and create another.

Official references: Bybit V5 API (https://bybit-exchange.github.io/docs/v5/guide), P2P API (https://bybit-exchange.github.io/docs/p2p/guide), Help Center "How to Create Your API Key".
