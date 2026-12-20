# Cee Ledger research, round 2 (2026-12-20)

Method: Treg search and page reads. About 6 Google searches and 11 page reads, roughly $0.007 spent
(round 1 was about $0.025). Everything below is tagged by how well it was verified.

- **[PRIMARY]** read on the issuer's own page
- **[SECONDARY]** a law firm, news site or vendor help page
- **[GAP]** my own comparison of the app against the primary text

## 1. NRS Guidelines, read directly [PRIMARY]

Source: `https://www.nrs.gov.ng/uploads/Guidelines_on_taxation_of_Virtual_Assets_31_7_26_7cd2ef8dab.pdf`
(Information Circular 2026/21, 31 July 2026, 28 pages, all read.)

Result: the app already follows this document. Every number in `taxengine` matches it:
1% WHT on gross disposal proceeds (Categories 1, 3, 5; none on stablecoins), 10% on income receipts,
1.5% stamp duty in tokens on the transferee, 7.5% VAT on VASP fees, USD-referenced gain converted
at the disposal-date NAFEM rate, FIFO default or weighted average if elected from the start,
annual netting, indefinite loss carry-forward, penalties table. Illustrations 2 and 3 are already
used as test vectors.

Correction to my round 1 note: stamp duty IS modelled (`STAMP_DUTY_RATE`, `net_units_after_stamp_duty`).

### Gaps between the circular and the app [GAP]

The app's `Transaction.Kind` list is: buy, sale, p2p_sale, swap, reward, bank_in, bank_out, own_transfer.
The circular's taxable-events table (7.1) has cases with no matching kind:

| Circular | Case | Rule | In app? |
|---|---|---|---|
| 7.1 item 5 | Paying for goods or services with crypto | Disposal (gain) plus VAT on the underlying supply | no kind |
| 7.1 items 6, 7 | Salary or professional fees received in crypto | Income at USD FMV, NAFEM rate on the day; PAYE or 5/10% WHT | no kind; `reward` is staking/mining/airdrop |
| 7.1 item 15 | Gift of crypto | No tax for donor; recipient's gain deferred; cost per s.36(2) NTA | no kind |
| 7.1 item 16 | DeFi collateral liquidated | Gain = proceeds minus cost base; WHT on gross | no kind |
| 10.1, 10.2 | Wrapping (BTC to WBTC) and DeFi receipt tokens (ETH to stETH) | Not a disposal; cost base and holding period carry over | would look like a swap and create a false gain |
| 9.6(3), 9.6(4) | Hard fork vs airdrop with no market value | Fork: original cost base untouched. No FMV: nil at receipt, nil cost base, all proceeds taxable later | `reward` covers part; no "no realisable value" flag (verify) |
| 7.2.3 | Staking lock-up | Not a disposal | only via `own_transfer` |
| 9.4(9) | Disposal to a connected person | Use FMV, not actual price | not verified |
| 6.2 | VAT on exchange fees | 7.5%, shown separately | `fee_usd` is one number; VAT split not verified |

Wrapped and receipt tokens are the most likely to cause a wrong tax figure, because a swap would be
treated as a disposal at FMV. DeFi users are a minority of Nigerian users (see section 3), so the
order below is by likely frequency, not severity.

## 2. New since the circular [SECONDARY]

- The Deduction of Tax at Source (Withholding) Regulations, 2026 were signed on 30 Nov 2026. They
  exempt stablecoins used for payments from withholding tax from **1 Jan 2027**. The release does
  not say whether dollar-backed stablecoins qualify or only naira-backed ones such as cNGN.
  The NRS will issue guidance before the rules start. (Techpoint Africa, 1 Dec 2026.)
  Not in the app. Model it as an open point with an effective date.
- The same regulations raise the small-company payer threshold from ₦2m to ₦8m a month, and
  entitle a payee to the credit if tax was deducted, even if the payer never remitted it.
- A 17 July 2026 executive order created a Virtual Assets Council (CBN chair; NRS and SEC vice-chairs).
  It creates no tax obligations by itself. (Legal500 / Alliance Law Firm, 8 Dec 2026.)
- Legal500 repeats the app's open points: no effective date for the circular; stamp duty on
  conversions and remittance in kind may lack a clear statutory basis; no approved price aggregator list;
  unclear when a facilitation platform counts as a VASP. Nothing here is new to the app's open-points register.
- Quidax, Blockchain.com and Luno now hold full SEC registration. (Techpoint Africa.)

## 3. Which platforms Nigerians use [SECONDARY]

Techpoint Africa (29 Oct 2025), reporting "State of Crypto Adoption in Nigeria 2025" by Quidax and IFS Insights
(survey of 1,850+ people): nearly 8 in 10 Nigerian users use Binance; Binance, Bybit, OKX and informal
WhatsApp/Telegram P2P account for about 90% of centralised activity; local exchanges (Quidax, Roqqu,
Bitmama) hold under 10%. The report is from Quidax, a local exchange. Treat the percentages as one survey.

What this means for imports, in order of likely usefulness:
1. Binance transaction history CSV (Spot, Funding, Earn, P2P legs together).
2. Binance P2P order export.
3. Bybit Transaction Log and Order History CSVs, plus P2P export.
4. WhatsApp P2P has no export at all, only the bank or fintech statement. The app already reads those
   and has `matching.py`, so this is a strength.
5. Quidax by API key.

## 4. Export formats [SECONDARY, not tested against a real file]

**Binance transaction history** (Assets, Asset History, Export Transaction Records)
- CSV columns: `User_ID, UTC_Time, Account, Operation, Coin, Change, Remark` (Recap.io's import guide, Oct 2026).
  This is a ledger of balance changes, not a trade list, so a sale shows as separate rows
  per coin that must be paired by time and Operation.
- Preset ranges cover only the last 6 months; older needs custom ranges. The number of exports per month is
  capped (Recap cites Binance's help page as 15 to 40). Download links expire after 7 days.
- Set Account and Coin to All or rows go missing. Opening and re-saving in Excel can corrupt dates.
- Recap prefers statements to the API because the API can miss older history and some product types.
- Unrecognised `Operation` values are the main failure; an importer must reject them visibly rather than guess.

**Binance P2P**: Trade, P2P, Orders, All Orders, filter, Export CSV. Exact column names: not found.
I could not read the Binance help page (it redirected to a login-style page). Needs a real sample file.

**Bybit** (website only; not available in the app)
- Three datasets: Account Statement (PDF, balance snapshot only), Transaction Log (CSV, asset flows),
  Order History (CSV, trades). Neither CSV alone is enough; reconcile both.
- Data Export page: one file covers at most 1 year; data back to 1 Jan 2022; link valid 7 days;
  generation takes 1 to 3 days. The shorter routes cap at 10,000 rows and 6 months per export.
- P2P order history is exported separately and sent to email.
- Bybit's own page contradicts itself on how far back you can go (5 years vs 3 years).
- Bybit offers a read-only "Tax API" key (expires after 3 months, needs Google Authenticator) meant for tax vendors.

**Quidax**: REST API with key auth, docs at `docs.quidax.io`. Endpoints exist for trades, orders, deposits,
withdrawals, swap transactions and wallets, with webhooks. Field names not read.

## 5. Ranked roadmap (my judgement, not measured demand)

1. **Exchange import, CSV first**: Binance transaction history, Binance P2P, Bybit Transaction Log and
   Order History. Needs 2 or 3 real files from the user to build against; do not code from help pages.
   Show unrecognised rows instead of dropping them. Warn on gaps and overlaps between files.
2. **New transaction kinds**: payment-in-crypto, income-in-crypto, gift, wrapped/receipt-token
   conversion (no disposal, cost carried over), liquidation, "no realisable value" airdrop flag.
3. **Platform-withholding reconciliation screen**: expected 1% WHT and 1.5% stamp duty vs what the platform
   reports. `reconcile_wht` exists; check there is a screen for it.
4. **Stablecoin WHT exemption from 1 Jan 2027**: model as dated rule with an open point on which tokens.
5. **Proof pack export** (rate source, lots, audit log, balance proof) for a bank or NRS query.
6. **Read-only API sync** (Quidax, Bybit Tax API, Binance read-only key) after CSV works.

## 6. Not done or not known

- No real export file was read, so no column list here has been tested.
- Binance P2P columns, Quidax response fields, Mono pricing and TaxPro Max formats remain unread.
- I did not find a Nigeria-specific keyword demand source; the earlier Treg keyword call returned empty rows.
- Nothing here is tax or legal advice. The app's own open-points register still applies.
