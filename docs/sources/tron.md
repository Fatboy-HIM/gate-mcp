# Tron wallet (TRX + USDT-TRC20) - import guide

CeeLedger reads your **public wallet address** only. No exchange key, no password, no seed phrase, and the connector can never send or sign anything.

## What is imported

| On-chain event | Imported as | Notes |
| --- | --- | --- |
| USDT (TRC20) received | Deposit | Amount uses the token's 6 decimals, e.g. `150250000` -> `150.25 USDT`. Network `TRC20`. |
| USDT (TRC20) sent | Withdrawal | Counterparty address is stored. |
| TRX received / sent | Deposit / Withdrawal | Network fee paid by you is stored on the withdrawal (TRX). |
| Move between two of your own addresses | Transfer | Only when you add both addresses (see below). Imported once, not twice. |

Each record keeps the transaction hash, so you can match it to a Binance/Bybit/Quidax deposit or withdrawal and to the NGN you cashed out.

### What is ignored (on purpose)

- **Zero-value transfers** (a common "address poisoning" trick).
- **Incoming transfers below 0.01** of the asset (dust). Change it with the *dust_min* setting. Money you *send* is never dropped for being small.
- **Unknown tokens.** Only USDT-TRC20 (contract `TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t`) and TRX are imported by default. Scammers create fake tokens that also call themselves "USDT", so tokens are matched by **contract address**, never by name.
- Failed transactions, token approvals, TRC10 tokens, staking rewards, and the TRX burned as fee when you send a token (the fee of a TRX transfer *is* recorded).

To add another token (for example USDC) put its contract address in *Extra TRC20 contracts*. To import everything, including spam, set *Import every TRC20 token* to `true`; look-alike symbols are then shown as `USDT(TXxxxx)` so they cannot be mistaken for real USDT.

## Find your wallet address

- **TronLink / Trust Wallet / Exodus:** open the wallet, choose *Receive* and copy the address. It starts with **T** and is 34 characters.
- **Exchange deposit address (Binance, Bybit, ...):** that is the *exchange's* address. Connect the exchange itself, not its deposit address, unless it is your own self-custody wallet.
- Never paste a seed phrase or private key anywhere in CeeLedger. We only ask for the address.

Several wallets: type them separated by commas, e.g. `TXxxx...,TYyyy...`.

## API key (optional but recommended)

1. Create a free account at <https://www.trongrid.io/> and make an API key.
2. Paste it in *TronGrid API key*. It is sent as the `TRON-PRO-API-KEY` header and never shown again.

Without a key TronGrid rate-limits heavily (HTTP 429 or 403). TronGrid does not publish fixed limits ("they change by plan"), so the importer backs off and retries.

## Privacy

- A blockchain address is public. **Anyone who knows it can see every transaction and the balance.** If you link your address to your name here, CeeLedger and your accountant can see your wallet history; keep that in mind before adding a wallet you use for other purposes.
- The request to TronGrid contains your address and your IP. TronGrid can see which addresses you look up.
- Do not add an address that is not yours.

## Limits

- Confirmed transactions only (pending ones appear on the next sync).
- 200 records per request; long histories take several requests.
- Time windows use block timestamps in UTC.

## Troubleshooting

| Message / symptom | Cause | Fix |
| --- | --- | --- |
| "Not a valid Tron address" | Typo or a different chain (a `0x...` address is not Tron) | Re-copy it; Tron addresses start with `T`. |
| `HTTP 403 ... add a free TronGrid API key` | TronGrid blocked/rate-limited your IP | Add a TronGrid API key, wait a few minutes, retry. |
| "The key exceeds the frequency limit" (429) | Too many requests | Retry later; use your own key. |
| A deposit is missing | Token not on the allow-list, below the dust limit, or not yet confirmed | Add the contract under *Extra TRC20 contracts*, lower *dust_min*, or wait. |
| Own-wallet move shows as Withdrawal | The second address was not added | Add both addresses, comma separated. |
| USDT amount looks 1,000,000 times too big/small | Should not happen: decimals come from TronGrid per token | Report it with the transaction hash. |
