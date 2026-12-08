# Tax and process claims: independent fact-check

Reviewed 2026-12-08. Read-only review of `app/backend/taxengine/`, `app/backend/ledger/services.py`, `docs/research/phase5/*`, `docs/recommendations.md`, and the user-facing copy in `app/frontend/src`. Engine tests: **31 passed** (`pytest tests/engine -q`).

## Sources and how well each was read

| Tag | Source | Date | How read |
|---|---|---|---|
| **[IC]** | NRS Information Circular 2026/21, Guidelines on the Taxation of Virtual Assets. https://nrs.gov.ng/documents/vasp-guidelines.pdf (same text: https://www.nrs.gov.ng/uploads/Guidelines_on_taxation_of_Virtual_Assets_31_7_26_7cd2ef8dab.pdf) | 31 Jul 2026 | Primary. Downloaded, `pdftotext`, read in full (28 pp). |
| **[NTAA]** | Nigeria Tax Administration Act 2025, Official Gazette No. 117, 26 Jun 2025. https://www.nrs.gov.ng/uploads/NIGERIA_TAX_ADMINISTRATION_ACT_2025_8c945071a7.pdf | 26 Jun 2025 | Primary. ss. 31, 33 and Fifth Schedule read. |
| **[GAID]** | NDPC GAID 2025. https://ndpc.gov.ng/wp-content/uploads/2025/07/NDP-ACT-GAID-2025-MARCH-20TH.pdf | 20 Mar 2025 | Primary. Art. 10, Schedules 7 and 10 read. |
| **[PwC-TA]** | PwC Nigeria Tax Alert, "Taxing the intangible". https://www.pwc.com/ng/en/assets/pdf/tax-alert-taxing-the-intangible.pdf | Aug 2026 | Secondary (Big-4), read in full. |
| **[PwC-WWTS]** | PwC Worldwide Tax Summaries, Nigeria: https://taxsummaries.pwc.com/nigeria/individual/taxes-on-personal-income , .../individual/income-determination , .../corporate/taxes-on-corporate-income | undated, read 2026-12-08 | Secondary. |
| **[NTA-FS]** | Nigeria Tax Act 2025 Fourth Schedule, as quoted in a Tax Appeal Tribunal copy of the Act (tat.gov.ng), seen only as a search excerpt | 2025/26 | Secondary excerpt of primary. I could not open the Act text itself: every host serving it (nass.gov.ng, gazettengr.com, africacheck.org, lirs.gov.ng, tat.gov.ng) was blocked by the session proxy, and the NRS site lists it only through a dynamic page. Firecrawl credits were exhausted. |

Not verified from any primary text: NTA section numbers (27, 28, 36(2), 56, 57, 58, 184(h)), NTA Ninth Schedule item 33 wording, the 2024 WHT Regulations. Treat NTA-derived rows as "confirmed by secondary source".

## A. Findings that need a change (most important first)

| # | Where | Claim or behaviour | Verdict | What the sources say | Fix |
|---|---|---|---|---|---|
| A1 | `ledger/services.py:119-131`; `SettingsWorkspace.tsx:97-103`; `Gains.tsx:89` | Workspace can be set to taxpayer type "Company", but `gains_report` always runs `tax_on()` on the individual bands. `taxpayer_type` is never read in `services.py` or `taxengine/`. The screen then says "increase in personal income tax". | **CONTRADICTED (rule applied that no source supports)** | [IC] 8.1: companies pay "30% for companies other than small companies"; 6.1.2: companies are taxed under the NTA on VA profits. [PwC-WWTS corporate]: 30% for companies above ₦100m turnover or ₦250m fixed assets; 0% for a small company (turnover ≤ ₦100m and fixed assets ≤ ₦250m); 4% development levy on non-small companies. [IC] 7.2.2: wallet-transfer relief does not apply to companies. | Until built: remove the "Company" option, or when `taxpayer_type == "company"` return `years` with tax fields `null` and show "Company tax is not computed. Your accountant applies 30% (0% for a small company) and the 4% development levy." If built: add a company path (flat 30% on net profit, small-company test inputs, no wallet-transfer relief flag for `own_transfer`). |
| A2 | `withholding.py:19-24`; `services.py:126-127`; `Gains.tsx:70,89-90` | "1% withholding is the amount expected to have been deducted at source", subtracted from the extra tax for every Category 1/3/5 sale. | **PARTLY CONTRADICTED** | [IC] 8.1: 1% of gross proceeds, categories 1, 3, 5, withheld by "VASP / VASP-operated P2P marketplaces". [IC] 8.2: class C (off-platform) has no intermediary and is self-assessed. [IC] 9.1.2 step 5(c): the credit is the naira value of the token withheld at the withholding date, not 1% of the naira gross. [IC] 9.4(4): withholding is credited "with any balance payable or refundable". [PwC-TA]: WHT is collected by VASPs; the NRS may not be able to impose it outside the 2024 WHT Regulations, and off-platform P2P "relies entirely on annual self-assessment". | The engine assumes withholding happened on every sale. For an off-platform sale, or a platform that is not a registered VASP or did not withhold, the balance to pay is understated by 1% of gross. Change copy to: "1% withholding is what a registered exchange or platform should have taken from the coins on sales of category 1, 3 and 5 assets. Sales you made off a platform have no withholding to credit." Code: take the credit from platform-reported amounts (`reconcile_wht` exists but is not wired into `gains_report`); default the credit to 0 where the P2P class (A/B/C) is unknown. |
| A3 | `Gains.tsx:90` | "Balance to pay ... is never below nil." | **CONTRADICTED** | [IC] 9.4(4): tax withheld "shall be credited against the final tax liability, with any balance payable or refundable". | Show a signed balance and label it "Refundable" when negative; stop flooring (`services.py:127`). Note the credit is set against the whole liability, not only the extra tax from gains. |
| A4 | `services.py:82-83`; `Gains.tsx` | `reward` rows (staking, mining, airdrop) create a stepped-up lot at USD FMV but the income is never added to taxable income. Only the user-typed "other taxable income" feeds `tax_on`. | **Rule applied without its other half** | [IC] 6.1.1(2)(e)-(l), 9.5(4), 9.6(1): the FMV on receipt is taxable income at receipt, and the same value becomes the cost base "to prevent double taxation". [IC] 8.1: 10% WHT on these receipts. | Either add reward income (USD FMV x NAFEM rate on receipt date) to `other + gains` in `gains_report`, or state on the Gains and Settings "other income" hint: "Include staking, mining and airdrop income at its naira value on receipt; Cee Ledger does not add it." Otherwise the step-up lowers later gains while the income is untaxed. |
| A5 | `services.py:122-131`; `Gains.tsx:77-78,91` | Years before `first_dollar_year` are shown with a chip but still get PIT-band tax and the dollar method. Default is 2026; the setting accepts 2020 onward. | **Not supported for earlier years** | [PwC-WWTS income-determination]: chargeable gains are included in total income at progressive rates "rather than the previous CGT rate of 10%". NTA effective 1 Jan 2026 (Mondaq, Nairametrics; signed 26 Jun 2025). [IC] and [PwC-TA]: no effective date for the dollar method. | For any year before 2026 do not print Extra tax or Balance. Show "Earlier years fall under the previous capital gains regime (naira basis, flat rate). Your accountant works these out." The circular start date remains an open setting. |
| A6 | `recommendations.md:69` | "Obligations to track for business users: ... seven-year record retention". | **CONTRADICTED as worded** | [NTAA] s.31(5): every person keeps books and records "not less than six years after the Year of assessment in which the income relates". [NTAA] Fifth Schedule para 5 sends ordinary taxpayers back to s.31. Seven years ("after the date of the last transaction") is in para 6(f) and binds **VASPs only**. | Reword: "Record retention: six years after the year of assessment for ordinary taxpayers (NTAA s.31(5)); seven years after the last transaction for VASPs (NTAA Fifth Schedule para 6(f))." |
| A7 | `Audit.tsx:11-12,17-19` | "an edited or deleted entry breaks the chain"; "No entry has been changed or removed." | **OVERSTATED (process claim)** | Code check: `audit.verify` (`ledger/audit.py:29-36`) detects edits, reordering, and a missing first or middle entry (sequence gap). Deleting the **last** entries leaves a valid chain, and nobody holding database write access is stopped from recomputing every hash. No head hash is stored anywhere else. | Either store the latest hash in a second place (signed daily head, or print it on each sign-off pack) or soften: "Edited entries and gaps in the middle are detected." |
| A8 | `SignOff.tsx:54,95`; `services.py:336-352,381` | "Sign-off takes two people"; approver "must be a different person"; "Only a tax professional can confirm the rules". | **UNVERIFIABLE as a legal requirement; enforced as a software control** | No statute or circular requires maker-checker. [NTAA] s.33(3)-(4): a return counts as filed only if filed by the taxpayer or a tax agent **accredited by the tax authority**, with a taxpayer declaration of truth and completeness or an agent declaration of technical competence. Code: owner-only prepare, accountant-only approve, `same_person` refusal, stale-fingerprint refusal, lock all present and tested (`tests/test_api.py:261`). Gaps: one human can run two accounts (the unique constraint is per user, not per person); nothing checks that the "accountant" is accredited or holds ICAN or CITN status. | Reword to "two different accounts", and add to the sign-off copy: "Approval here is an internal control. It is not a filing, and only you or an accredited tax agent can file the return." |

## B. Claims checked against sources

### B1. NRS Circular 2026/21 and the research doc

| Claim | Where | Verdict | Source says (para) | Date |
|---|---|---|---|---|
| Dollar-referenced method: USD cost at acquisition-date rate, USD proceeds at disposal-date rate, gain x disposal-date rate | `gains.py:1-8`; research doc §1; `Gains.tsx:38` | **CONFIRMED** | [IC] 9.1.1(1), 9.1.2 steps 1-4; [PwC-TA] agrees. Note this is an NRS position, not statute (PwC says the circular introduces obligations "not in the NTA or NTAA"). | 31 Jul 2026 |
| Rate source "CBN/NAFEM" | `rates.py:1-8`; `SettingsWorkspace.tsx:23`; `Review.tsx:12` | **CONFIRMED, definition still open** | [IC] uses "CBN/NAFEM rate" in 9.1.1, 9.1.2, 9.4(2) and never says buy, sell, mid or which series. CBN's own page calls the daily figure the NFEM rate, "Volume Weighted Average ... the official exchange rate for the day" (search excerpt of cbn.gov.ng, table not readable). | 2026 |
| No effective date | `models.py:37`; `services.py:136`; `SettingsWorkspace.tsx:126` | **CONFIRMED** | [IC] has no commencement clause. [PwC-TA]: "does not include any effective date". | Aug 2026 |
| Fees: circular silent; app default "fees do not reduce the gain" | `gains.py:213-214`; `SettingsWorkspace.tsx:140` | **CONFIRMED (silent)** | Full-text read of [IC]: no paragraph allows or bars deducting fees or incidental costs. Step 3 reads "Dollar disposal proceeds minus dollar cost base", so the literal default (no fee deduction) matches. `docs/research/phase2` cites NTA s.40 for deductibility. I could not read the NTA, so that stays **UNVERIFIABLE** here. | 31 Jul 2026 |
| Illustration 2: cost $1,000; proceeds $1,313.33; gain $313.33; taxable ₦470,000 | `test_gains.py:16-26` | **CONFIRMED** | [IC] p.17, Illustration 2, same figures. Note the circular's own arithmetic: $313.33 x 1,500 = ₦469,995, so ₦470,000 only holds with the unrounded gain. The engine rounds once, at the end, which reproduces ₦470,000 (see C1). | 31 Jul 2026 |
| Illustration 3: $4,000 FMV - $3,000 cost = $1,000 x ₦1,600 = ₦1,600,000; new cost base $4,000 | `test_gains.py:29-37` | **CONFIRMED** | [IC] p.17-18, Illustration 3. Two test gaps: the circular's new asset is **0.1 BTC** (test uses 0.05, harmless), and the same illustration's 1% WHT step (0.02 ETH, which the engine would show as ₦64,000 at ₦1,600) has no test. | 31 Jul 2026 |
| Illustration 1: 1.5% stamp duty, 1 BTC gives 0.985 BTC, sold at ₦2m per BTC gives ₦1,970,000, buyer gets 0.970225 BTC | `test_annual_and_rules.py:75` | **CONFIRMED**, test only covers 100 -> 98.5 | [IC] p.7. Engine `net_units_after_stamp_duty("0.985")` returns 0.970225 (run). Add the vector. | 31 Jul 2026 |
| Stamp duty 1.5%, borne by token transferee, withheld in tokens, remitted by 15th and 30th, crystallises at token<->fiat conversion in Nigeria | `withholding.py:9`; research doc §2 | **CONFIRMED** | [IC] 6.3(1), (8), (9), (10), 8.1. Duty is embedded in cost, not deducted again: 9.3.1(2). | 31 Jul 2026 |
| Stamp duty ₦10m token threshold "not confirmed" | research doc §3 item 3 | **Partly corroborated** | [PwC-TA]: "based on the law, if those transactions (including VAs) are N10m or less, stamp duty should not apply", presented as PwC's reading of the NTA, not the NRS position. The circular states no threshold. | Aug 2026 |
| 1% WHT: gross proceeds, categories 1, 3, 5 only, no WHT on stablecoins, VASP or VASP-run P2P withholds in tokens | `withholding.py:7,10`; research doc §2 | **CONFIRMED as the circular's text** | [IC] 8.1, 9.1.2 step 5, 9.5(1). Legal basis questioned by [PwC-TA] (the 2024 WHT Regulations). See A2 for who actually withholds. | Aug 2026 |
| 10% WHT on passive income receipts | `withholding.py:8` | **CONFIRMED** (constant unused outside tests) | [IC] 8.1. | 31 Jul 2026 |
| FIFO default; WAC only if elected from the start; no retrospective switch | `gains.py:26-27`; `SettingsWorkspace.tsx:124` | **CONFIRMED** | [IC] 9.3.3(3). Nuance: the app locks the method at first "prepare", but the circular says "from the commencement of VA activity", so a user who traded before using the app can still pick freely. | 31 Jul 2026 |
| Losses offset only VA gains, carry forward without limit | `annual.py:1-5` | **CONFIRMED, one omission** | [IC] 9.4(5)-(7). 9.4(8): an individual running a VA **trading business** may deduct trading losses under NTA s.28. The engine ring-fences all losses (conservative). | 31 Jul 2026 |
| Missing rate blocks the figure; weekend look-back and "stand-in rates" with disclosure | `rates.py`; `Review.tsx:21`; `SettingsWorkspace.tsx:30,129` | **UNSUPPORTED (disclosed app policy)** | [IC] requires the rate "on the acquisition/disposal date" and offers no look-back or substitute. Keep, but never present as an NRS rule. | 31 Jul 2026 |
| Prices must come from an NRS-approved aggregator; no list published | `services.py:137` | **CONFIRMED** | [IC] 9.2(2); [NTAA] Fifth Schedule para 4 ("recognised virtual asset exchange platform approved by the Service"); [PwC-TA]: list "as-yet-unpublished". | Aug 2026 |
| Six-year retention for valuation method documents | research doc §1, §2 | **CONFIRMED** | [IC] 9.2(4), 9.6(5). | 31 Jul 2026 |
| Penalties (₦50k/₦25k; ₦100k/₦50k; books ₦10,000 individual; VASP ₦10m/₦1m) | research doc §2 | **CONFIRMED** (omits ₦50,000 for a company failing to keep books) | [IC] 13.0 rows 1, 2, 3, 6. | 31 Jul 2026 |
| Stablecoin (Cat 2) gain "measured against the pegged fiat"; engine computes it like any asset | `gains.py` (no category branch) | **GAP** | [IC] 9.1.1(2): "nil or negligible"; 8.1 and 9.5(1): self-assessed, no WHT. The engine takes category only for the WHT test, so a P2P stablecoin bought at a premium to NAFEM shows a gain that the circular treats as nil. The research doc flags this as open (§3 item 4) but no UI text does. | 31 Jul 2026 |

### B2. Nigeria Tax Act 2025 figures in the code

| Claim | Where | Verdict | Source says | Date |
|---|---|---|---|---|
| Bands: 0% to ₦800,000; 15% to ₦3m; 18% to ₦12m; 21% to ₦25m; 23% to ₦50m; 25% above | `bands.py:14-21` | **CONFIRMED** | [PwC-WWTS]: first ₦800,000 at 0, next ₦2.2m at 15, next ₦9m at 18, next ₦13m at 21, next ₦25m at 23, above ₦50m at 25. Same six bands in the Fourth Schedule excerpt [NTA-FS]. Cumulative bounds in code (3m, 12m, 25m, 50m) add up. | 2025/26 |
| Zero band replaces old 1% minimum tax; no separate exemption threshold beyond the ₦800,000 band | `bands.py` (no minimum tax) | **CONFIRMED** | [PwC-WWTS]: "old minimum tax rule ... effectively replaced by the expanded 0% tax band". | 2026 |
| Gains are added to other income and taxed on these bands (individuals) | `bands.py:5`; `services.py:124-125` | **CONFIRMED** | [IC] 8.1; [PwC-WWTS income-determination]: gains "included in an individual's total income and taxed at the applicable progressive PIT rates (0% to 25%)". Reliefs (for example rent relief) are not modelled, so `other_income_ngn` must be net taxable income; the copy says "Other taxable income", which is right. | 2026 |
| Company rate (not coded, see A1) | n/a | **30% large; 0% small** | [IC] 8.1; [PwC-WWTS corporate]: small = turnover ≤ ₦100m and fixed assets ≤ ₦250m; 4% development levy; 15% minimum effective tax for turnover ≥ ₦50bn. Small companies are also exempt from capital gains tax (secondary reports). | 2026 |
| Gains from 1 Jan 2026 taxed as income, CGT Act repealed | research doc §2 last row | **CONFIRMED (secondary)** | [PwC-WWTS income-determination]. | 2026 |

### B3. Stamp duty and other statutory figures

| Claim | Where | Verdict | Note |
|---|---|---|---|
| "Stamp duty on bank credits" | Not found anywhere in `app/`, `docs/recommendations.md` or `docs/research/phase5` | **No such claim exists** | The only stamp-duty statements are the 1.5% token-transfer duty (B1). If a bank-credit duty is intended, it is not in code or copy and was not researched. |
| NDPC controller-of-major-importance fees ₦250,000 (UHL), ₦100,000 (EHL), ₦10,000 (OHL); fintechs listed at UHL | `ndpc-privacy-requirements.md:45` | **CONFIRMED** | [GAID] Schedule 7 para 3(1). |
| NDPC annual CAR by 31 March (pre-12 Jun 2023 controllers), 15 months for later ones, 50% late penalty | `ndpc-privacy-requirements.md:48` | **CONFIRMED** | [GAID] Art. 10(7)-(9). CAR filing fees are in Schedule 10: UHL ₦500,000 to ₦1,000,000, which is where recommendations.md "NGN 500,000 or more a year" comes from (it is a filing fee, not a registration fee). |
| VASP registration by 30 Nov 2026, integration by 31 Dec 2026 | research doc §4 | **PARTLY UNVERIFIED** | A Lexology summary reports a notice requiring registration by 30 Nov 2026; I did not find the 31 Dec date. Not read from the NRS notice. |

### B4. Record retention and process claims

| Claim | Where | Verdict | Source says |
|---|---|---|---|
| "Tax rules require some records to be kept for at least six years" | `privacy-notice.md:47` | **CONFIRMED** | [NTAA] s.31(5); [PwC-TA] "Record-keeping for at least six years is mandatory". |
| "...six years after the end of the tax year they relate to" | `privacy-notice.md:90` | **CONFIRMED, tighten wording** | s.31(5): "not less than six years after the Year of assessment in which the income relates". Suggested: "for six years after the year of assessment they relate to". For a VASP customer the period is seven years from the last transaction. |
| Seven-year retention | `recommendations.md:69` | See A6. | |
| Maker-checker, locking, reopen with reason, owner request path | `SignOff.tsx`, `services.py` | See A8. Behaviour matches the copy. | |
| "Approving locks the books" | `SignOff.tsx:55`; `services.py:350` | **CONFIRMED in code** | `ensure_unlocked` guards link, resolve, statement, batch, confirm_rules. |

## C. Independent recomputation (by hand with exact fractions, then against the engine)

| # | Case | Working | Hand result | Engine result |
|---|---|---|---|---|
| C1 | Illustration 2 | Cost = 1,000,000 / 1,000 = $1,000. Proceeds = 1,970,000 / 1,500 = $1,313.3333... Gain = $313.3333... x 1,500 = ₦470,000.00 (rounded USD to cents first would give ₦469,995.00) | ₦470,000.00 | ₦470,000.00 (rounds once, in kobo) |
| C2 | Illustration 3 plus WHT | Gain = 4,000 - 3,000 = $1,000 x 1,600 = ₦1,600,000.00. WHT: 1% x (4,000 x 1,600) = ₦64,000.00 (circular: 0.02 ETH) | ₦1,600,000.00; ₦64,000.00 | gain ₦1,600,000.00 (test); WHT path same formula |
| C3 | Prototype BTC sample, FIFO, fees on | t21 sells 0.06 BTC: 0.05 from t19 ($3,000) + 0.01 from t20 ($1,980 x 1/3 = $660) = $3,660. Gain = 4,200 - 12 - 3,660 = $528 x 1,838 = ₦970,464.00. t22 sells 0.02 BTC from t20: cost 1,980 x 0.02/0.03 = $1,320. Gain = 1,440 - 1,320 = $120 x 1,842 = ₦221,040.00. Net ₦1,191,504.00 | ₦970,464.00; ₦221,040.00; ₦1,191,504.00 | identical (run) |
| C4 | Tax on ₦3,591,504 and the full Gains row | Bands: 0 on 800k; 2.2m x 15% = 330,000; 591,504 x 18% = 106,470.72 -> ₦436,470.72. Without gain, ₦2.4m income: 1.6m x 15% = ₦240,000. Extra tax = ₦196,470.72. 1% WHT on gross: 7,719,600 -> 77,196.00; 2,652,480 -> 26,524.80; total ₦103,720.80. Balance = 196,470.72 - 103,720.80 = ₦92,749.92 | extra ₦196,470.72; WHT ₦103,720.80; balance ₦92,749.92 | extra ₦196,470.72, WHT ₦103,720.80 (run; the balance is the same subtraction) |
| C5 | Top band | 60m: 0 + 330,000 + 1,620,000 + 2,730,000 + 5,750,000 + 2,500,000 = ₦12,930,000.00 | ₦12,930,000.00 | matches `test_bands_at_each_boundary` |

Arithmetic is correct. Every defect above is in which rule is applied, not in the sums.

## D. Rules the engine or services apply that no source supports

| Rule | Where | Status |
|---|---|---|
| Individual bands for every taxpayer type | `services.py:121-131` | A1 |
| Withholding assumed on every Cat 1/3/5 sale; credit at 1% of naira gross | `withholding.py:18-24` | A2 |
| Balance floored at nil | `services.py:127` | A3 |
| Reward lots without reward income | `services.py:82-83` | A4 |
| Pre-2026 years taxed on PIT bands plus dollar method | `services.py:131` | A5 |
| Weekend look-back and stand-in rates | `rates.py`, `models.py:73` | No source; disclosed as settings |
| Same-day acquisitions consumed before disposals | `gains.py:223` | Circular silent; reasonable, undisclosed |
| Per-disposal single rounding to kobo; WHT rounded per disposal | `money.py`, `withholding.py:23` | Circular silent; reproduces Illustration 2 |
| Stablecoins computed like other assets | `gains.py` | Contrary to [IC] 9.1.1(2) intent; see B1 |
| `own_transfer` silently ignored for every workspace | `services.py` | Right for individuals (7.2.2); wrong for companies, which must be flagged |
| Method locked at first prepare rather than "from commencement" | `services.py:326-327` | Weaker than [IC] 9.3.3(3) |

## E. Smaller wording points

| Where | Text | Suggestion |
|---|---|---|
| `Gains.tsx:38-39` | "follow the dollar-referenced method in NRS Information Circular 2026/21" | Add "This is NRS guidance. The Act itself taxes money or money's worth, and advisers question parts of the circular." Source: [PwC-TA]. |
| `SettingsWorkspace.tsx:163` | "The rule set follows NRS Information Circular 2026/21." | Also names NTA 2025 bands; say "and the Nigeria Tax Act 2025 rate bands". |
| `services.py:24` | `RULEPACK = "ng-pit-2026.12.08-proto"` | "pit" is wrong for a company workspace; bump when A1 to A5 are fixed, since it is part of every fingerprint. |
| `test_gains.py:29-37` | BTC units 0.05 | Use 0.1 BTC to match the circular. |
