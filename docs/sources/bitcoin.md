# Bitcoin wallet - import guide

CeeLedger reads your **public Bitcoin addresses** from the public mempool.space API (Blockstream's identical Esplora API works too). No key, no account, no seed phrase; nothing can be sent or signed.

## What is imported

Each confirmed transaction is looked at as a whole, using every address you supplied:

| Situation | Imported as | Amount |
| --- | --- | --- |
| None of your coins are spent, you receive | Deposit | Sum paid to your addresses |
| You spend coins and pay someone else | Withdrawal | What reached *other* addresses. Change returning to you is **not** counted. The miner fee is stored separately (BTC) when all inputs are yours |
| You spend coins and everything stays with your own addresses | Transfer | What reached an address that did not fund the transaction (change excluded) |

Amounts are exact (satoshis converted to BTC, 8 decimals, never floating point). Network is `BTC`; the counterparty address and transaction id are stored.

### Ignored on purpose

- Incoming amounts below **0.00001 BTC (1,000 sats)** - this hides the 546-sat "dust attack" outputs. Change with *dust_min* (in BTC).
- Unconfirmed transactions (they appear after the first confirmation).
- `xpub` / `zpub` keys: the public API cannot expand them. List the individual addresses you have used (comma separated).

## Find your address

Wallet app (BlueWallet, Trust, Exodus, Ledger Live): *Receive* shows an address starting with `1`, `3`, `bc1q` (SegWit) or `bc1p` (Taproot). Wallets create a new address for each receive; add every address that ever held your coins. Exchange deposit addresses are the exchange's, not yours.

## Privacy

- **Bitcoin addresses are public and reusable as identifiers.** Linking addresses to your name lets anyone who learns the link follow your whole history, and wallets that reuse change addresses expose more than you expect.
- The public explorer sees your IP and which addresses you look up. For maximum privacy you can run your own Esplora server and set its URL as the connector's base URL.
- Do not add addresses that are not yours.

## Limits

- Public servers return **25 confirmed transactions per request** (newest first); the importer pages back until your sync start date. Addresses with thousands of transactions sync slowly.
- mempool.space rate-limits (HTTP 429, and may ban repeated offenders). The importer backs off and retries.
- CoinJoin / multi-party transactions: the fee is not attributed to you because you did not fund every input.

## Troubleshooting

| Message | Cause | Fix |
| --- | --- | --- |
| "Not a valid Bitcoin address" | Typo (checksum check), testnet `tb1...`, or an `xpub` | Re-copy; use mainnet addresses. |
| "Explorer check failed: HTTP 429" | Rate limited | Wait a few minutes; sync fewer addresses at a time. |
| A payment is missing | Unconfirmed, below dust, or sent to an address you did not add | Wait for confirmation, lower *dust_min*, add the address. |
| Transfer shows as Withdrawal | The receiving wallet's address was not added | Add all your addresses. |
| Withdrawal amount differs from the wallet app | The app shows amount + fee; CeeLedger stores amount and fee separately | Add them to compare. |
| "explorer returned an input without prevout" | A custom explorer without full transaction details | Use mempool.space or blockstream.info. |
