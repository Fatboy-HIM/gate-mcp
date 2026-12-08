# CeeLedger Phase 2: ICAN / FRC / IFRS / Nigerian-law requirements for crypto bookkeeping software

Researched 2026-12-07. No code changes.

## 0. Research limits (read first) - UPDATED after Treg retry

- **ICAN's own domain is icanig.org, not ican.org.ng.** `ican.org.ng` (and www., portal., members., icanlearn.) fail from this session (connection reset or proxy 403), and archive.org is refused. But the Treg `treg.web.extract` and `treg.web.search` tools (cost about $0.0002 to $0.002 per call, about $0.01 in total) reached **icanig.org**, whose pages and PDFs are hosted there. `www.ican.org.ng` itself resolved only to an icanportal.org exemptions page. Raw JSON output is under `raw/treg_*` in this directory (untrusted data).
- **Verified verbatim from ICAN primary documents (icanig.org):**
  - ICAN Professional Examinations: Pathfinder, November 2018, Question 6 and its suggested solution on how to classify cryptocurrency (section 2).
  - ICAN 2025 Study Texts: Audit, Assurance and Forensics (AAF) and Advanced Audit, Assurance and Forensics (AAAF) (sections 8-9 below, on ISA 230, audit trail, ISA 402, confidentiality, cloud, blockchain).
  - ICAN Professional Code of Conduct and Guide for Members (approved 2009): only the table of contents was extractable (see section 6).
- **Verified verbatim from other primary text:** IFRIC agenda decision (June 2019); NRS Circular 2026/21 (31 July 2026); NDPC GAID 2025 and the Dec 2024 Guidance Notice; FRC site search; IFRS Foundation summary pages for IAS 21 and IFRS 15.
- **Important: study texts and exam answers are ICAN training material, not binding technical pronouncements.** I did not find an ICAN technical release, exposure draft or members' notice on crypto (see section 1).
- **Still unread or secondary:** NDPA 2023 own text (quoted only as the GAID reproduces it), CAMA 2020, NTAA 2025, full IAS 21/IAS 38/IFRS 15 paragraph text, the current ICAN Code of Ethics (the document found is dated 2009), ICAN practice-review rules (the only practice-review material found is exam syllabus lines).

## 1. What ICAN and FRC publish on crypto

**Finding: no crypto-specific technical pronouncement found from either body. ICAN does teach and examine crypto under IFRS.**

- **FRC, VERIFIED (site search, 2026-12-07):** `https://www.frcnigeria.gov.ng/?s=virtual+asset` returns "0 Articles Nothing found! It looks like nothing was found here!". `?s=crypto` returns exactly one article. This is the site's own search of articles; it does not search every uploaded PDF.
- **The one FRC crypto mention is a speech, not guidance (VERIFIED):** https://www.frcnigeria.gov.ng/2025/10/08/frc-champions-ethical-leadership-as-foundation-for-nigerias-economic-transformation-at-55th-ican-conference/ . Quote: "He also addressed the emerging ethical challenges in the digital era, including artificial intelligence, data misuse, crypto assets, and ESG misreporting. 'Algorithms cannot replace ethics,' Dr. Olowo cautioned, urging accountants to ensure technology serves integrity above convenience."
- **ICAN technical release, exposure draft or members' notice on crypto: none found.** A Google-backed site search of icanig.org for "virtual assets OR crypto OR digital assets ... members notice technical release exposure draft" returned five results, all training or journal material: the 2025 professional syllabus, a Business Law study text, a Nigerian Accountant 2023 article, and two Information Technology study texts. It returned no notice or release. This is a search-engine result, not an index of the whole site, so absence is not proven. NOT VERIFIED that none exists.
- **ICAN syllabus covers crypto tax (VERIFIED snippet):** https://icanig.org/ican/assets/docs/UPDATED_SYLLABUS_2025_APPENDIX6_No_Highlights.pdf : "(o) Discuss the taxation of digital and virtual assets related ..." (snippet only; the syllabus line is cut off).
- **ICAN exam material on crypto classification (VERIFIED; see section 2):** the November 2018 Pathfinder gives the model answer that crypto may be IAS 2 inventory or IAS 38 intangible, not an IAS 32 financial instrument.
- A Facebook post by ICMAP (Pakistan) says "ICAN, ANAN, and others must create practical frameworks for digital asset reporting, especially stablecoins". Opinion piece; weak evidence. https://www.facebook.com/icmapak/posts/1368276742003351/
- "Nigerian entities apply IFRS, so the IFRIC decision is the operative guidance" remains an inference. The FRC Act (https://frcnigeria.gov.ng/wp-content/uploads/2024/09/The-FRC-Actupdated.pdf) was not read. NOT VERIFIED. ICAN's 2025 AAF/AAAF study texts list ISAs and IFRS as the examinable standards, which is consistent with this.

**Action for CeeLedger:** Do not market anything as "ICAN-approved" or "FRC-compliant for crypto". Ask ICAN's technical services department whether any crypto guidance or practice-review expectation exists, and cite the IFRIC decision and NRS circular as the working authorities.

## 2. Accepted accounting treatment under IFRS (VERIFIED)

Source: https://www.ifrs.org/content/dam/ifrs/supporting-implementation/agenda-decisions/2019/holdings-of-cryptocurrencies-june-2019.pdf

Scope of the decision. A "cryptocurrency" is a subset of cryptoassets with all of these characteristics:
- "a digital or virtual currency recorded on a distributed ledger that uses cryptography for security."
- "not issued by a jurisdictional authority or other party."
- "does not give rise to a contract between the holder and another party."

Which Standard applies:
- "The Committee concluded that IAS 2 Inventories applies to cryptocurrencies when they are held for sale in the ordinary course of business. If IAS 2 is not applicable, an entity applies IAS 38 to holdings of cryptocurrencies."
- Why IAS 38 applies: a holding "meets the definition of an intangible asset in IAS 38 on the grounds that (a) it is capable of being separated from the holder and sold or transferred individually; and (b) it does not give the holder a right to receive a fixed or determinable number of units of currency."
- Not cash: "a holding of cryptocurrency is not cash because cryptocurrencies do not currently have the characteristics of cash."
- Not a financial asset: "The Committee concluded that a holding of cryptocurrency is not a financial asset."
- Broker-traders: "an entity may act as a broker-trader of cryptocurrencies. In that circumstance, the entity considers the requirements in paragraph 3(b) of IAS 2 for commodity broker-traders who measure their inventories at fair value less costs to sell."
- Disclosure: IAS 2 paras 36-39; IAS 38 paras 118-128; IFRS 13 paras 91-99 if measured at fair value; IAS 1 para 122 judgements; IAS 10 para 21 non-adjusting events.

**ICAN's own exam answer on crypto classification (VERIFIED):** ICAN Professional Examinations Pathfinder, November 2018, Question 6 and suggested solution: https://icanig.org/students/documents/Novemebr-2018-Pathfinder-Professional.pdf . The question reads: "Following your presentation, you are asked how a holding of cryptocurrency should be classified in the financial statements of your clients." The model answer says: "Cryptocurrency meets the definition of an intangible asset because it has no physical substance and is non-monetary. In view of this, cryptocurrency can be classified as intangible asset in the financial statements either at cost or, if there is an active market and the entity chooses to apply the revaluation model, at fair value with changes in value recognized in other comprehensive income (if above cost) or profit or loss (if below cost) as required by IAS 38." It also says: "Cryptocurrency falls in the scope of IAS 2 and can be classified as inventory in the financial statements." And: "Cryptocurrencies do not meet this definition because they do not give any contractual rights to the holder", so they are not financial instruments. Caveats: (a) this predates the June 2019 IFRIC decision, (b) it is an exam suggested solution, not an ICAN technical pronouncement, and (c) the marking guide lists the three headings as "IFRS 9 / IAS 32 / IAS 2" inconsistently, so treat the text as indicative. It supports the IAS 2 / IAS 38 split and the IAS 38 cost or revaluation-model choice in the table below, so those are now supported by ICAN training material as well as by the IFRIC text.

Mapping to the three CeeLedger user types. This is the writer's application of the decision; ICAN confirmation is NOT VERIFIED:

| User | Likely treatment | Basis |
|---|---|---|
| Crypto trader or P2P dealer (holds for sale in ordinary course) | IAS 2 inventory; broker-trader fair value less costs to sell is available if the IAS 2 para 3(b) conditions are met | IFRIC text above |
| Business holding crypto as treasury or investment (not for sale in ordinary course) | IAS 38 intangible. Cost model, or revaluation model "if there is an active market" (ICAN Pathfinder Nov 2018 answer, above; IAS 38 text itself not retrieved) | IFRIC text above |
| Individual | Not within IFRS financial reporting. Tax rules apply (NRS circular below). No accounting standard was verified for individuals | n/a |

Open standards issue (secondary): EFRAG states "IAS 38 does not allow FVPL when cryptocurrencies are held as trading or investment" and recommends amendments. https://www.efrag.org/sites/default/files/sites/webpublishing/SiteAssets/Recommendations%20and%20Feedback%20Statement%20on%20EFRAG%27s%20DP%20Crypto-Assets%20final.pdf
- Whether the IASB has since changed this was not verified. NOT VERIFIED.
- Software should let the accountant choose the measurement basis per entity and per asset class, not hard-code one.

IAS 21 and IFRS 15 (IFRS Foundation summary pages read; full paragraph text needs an IFRS sign-in, so only the summaries are VERIFIED):
- IAS 21, https://www.ifrs.org/issued-standards/list-of-standards/ias-21-the-effects-of-changes-in-foreign-exchange-rates/ : "IAS 21 prescribes how an entity should: account for foreign currency transactions; translate financial statements of a foreign operation into the entity's functional currency; and translate the entity's financial statements into a presentation currency". Also: "An entity's functional currency is the currency of the primary economic environment in which the entity operates". For CeeLedger: a Nigerian entity's functional currency is normally NGN, so USD-denominated cash and USD stablecoin balances raise FX questions. That is an application by the writer. NOT VERIFIED that stablecoins are monetary items under IAS 21.
- The IFRIC decision (VERIFIED, quoted above) says crypto with no contract right is non-monetary, citing IAS 21 para 16: "the essential feature of a non-monetary item is the absence of a right to receive (or an obligation to deliver) a fixed or determinable number of units of currency". So for IAS 2 / IAS 38 holdings the asset is carried in NGN at historical cost, or at the measurement basis chosen; no IAS 21 retranslation of the asset. The decision's scope excludes anything that "gives rise to a contract between the holder and another party", so it does not settle USDT/USDC. NOT VERIFIED for stablecoins.
- IFRS 15, https://www.ifrs.org/issued-standards/list-of-standards/ifrs-15-revenue-from-contracts-with-customers/ : "recognise revenue when a performance obligation is satisfied by transferring a promised good or service to a customer". Applies to a service fee or P2P facilitation fee earned from a customer. Whether a P2P spread is revenue under IFRS 15 or a trading margin under IAS 2 depends on whether the entity acts as principal or agent. NOT VERIFIED; needs the full standard and ICAN view.
- Impairment and revaluation mechanics of IAS 38: NOT VERIFIED (full text not retrieved).

## 3. Nigerian tax rules that drive the ledger (VERIFIED, NRS Circular 2026/21)

Source: https://www.nrs.gov.ng/uploads/Guidelines_on_taxation_of_Virtual_Assets_31_7_26_7cd2ef8dab.pdf (NRS Information Circular No. 2026/21, 31 July 2026). Section numbers refer to the circular. The circular may be amended: "The Service may, at any time, withdraw or replace these Guideline or publish an amended or updated version." (14.0).

Scope includes P2P: "These Guidelines apply to any person who ... (c) operates as a VASP and P2P marketplace". (4.0)

Valuation and gain method:
- Dollar-referenced gain: "The income tax on gain arising from the disposal of VA in Category 1 is computed by reference to the USD value of the asset at acquisition and at disposal. Only the resulting dollar gain is then converted to Naira at the CBN/NAFEM rate on the disposal date". (9.1.1) The circular's worked example shows the Naira depreciation component is excluded from tax (Illustration 2: "Taxable Naira gain = $313.33 × ₦1,500 = ₦470,000").
- Stablecoins: "Gains arising on disposal of VA in Category 2 are measured against the underlying pegged fiat currency and will in normal circumstances be nil or negligible." (9.1.1(2))
- Cost base method: "FIFO is the default cost base method, or Weighted Average Cost is accepted as an alternative where elected consistently from the commencement of VA activity and applied without interruption. A taxpayer shall not switch methods retrospectively." (9.3.3(3))
- Fiat acquisition cost base: "total fiat consideration paid divided by the net token units received after stamp duty deduction, converted to dollars at the CBN/NAFEM rate on the acquisition date." Stamp duty is "embedded in the cost base and is not separately deductible at disposal". (9.3.1)
- Token-to-token swap: "treated as a disposal of 2 ETH and an acquisition of 0.1 BTC"; "cost base of the new token received is the dollar FMV of the token disposed of at the swap date". (Illustration 3, 9.3.2)
- Price source: "All prices must be sourced from an aggregator approved by the Service." (9.2(2)) Non-USD-priced tokens are converted via the primary trading pair at the transaction timestamp. (9.2(1))
- No verifiable price: "the taxpayer must document the valuation methodology and retain it for at least six years". (9.2(4))
- Income receipts (staking, mining, airdrops, DeFi): taxable "on the date of receipt. The value recognised as income shall become the acquisition cost". (9.5(4)) Airdrop with no observable FMV: nil at receipt, taxed on disposal with nil cost base; "Taxpayers must document the absence of FMV at receipt and retain records for six (6) years." (9.6(4)-(5))
- Annual netting: "VA losses may only be set off against VA gains." (9.4(5)) "Capital losses may be carried forward indefinitely and set off only against future VA gains." (9.4(7))
- Own-wallet transfers: a transfer between wallets of the same individual is not a disposal (7.2.2), but "This does not apply where the transfer involves a company, partnership, trust ... or where there is any change in beneficial ownership."
- Wrapped and DeFi receipt tokens carry over cost base (10.1, 10.2).
- Naira-to-crypto for cross-border payment is "not ... a taxable disposal" (9.5(2)).

Rates and collection (8.1, 6.3, 6.2):

| Item | Rate and mechanism |
|---|---|
| Stamp duty on TOKEN/FIAT | 1.5%; withheld in tokens from the transferee; remitted by the VASP "not later than the 15th and 30th of the month of transaction" |
| WHT on gross disposal proceeds, Categories 1, 3, 5 | 1% of gross, withheld in token; WHT credit = Naira equivalent at CBN/NAFEM rate on withholding date |
| WHT on staking, mining, airdrop, DeFi receipts | 10% |
| Professional fees WHT | 5% or 10% |
| VAT on VASP fees | 7.5% |
| Company income tax | 30% (companies other than small companies) |

- VAT: "The transfer of ownership of a VA shall not, of itself, constitute a taxable supply for VAT purposes" but fees (exchange, brokerage, custody, "transaction facilitation fees") are VATable. (6.2) VAT is "computed using the FMV of the VA at the time of transaction and remitted in the currency of transaction". (6.2(7))
- P2P: three categories, A (escrow), B (facilitation platform), C (off-platform bilateral). Category C: "Annual Self-assessment returns by taxpayer applies." (8.2)

Records and penalties:
- "(f) maintain records in accordance with section 31 and the Fifth Schedule to the NTAA." (12.1(f)). The NTAA text was not read, so the NTAA retention period is NOT VERIFIED. The six-year figure appears in 9.2(4) and 9.6(5) for specific records.
- Penalty for "Failure to keep books and records": "₦50,000 (company); ₦10,000 (individual)". (13.0)
- Registration: "Any person engaged in VAs activities shall register for tax purposes and obtain a Tax ID." (12.0(1))
- Employer reporting of VA pay: "the employer shall report the remuneration in VA and the quantity paid, together with its FMV in USD as at the date of payment". (6.1.1(5))

Other regulators (titles seen only; NOT VERIFIED beyond that):
- CBN, "Regulations for the Operations of Non-Security Virtual Assets in Nigeria" (2026): https://www.cbn.gov.ng/Out/2026/CCD/REGULATIONS%20FOR%20THE%20OPERATIONS%20OF%20NON-SECURITY%20VIRTUAL%20ASSETS%20IN%20NIGERIA.pdf
- SEC Nigeria, proposed "Rules on Digital and Virtual Asset Operations, Custody and Markets": https://sec.gov.ng/documents/1503/Proposed_Rules_on_Digital_and_Virtual_Asset_Operations_Custody_and_Markets.pdf

## 4. CAMA 2020 books of account and retention (SECONDARY, NOT VERIFIED against statute)

- Section 374 summary from a law site: every company must keep accounting records "that disclose with reasonable accuracy, at any time, the financial position of the company", including day-to-day entries of money received and expended and a record of assets and liabilities (search summary of https://www.lawglobalhub.com/?p=58996). Statutory text not read.
- Six-year retention: a Mondaq article says corporate bodies must retain records for six years (https://www.mondaq.com/nigeria/data-protection/1375916/record-retention-compliance-for-business-organisations). It does not tie this to s.374 specifically; the search found nothing confirming that s.374 or s.375 itself fixes six years. NOT VERIFIED.
- The FRC also published an "Enhanced Financial Statement Certification" document (2026): https://frcnigeria.gov.ng/wp-content/uploads/2026/03/Enhanced_Financial_Statement_Certification-Final.pdf. It was not read. It may be relevant to directors' certification; NOT VERIFIED.

## 5. Data protection: NDPA 2023 and GAID 2025 (VERIFIED from the GAID primary text)

Source for this section: NDPC General Application and Implementation Directive (GAID) 2025, dated 20 March 2025: https://ndpc.gov.ng/wp-content/uploads/2025/07/NDP-ACT-GAID-2025-MARCH-20TH.pdf . Raw copy: `raw/gaid/gaid.pdf`. The NDPA 2023 itself could not be fetched from an allowed host; where the GAID quotes the Act, the quote is shown. A newer NDPC upload (Jan 2026) exists and was not compared.

| Point | What the GAID says (quote) | Where |
|---|---|---|
| Who must register | "keeps or has access to a filing system (whether analogue or digital) for the processing of personal data; and: (a) Processes the personal data of more than Two-Hundred (200) data subjects in six (6) months; or ... (c) Processes personal data as an organisation or a service provider in anyone of the following sectors: ... vi. Financial" | Schedule 7 (Guidance Notice NDPC/HQ/GN/VOL.03/B/24), para 1(1) |
| Fintech tier and fee | "Ultra-High Level (UHL) - the amount payable is N250,000. These are: ... xi. Fintechs." Also "organisations that process personal data of over Five-Thousand (5,000) data subjects in six (6) months are also in in the category of Ultra-High Level (UHL)" | Schedule 7, para 3(1)(a)-(b) |
| Lower tiers | Extra-High: "N100,000", "over One-Thousand (1,000) data subjects but less than Five-Thousand (5,000) within six (6) months". Ordinary-High: "N10,000", "over Two-Hundred (200) data subjects but less than One-Thousand (1000) within six (6) months" | Schedule 7, para 3(1)(c)-(f) |
| Not of major importance | "Traders with less than fifteen (15) employees, or Artisans who do not keep any specific filing system of personal data relating to their customers except routine phone contacts files, receipts data, contact addresses and electronic mail addresses." | Schedule 7, para 4(b) |
| Registration mechanics | "A data controller or a data processor in the category of UHL or EHL shall register once and shall only be required to file CAR annually." OHL "shall renew its registration ... on an annual basis". Changes must be notified "within sixty (60) days" | Art. 9(2)-(4) |
| Compliance Audit Return (CAR) | Entities established before 12 June 2023 file "not later than 31st of March each year"; later entities "not later than fifteen (15) months after its establishment". Late filing: "an administrative penalty, which shall be 50% of the stipulated CAR filing fee". UHL and EHL "shall file CAR through a Data Protection Compliance Organisation (DPCO) licensed by the Commission" | Art. 10(6)-(9), (14) |
| CAR fee (UHL) | Tier A 50,000+ data subjects: N1,000,000; Tier B 25,000-49,999: N750,000; Tier C below 25,000: N500,000 | Schedule 10 |
| DPO | "Section 32 of the NDP Act mandates the designation of a DPO, accordingly, the DPO may be a member of staff of the data controller or data processor, or fulfil the tasks on the basis of a service contract." Contact details must be published and sent to the Commission. For major-importance entities: "designate a Data Protection Officer (DPO)" | Art. 11(1)-(2); see also the obligations list near line 405 of the extracted text |
| Lawful basis | "In line with Section 25 of the NDP Act ... The lawful bases are: a) Consent b) Contractual Obligation c) Legal Obligation d) Vital Interest e) Public Interest f) Legitimate Interest." "the data controller is ultimately responsible for determining the lawful bases" | Art. 16(1)-(3) |
| Breach notification | "a data controller shall, within 72 hours of becoming aware of a breach which is likely to result in a risk to the rights and freedoms of individuals, notify the Commission" (quoting NDPA s.40(2)); affected data subjects must be notified "immediately after becoming aware of the breach" | Art. 33(1), (3) |
| Cross-border transfer | Grounds: "a) Adequacy Decision by the Commission; b) Cross-Border Data Transfer Instrument (CBDTI) approved by the Commission; and c) Other lawful bases." A DPIA is mandatory for "o. Cross-border data transfer" and for "h. Financial services involving the processing of personal data through digital devices"; "A DPIA shall be vetted by a certified DPO duly accredited by the Commission." | Schedule 5 para 1; Art. 45; Art. on DPIA (list items h, o) |
| Retention | Personal data must be "retained for not longer than it is necessary to achieve the lawful bases"; "the retention policy should be consistent with relevant laws"; unneeded residue "should be properly destroyed or irreversibly de-identified". The controller must communicate its retention policy to data subjects | Schedule 1, para 4 |

Implications for CeeLedger (the writer's application, not legal advice):
- If CeeLedger stores personal data of an accountant's clients and their counterparties, it is probably a data processor, or a controller in its own right for its users. A fintech tag and the 200-subject threshold make registration likely. Get Nigerian counsel to confirm the category.
- Tension to resolve in the retention policy: tax records must be kept for six years (NRS 9.2(4), 9.6(5)), while the GAID says data must not be retained longer than necessary and the policy "should be consistent with relevant laws". Document the legal-obligation basis for the six-year ledger retention and purge or de-identify personal data beyond it.
- Foreign cloud regions or foreign sub-processors trigger the cross-border rules and a DPIA.

## 6. ICAN ethics, audit documentation and technology (VERIFIED from ICAN documents; study texts are training material, not pronouncements)

**What an ICAN-trained accountant is taught to expect from records and software:**

| Topic | Quote | Source |
|---|---|---|
| Audit documentation purpose (ISA 230) | "Audit documentation is the record of: (a) audit procedures performed; (b) audit evidence obtained, and (c) conclusion reached." Documentation must be "sufficient to enable an experienced auditor, with no previous connection with the audit to understand: (a) the nature, timing and extent of the audit procedures performed; (b) the results of the audit procedures and the audit evidence obtained, and (c) significant matters" | ICAN 2025 Study Text AAF, 6.3.1: https://icanig.org/ican/assets/docs/pro-study-texts-2025/ICAN%202025%20STUDY%20TEXT%20-%20AAF.pdf |
| Changes after sign-off | The auditor must document "when and by whom the resulting changes to audit documentation were made and who reviewed them." | AAF 6.3 (same URL) |
| Retention | "ISA 230 requires a minimum period of five years from the date of the audit report". Also: "Ownership of the audit documentation rests with the auditor. The working papers do not form part of the accounting records of the client" | AAF 6.3.4 |
| Computer-based working papers | "The review process can be carried out 'remotely', without it being necessary for the review to take place at the client's premises." Advantages include "The risk of errors in processing adjustments (updates, amendments, corrections) is reduced." | AAF 6.3.3 |
| Audit trail in computer systems | "An audit trail refers to the ability of the auditor to trace a transaction through all its processing stages. An audit trail can be provided by a record ('log') of how the computer has processed any transaction. An audit trail may not exist in 'paper form' in an online system, but the computer program should be written so as to generate the audit trail on request for any transaction." | AAF, internal control / IT chapter |
| Service organisations (outsourcing a function to a software provider) | Examinable standard "3402 Assurance Reports on Controls at a Service Organisation"; ISA 402 requires the auditor to understand how the entity uses a service organisation and, where relying on its controls, to test them, "including: obtaining a Type 2 report testing controls at the service organisation" | ICAN 2025 Study Text AAAF, applicable standards and ISA 402 section: https://icanig.org/ican/assets/docs/pro-study-texts-2025/ICAN%202025%20STUDY%20TEXT%20-%20AAAF%20-%20QC.pdf |
| Confidentiality | "The ICAN Code of Conduct applies IESBA's Code of Ethics regarding confidentiality. In both codes the duty of confidentiality is a fundamental principle of professional behaviour that information obtained in the course of professional work should not be disclosed to others or used unless" disclosure is permitted or required by law, or there is a professional duty or right to disclose | AAAF, 3.4.1 |
| Cloud and blockchain | "cloud-based accounting systems (cloud computing); big data analytics; artificial intelligence and robotics; blockchain technology" are listed as technologies impacting audit. Syllabus line: "Discuss audit in a blockchain environment." | AAAF, 16.2 and syllabus list |
| Examinable standards | ISA 230, 402, 500, 315, 540 and "IFAC IESBA Code of Ethics for Professional Accountants" | AAF/AAAF "Applicable Standards" tables |

**ICAN Code of Conduct:** the document is https://icanig.org/documents/PROFESSIONAL_CODE_OF_CONDUCT_AND_GUIDE_FOR_MEMBERS.pdf , title page "PROFESSIONAL CODE OF CONDUCT AND GUIDE FOR MEMBERS Approved 2009". Only the table of contents could be extracted (the scan is poor). Chapter headings include "Custody of Client Assets", "Independence-Assurance Engagements", "Members in Business" and "Enforcement of Ethical Standards". No chapter on technology or outsourcing appears in the contents. Whether a newer ICAN code replaces it is NOT VERIFIED; the 2025 syllabus lists "IESBA Code of Ethics for Professional Accountants" and "ICAN Professional Code of Ethics and Guide for Members" side by side (snippet: https://icanig.org/ican/assets/docs/UPDATED_SYLLABUS_2025_APPENDIX6_No_Highlights.pdf). The body text of the code on technology, outsourcing and reliance on software was not read: NOT VERIFIED.

**Practice review:** the ICAN 2025 syllabus lists "Explain the concepts of quality control and peer review" and ISA 220/230 (https://icanig.org/ican/assets/docs/Professional_Syllabus_2025.pdf, snippet). An ICAN practice-review manual or checklist was not found. NOT VERIFIED what a practice reviewer inspects.

**Export formats (SECONDARY, search snippets only):**
- TaxPro-Max uses Excel templates for some filings: "VAT filing on TaxPro Max requires taxpayers to upload an Excel template containing transaction-level details" (https://vatabout.com/nigeria-vat-compliance-taxpro-max-explained); WHT: "Download Sample Template" (LinkedIn post by a chartered accountant, https://www.linkedin.com/posts/adedayo-adebisi-ca-7a4970186_steps-on-how-to-upload-withholding-tax-wht-activity-7079361217680543744-TySY); CITN: "All documents to be uploaded in PDF format except Notes to the Account which is in excel format." (https://portal.citn.org/firs-taxpromax-solution-filing-requirements-and-procedures/).
- The portal in these sources is FIRS TaxPro-Max; whether the NRS now offers a crypto or VASP template is NOT VERIFIED.
- QuickBooks, Sage and Xero journal import formats: NOT VERIFIED (not researched).

**Still NOT VERIFIED:** ISA 315/540 text on fair value estimates for crypto; CAMA 2020 and NTAA 2025 section text; NDPA 2023 own text (only as the GAID quotes it); full IAS 38 paragraphs; whether the NRS list of approved price aggregators has been published. The chart of accounts (section 7) is a design proposal, not an ICAN-published chart.

## 7. Proposed minimal chart of accounts (design proposal; NOT an ICAN standard)

The tax-driven features below are backed by the NRS circular. The account structure itself is the writer's design and is NOT VERIFIED against ICAN or FRC.

Assets:
- Bank accounts (NGN)
- Exchange or custodian balances: fiat (NGN and USD)
- Stablecoin wallets (USDT/USDC), kept separate by token
- Crypto inventory (IAS 2) or crypto intangible assets (IAS 38), by asset and by lot
- Crypto in transit (between wallets, or awaiting escrow release)
- P2P escrow receivable
- Stamp duty and WHT credit receivable

Liabilities and equity:
- Customer or counterparty payables
- VAT output payable (7.5% on fees, circular 8.1)
- Stamp duty and WHT payable, if acting as a VASP

Income and expense:
- Crypto sales proceeds (inventory trader) and cost of crypto sold
- P2P spread or margin income, recorded separately from fee income
- Trading fees and network or gas fees (expensed, or capitalised into cost where the policy allows; policy choice NOT VERIFIED)
- Staking, mining, airdrop and DeFi income (taxable on receipt at FMV, circular 9.5(4))
- Realised gain or loss on crypto disposal (USD-referenced for tax, per 9.1)
- Unrealised FV gain or loss or impairment (only if the chosen measurement basis requires it)
- Realised and unrealised FX gain or loss on NGN/USD balances (kept separate from crypto price gain; the circular's method excludes the Naira depreciation component from taxable gain)
- Stamp duty expense (embedded in cost base when paid on acquisition, circular 9.3.1)

## 8. Accountant-grade requirements checklist

MUST/SHOULD reflects the strength of the backing. "Design" means the writer's recommendation with no verified authority.

| # | Requirement | Level | Authority |
|---|---|---|---|
| 1 | Per-lot cost tracking with FIFO default and an optional consistently-elected weighted average, with no retrospective switching | MUST | NRS Circular 2026/21, 9.3.3(3) |
| 2 | Store USD value and NGN value for every acquisition and disposal; compute gain in USD, then convert at the CBN/NAFEM rate on the disposal date | MUST | NRS 9.1.1, 9.4(2) |
| 3 | Record the rate used, its source and its timestamp on every transaction. Price source must be an NRS-approved aggregator where one is published; keep the approved-aggregator list as configuration | MUST | NRS 9.2(2) |
| 4 | Where no verifiable price exists, capture the valuation methodology and the evidence of no FMV, and retain for at least 6 years | MUST | NRS 9.2(4), 9.6(5) |
| 5 | Treat token-to-token swaps as disposal plus acquisition at USD FMV on the swap date | MUST | NRS 9.3.2, Illustration 3 |
| 6 | Record staking, mining, airdrop and DeFi receipts as income at FMV on receipt and set the cost base to that value; support the nil-FMV airdrop deferral | MUST | NRS 9.5(4), 9.6 |
| 7 | Do not treat same-owner individual wallet transfers as disposals; do treat company or beneficial-ownership changes as disposals | MUST | NRS 7.2.2 |
| 8 | Separate treatment for stablecoins (gain against pegged fiat; no WHT) | MUST | NRS 9.1.1(2), 9.5(1) |
| 9 | Capture stamp duty (1.5%) and 1% / 10% WHT withheld in tokens as separate lines; WHT credit at the Naira rate on the withholding date | MUST | NRS 6.3, 8.1, 9.1.2 Step 5 |
| 10 | Separate fee lines so 7.5% VAT on service fees can be computed and reported | MUST | NRS 6.2, 8.1 |
| 11 | VA losses netted only against VA gains, with indefinite carry-forward against future VA gains | MUST | NRS 9.4(5)-(7) |
| 12 | Support the accounting basis choice per entity and asset: IAS 2 inventory (including broker-trader fair value less costs to sell), or IAS 38 intangible | MUST | IFRIC agenda decision, June 2019 |
| 13 | Produce the disclosures the IFRIC decision lists (IAS 2 paras 36-39; IAS 38 paras 118-128; IFRS 13 paras 91-99; IAS 10 para 21 post-period price events) as report schedules | SHOULD | IFRIC agenda decision, June 2019 |
| 14 | Keep complete books and records; the NRS penalty for failure is ₦50,000 (company) / ₦10,000 (individual) | MUST | NRS 13.0, 12.1(f); NTAA s.31 text NOT VERIFIED |
| 15 | Retention of at least 6 years, configurable upward | MUST | NRS 9.2(4), 9.6(5) for those records; general CAMA / tax 6-year figure SECONDARY (Mondaq, NOT VERIFIED against statute) |
| 16 | Daily-entry accounting records that show financial position at any time (immutable journal, double entry) | MUST | CAMA 2020 s.374, SECONDARY summary; statute text NOT VERIFIED |
| 17 | Per-transaction evidence pack: source document or exchange statement, on-chain hash or P2P order reference, bank-statement match, rate and rate source | SHOULD | NRS 9.2 and 9.6 evidence duties; ICAN AAF 6.3.1 ISA 230 ("sufficient to enable an experienced auditor, with no previous connection with the audit to understand ... the audit evidence obtained") |
| 18 | Append-only audit trail (who, when, before/after) that can be produced "on request for any transaction"; maker-checker on postings and adjustments; period lock after sign-off with post-lock changes logged as "when and by whom ... and who reviewed them" | MUST (audit trail, change log); SHOULD (maker-checker, period lock) | ICAN AAF IT-controls text on audit trail and AAF 6.3 on post-report changes. Maker-checker and period lock are design, not quoted in ICAN material |
| 19 | Period-end: revaluation or impairment run, cut-off by timestamp (WAT) with timezone handling, wallet and exchange balance reconciliations, bank reconciliation, unmatched-items report | SHOULD | Design, derived from IAS 2 / IAS 38 and the IFRIC disclosure list (IAS 10 para 21 post-period price moves). No ICAN guidance found |
| 20 | Exports: Excel/CSV journals and schedules; journal files for QuickBooks / Sage / Xero; schedules in Excel for TaxPro-Max-style template uploads; PDF working-paper pack | SHOULD | Design. TaxPro-Max Excel-template and PDF practice is SECONDARY (CITN, vatabout.com snippets); QuickBooks/Sage/Xero formats NOT VERIFIED |
| 21 | NDPA 2023 / GAID 2025: documented lawful basis per processing purpose; DPO designated and published; breach notice to NDPC within 72 hours and to data subjects immediately; CBDTI or adequacy plus DPIA for any cross-border transfer; NDPC registration (fintech = UHL tier, N250,000; 200-subject threshold) and annual CAR via a licensed DPCO; retention policy aligned with the six-year tax record rule | MUST | GAID 2025 Schedule 7 paras 1, 3; Art. 9-11, 16, 33, 45; Schedule 5, 10 (primary text, section 5). Legal confirmation still advised |
| 22 | Make the software's outputs reproducible: same inputs yield the same ledger; lot-level drill-down from every balance to source records | SHOULD | Design |
| 23 | Report the NRS circular version and date applied in every tax output, because the Service may replace it | SHOULD | NRS 14.0 |
| 24 | Do not claim ICAN or FRC endorsement | MUST | Section 1: no FRC or ICAN crypto technical pronouncement found (ICAN has exam material only) |
| 25 | Working-paper pack must be exportable so the accountant, not the vendor, holds it; retain at least 5 years for ISA 230 and 6 years for NRS records, so use the longer | SHOULD | ICAN AAF 6.3.4 ("minimum period of five years"; "Ownership of the audit documentation rests with the auditor"); NRS 9.2(4), 9.6(5) |
| 26 | Provide a control report an auditor can use when relying on CeeLedger as a service organisation (documented controls, access logs, change management; ideally an independent Type 2-style report later) | SHOULD | ICAN AAAF on ISA 402 and ISAE 3402 ("obtaining a Type 2 report testing controls at the service organisation") |
| 27 | Tenant-level confidentiality: a firm's client data must not be visible to other firms; disclosure only as the law permits | MUST | ICAN AAAF 3.4.1 confidentiality; NDPA/GAID (section 5) |

## 9. Follow-up to close the gaps

**Closed (by retries):** NDPA/GAID thresholds, fees, DPO, lawful bases, breach, cross-border (section 5); IAS 21 and IFRS 15 summaries (section 2); FRC crypto search (section 1); ICAN exam-answer classification of crypto, ISA 230 documentation, audit trail, service-organisation and confidentiality teaching (sections 2 and 6).

**Still open:**
1. The body text of the current ICAN Code of Ethics (technology, outsourcing, reliance on software) and any ICAN practice-review manual. The only code found is the 2009 edition and only its table of contents was readable. The ICAN technical services department could confirm in minutes.
2. Whether ICAN has issued any crypto technical release, exposure draft or members' notice (none surfaced in search, not proven absent). Try browsing icanig.org news and "technical" pages directly.
3. Full IAS 38 / IAS 21 / IFRS 15 paragraph text and the IFRIC position on stablecoins (needs IFRS login or a licensed copy).
4. NDPA 2023 own text, CAMA 2020 ss.374-375, NTAA 2025 s.31 and Fifth Schedule.
5. The NRS list of approved price aggregators (circular 9.2(2)); NRS VASP reporting or TaxPro-Max crypto template; QuickBooks/Sage/Xero import formats.
