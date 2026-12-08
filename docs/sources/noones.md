# NoOnes - recover your history from exports (CSV only)

Status: **csv_only**. `python -m ceeledger_sources verify noones` reports FAIL by design and `sync noones` imports nothing.

## Why there is no API sync

NoOnes' own help-centre notice ("An Important Update: NoOnes Is Winding Down", <https://help.noones.com/portal/en/kb/articles/an-important-update-noones-is-winding-down>) says:

* wind-down began **Monday 17 Aug 2026, 06:00 UTC**;
* the **P2P marketplace closed Friday 21 Aug 2026, 23:59 UTC**;
* afterwards NoOnes is **withdrawal-only**: you can sign in, view balances, withdraw and contact support, but not trade;
* NoOnes recommended withdrawing everything by **23 Aug 2026**. Only Bitcoin (Bitcoin network) and USDT on TRON (TRC-20) withdrawals were listed as working.

A developer API with OAuth2 client credentials was documented (<https://dev.noones.com/documentation/directAccess>), but its data calls are all POST requests, and we cannot confirm it still answers on a withdrawal-only platform. CeeLedger therefore does not ship an API connector and asks you **not** to create API keys there.

## What to export (try in this order)

1. **Trade history export.** Sign in at noones.com, open **Dashboard > Trade history > Past trades** (<https://noones.com/user-dashboard/trade-history/past-trades>). The page shows filters (currency, type, status, payment method, date) and an **Export** button. Set date to *All time*, then export. *We could read the page's controls but could not open an account, so the exact file format and columns are unverified.*
2. **Wallet transactions.** NoOnes' API docs mention a transactions page at <https://noones.com/account/transactions> (where users can leave notes on transactions). Export or screenshot it for your deposits, withdrawals and escrow movements.
3. **Support.** If sign-in or export fails, open a ticket at <https://help.noones.com/portal/en/newticket> and ask for a **statement of all completed trades** for your account. Official channels only: nobody from NoOnes will ask for your recovery phrase, password or 2FA codes.
4. **Your bank statements.** For every naira trade, download your bank or OPay/Moniepoint statement as CSV. CeeLedger's bank-matching engine pairs bank credits and debits with trades using the **trade hash / reference** and the counterparty name in the narration.
5. **On-chain side.** Withdrawals went out on Bitcoin or TRON. Add the receiving addresses in the Bitcoin and Tron connectors to see the on-chain legs.

## Import the CSV

Use the generic importer (`docs/sources/csv-import.md`). No NoOnes preset is shipped because the export layout is not confirmed on an official page. Map these columns:

| CeeLedger field | Look for |
| --- | --- |
| `kind` | set to `p2p_order` for every trade row |
| `external_id` and `payment_reference` | trade hash / trade ID |
| `side` | buy / sell **from your point of view** (check one trade by hand: NoOnes lists offer type, which is the *offer owner's* side) |
| `base_asset`, `base_qty` | crypto and amount |
| `quote_asset`, `quote_qty`, `price` | NGN and amount; price per coin |
| `fee_qty`, `fee_asset` | trade fee (NoOnes charged buyer and seller fees; check which applies to you) |
| `counterparty` | partner username |
| `payment_method` | e.g. Bank Transfer, OPay, gift card name |
| `status` | only `completed`/`released`/`successful` rows should become `completed`; cancelled, expired and dispute-lost trades must not |
| `ts` | completion time; confirm whether it is UTC or WAT |

Import with `strict=False`, read the error list, and fix ambiguous dates (day/month) by telling the importer the order. Never let it guess.

## Known gaps

* Trades that were cancelled or lost in dispute are not income or disposals; keep them out (or mark `cancelled`).
* Gift-card trades usually carry the card brand as payment method; the card face value in USD is not the same as the naira you received, so check the amounts.
* If you used NoOnes Swap, Visa or the off-ramp, those were separate services and are not in the P2P export.

## Security notes

* CeeLedger never asks for your NoOnes password, 2FA code, API client id or secret.
* If you already created an API app on NoOnes, delete it from the developer dashboard. Its token can carry trade-release rights.
* NoOnes warned that transfers from its wallets may be delayed or rejected by exchanges; this affects your cash-out tracing, so keep transaction hashes.
