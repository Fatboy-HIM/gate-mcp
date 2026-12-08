# Connect OKX to CeeLedger

CeeLedger reads your OKX history with a **read-only API key**. The connector only makes GET (look-up) requests. It cannot place orders, transfer or withdraw.

Status: `fixture_tested` (built from OKX's official v5 API docs and tested offline; not yet verified against a live account).

## What is imported

| Data | Imported? | Notes |
|---|---|---|
| Spot and margin trades (fills) | Yes | **Last 3 months only** (OKX limit). |
| Deposits (on-chain and internal transfers in) | Yes | |
| Withdrawals (on-chain and internal) | Yes | Fee amount and fee coin included. |
| Convert (instant swap) | Yes | Successful and rejected conversions. |
| Fiat deposits / withdrawals | Yes, where OKX offers them | OKX documents TRY, BRL, EUR and similar; NGN is not listed. If you never used OKX fiat you can ignore an error on these two items. |
| P2P orders | **No** | OKX has a P2P API only for Super/Diamond merchants (by application); its documentation is not public. Export your P2P orders from the OKX website/app and upload the CSV. |
| Futures, swaps, options, Earn, staking | No | Not covered yet. |

## Create a read-only API key

1. Log in at okx.com on a computer.
2. Open your profile menu and choose **API** (direct link: https://www.okx.com/account/my-api). Menu names can vary slightly between OKX versions.
3. Click **Create V5 API key**.
4. Enter an **API key name**, e.g. `CeeLedger read-only`.
5. Enter a **Passphrase** and write it down. **OKX cannot recover it**; if you lose it you must create a new key. CeeLedger needs the API key, the secret key **and** this passphrase.
6. **Permissions**: tick **Read** only.
   - Do **NOT** tick **Trade**.
   - Do **NOT** tick **Withdraw**.
7. **IP address allowlist**: bind the CeeLedger server IP address (shown in CeeLedger's OKX screen). OKX lets one key bind up to 20 addresses. Keys with Trade or Withdraw rights and no IP bound are the risky ones; a Read key without an IP still works but binding one is strongly advised.
8. Complete the verification codes and confirm.
9. Copy the **API key**, **Secret key** and the **Passphrase**. The secret key is shown once.

Use a key from the **same OKX site** you log in to (global, EEA, US). A key from another site fails with error `50101`.

## Connect it

1. In CeeLedger choose **Add source > OKX** and paste the three values.
2. Or test from the command line: `python -m ceeledger_sources verify okx` (see `python -m ceeledger_sources verify --help` for how credentials are supplied).
3. A good result says `Key accepted` with permission `read_only` and no risky permissions. If it lists `trade` or `withdraw`, delete that key and create a Read-only one.

## History limits

- **Spot/margin fills: 3 months.** Older trades: download the history from the OKX website (profile > Orders > Trade history/export) and upload the file.
- Deposits, withdrawals, convert and fiat orders: OKX's docs state no lookback limit; CeeLedger pages back to the start date you choose.
- OKX allows only a few requests per second on these endpoints (for example 10 per 2 seconds for fills); CeeLedger paces itself and retries on rate limits.

## Troubleshooting

| What you see | Meaning | Fix |
|---|---|---|
| `50111` Invalid OK-ACCESS-KEY | API key typed wrongly or deleted | Re-copy the key |
| `50113` Invalid signature | Secret key wrong or has spaces | Re-paste the secret key |
| `50105` / `50104` passphrase incorrect / empty | Passphrase wrong | Re-enter it exactly; if lost, create a new key |
| `50102` / `50112` timestamp expired / invalid | This computer's clock is off by more than 30 seconds | Turn on automatic time sync |
| `50110` / `50121` IP not in whitelist | The server's IP is not on the key's allowlist | Add the CeeLedger IP at OKX |
| `50101` APIKey does not match current environment | Key belongs to a different OKX site (or demo trading) | Create the key on the site you use |
| `50100` API frozen | OKX froze the key | Contact OKX support |
| `50120` / `50030` no permission | Key lacks Read permission for this data | Create a new key with Read ticked |
| `50011` / HTTP 429 | Too many requests | CeeLedger waits and retries automatically |
| Fiat item shows an error | OKX fiat is not available for your account/region | Ignore it if you never used OKX fiat |
| No trades older than 3 months | OKX API limit | Upload the website export |

## Security notes

- Use **Read-only** keys only and bind an IP address.
- The passphrase and secret key are as sensitive as your password. Never paste them into chat, email or screenshots. CeeLedger stores them encrypted and never logs them.
- To disconnect, delete the API key in OKX **API** settings.
- If you suspect a leak, delete the key at once and create a new one.

Official references: OKX API v5 guide (https://www.okx.com/docs-v5/en/), API key page (https://www.okx.com/account/my-api).
