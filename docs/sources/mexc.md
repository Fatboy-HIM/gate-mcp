# Connect MEXC to CeeLedger

CeeLedger reads your MEXC history with a **read-only API key**. The connector only makes GET (look-up) requests. It cannot place orders, transfer or withdraw.

Status: `fixture_tested` (built from MEXC's official Spot V3 API docs and tested offline; not yet verified against a live account).

## What is imported

| Data | Imported? | Notes |
|---|---|---|
| Spot trades | Yes | **Only the last month** is available through the API, and only **per trading pair**. See "Trading pairs". |
| Deposits | Yes | At most the last 90 days. |
| Withdrawals | Yes | At most the last 90 days. Fee included. |
| P2P orders | **Only for verified P2P merchants** | MEXC's P2P API belongs to the merchant programme. Normal P2P users upload the CSV/receipts export. |
| Futures, Earn, convert/dust, internal transfers | No | Not covered yet. |

## Create a read-only API key

1. Log in at mexc.com on a computer.
2. Open **API Management** (direct link: https://www.mexc.com/user/openapi; reached from the profile menu, wording can vary).
3. Create a new API key and give it a note such as `CeeLedger read-only`.
4. **Permissions**: tick the **read** permissions only:
   - Account/asset **Read** (MEXC calls this `SPOT_ACCOUNT_READ`) - needed for trades and key checks.
   - **Withdraw Read** (`SPOT_WITHDRAW_READ`) - needed to list deposits and withdrawals. Despite the name it only reads history.
   - Only if you are a verified P2P merchant: **P2P Account Read**.
   - Do **NOT** tick Trade/Order permissions.
   - Do **NOT** tick **Withdraw**.
5. **IP access whitelist**: bind the CeeLedger server IP address (shown in CeeLedger's MEXC screen). MEXC allows up to 10 addresses per key. **A key without an IP whitelist expires after 90 days.**
6. Complete the verification codes and confirm.
7. Copy the **Access key** and **Secret key**. The secret key is shown once.

If you want to be sure all your pairs are imported, also type them in CeeLedger's optional **Trading pairs** box (see below).

## Connect it

1. In CeeLedger choose **Add source > MEXC**, paste the access key and secret key.
2. Or test from the command line: `python -m ceeledger_sources verify mexc` (see `python -m ceeledger_sources verify --help` for how credentials are supplied).
3. MEXC's account call reports `canTrade` / `canWithdraw`. MEXC does not document whether those describe the **key** or the **whole account**, so if they show `true` CeeLedger reports them as risky and warns you. Open MEXC API Management and make sure only the read permissions are ticked on this key.

## Trading pairs (important)

MEXC's trade-history endpoint needs a pair (for example `BTCUSDT`) on every request; it has no "all trades" call. CeeLedger therefore works out which pairs to ask for from: coins you currently hold, coins you deposited or withdrew in the last 90 days, and any pairs you type into the optional **Trading pairs** box (comma separated, e.g. `BTCUSDT,ETHUSDT`). A coin you bought and fully sold more than 90 days ago, and never deposited, can be missed. List such pairs yourself or import the website export.

## History limits

- **Trades: the last month via the API.** For anything older use MEXC's website export (MEXC says it covers up to 540 days) and upload the file.
- **Deposits and withdrawals: at most 90 days back**, fetched in 7-day slices.
- MEXC limits each account to 500 weight per 10 seconds; CeeLedger paces itself and stops if MEXC answers 429/418.

## Troubleshooting

| What you see | Meaning | Fix |
|---|---|---|
| HTTP 401 / "Api key info invalid" | Access key wrong, deleted or expired | Re-copy the key; keys with no IP whitelist expire after 90 days - renew it (My API Key > Action > Renew) |
| Signature error | Secret key wrong or has spaces | Re-paste the secret key |
| Timestamp / `recvWindow` error | This computer's clock is wrong (limit 5 seconds) | Turn on automatic time sync |
| IP not whitelisted | The server's IP is not on the key's whitelist | Add the CeeLedger IP at MEXC |
| HTTP 403 | MEXC's web firewall blocked the request | Wait a few minutes and retry |
| HTTP 429 | Rate limit | CeeLedger waits; if repeated, the IP can be banned for 2 minutes up to 3 days |
| HTTP 418 | IP banned for exceeding limits | Wait for the ban to end (Retry-After) |
| Error on P2P | You are not a verified P2P merchant | Ignore it and use the P2P CSV export |
| Missing trades | Pair was not discovered, or older than a month | Add the pair in the Trading pairs box; upload the website export |

## Security notes

- Use **read** permissions only and bind an IP address.
- The secret key is as sensitive as your password. Never paste it into chat, email or screenshots. CeeLedger stores it encrypted and never logs it.
- To disconnect, delete the API key in MEXC **API Management**.
- If you suspect a leak, delete the key at once and create a new one.

Official references: MEXC Spot V3 API (https://www.mexc.com/api-docs/spot-v3/introduction), P2P Open API introduction (https://www.mexc.com/support/article/introduction-to-p2p-open-api-354433199621787648).
