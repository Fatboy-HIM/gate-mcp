# LocalCoinSwap - connect with a read-only API key

Status: **fixture_tested** (built from the official API reference and tested against fixtures shaped from its documented example; **not verified live**: no real key was available).

LocalCoinSwap is a non-custodial P2P marketplace. It is the one P2P platform we found with a documented, GET-only, scoped-key history API that is still operating (NoOnes closed its marketplace on 21 Aug 2026; Paxful shut down in 2025).

## What CeeLedger imports

| CeeLedger kind | LocalCoinSwap data | Notes |
| --- | --- | --- |
| `p2p_order` | Your finished trades (`GET /api/v2/trades/list/?stage=past`) | Buy or sell from your side, coin and amount, fiat (e.g. NGN) and amount, counterparty username, payment method name, trade UUID as reference. |

Details:

* **Only completed trades are `completed`.** A trade resolved by dispute in favour of the buyer counts as completed (the crypto reached the buyer). Cancelled, expired, rejected and dispute-lost trades are skipped; tick the optional "Also import cancelled" field (enter `1`) to bring them in with status `cancelled`.
* **Price is derived** (fiat amount / coin amount): the trade list has no price field.
* **Time is the trade's creation time.** The list has no completion time.
* **Fees are not imported.** The list does not include them (the separate "Download trade history" CSV does include a Trading Fee column; you can import it via the CSV importer if you need fees).
* Deposits, withdrawals, swaps and wallet movements are not imported: wallet endpoints need the `wallet` scope, which we refuse to ask for. Use the Bitcoin/EVM/Tron connectors for on-chain legs.

## Create the key (read scope only)

From LocalCoinSwap's API reference (<https://localcoinswap.com/developers>, "Authentication"):

1. Register or sign in at <https://localcoinswap.com>.
2. Turn on the **authenticator app** under **Security** (<https://localcoinswap.com/preferences/security>). It is required to create a key.
3. Open **Preferences > API** (<https://localcoinswap.com/preferences/api-token>).
4. Enter a **name** (for example `CeeLedger read-only`), **choose the key's access**, enter the 6-digit authenticator code and click **Create key**.
5. **Copy the secret immediately.** It is shown once and looks like `lcs_<prefix>_<secret>`.

### Scopes

| Scope | Tick? | Why |
| --- | --- | --- |
| `read` | **Yes** (every key has it) | GET requests outside the wallet endpoints: our trade list. |
| `trade` | **No** | Lets a key create offers, start/accept/cancel trades, chat, give feedback. |
| `wallet` | **No** | Lets a key sign and broadcast transactions and read encrypted wallet keys. |

LocalCoinSwap says keys created before scopes existed have all three. If your key is old, revoke it and create a new one. CeeLedger cannot read a key's scopes from the API, so `verify` can only warn; check the key list on the API page. Up to five active keys are allowed, and the list shows when each was last used.

## Check it

```
export CEELEDGER_LOCALCOINSWAP_API_KEY='lcs_...'
export CEELEDGER_LOCALCOINSWAP_USERNAME='your_username'
python -m ceeledger_sources verify localcoinswap
python -m ceeledger_sources sync localcoinswap --since 2025-01-01 --out lcs.jsonl
```

(Or leave the variables unset and the CLI prompts; the secret is not echoed.) The username is required because the trade list names buyer and seller but not which one is you. If it matches neither party CeeLedger stops with an error rather than guessing the side.

## Limits

* 60 requests per minute per account across all keys; CeeLedger sends at most one per second and honours `Retry-After` on HTTP 429.
* No history cap is documented. Trades are read 50 per page, newest first.
* UK access ended 17 Nov 2025 and India services ended. Nigeria availability: the site says 187 countries; we did not verify Nigeria.

## Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| `HTTP 401` / "AuthError" | Key missing, mistyped or revoked. Copy it again exactly (`lcs_...`); send as `ApiKey`, not `Bearer` (CeeLedger does this for you). |
| `HTTP 403 code=api_key_scope` | Key lacks `read` (unusual) or the object is not yours. Create a new key. |
| "neither the buyer nor the seller" | `username` is wrong (case does not matter, spelling does). |
| `HTTP 429` after retries | You or another app hit the 60/min cap; wait a minute. |
| Fewer trades than expected | Cancelled/expired trades are skipped by default; or trades are older than the window you asked for. |

## Security notes

* The key is sent only in the `Authorization` header, never in a URL, and never logged.
* CeeLedger only issues GET requests; it cannot start, release, cancel or dispute a trade, or move funds (tests enforce this).
* Revoke the key on **Preferences > API** when you stop using CeeLedger. Never paste it into chat, e-mail or screenshots.
