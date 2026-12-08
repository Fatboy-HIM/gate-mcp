# Paxful - recover your history from whatever you still have (CSV only)

Status: **csv_only**. `python -m ceeledger_sources verify paxful` reports FAIL by design.

## Is Paxful still operating? Does it still have an API?

**No.** Paxful's announcement (<https://paxful.com/blog/paxful-closure-announcement>) said it would wind down all operations by **1 Nov 2025**. <https://paxful.com/wind-down> now reads "Paxful has shut down. Withdraw all funds as soon as possible", and its restricted-jurisdictions page says it moved to "limited operations" effective 1 Nov 2025. The developer portal (developers.paxful.com) is still reachable, but the only copy we could read was cached in June 2025, before the shutdown, so we treat the API as gone. CeeLedger ships no API connector for Paxful and you should not enter any Paxful credentials anywhere except paxful.com itself.

We could not sign in, so we cannot say whether accounts can still view history. Third-party write-ups say there was no migration or "export your trade history" tool; treat that as unconfirmed.

## Where history may still exist (try in this order)

1. **Paxful account, if sign-in still works:** look for *Trade history*, *Transactions* or *Download* options and export everything. (Menu names unverified.)
2. **E-mail:** search your inbox for trade notifications and receipts from Paxful (trade started, payment marked, bitcoin released). Each has the trade hash, amounts and counterparty.
3. **Support:** <https://support.paxful.com/> - ask for an account statement of completed trades. Response is not guaranteed.
4. **Bank statements (most reliable for naira):** download full-year statements as CSV from every bank or fintech account you used. Look at narrations around the trade times.
5. **Wallet and on-chain history:** Paxful wallet withdrawals landed on Bitcoin addresses (and USDT on TRON/Ethereum). Add those addresses to the Bitcoin, Tron and EVM connectors; they list the on-chain receipts with timestamps and transaction hashes.
6. **Trade partners and chat screenshots:** only as last-resort evidence of a specific trade.

## Rebuild a CSV and import it

Use the CeeLedger CSV template (`docs/sources/csv-import.md`), one row per trade, `kind = p2p_order`:

`ts, external_id (trade hash if you have it), side (buy/sell from your view), base_asset, base_qty, quote_asset (NGN), quote_qty, price, counterparty, payment_method, payment_reference, status`

Rules of thumb:

* Mark a row `completed` only if bitcoin or USDT was actually released. Cancelled, expired and disputed-without-release trades must not be `completed`.
* If you only have a bank credit and a wallet receipt, the date and NGN amount come from the bank, the crypto amount from the chain. Put the trade hash in `payment_reference` if you have it, otherwise the bank narration.
* Where you had to estimate (price, time), say so in the row's notes so a tax reviewer can see which numbers are reconstructed.

## Security notes

* Beware of "Paxful recovery" services and e-mails. Paxful will not ask for your recovery phrase, password or 2FA code.
* CeeLedger never asks for Paxful credentials.
