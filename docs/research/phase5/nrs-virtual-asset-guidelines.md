# NRS virtual-asset tax rules: what the primary sources say, and what Cee Ledger must change

Researched 2026-12-08. Method: the NRS site lists its guides through its own public page API; I downloaded the PDFs it links and read them with `pdftotext`. Tags: **[NRS-VA]** = Information Circular 2026/21 (Guidelines on the Taxation of Virtual Assets, 31 July 2026, 28 pages, read in full); **[NRS-CG]** = Information Circular 2026/03 (chargeable gains, 12 pages, first 9 read); **[NRS-VASP]** = NRS public notice and VASP page; **[LAW]** = law-firm commentary (Alliance, Banwo & Ighodalo), secondary; **UNVERIFIED** = not seen on a page.

What this is not: the Acts themselves. The compendium NRS links under "Tax Laws" is the 2012 FIRS compendium (Capital Gains Tax Act era), not the Nigeria Tax Act 2025 or the Nigeria Tax Administration Act 2025. The Act text is still unread; every section number below is the circular's own citation.

Sources (all on nrs.gov.ng): `/documents/vasp-guidelines.pdf` (identical to the circular on the Tax Guides page, checked by text comparison), `/documents/vasp-public-notice.pdf`, `/vasp`, `/uploads/INFORMATION_CIRCULAR_ON_CLARIFICATION_ON_ASCERTAINMENT_OF_CHARGEABLE_GAINS_…pdf`. Also listed but not read: dutiable-instruments circular (stamp duty), VAT-administration circular, withholding-of-VAT guidelines.

## 1. This changes our engine: gains are dollar-referenced [NRS-VA 9.1, 9.4]

Until now Cee Ledger computed FIFO gains in naira. The circular says otherwise for Category 1 (and by extension 3 and 5):

1. Dollar cost base = fiat paid ÷ **net** token units received after stamp duty, converted to USD at the CBN/NAFEM rate on the acquisition date (9.1.2 step 1a, 9.3.1).
2. Dollar proceeds = naira received ÷ the CBN/NAFEM rate on the disposal date (step 2a). For a swap, the USD fair market value (FMV) of what was received (2b).
3. Dollar gain = proceeds − cost base (step 3). Losses are dollar losses for netting.
4. Naira taxable gain = dollar gain × the NAFEM rate **on the disposal date** (step 4).
5. Year-end: each disposal is computed in USD, converted at its own date's rate, and the naira amounts are netted (9.4(1)-(3)).

Worked check from the circular (Illustration 2): ₦1,000,000 buys BTC at ₦1,000/$ → $1,000 cost. Sold for ₦1,970,000 at ₦1,500/$ → $1,313.33 proceeds, $313.33 gain, taxable ₦470,000 (naira-only would have shown ₦970,000). Illustration 3 (ETH→BTC swap): $4,000 FMV − $3,000 cost = $1,000 × ₦1,600 = ₦1,600,000, and the BTC's new cost base is $4,000. These two are used as test vectors in the new backend.

Consequences:
- Every lot must carry a USD cost base and the rate used. Every disposal needs a rate. The app needs a dated NAFEM series (the CBN page says the NFEM rate is the volume-weighted average and "stands as the official exchange rate for the day"; the table loads dynamically and I could not read data rows. The app must import a dated series and show which rate was used for every figure).
- Naira depreciation drops out of the gain. A pure naira FIFO overstates tax when the naira falls.
- Prices must come from "an aggregator approved by the Service" (9.2(2)). NRS says it will publish the list; [LAW] says none is published yet. Until then the app must label price sources as "not an NRS-approved list".
- Where no market price exists the taxpayer documents the method and keeps it six years (9.2(4)).

## 2. Rules the circular states (each with its paragraph)

| Topic | Rule | Ref |
|---|---|---|
| Categories | 1 crypto/exchange tokens; 2 stablecoins; 3 security tokens; 4 utility/governance and yield tokens; 5 NFTs; 6 CBDCs (eNaira, no VA tax) | 5.0 |
| Cost-base method | FIFO default; weighted average cost accepted if elected consistently from the start of VA activity; no retrospective switch | 9.3.3(3) |
| Fiat acquisition | Stamp duty is embedded in cost base; not separately deductible at disposal | 9.3.1 |
| Swap | Disposal of A at USD FMV and acquisition of B at the same USD value | 9.3.2, Illus. 3 |
| Rewards (staking, mining, DeFi, airdrop with realisable FMV) | Income at USD FMV converted at NAFEM on the receipt date; cost base stepped up to that FMV | 6.1.1(3), 9.3.3(1), 9.5(4), 9.6 |
| Airdrop/fork with no observable FMV | Nil at receipt, nil cost base, full proceeds taxable at first disposal; document absence of FMV, keep six years | 9.6(4)-(5) |
| Hard fork | Original tokens' cost base unchanged; new tokens get their own cost base equal to FMV at receipt | 9.6(3) |
| Own-wallet transfers | Not a disposal for an individual with no change of beneficial owner; does **not** apply to companies, partnerships, trusts | 7.2.2 |
| Wrapped tokens, DeFi receipt tokens | Not a disposal when beneficial ownership stays and no other consideration; cost base and holding period carry over | 10.1-10.2 |
| Staking lock-up, NFT mint, collateralised loan | Not taxable events | 7.2.3-7.2.6 |
| Stablecoins (Cat 2) | Gain measured against the pegged fiat ("nil or negligible"); no WHT; self-assessed; yield part is Cat 4 | 9.1.1(2), 9.5(1), 5.0 |
| Gifts | No tax for donor; recipient's consideration per section 36(2) NTA; gain deferred to recipient's disposal | 7.1 item 15 |
| Losses | VA losses only against VA gains; carry forward without limit, VA gains only; connected-person disposals use FMV | 9.4(5)-(9) |
| Withholding on disposal | 1% of **gross** proceeds, in tokens, by the VASP or VASP-run P2P platform, Categories 1, 3, 5 only; the naira value at the withholding date is a WHT credit on the annual return | 8.1, 9.1.2 step 5 |
| Withholding on income receipts | 10% (passive: staking, mining, airdrops, DeFi yield); 5% or 10% on professional fees | 8.1 |
| Stamp duty | 1.5%, borne by the token **transferee** (the buyer), withheld in tokens by the VASP, remitted by the 15th and 30th; crystallises on token-to-fiat or fiat-to-token conversion in Nigeria | 6.3, 8.1 |
| VAT | 7.5% on VASP service fees; transfer of a VA is not itself a supply | 6.2, 8.1 |
| Individuals | Progressive NTA rates, gains added to chargeable income; companies 30% | 8.1, [NRS-CG 7.0] |
| P2P classes | A: VASP escrow (full collection). B: platform without escrow (same, if it is a VASP). C: true off-platform: taxpayer self-assesses | 8.2 |
| Records | Six years minimum for valuation methods; Tax ID required; VASPs must require a valid Tax ID at account activation | 9.2(4), 9.6(5), 12.0 |
| Penalties (selection) | No registration ₦50,000 then ₦25,000/month; failure to file ₦100,000 then ₦50,000/month; no books ₦10,000 (individual); late payment 10% + CBN MPR; VASP/P2P operator non-compliance ₦10,000,000 then ₦1,000,000/month | 13.0 |
| Chargeable gains from 1 Jan 2026 | Taxed as income under the NTA (CGT Act repealed); assets include "digital or virtual assets" | [NRS-CG 3.0, 8.1] |

## 3. What the circular leaves open (do not hide these in the app)

1. **No effective date** stated [LAW]. Which tax year the dollar method first applies to is unknown. The app must make the first year a setting, not a constant.
2. **Approved price aggregators**: no list published [LAW]. Show the price source on every valuation.
3. **Stamp duty on the seller's side of a P2P trade**: the duty falls on the transferee. A merchant who *sells* USDT for naira is not the transferee of the token; the buyer is. The merchant who *buys* USDT with naira is. Item 33 of the dutiable-instruments schedule is "Transfer, ad valorem 1.5%, payable by the transferee" [read, dutiable-instruments circular, table]. The ₦10,000,000 exemption in that circular appears under "conveyance or transfer on sale" of real property (its para 7.2), and the VA circular states no threshold for tokens, so a ₦10 million token threshold [LAW] is **not confirmed** by anything I read. Whether item 33 reaches individuals trading off-platform is open.
4. **Stablecoin premium**: Category 2 gains are measured against the pegged fiat. A Nigerian merchant buying USDT at ₦1,600 when NAFEM is ₦1,500 pays a premium. The circular does not say if the premium is cost base, a deduction or ignored. The app defaults to cost base = purchase price in naira ÷ NAFEM on that date (consistent with 9.1.2 step 1a) and flags it "NRS position unresolved, accountant to confirm".
5. **WHT on gross proceeds vs. tax on net gains**: reconciled on the annual return [LAW]; the legal basis for the 1% outside the 2024 WHT Regulations is questioned [LAW].
6. **Wallet-transfer relief covers individuals only.** Company users get no safe harbour, so an own-wallet transfer by a company must be flagged for review.
7. **Part-disposal and incidental costs**: [NRS-CG 7.1-7.2] lets incidental disposal costs reduce a chargeable gain for ordinary assets; the VA circular does not mention fees. The app records fees separately and applies them only when the accountant switches the position on.
8. The text of the NTA 2025 and NTAA 2025 (sections 27, 28, 31, 34, 36(2), 56, 57, 79, Fourth, Fifth, Ninth Schedules) is not read. Keep those rows "NRS position" not "Verified".

## 4. VASP Tax Portal and Cee Ledger's own status [NRS-VASP]

- Public notice: persons providing virtual-asset services in Nigeria or to Nigerian residents must register on the VASP Tax Portal. Registration form by **30 November 2026** (already past on 2026-12-08); technical integration by **31 December 2026**; penalties for missing the timelines; registration is not a licence; the portal creates no new tax.
- Registration steps on the NRS page: Tax ID/CAC validation, registration form, technical integration with NRS technical support (API), then reporting. Support: vasp-support@nrs.gov.ng. No API specification is public; I found none.
- In-scope services (public notice, para 4): exchange, transfer, custody, operating an exchange or trading platform, payment/remittance involving VAs, issuance/staking/lending, and any other activity.
- **Is Cee Ledger a VASP?** A non-custodial bookkeeping tool that only reads exchange data and never holds or moves value is plausibly outside the list, but this is a legal question for counsel, not something I can settle. Cee Ledger's users who run P2P merchant businesses may themselves be operators under class B (8.2). The product should never move assets (already a standing rule) and the legal note should be obtained before launch.
- Opportunity: exchanges and P2P platforms (our connectors) will now report to NRS. A tool that reconciles what a platform withheld (1% WHT, stamp duty in tokens) against the user's own records is useful and is not offered by any peer I found.

## 5. What this adds to the product (new requirements)

1. USD-referenced FIFO and weighted-average engines, with per-lot rate and source recorded, and a locked method election (cannot change after first use; changing needs a logged reason and an accountant step).
2. NAFEM rate table (dated, source, import by CSV, gaps flagged). Missing rate on a taxable date blocks that figure rather than guessing.
3. WHT and stamp-duty credit ledger: tokens withheld, naira value at the withholding date, platform, evidence reference; shown against the annual liability.
4. Income-receipt ledger (staking, mining, airdrop, DeFi yield, rewards) with 10% WHT credit and cost-base step-up.
5. Token category tag (1-6) on every asset, defaulting from a maintained list and editable; changes logged.
6. P2P class tag per connection (A, B, C) deciding whether to expect platform withholding.
7. Loss carry-forward ledger for VA losses.
8. Six-year record retention, with a retention date per record and a legal-hold flag.
9. Tax ID capture and validation link (NRS taxid.nrs.gov.ng exists; no API is documented).
10. Penalty and deadline calendar (rows from 13.0), labelled as the circular's own figures.
11. Balance attestation, lot lineage and the "ready to confirm" batch bar (peer research, already scoped).
12. Open-points register: the eight items in section 3, each linked to the rows they affect.
