# Spenda (Nigeria) - statement / CSV import only

Status: **csv_only**. There is no API connector, so `python -m ceeledger_sources verify spenda` and `ping spenda`
report "unsupported" by design, and `sync spenda` imports nothing.

## What Spenda is (confirmed)

Spenda (operated by Spenda Africa Limited / Spenda Payments Limited, <https://spenda.africa>) is a Nigerian
consumer "crypto spending" app. Per its FAQ: you deposit supported crypto and it **auto-converts to Naira**
(you cannot hold crypto in the app); you can pay bills, transfer to Nigerian bank accounts, fund a USD virtual
card and send stablecoins from your Naira balance. Naira deposits are accepted only by bank transfer from an
account in your own name.

## What we could and could not confirm

| Item | Result |
| --- | --- |
| Public developer API / API keys for users | **Not found.** No mention on spenda.africa (home, FAQ, About, product pages) or the App Store listing. |
| Documented transaction-history endpoint | **None found.** |
| In-app statement/CSV export | **Not confirmed.** Nothing on the public site or App Store listing says either way. Check the app yourself (below). |
| `developer.bitspenda.app` "BitSpenda Payout API" | A different business payout-rail product (API key via `X-API-Key`, payout quotes). **No evidence it is the same company**, and it does not expose a consumer's history. Not used. |
| `spenda.co`, `spenda-sa.com` | Unrelated companies. Ignore. |

## How to get your Spenda data into CeeLedger

Use whichever of these you have; the first is the most reliable because a bank statement is a primary record.

1. **Your bank statement (recommended).** Every Spenda Naira payout goes to a bank account, and every Naira
   deposit comes from your own-name bank account. Download that bank's statement as CSV/PDF for the period and
   import it as a bank source in CeeLedger. The narration lines let the bank-matching engine pair them with
   the Spenda records you add below.
2. **In-app history / statement (unconfirmed).** Open the Spenda app, go to your transaction history and look
   for an option to export, download a statement or share a receipt. If an export exists, import the CSV. If
   it only offers per-transaction receipts, screenshot or save them and enter them manually.
3. **Ask Spenda support.** Request a statement of account for the date range from the in-app support chat.
   Some App Store reviewers report slow support, so request this early.
4. **Your crypto source side.** Deposits you made to Spenda are on-chain withdrawals from your exchange or
   wallet. Those already appear through your exchange connector or the wallet connectors (for example Tron or
   EVM). Spenda's deposit addresses are fixed per user and network, so you can recognise them by address.

## Tax / bookkeeping notes

* Because Spenda converts crypto to Naira at deposit time (per its FAQ), the disposal is likely the on-chain
  deposit to Spenda at Spenda's conversion rate, not the later bank payout. Confirm the treatment with your
  tax adviser; this guide is not tax advice.
* Keep the conversion rate shown in the app or statement for each deposit; it is the best evidence of the
  Naira value.
* A flat fee per transfer is described by users (about N20 per bank transfer and USD 1 per withdrawal) but this
  is unverified; use the fees on your statement.

## Security notes

* Never share your Spenda password, PIN or OTP with CeeLedger or anyone else. CeeLedger does not need them.
* Be careful with screenshots: crop out card numbers and wallet addresses you do not want stored.

## If Spenda publishes an API later

Add a real connector in `ceeledger_sources/connectors/spenda.py` (keep the slug) and change the status to
`fixture_tested` only after it is built from the official docs and tested against recorded responses.
