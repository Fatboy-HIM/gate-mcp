# Nigeria: tax law on an individual's crypto / digital-asset activity (as of 2026-12-07)

Prepared for CeeLedger. No code changed. Research date 2026-12-07.

## 0. Method, limits, and how to read this file

- Firecrawl hit its daily credit limit mid-task (resets 2026-12-08). The egress proxy blocks nrs.gov.ng, pwc.com, assets.kpmg.com, mondaq.com, cbn.gov.ng, sec.gov.ng, allafrica.com for curl and WebFetch. Everything below was read from text I actually retrieved earlier today via Firecrawl scrape (full text saved locally, see section 12) or from WebSearch result summaries.
- Evidence grades used in every row:
  - **PRIMARY-TEXT**: I read the statute/circular text myself.
  - **SECONDARY-READ**: I read the whole adviser article myself (EY, Lexology/Alliance Law Firm, Legal500/Banwo & Ighodalo).
  - **SEARCH-SUMMARY**: only a WebSearch summary or search-result snippet was seen; the underlying page was not opened. These are never marked VERIFIED on their own.
- **Biggest caveat on the statute text.** The only full NTA text I could read is the copy headed "A Bill" at thenigerialawyer.com (file name "FINAL COPY-NIGERIA-TAX-ACT-2025", uploaded June 2025). The Act as gazetted had reported discrepancies; the National Assembly ordered re-gazetting and released certified copies in January 2026 (KPMG TaxNewsFlash, 2026/01, via WebSearch). Section numbers below are the numbers in that bill copy. The NRS circular cites some different numbers (e.g. it cites "section 184(h) NTA" for the stocks-and-shares exemption; in the bill copy the exemptions are in s.163 and s.51-55). Treat NTA section numbers as "bill-copy numbering; re-check against the certified Act before hard-coding citations". Substantive numbers (bands, rates) are cross-confirmed by independent sources (EY, PwC, a Gombe State IRS copy) so are less at risk.
- The NTAA copy (cwg-plc.com, titled "NIGERIA TAX ADMINISTRATION ACT, 2025 (Edied for 2026)") is a later edited copy; same caveat on numbering.
- Not found at all: any Deloitte, ICAN or CITN publication on this topic (searched; nothing returned). NOT VERIFIED.

## 1. Hierarchy of authority (important for the engine)

1. Nigeria Tax Act 2025 (NTA) and Nigeria Tax Administration Act 2025 (NTAA): law, in force 1 Jan 2026.
2. NRS Information Circular No. 2026/21, "Guidelines on the Taxation of Virtual Assets", 31 July 2026: administrative guidance. It states no effective date. Lexology/Alliance Law Firm: "the Guidelines were issued without a stated commencement date" and "Maideribe v. F.R.N." says circulars "have no legal effect whatsoever, having no statutory authority". So the USD-referenced method, 1% WHT, and tax-in-kind are NRS's stated administrative position, not statute. The engine should therefore be configurable (see section 11).
3. Regulations (WHT Regulations 2026 reportedly effective 1 Jan 2027, SEARCH-SUMMARY only), CBN regulations (November 2026), SEC rules.

## 2. Q1: Definition of digital/virtual assets; are disposals chargeable?

| Point | Finding | Evidence |
|---|---|---|
| NTA definition | "digital assets" means "digital representation of value that can be digitally exchanged, including crypto assets, utility tokens, security tokens, nonfungible tokens (NFT), such other similar digital representation or derivatives of any of the listed or similar assets and any other asset as may be defined by the relevant regulatory authority" (NTA interpretation section, bill copy). | PRIMARY-TEXT. https://thenigerialawyer.com/wp-content/uploads/2025/06/FINAL-COPY-NIGERIA-TAX-ACT-2025-TheNigeriaLawyer.pdf |
| Income head | s.4(1)(i) "profits or gains from transactions in digital or virtual assets" listed in chargeable income (the bill copy lists two items lettered "(i)"). | PRIMARY-TEXT, same URL. Gombe IRS copy snippet: "profits or gains from transactions in digital or virtual assets" https://irs.gm.gov.ng/docs/national/NIGERIA_TAX_ACT_2025.pdf (search snippet only) |
| Chargeable asset | s.34(1)(a): "all forms of property shall be chargeable assets... including (a) any form of asset, shares, options, rights, debts, digital or virtual assets and incorporeal property generally". | PRIMARY-TEXT, same URL. |
| Disposal | s.35(1): "there is a disposal of assets by a person where any sum is derived from a sale, lease, transfer, an assignment, a compulsory acquisition or any other disposition of assets". | PRIMARY-TEXT. |
| Situs | s.46(n): "incorporeal property including digital assets are situated in Nigeria where the person who holds direct or indirect beneficial ownership, control or interest over the right or property is resident in Nigeria". | PRIMARY-TEXT. |
| NTAA definition (separate) | NTAA Fifth Schedule (s.79) para 7: "virtual asset" means "a digital representation of value that can be digitally traded or transferred and used for payment, investment, or other financial purposes which include cryptocurrencies, tokens, and digital collectibles"; excludes national currencies, CBN-licensed e-money, loyalty-type access instruments, and assets under the Investments and Securities Act 2007 (sic). | PRIMARY-TEXT. https://einvoiceappprd.cwg-plc.com/Handlers/PdfStream.ashx?file=Nigeria_Tax_Administration_Act_2025.pdf |
| NRS classification | Six categories (crypto/exchange tokens; stablecoins; security tokens; utility/governance tokens; NFTs; sovereign digital currency such as eNaira). Categories 1-4 and 5: "Income tax on gains arising from the disposal of VA". Category 6: "Same treatment applicable to fiat currencies; no VA tax obligations arise." | PRIMARY-TEXT. https://www.nrs.gov.ng/uploads/Guidelines_on_taxation_of_Virtual_Assets_31_7_26_7cd2ef8dab.pdf para 5.0 |
| Cross-check | EY: "Taxable income now includes digital/virtual asset gains, prizes, honoraria, grants and nontraditional sources". PwC Worldwide Tax Summaries: "The Act recognises profits or gains from transactions in digital or virtual assets as taxable income for individuals and companies." | SECONDARY-READ (EY) https://www.ey.com/en_gl/technical/tax-alerts/nigeria-tax-act-2025-has-been-signed-highlights ; SEARCH-SNIPPET (PwC) https://taxsummaries.pwc.com/nigeria/individual/significant-developments |

Conclusion: disposals of crypto by a Nigerian-resident individual are chargeable gains under NTA Part VIII (s.33-55) and flow into the individual's taxable income. VERIFIED (statute plus NRS plus EY).

Note ISA 2025: SEC page and press (SEARCH-SUMMARY) say ISA 2025 brings virtual/digital assets into the securities definition (commencement 25 March 2025 per a PwC/press summary). The exact ISA 2025 definition wording was not retrieved. NOT VERIFIED (wording). NRS Category 3 is tied to ISA: "regulated as securities under the Investments and Securities Act, 2025".

## 3. Q2: Personal income tax bands, rent relief, exemptions, CGT for individuals

### 3.1 Bands (Fourth Schedule, applied to chargeable income after reliefs; s.58)

Quote (bill copy, Fourth Schedule): "(a) First N800,000 at 0%; (b) Next N2,200,000 at 15%; (c) Next N9,000,000 at 18%; (d) Next N13,000,000 at 21%; (e) Next N25,000,000 at 23%; and (f) Above N50,000,000 at 25%."
Source: https://thenigerialawyer.com/wp-content/uploads/2025/06/FINAL-COPY-NIGERIA-TAX-ACT-2025-TheNigeriaLawyer.pdf (PRIMARY-TEXT, bill copy).
Independent confirmation: Gombe IRS copy snippet "First N800,000 at 0%" (https://irs.gm.gov.ng/docs/national/NIGERIA_TAX_ACT_2025.pdf); law-firm snippet "0% for the first N800,000 to 25% for income above N50,000,000" (https://topeadebayolp.com/nigerias-new-crypto-tax-rules-what-virtual-asset-service-providers-need-to-know-and-the-legal-questions-that-remain/); EY: "a tax rate range of 0% to 25%". Search summaries also confirm 15% on the next ₦2.2m (PwC) and 23%/25% top (KPMG). The 18%/21% middle bands are confirmed only in the bill copy. Cumulative breakpoints derived: 0.8m, 3.0m, 12.0m, 25.0m, 50.0m (arithmetic from the bands; not quoted).
Also: s.58 excludes "an individual earning the Minimum Wage" from this schedule.

### 3.2 Rent relief and other deductions (s.30)
- Quote: "rent relief of 20% of annual rent paid, subject to a maximum of ₦500,000, whichever is lower, provided that the individual accurately declares the actual amount of rent paid" (s.30(2)(a)(vi), bill copy). EY: "rent relief (20% of rent, up to a maximum 500k), replacing the previous consolidated relief". VERIFIED (two sources).
- Other eligible deductions listed in s.30: NHF, NHIS, Pension Reform Act contributions, interest on owner-occupied home loans, life insurance/annuity premiums. s.31: deductions must be "claimed in writing".

### 3.3 Capital gains of individuals
- s.28(2)(a): taxable income is the aggregate of trade/business profits, employment income, investment income, other income, "and (v) chargeable gains from the disposal of chargeable assets." So gains are aggregated with other income and taxed on the Fourth Schedule bands. PRIMARY-TEXT.
- EY: "Capital gains are now taxed under personal income tax rates (up to 25%), instead of the flat 10% CGT rate." SECONDARY-READ. NRS Guidelines 8.1: "Progressive rates for individuals". PRIMARY-TEXT. WebSearch summary of PwC: "capital gains will be taxed at the applicable income tax rate based on the progressive tax band of the individual" (SEARCH-SUMMARY).
- Verdict: VERIFIED that individual crypto gains are taxed at the progressive Fourth Schedule rates, aggregated with other income; no separate flat CGT rate for individuals. Old 10% CGT (CGTA, as amended by Finance Act 2023) is repealed (NTA s.196(a): "Capital Gains Tax Act, Cap. C1").
- Exemptions relevant to crypto: the personal-chattels exemption (s.52) is limited to "tangible movable property" and "shall not apply to a disposal of currency of any description", so it does not cover crypto. Private residence (s.51), two private vehicles (s.53), gift-on-gift (s.54) exemptions are irrelevant except s.54: "Where a person disposes by way of a gift, an asset acquired by him by way of a gift... the gains accruing from the disposal shall not be chargeable gains." The Nigerian-share proceeds-and-gain threshold (₦150,000,000 and ₦10,000,000, s.34 proviso) applies to shares only, not crypto (the NRS says the stocks exemption "applies to tokenised Nigerian stocks and shares specifically").
- No annual crypto-gain allowance/threshold exists other than the ₦800,000 zero band. NOT VERIFIED that no other relief applies (no source states one).

### 3.4 Timing basis (flag)
Bill-copy s.26(3): "With respect to disposal of a chargeable asset, the assessable income of an individual shall be the amount of the chargeable gains accruing from assets disposed during the year immediately preceding the year of assessment" (text as printed). NTAA s.13(2)(b) says the return shows "the amount of income from every source for the year preceding the year of assessment". The NRS Guidelines net gains "in a year of assessment" and use dates of transaction. Whether 2026 disposals fall in year of assessment 2026 or 2027 is therefore NOT VERIFIED from certified text. Engine should store `tax_year = calendar year of disposal` and make the assessment-year label configurable.

## 4. Q3: Gains computation rules

### 4.1 Statute (NTA)
| Rule | Text | Evidence |
|---|---|---|
| Gain formula | s.39(b): "the chargeable gain shall be determined by deducting from the disposal proceeds, the amount or value of the consideration, in money or money's worth, incurred, wholly and exclusively for the acquisition of the asset." | PRIMARY-TEXT bill copy |
| Incidental costs | s.40: "Any incidental cost incurred wholly and exclusively for the purpose of disposal of a chargeable asset is deductible from the disposal proceeds". Acquisition incidental costs/enhancement: s.41 refers to "acquisition cost... together with any expenditure wholly and exclusively incurred for the purpose of enhancing the value of the asset". | PRIMARY-TEXT |
| Market value | s.45(1): "the price which the asset might reasonably be expected to fetch on a sale conducted at arm's length, or in the open market." s.45(3): where actual consideration paid is less than market value, cost is "the amount actually paid". | PRIMARY-TEXT |
| Non-arm's-length / gifts | s.36(1): deemed consideration equals market value where the asset is acquired "otherwise than by way of a bargain made at arm's length". s.36(2): donee deemed to acquire "for a consideration equal to the amount for which the asset was last disposed of by way of a bargain made at arm's length" or, if unascertainable, market value on the date of that disposal. | PRIMARY-TEXT |
| Date of acquisition/disposal | s.38: deemed at the date of "an enforceable right to acquire or a binding duty to dispose". | PRIMARY-TEXT |
| Losses (individual) | s.28(3)(b): deduct "the amount of loss incurred on the disposal of a chargeable asset"; proviso (iv): "any loss incurred in any period from sales, disposal or any other transaction in digital or virtual assets shall only be deductible against the profit or gain from digital or virtual assets." Companies: s.27(6) equivalent. | PRIMARY-TEXT bill copy. Cross-check: KPMG (SEARCH-SUMMARY) "losses incurred from transactions in digital assets would only be deductible from the profits from digital assets business"; PwC (SEARCH-SUMMARY) "losses from digital asset transactions can only offset gains from similar transactions". |
| Currency of computation | NTA gains provisions say "money or money's worth" and do not prescribe USD. EY (on s.20(4), deductible expenses): "Expenses in foreign currency are deductible only at the official Naira exchange rate". | PRIMARY-TEXT / SECONDARY-READ |
| Cost-basis method | NTA does not prescribe FIFO/average. NOT VERIFIED in statute. | - |

### 4.2 NRS Circular 2026/21 (administrative; all PRIMARY-TEXT at https://www.nrs.gov.ng/uploads/Guidelines_on_taxation_of_Virtual_Assets_31_7_26_7cd2ef8dab.pdf)
| Topic | Rule (para) | Verbatim quote |
|---|---|---|
| Method (Category 1) | USD-referenced gain, then convert gain to NGN (9.1.1) | "computed by reference to the USD value of the asset at acquisition and at disposal. Only the resulting dollar gain is then converted to Naira at the CBN/NAFEM rate on the disposal date" |
| Steps (9.1.2) | cost base USD = fiat paid / net token units after stamp duty, converted at CBN/NAFEM on acquisition date; proceeds USD = NGN proceeds / CBN/NAFEM on disposal date; gain USD; NGN gain = USD gain x CBN/NAFEM rate on disposal date | "Step 4 - Naira taxable gain. Multiply the dollar gain by the CBN/NAFEM rate on the disposal date." |
| Stablecoins | measured against pegged fiat; no WHT (9.1.1(2), 9.5(1)) | "Gains arising on disposal of VA in Category 2 are measured against the underlying pegged fiat currency and will in normal circumstances be nil or negligible." |
| Cost-base method | FIFO default; weighted average alternative (9.3.3(3)) | "FIFO is the default cost base method, or Weighted Average Cost is accepted as an alternative where elected consistently from the commencement of VA activity... A taxpayer shall not switch methods retrospectively." |
| Swaps | taxable disposal + acquisition (Illustration 3; 9.3.2) | "The swap is treated as a disposal of 2 ETH and an acquisition of 0.1 BTC." New cost base = "dollar FMV of the token disposed of at the swap date". |
| Stamp duty in cost | 9.3.1(2) | "the duty paid at acquisition is embedded in the cost base and is not separately deductible at disposal." |
| Price source | 9.2(2) | "All prices must be sourced from an aggregator approved by the Service." Tokens not priced in USD: derive via primary trading pair at timestamp (9.2(1)). |
| No market price | 9.2(4) | "document the valuation methodology and retain it for at least six years" |
| Own-wallet transfers | 7.2.2 | "shall not constitute a disposal for income tax purposes, provided that there is no change in the beneficial ownership"; does not apply to companies/partnerships/trusts. |
| Gifts | Table 7.1 item 15 | "No income tax on donor; Recipient acquires VA for a consideration determined in accordance with section 36(2) NTA; Gain deferred to recipient's disposal." |
| Airdrops/hard forks | 9.6; table items 10-11 | Taxable at FMV on receipt, "converted to Naira using the prevailing CBN/NAFEM exchange rate on that date"; cost base stepped up; if no FMV: "the taxable amount at receipt is nil. Tax is deferred until first disposal... with a nil cost base." Original token cost base unchanged on a hard fork (9.6(3)). |
| Staking/mining/DeFi rewards | 6.1.1(2), 9.5(4), table items 8, 9, 14 | "shall constitute taxable income on the date of receipt. The value recognised as income shall become the acquisition cost". Staking lock-up itself is not a disposal (7.2.3). |
| Wrapped / receipt tokens | 10.1, 10.2 | Wrapping and DeFi receipt tokens "shall not constitute a taxable disposal" if beneficial ownership retained; cost base and holding period carried over. |
| Payment for goods/services | Table item 5 | "Income tax on real dollar gain from the disposal of the VA" plus VAT on underlying supply. |
| P2P | 8.2 | Category A (escrow) and B (no escrow but a VASP) "Same treatment as regular exchange VASPs"; Category C off-platform: "Annual Self-assessment returns by taxpayer applies." Disposal via P2P is a normal disposal. |
| Netting | 9.4 | "Each disposal gain or loss shall first be computed in USD and then converted to Naira using the CBN/NAFEM exchange rate on the date of the transaction... aggregated"; "VA losses may only be set off against VA gains"; "Capital losses may be carried forward indefinitely and set off only against future VA gains." |
| Connected-party losses | 9.4(9) | computed by reference to FMV at disposal, not actual consideration. |
| Employment/fees in VA | 6.1.1(3); table items 6-7 | Recognised "at the FMV of the VA on the date the taxpayer acquires unrestricted ownership or control"; payroll converted at "CBN/NAFEM rate at payroll date (monthly)". |
| Borrowing | 7.2.6 | Receipt of loan secured by VA is not income; collateral liquidation on default is a disposal (table item 16). |

Conflict to flag: the NTA text says "money or money's worth" and a Naira-denominated charge; the USD-referenced method (which excludes Naira depreciation from tax) is NRS administrative guidance only (Lexology: "better read as the NRS's statement of how it intends to administer the law than as a settled source of enforceable obligation"). For a loss-making USD position in a Naira-appreciation period, or a gain that is only a Naira-depreciation gain, the two methods diverge. Primary for law = NTA; primary for current NRS practice = the Circular. Recommendation to CeeLedger: implement Circular method as default, with a switchable straight-Naira computation, and show both figures.

Worked examples in the Circular (use as test vectors): Illustration 2 (cost ₦1,000,000 at ₦1,000/$ -> $1,000; proceeds ₦1,970,000 at ₦1,500/$ -> $1,313.33; gain $313.33; taxable ₦470,000) and Illustration 3 (swap 2 ETH cost $3,000, FMV $4,000, rate ₦1,600/$ -> ₦1,600,000; 1% WHT = 0.02 ETH). Illustration 1 for stamp duty (1.5% of 1 BTC = 0.015 BTC; 0.985 BTC net).

## 5. Q4: VAT, stamp duty, withholding

| Item | Rule | Evidence |
|---|---|---|
| VAT rate | NTA s.148: "VAT shall be charged on the value of all taxable supplies at the rate of 7.5%." | PRIMARY-TEXT bill copy |
| VAT on transfers | Circular 6.2(1): "The transfer of ownership of a VA shall not, of itself, constitute a taxable supply for VAT purposes." | PRIMARY-TEXT |
| VAT on fees | 6.2(2): applies to "exchange fees charged by VASPs; brokerage commissions; custody fees; wallet management fees; ... transaction facilitation fees". Remitted "in the currency of transaction" (6.2(7)). Rate 7.5% (8.1 table). | PRIMARY-TEXT. Lexology: "charged at the standard rate of 7.5 per cent." |
| VAT on payment with crypto | 6.2(3): VAT on the underlying supply "as if payment had been made in fiat currency". | PRIMARY-TEXT |
| Stamp duty | Circular 6.3(1): "Stamp duty applies to TOKEN to FIAT and FIAT to TOKEN transfers under item 33 of the Ninth Schedule to the NTA." Rate 1.5% (8.1). Borne by transferee (the buyer of the token), "withheld from the token credited to the transferee" (6.3(9)). Token-to-token swaps: N/A (11.3 table). | PRIMARY-TEXT |
| Statutory basis of stamp duty | NTA Ninth Schedule (bill copy), item 33: "Transfer (see Conveyance) | Ad Valorem | 1.5% | Transferee". NTA definition: "conveyance on sale" means "the transfer of interest in real property, being land and building, only". s.131: "Every transfer of interest or rights in real property shall be subject to duty under this section as conveyance on sale." So the statute text on its face concerns real property; applying item 33 to tokens is NRS interpretation. PwC (via press, SEARCH-SUMMARY) flagged the NRS position "could imply a broader 1.5 per cent stamp-duty exposure". | PRIMARY-TEXT; legal-risk flag, NOT a settled point. Lexology: stamp duty relies on item 33 and "Each must be traceable to an express statutory provision; otherwise, it is open to challenge." |
| WHT on disposals | Circular 8.1: "WHT rate of 1% on gross disposal proceeds" for Categories 1, 3 and 5, by VASP/VASP-operated P2P; none for stablecoins (Category 2). Credited against annual liability (9.1.2 step 5, 9.4(4)). | PRIMARY-TEXT |
| WHT on receipts | 8.1: staking/mining/airdrops/DeFi yield "10%", professional fees "5% or 10%". | PRIMARY-TEXT |
| Authority for the WHT | Circular cites "Deduction of Tax at Source Regulations (WHT Regulations)". WebSearch summaries: PwC "questioned whether the NRS can legally introduce a 1% WHT on gross virtual asset sales solely by administrative circular"; WHT Regulations 2026 reportedly signed 30 Nov 2026 and effective 1 Jan 2027; no source found confirming a 1% digital-asset row in the 2026 Regulations. | SEARCH-SUMMARY; NOT VERIFIED |
| Exchange fees as deduction | Trading fees paid are "incidental cost incurred wholly and exclusively for the purpose of disposal" (NTA s.40) so deductible from proceeds; the Circular is silent on trading-fee treatment other than stamp duty embedded in cost. NOT VERIFIED that NRS accepts fees in USD computation. | NTA s.40 PRIMARY-TEXT |

## 6. Q5: Filing deadline, penalties, interest (individuals)

| Item | Finding | Evidence / status |
|---|---|---|
| Duty to file | NTAA s.13(1): "A return of income shall be filed, in the prescribed form... in each year of assessment and without notice or demand, by (a) every taxable person whether or not liable to pay tax". Return contains "personal relief and tax computation" and "evidence of payment of the tax due" (s.13(2)). | PRIMARY-TEXT https://einvoiceappprd.cwg-plc.com/Handlers/PdfStream.ashx?file=Nigeria_Tax_Administration_Act_2025.pdf |
| Deadline | The s.13 text in the copy I read states no date. Multiple news/adviser summaries say 31 March for individuals (e.g. Lagos "the statutory deadline for filing of individual annual tax returns is March 31, every year"; LIRS extended 2026 to 14 April, FCT-IRS to 30 April, both one-offs). Next: 31 March 2027. | SEARCH-SUMMARY only. NOT VERIFIED against statute text. Sources: https://allafrica.com/stories/202604010560.html , https://www.icirnigeria.org/lagos-alerts-taxpayers-to-march-deadline-for-filing-individual-annual-returns/ |
| Late/incomplete filing penalty | NTAA s.101: "N100,000.00 in the first month in which the failure occurs; and N50,000.00 for each subsequent month in which the failure continues." Circular 13.0 item 2 repeats it. | PRIMARY-TEXT VERIFIED |
| Failure to register | NTAA s.100: "N50,000 in the first month... N25,000 for each subsequent month". | PRIMARY-TEXT VERIFIED |
| Failure to keep records | NTAA s.102: "a person other than a company, N10,000.00". | PRIMARY-TEXT VERIFIED |
| Late payment | NTAA s.65(1): "a sum equal to ten percent of the amount of the tax payable shall be added thereto"; Naira tax "shall carry interest at the prevailing monetary policy rate of the Central Bank of Nigeria plus spread to be determined by the Minister"; foreign-currency remittance at SOFR plus spread. Circular 13.0 items 8-9 repeat. The Minister's spread is NOT VERIFIED (not found). | PRIMARY-TEXT; spread NOT VERIFIED |
| Self-accounting default | NTAA s.107(2): 10% per annum administrative penalty on the amount not self-accounted plus CBN MPR interest. | PRIMARY-TEXT |
| Employer return | NTAA s.14(1): "not later than 31st January of each year". | PRIMARY-TEXT (relevant for crypto salary only) |
| Current CBN MPR | NOT VERIFIED (not retrieved). |

## 7. Q6: Record-keeping duration

- NTAA s.31(5): "kept for a period not less than six years after the year of assessment in which the income relates." (every person, s.31(1): "Every person... shall, whether or not the person is liable to pay tax, maintain books or records of accounts"). PRIMARY-TEXT VERIFIED.
- Circular 9.2(4) and 9.6(5): six years for valuation methodology and no-FMV documentation. PRIMARY-TEXT.
- VASPs: NTAA Fifth Schedule para 5(f): "at least seven years after the date of the last transaction". PRIMARY-TEXT. (Different from individual 6 years; both apply to different persons.)
- Records must be in English, s.31(3).

## 8. Q7: VASP reporting to NRS

- NTAA s.25(1)-(2): a VASP must submit, "with or without a notice", returns containing "(a) a description of the virtual asset service..., (b) the date of the transaction; (c) the type and value of the virtual assets involved; (d) the sales value...; (e) the name, address, telephone number, email address and Tax ID of the customer including the national identification number of the customer if he is an individual; (g) the name, address, telephone number and email address of any counterparty". Monthly ("provided during the month"). s.25(3): NRS may request further information any time. PRIMARY-TEXT.
- Fifth Schedule para 5(d): "provide periodic reports of customer transactions to the Service"; 5(a) large/suspicious transaction reports to NRS and NFIU; para 6 KYC. Para 3: valuation by "a recognised virtual asset exchange platform approved by the Service". PRIMARY-TEXT.
- Circular 12.0: Tax ID is "a valid Tax ID a precondition for account activation" (NTAA s.8). VASP remittance of withheld tax/stamp duty "not later than the 15th and 30th of the month of transaction" (6.3(10), stamp duty). PRIMARY-TEXT.
- Registration/portal: Lexology (Alliance Law Firm, 1 Dec 2026): NRS notice of 20 Nov 2026 requires VASP portal registration "by 30th November, 2026" and technical API integration "by 31st December, 2026"; "individual retail users trading solely for personal investment are exempt from VASP registration". SECONDARY-READ https://www.lexology.com/library/detail.aspx?g=30c2bd7e-e90d-417f-8ffd-b3946607b5c2 . The Notice itself was not retrieved.
- Implication for CeeLedger: customer data reaches NRS from exchanges with NIN and Tax ID; the user's own records must reconcile with those VASP reports. If CeeLedger itself provides custody, exchange or transfer services it could be a VASP; if it only computes tax from user-imported data it is a record/tax-preparation tool (NOT VERIFIED either way; get a legal opinion).

## 9. Q8: Transitional / pre-2026 gains

- NTA repealed the Capital Gains Tax Act (s.196(a)) from commencement 1 Jan 2026. EY: "taking effect on 1 January 2026". NTA s.199 saves things done under repealed laws ("shall not affect anything done under the enactments").
- Before 2026: Finance Act 2023 added digital assets to CGTA chargeable assets (effective 1 Sep 2023) at flat 10%, with semi-annual self-assessment ("not later than 30 June and 31 December"), and "capital losses are not allowed as an offset against chargeable gains". SECONDARY-READ https://www.legal500.com/intelligence/nigeria/tax/taxation-of-digital-assets-in-nigeria-what-taxpayers-and-businesses-should-expect . Gains realised before 2026 therefore belong to the old regime (10%, no loss offset); engine must key the rule set by disposal date.
- General Transition Guidelines (issued June 2026 under NTA s.200/NTAA s.144, per press): search summaries disagree. One says gains/losses on assets disposed in 2025 go into the 2026 YOA under NTA; a July 2026 Templars analysis says pre-commencement disposals stay under repealed laws. A commentary also says cost base of existing investments is "reset" to a higher-of value, wording truncated. All SEARCH-SUMMARY (https://www.mondaq.com/nigeria/tax-authorities/1815104/... , https://fmino.gov.ng/federal-government-issues-transition-guidelines-for-tax-acts-2025/). NOT VERIFIED. Do not implement a cost-basis step-up at 1 Jan 2026 until the Guidelines text is read.
- Assets acquired before 2026 and sold after: no statutory step-up found in NTA text or NRS Circular; the Circular's cost base uses the USD value at acquisition date. The Circular has no effective date (Lexology), so whether it applies to 2026 H1 disposals is unclear. NOT VERIFIED.
- Pending change risk: press (SEARCH-SUMMARY): a 2026 finance bill was floated in April 2026; a technical subcommittee in Sept 2026 is drafting a Finance Bill 2027 covering "capital gains treatment". No enacted amendment to the NTA or NTAA found as of 7 Dec 2026 (absence not proven).

## 10. Q9: CBN position and the official FX rate source

- CBN 22 Dec 2023 circular reversed the 2021 ban on banks servicing crypto firms; banks "still prohibited from trading, holding or transacting in cryptocurrencies" (SEARCH-SUMMARY, https://gazettengr.com/cbn-directs-banks-to-disregard-initial-ban-on-cryptocurrency/). Lexology: ban "lifted in December 2023" and "banks are still prohibited from trading crypto for their own profit". SECONDARY-READ.
- CBN "Regulations for the Operations of Non-Security Virtual Assets in Nigeria", reported effective 5 Nov 2026 (SEARCH-SUMMARY, https://www.cbn.gov.ng/Out/2026/CCD/REGULATIONS%20FOR%20THE%20OPERATIONS%20OF%20NON-SECURITY%20VIRTUAL%20ASSETS%20IN%20NIGERIA.pdf , not opened). Executive Order on Virtual Assets Coordination (17 July 2026): CBN chairs a Virtual Assets Council, NRS and SEC vice-chairs (Lexology, SECONDARY-READ). It "does not by itself create tax obligations".
- SEC: ISA 2025 gives SEC oversight of digital assets that are securities; SEC page lists "Proposed Rules - Digital and Virtual Assets Operations, Custody and Markets" (dated 20 Aug 2026) as proposed, not final; 2022 SEC rules on issuance/offering/custody remain operative (SEARCH-SUMMARY). Neither is a tax rule. 
- FX rate source for tax: the only statement is the NRS Circular's "CBN/NAFEM rate" on transaction date (used 20+ times; 11.1(4) "using the CBN/NAFEM exchange rate applicable on each transaction date"). The Circular does not define NAFEM beyond the acronym list ("Nigerian Autonomous Foreign Exchange Market"), gives no URL, and does not say whether the closing, buying or selling rate is meant. I found no CBN document confirming a published daily "NAFEM rate" series, nor a statute naming the rate. NOT VERIFIED. Engine: store rate type/source per rate row and make source pluggable; fetch CBN's published rate manually once confirmed.
- Price source for the USD value of tokens: "aggregator approved by the Service" (9.2(2)). PwC via press: "there is currently no published list of approved aggregators" (SEARCH-SUMMARY). NOT VERIFIED that a list exists as of 7 Dec 2026.

## 11. Engine-critical number table

All "as of" dates = 2026-12-07 retrieval. Status VERIFIED = read in primary text AND confirmed by at least one independent source, or quoted verbatim from the primary text for an administrative-only figure (flagged). Else NOT VERIFIED.

| # | Parameter | Value | Section ref | Source URL | Status |
|---|---|---|---|---|---|
| 1 | NTA/NTAA commencement | 1 Jan 2026 | NTA commencement; EY | https://www.ey.com/en_gl/technical/tax-alerts/nigeria-tax-act-2025-has-been-signed-highlights ("These laws should take effect from 1 January 2026") | VERIFIED |
| 2 | PIT band 1 | first ₦800,000 at 0% | NTA s.58, Fourth Sch. (a) | https://thenigerialawyer.com/wp-content/uploads/2025/06/FINAL-COPY-NIGERIA-TAX-ACT-2025-TheNigeriaLawyer.pdf ; Gombe copy https://irs.gm.gov.ng/docs/national/NIGERIA_TAX_ACT_2025.pdf | VERIFIED (bill copy + 2 independent snippets) |
| 3 | PIT band 2 | next ₦2,200,000 at 15% | Fourth Sch. (b) | same | VERIFIED (bill copy; PwC summary snippet) |
| 4 | PIT band 3 | next ₦9,000,000 at 18% | Fourth Sch. (c) | bill copy; PwC https://taxsummaries.pwc.com/Nigeria/Individual/Taxes-on-personal-income ("Next 9,000,000 | 18") | VERIFIED (updated via Treg) |
| 5 | PIT band 4 | next ₦13,000,000 at 21% | Fourth Sch. (d) | bill copy; PwC same URL ("Next 13,000,000 | 21") | VERIFIED (updated via Treg) |
| 6 | PIT band 5 | next ₦25,000,000 at 23% | Fourth Sch. (e) | bill copy; PwC same URL ("Next 25,000,000 | 23") | VERIFIED (updated via Treg) |
| 7 | PIT band 6 / top rate | above ₦50,000,000 at 25% | Fourth Sch. (f) | bill copy; EY "0% to 25%"; law firm snippet | VERIFIED |
| 8 | Rent relief | 20% of annual rent paid, max ₦500,000, lower of; must declare rent | NTA s.30(2)(a)(vi) | bill copy; EY | VERIFIED |
| 9 | Individual CGT treatment | gains aggregated into taxable income, taxed on bands above (no flat 10%) | NTA s.28(2)(a)(v), s.58; Circular 8.1 | bill copy; EY; NRS PDF | VERIFIED |
| 10 | Company rate (not for individuals) | 30% (small company 0%) | NTA s.56 | bill copy; Circular 8.1 | VERIFIED |
| 11 | Digital-asset loss ring-fence | VA losses only against VA gains | NTA s.28(3) proviso (iv); Circular 9.4(5)-(6) | bill copy; NRS PDF; KPMG/PwC summaries | VERIFIED |
| 12 | Loss carry-forward | indefinite, only against future VA gains | Circular 9.4(7) | NRS PDF | VERIFIED as NRS position; NTA s.28(3)(ii) says deduct from following years "until the loss is fully recouped" |
| 13 | Cost-basis method | FIFO default; weighted average if elected consistently from start | Circular 9.3.3(3) | NRS PDF | VERIFIED (administrative) |
| 14 | Computation currency | USD gain then convert at disposal-date rate | Circular 9.1 | NRS PDF; Lexology; Legal500/Banwo | VERIFIED (administrative only; conflicts with plain NTA "money's worth") |
| 15 | FX rate source | "CBN/NAFEM rate" on transaction date | Circular 9.1, 9.4(2), 11.1(4) | NRS PDF | rate name VERIFIED as written; the actual series/URL NOT VERIFIED |
| 16 | USD price source | NRS-approved aggregator; list not found | Circular 9.2(2) | NRS PDF | rule VERIFIED; list NOT VERIFIED |
| 17 | VAT rate | 7.5% on VASP fees; transfer of VA not a supply | NTA s.148; Circular 6.2, 8.1 | bill copy; NRS PDF | VERIFIED |
| 18 | Stamp duty | 1.5% token<->fiat, borne by transferee, withheld in tokens | NTA Ninth Sch. item 33; Circular 6.3, 8.1 | bill copy; NRS PDF | rate in schedule VERIFIED; application to tokens is NRS interpretation (legal-risk flagged) |
| 19 | WHT on disposal proceeds | 1% of gross proceeds (Cat. 1, 3, 5), none for stablecoins | Circular 8.1, 9.1.2 step 5 | NRS PDF; Lexology; KPMG/PwC summaries | VERIFIED as NRS position; statutory basis NOT VERIFIED; WHT Regs 2026 effective 1 Jan 2027 (SEARCH-SUMMARY) |
| 20 | WHT on staking/mining/airdrop/DeFi receipts | 10% | Circular 8.1 | NRS PDF | VERIFIED as NRS position |
| 21 | Stamp-duty remittance dates by VASP | 15th and 30th of month | Circular 6.3(10) | NRS PDF | VERIFIED |
| 22 | Individual return deadline | within 90 days of end of fiscal year (= 31 March; Jan 31 + Feb 28 + Mar 31 = 90) | NTAA s.13 (no date in text read); PwC | https://taxsummaries.pwc.com/nigeria/individual/tax-administration ("Returns should be filed with the relevant tax authority within 90 days of the end of the fiscal year.") plus press 31 March | VERIFIED by PwC (secondary) and consistent with press; statute wording still unread. NRS calendar page is a JS shell, content not retrievable |
| 23 | Late-filing penalty | ₦100,000 first month + ₦50,000 each further month | NTAA s.101; Circular 13.0(2) | NTAA copy; NRS PDF | VERIFIED |
| 24 | Failure to register penalty | ₦50,000 first month + ₦25,000/month | NTAA s.100 | NTAA copy | VERIFIED |
| 25 | Failure to keep records (individual) | ₦10,000 | NTAA s.102; Circular 13.0(3) | NTAA copy; NRS PDF | VERIFIED |
| 26 | Late payment | +10% of tax plus CBN MPR + Minister spread (NGN); SOFR + spread (FX) | NTAA s.65(1) | NTAA copy | % VERIFIED; spread and current MPR NOT VERIFIED |
| 27 | Record retention (individual) | 6 years after year of assessment | NTAA s.31(5) | NTAA copy | VERIFIED |
| 28 | Record retention (VASP) | 7 years after last transaction | NTAA 5th Sch. para 5(f) | NTAA copy | VERIFIED |
| 29 | VASP monthly customer return | monthly, includes customer NIN/Tax ID | NTAA s.25 | NTAA copy | VERIFIED; exact filing day NOT VERIFIED |
| 30 | VASP portal deadlines | 30 Nov 2026 registration form; 31 Dec 2026 integration | NRS Notice (homepage dated Nov 23, 2026; Lexology says 20 Nov) | https://www.nrs.gov.ng/ ("complete and submit the Registration Form by 30 November 2026; and (ii) complete the required integration with the VASP Tax Portal by 31 December 2026") | VERIFIED (primary, via Treg) |
| 31 | Own-wallet transfers | not a disposal for individuals | Circular 7.2.2 | NRS PDF | VERIFIED |
| 32 | Gift to third party | no donor tax; donee takes cost under NTA s.36(2) | Circular 7 table item 15; NTA s.36(2) | NRS PDF; bill copy | VERIFIED |
| 33 | Airdrop/staking income recognised at FMV on receipt, cost base stepped up | USD FMV x CBN/NAFEM rate on receipt date | Circular 6.1.1(3), 9.5(4), 9.6 | NRS PDF | VERIFIED (administrative) |
| 34 | Pre-2026 gains regime | flat 10% CGT, no loss offset, semi-annual returns (30 Jun / 31 Dec); disposals before 2026 stay under repealed laws | CGTA s.2(4), s.5 (as amended by Finance Act 2023); Transition Guidelines | Legal500/Banwo & Ighodalo; https://fmino.gov.ng/federal-government-issues-transition-guidelines-for-tax-acts-2025/ ("Tax liabilities, assessments, audits, investigations, disputes and enforcement actions relating to periods before that date will be treated under the repealed tax laws.") | Old-law description single secondary source; transition rule VERIFIED (official release + Babalakin & Co) |
| 35 | Personal-chattel/other CGT exemptions apply to crypto | No (tangible movables only; excludes currency) | NTA s.52 | bill copy | VERIFIED (by reading) |
| 36 | Effective date of the NRS Circular | none stated | Circular | Lexology | VERIFIED that none is stated |

## 12. Source conflicts and which is primary

1. USD-referenced vs Naira gain: NTA text (money/money's worth) vs NRS Circular 9.1 (USD). Primary law = NTA; operative practice = Circular; enforceability of the Circular contested (Lexology). 
2. 1% WHT and 1.5% stamp duty on tokens: Circular asserts; PwC (press) and Lexology question basis; NTA item 33 text points to conveyance/real property. No amendment found.
3. Loss treatment: Finance Act 2023 regime (old) disallowed capital loss offsets; NTA s.28(3) allows loss deduction but ring-fenced for digital assets. Applies by disposal date.
4. Capital gains rate: legacy sources (Legal500 2023, a Facebook/Punch snippet claiming "10% tax on profits on digital assets") are outdated; current: progressive. Cointelegraph-style claims of "30% on capital gains" refer to companies (Circular 8.1: "30% for companies other than small companies").
5. Timing basis (preceding year vs current year): bill-copy s.26(3) and NTAA s.13(2)(b) say "preceding" year; Circular nets gains by transaction year. Unresolved.
6. Record retention: individuals 6 years vs VASPs 7 years; not a conflict, different persons.
7. Section numbering: Circular cites NTA sections (e.g. 184(h), 27, 28, 36(2), 57, Ninth Schedule item 33) that partly match the bill copy (27, 28, 36(2), 57, item 33) and partly do not (184(h)). Use certified Act before citing section numbers in product copy.
8. NTA text version risk: certified/re-gazetted version (Jan 2026) not read.

## 13. Open items needed before the tax engine is trusted

- Read the certified/gazetted NTA Fourth Schedule, ss.26-28, 30, 34-36, 39-41, 58 and NTAA s.13 deadline wording.
- Read the General Transition Guidelines (June 2026) on 2025 disposals and cost-base reset.
- Obtain NRS approved-aggregator list, "supported tokens" list, and the NRS Notice of 20 Nov 2026 (VASP registration).
- Confirm gazetted WHT Regulations 2026 rows for digital assets and their start date (1 Jan 2027 reported).
- Confirm what CBN publishes as the "NAFEM" daily rate and which rate (buy/sell/mid/closing) the NRS means.
- Read CBN Non-Security Virtual Assets Regulations (Nov 2026) and final SEC digital-asset rules for any tax/reporting hooks.
- Find Deloitte, ICAN and CITN positions (none found).

## 14. Local evidence files (data only)

Saved page text under /tmp/claude-0/s/443427491454/scratchpad/raw/: nrs_guidelines.md (NRS Circular 2026/21, full), nta_nigerialawyer.md (NTA bill copy), ntaa_cwg.md (NTAA copy), ey_nta_signed.md, lexology_circular.md (Alliance Law Firm, 1 Dec 2026), legal500.md (Banwo & Ighodalo, Finance Act 2023 piece), legal500_guidelines_highlights.md (Banwo & Ighodalo, NRS Guidelines).
Primary URLs: NRS Circular https://www.nrs.gov.ng/uploads/Guidelines_on_taxation_of_Virtual_Assets_31_7_26_7cd2ef8dab.pdf ; NTA copy https://thenigerialawyer.com/wp-content/uploads/2025/06/FINAL-COPY-NIGERIA-TAX-ACT-2025-TheNigeriaLawyer.pdf ; NTAA copy https://einvoiceappprd.cwg-plc.com/Handlers/PdfStream.ashx?file=Nigeria_Tax_Administration_Act_2025.pdf .


## 15. Update after Treg fetch route (2026-12-07)

Treg could render only some pages. nrs.gov.ng pages for tax calendar, individual income tax, tax laws and tax guides are JavaScript shells (only the menu returned), so the certified NTA/NTAA text and NRS tax calendar are STILL NOT retrieved. No CBN or SEC primary page was fetched (not attempted after the shell result; sandbox-blocked).

New verified facts:
- **Middle PIT bands confirmed** by PwC https://taxsummaries.pwc.com/Nigeria/Individual/Taxes-on-personal-income : table "First 800,000 | 0; Next 2,200,000 | 15; Next 9,000,000 | 18; Next 13,000,000 | 21; Next 25,000,000 | 23; Above 50,000,000 | 25". Same page: "employees who earn not more than the national minimum wage (NGN 70,000) are no longer liable to tax or deduction of monthly PAYE" (minimum wage figure NOT cross-checked elsewhere).
- **Individual gains rate**, PwC https://taxsummaries.pwc.com/nigeria/individual/income-determination : "Chargeable gains are now included in an individual's total income and taxed at the applicable progressive PIT rates (0% to 25%), rather than the previous CGT rate of 10%." VERIFIED.
- **Return deadline**, PwC https://taxsummaries.pwc.com/nigeria/individual/tax-administration : "Returns should be filed with the relevant tax authority within 90 days of the end of the fiscal year." and "The taxable year is the fiscal year, which runs from 1 January to 31 December." This reconciles the 90-day wording with the 31 March press date. Also: "PAYE tax must be remitted on or before the 10th day of the month following" (PwC). The statute wording of NTAA s.13 deadline remains unread.
- **VASP notice (primary)** https://www.nrs.gov.ng/ : "In accordance with the Nigeria Tax Act, 2025 (NTA), section 79 of, and the Fifth Schedule to, the Nigeria Tax Administration Act, 2025 (NTAA), persons engaged in virtual asset activities are subject to applicable tax obligations, including registration, record keeping, reporting, filing and payment of tax." Deadlines 30 Nov 2026 (form) and 31 Dec 2026 (integration). "The VASP Tax Portal does not impose any new tax or create any new tax obligation." Homepage date shown: Nov 23, 2026 (Lexology said 20 Nov; use the NRS page date).
- **Individuals need not register as VASPs**, https://www.nrs.gov.ng/vasp/faqs : "Simply buying, holding or selling crypto for personal investment, transferring your own assets between wallets or to another person, or making or accepting crypto payments for your own goods or services does not, by itself, require VASP registration." Same FAQ: "the VASP Tax Portal is the NRS platform for administering taxes collected in tokens only. NRS administers taxes payable in fiat currency through Rev 360."
- **Transition**: Federal Ministry of Finance release dated June 18, 2026 https://fmino.gov.ng/federal-government-issues-transition-guidelines-for-tax-acts-2025/ : "Tax liabilities, assessments, audits, investigations, disputes and enforcement actions relating to periods before that date will be treated under the repealed tax laws." and the Minister said "the new laws are not applied retrospectively". Babalakin & Co (Legal500, 10 Jul 2026) https://www.legal500.com/intelligence/nigeria/tax/general-transition-guidelines-for-the-tax-acts-issued-pursuant-to-section-200-of-the-nigeria-tax-act-2025-and-section-144-of-the-nigeria-tax-administration-act-2025-implications-for-taxpayers-practitioners-and-industry-stakeholders-taxalert-on : "transactions before commencement shall not be assessed under the new Acts"; "Transactions completed before 31st December 2025 are taxed under repealed laws for WHT, VAT, and stamp duties"; "For PAYE, 2025 income taxed under repealed laws remains so"; guidelines "effective 1st January 2026". Resolves the section 9 conflict: 2025 and earlier crypto disposals stay under the old CGT regime (10%, per Finance Act 2023 description), not the NTA. No cost-base step-up or reset appears in either summary (the "higher of" reset claim stays NOT VERIFIED). The Guidelines document itself was not read.
- **KPMG** https://kpmg.com/ng/en/insights/2026/10/taxing-the-digital-frontier.html : page is a landing page only ("The circular provides a comprehensive framework for the registration, tax obligations, reporting, filing, enforcement"); the downloadable PDF was not read.

Still NOT VERIFIED: certified NTA/NTAA wording (esp. s.26(3) year basis, s.13 deadline text); NRS tax calendar page; whether a CBN-published "NAFEM" rate series exists; NRS approved-aggregator list; WHT Regulations 2026 digital-asset rows and effective date; CBN Non-Security Virtual Assets Regulations text; SEC final rules; Deloitte/ICAN/CITN.


## 16. Update: NRS Information Circular 2026/03 on chargeable gains (primary, read 2026-12-07 via Treg litescrape)

URL: https://www.nrs.gov.ng/uploads/INFORMATION_CIRCULAR_ON_CLARIFICATION_ON_ASCERTAINMENT_OF_CHARGEABLE_GAINS_30_05_2026_revised_165e2ffae7.pdf  (header: "NO : 2026 /03 PUBLICATION DATE : 29TH JUNE, 2026"; "replaces FIRS Information Circular No. 2022/02 of 11th April 2022"; "issued for the information and guidance"). Administrative guidance, not law.

- Scope and statute reference: "The Nigeria Tax Act (NTA) No 7, 2025, Chapter Two, Part VIII, imposes tax on chargeable gains"; chargeable assets "include shares, options, rights, debts, digital or virtual assets, incorporeal property... under section 34 of the Nigerian Tax Act". This confirms s.34 (digital or virtual assets) and Part VIII numbering of the bill copy for the certified Act. Section 56 (company rate) also matches ("0% or 30% as prescribed under section 56 of NTA"). VERIFIED.
- Individuals: "In the case of individuals, such gains will be included as part of chargeable income and taxed at the applicable rates band specified under the Fourth Schedule". VERIFIED (primary, third independent confirmation).
- Year basis: for instalments paid in 2027/2028, "taxed at 30% on preceding year basis in line with the NTA"; "gains accruing in 2026 will be included in the income tax returns... and filed on Preceding Year Basis (PYB) in accordance with the provisions of NTA"; Illustration 4: a 2026 disposal with 40% paid in 2026 is shown under "2027 YOA". So for 2026 disposals the year of assessment is 2027 and the return is filed in 2027 (consistent with NTAA s.13(2)(b) "year preceding the year of assessment" and the 90-day/31 March rule). VERIFIED as NRS position (examples use companies, but NTA s.26(3) applies the same preceding-year wording to individuals). Engine: label by disposal year, file in following year.
- Computation: "the amount or value of the consideration for the acquisition of the asset and any incidental cost will be deducted from the disposal proceeds" (para 7.1(a)); market value "price which the asset might reasonably be expected to fetch on a sale conducted at arm's length or in the open market" (5.3). Matches NTA s.39-40, 45. VERIFIED.
- Transition (para 8.1): "All chargeable gains arising from the disposal of assets on or after 1 January 2026 are to be computed... In the case of individuals, such gains will be included as part of chargeable income and taxed at the applicable rates band specified under the Fourth Schedule." Gains from 1 Jul to 30 Nov 2025 "assessed and filed under the Capital Gains Tax Act by 31st December 2025"; December 2025 disposals "assessed under the CGTA and filed by 30th June 2026"; "Disposal of assets from 1st January 2026 are fully subject to the provisions of the NTA 2025". Old regime rate: "chargeable gains were taxable under the Capital Gains Tax Act (CGTA) at the rate of 10%". Also illustration 5 note: "The gains accruing in 2025 is taxed at 10% on actual year basis in line with CGTA." VERIFIED (primary). No cost-base step-up/reset at 1 Jan 2026 appears anywhere in this circular; cost base is original acquisition cost. This settles section 9 of this file: pre-2026 disposals = CGTA 10%; disposals from 1 Jan 2026 = NTA bands; no reset found (reset claim stays NOT VERIFIED).
- Gift exemption (9.9): "Where an asset acquired by way of gift... is disposed of by way of gift, the gain accruing from the disposal will not be chargeable gains except where the asset was acquired upon devolution on death." Personal chattels exemption (9.7) refers to "tangible movable personal chattels" (does not cover crypto).
- Circular para 10.0 on aggregating gains with profits and para 8.1(c) address companies; the circular does not mention crypto computation, USD basis, WHT or stamp duty.

### Fetch limits hit
After this circular, nrs.gov.ng HTML pages (filing-and-payment-deadlines, tax-guides-and-manuals, tax-laws/nigerian-administration-act) returned a Radware bot-challenge page ("We apologize for the inconvenience... made us think that you are a bot"). I did not attempt to bypass it. Therefore still NOT RETRIEVED: certified NTA and NTAA text (section numbers, s.26(3) and s.13 wording), NRS tax calendar, /withholding-tax and /stamp-duties pages, so the 1% WHT and 1.5% stamp duty enforceability remains unsettled (status per sections 5 and 12 unchanged). Direct /uploads/ PDF links work; exact PDF URLs for the Acts were not obtained (act pages blocked).
