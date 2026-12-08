# NRS filing automation and API: what CeeLedger can and cannot automate

Research date: 2026-12-07. Not legal or tax advice. Needs confirmation by a Nigerian tax professional.

## 0. Method, source grades and limits (read first)

Grades: [P-LOCAL] = primary legal text read in full from files saved earlier in this session (path given). [S-READ] = secondary page I scraped and read directly this session. [S-SNIPPET] = search-result excerpt only (page not read). [S-SUMMARY] = text produced by the WebSearch tool's summariser; NOT guaranteed verbatim, so treat as a lead, not a quote. [PRIOR] = from this session's earlier note /tmp/claude-0/s/443427491454/scratchpad/research/nigeria-fintech-and-tax.md, not re-read this run.

Limits that matter:
- The Firecrawl tool stopped working (quota error) after the first batch of calls. Everything fetched after that failed.
- WebFetch could not resolve nrs.gov.ng, einvoice.nrs.gov.ng, taxsummaries.pwc.com, techcabal.com, lookuptax.com, docs.interswitchgroup.com or blog.taxspire.com (hosts outside the session's allowed network). curl to nrs.gov.ng got a proxy 403. To read these hosts the user must allow them in the session's network settings.
- Result: no live NRS web page (nrs.gov.ng self-service page, TCP, VASP portal) was read this run, except einvoice.nrs.gov.ng (via Firecrawl, 2026-12-07). Claims about those pages are [PRIOR]/[S] and labelled.

Primary local files used:
- Nigeria Tax Administration Act 2025 (NTAA), Official Gazette No. 117, Lagos, 26 June 2025, Vol. 112, Govt Notice No. 24: /tmp/claude-0/s/443427491454/scratchpad/dl/nta/ntaa.md. Header quote: "Federal Republic of Nigeria Official Gazette ... No. 117 Lagos—26th June, 2025". Source URL of this download is not recorded; earlier note lists https://einvoiceappprd.cwg-plc.com/Handlers/PdfStream.ashx?file=Nigeria_Tax_Administration_Act_2025.pdf and https://gazettengr.com/wp-content/uploads/NIGERIA-TAX-ADMINISTRATION-ACT-2025.pdf as candidates. Note: some outlets carry an "edited for 2026" version; section numbers below are from the gazette text I read.
- NRS Information Circular No. 2026/21, "Guidelines on the Taxation of Virtual Assets", published 31 July 2026: /tmp/claude-0/s/443427491454/scratchpad/nrs.md (same text as research/_nrs.md). URL (from earlier note): https://www.nrs.gov.ng/uploads/Guidelines_on_taxation_of_Virtual_Assets_31_7_26_7cd2ef8dab.pdf

## 1. NRS e-filing systems, status, APIs

### 1.1 TaxPro-Max replaced by Rev360 (30 April 2026)
- Source: https://www.legal500.com/intelligence/nigeria/tax/rev360-nrs-deploys-a-new-digital-self-service-administration-system (WTS Blackwoodstone via Legal 500, article date 04 May 2026) [S-READ]. Quote: "The Nigeria Revenue Service (NRS) has officially transitioned from TaxProMax to a new era of tax administration tagged Rev360 effective from 30th April 2026".
- Same source, features: "Mandatory Tax ID inclusion ... The platform now requires the use of a Tax ID for all system processes and filings, with the Tax Identification Number (TIN) being gradually phased out"; "Multi-Currency Support"; "Expanded Tax Accounts ... specific credits for virtual assets"; "Offline Filing Options ... taxpayers can download Excel forms ... to populate detailed schedules and breakdowns offline before uploading them for submission"; "Automated Support Ecosystem ... AI chatbot ... internal ticketing system". The article's workflow text is about company-style filing (asset schedule, CIT withholding credits). It lists NO API.
- Source: https://blog.taxspire.com/rev360-login-after-taxpro-max/ (TaxSpire, published 9 Nov 2026, modified 17 Nov 2026; commercial vendor, "not official NRS guidance") [S-READ]. Quotes: "NRS launched Rev360 on 30 April 2026 as the replacement for TaxPro Max, with a phased rollout."; "The NRS said the transition would begin with medium and emerging taxpayers."; "NRS has not announced a date for switching TaxPro Max off."; "The official portal is selfservice.nrs.gov.ng."; "You sign in through 'Continue with NRS SSO'". It also cites NRS "press release of 21 April 2026" and the NRS Self-Service Portal page https://www.nrs.gov.ng/taxpayer-services/self-service-portal (not read by me).
- Legacy portal still online: https://taxpromax.firs.gov.ng/ returned a live TaxPro Max login/registration page in a search result today [S-SNIPPET]. Whether it still accepts filings: NOT VERIFIED.

### 1.2 Does Rev360 (or TaxPro Max) expose a public or partner API?
- No evidence found. The Legal 500 and TaxSpire descriptions of Rev360 (web form or Excel upload, chatbot, ledger) mention no API, developer portal or partner access. A search for Rev360 API / third-party integration returned nothing Nigeria-specific [S-SUMMARY]. Verdict: NOT VERIFIED that one exists; treat as "none public". Previous note [PRIOR] reached the same conclusion.
- How a third party would get access: NOT VERIFIED (no published process). Only plausible route is a written request to NRS (enquiries address in the VA Circular: enquiries@nrs.gov.ng, Tax Policy and Advisory Department, Plot 1241, Kur Mohammed Avenue, Abuja) [P-LOCAL, nrs.md para 15.0] or, for tax-ID services, the departments in 5.2.
- Legal hook for NRS automation: NTAA s.71(1): "A relevant tax authority may deploy technology to automate tax administration processes including tax assessment, collection, accounting and information gathering." [P-LOCAL]. NTAA s.34(3): "A tax return in the approved form completed and submitted electronically by a taxable person is a self-assessment notwithstanding that – (a) the form contains pre-entered information supplied by the tax authority". [P-LOCAL]. These permit NRS-side pre-fill; they do not create a third-party API.

### 1.3 E-invoicing: NRS Merchant Buyer Solution (MBS) / Electronic Fiscal System (EFS)
- Legal basis: NTAA s.23(1): "Where the Service deploys an Electronic Fiscal System (EFS), any person making a taxable supply shall use the EFS for recording and reporting all supplies." [P-LOCAL]. Penalty s.104 exists for failing to use it (heading only read).
- Status/dates: https://orbitax.com/news/country/article/Nigeria-announces-implementati_f4df5f0c-1693-11f1-ba00-4631098e87d4 (undated snippet) [S-SNIPPET]: "NRS' Electronic Fiscal System, also known as the Merchant Buyer Solution (MBS), officially went live on August 1, 2025, for large taxpayers, with the effective implementation extended to November 1, 2025". Legal 500/WTS (4 May 2026) says e-invoicing was being introduced "for Medium and Emerging Taxpayers" [S-READ]. Phase dates for medium/emerging: NOT VERIFIED.
- Official portal read today: https://einvoice.nrs.gov.ng/login (Firecrawl scrape, 2026-12-07) [S-READ, official]. Menu items and quotes: "Retrieve Integration Credentials"; "Become a Service Provider"; "Search Approved Service Providers" (https://www.mbs.gov.ng/service-providers-directory); "Developer's Community" (https://communitxy.nrsmbs.com/); "Standards Adopted"; "You must be enabled for e-invoicing to access your account". No endpoint list or spec text was visible on the pages I could read.
- API style: https://www.agilebridgetechnologies.com/blog/nrs-e-invoicing-in-nigeria-phases-deadlines-and-what-your-business-must-do (vendor blog, undated) [S-SNIPPET]: "Your NRS-accredited APP or SI sends the invoice to the MBS using RESTful APIs." and "a business invoice only counts as a valid tax document once the Nigeria Revenue Service has validated it and issued an Invoice Reference Number (IRN) and QR code." Access is therefore via accredited System Integrators (SI) and Access Point Providers (APP), accredited by NRS with NITDA (e.g. https://allafrica.com/stories/202601070349.html "Nrs, Nitda Okay Pillarcraft As System Integrator", Jan 2026 [S-SNIPPET title only]). NITDA guideline: https://nitda.gov.ng/wp-content/uploads/2026/03/NATIONAL-REGULATORY-GUIDELINE-FOR-ELECTRONIC-INVOICING-IN-NIGERIA-2025-Updated.pdf (not read; accreditation criteria NOT VERIFIED).
- Payload format: UBL, JSON vs XML unresolved in sources [S-SUMMARY]. Unofficial implementation docs: https://docs.interswitchgroup.com/docs/nrs-e-invoicing (Interswitch, third party; not read). Do not guess endpoints; they are not recorded here.
- Scope: invoices only (B2B/B2G supply records, IRN, QR). The MBS is not a personal income tax, capital gains or crypto-return channel. Nothing found says it accepts any return. Useful to CeeLedger only if it later issues invoices for SME users.

## 2. Who receives which return

Statute: NTAA 2025 s.3 "Jurisdiction of tax authorities" [P-LOCAL, gazette text]:
- s.3(1)(a): the NRS "shall ... have exclusive responsibility to administer taxes: (i) on companies, (ii) on persons employed in the Nigerian Army, the Nigerian Navy, the Nigerian Air Force, the Nigeria Police Force, other than in a civilian capacity, (iii) on officers of the Nigerian Foreign Service, (iv) on non-resident persons who derive profit or income from Nigeria ... and (v) ... value added tax ...".
- s.3(2): "The relevant tax authority in a State or the Federal Capital Territory, shall under to the First Schedule to this Act, be responsible for – (a) the administration of taxes for resident individuals in respect of – (i) imposition of tax on income, profits or gains, ... (v) ascertainment of chargeable gains, (vi) rates of tax, subject to subsection (1) (a) (ii) - (iv) of this section."
- s.13(1): "A return of income shall be filed, in the prescribed form, with the relevant tax authority in each year of assessment and without notice or demand, by (a) every taxable person whether or not liable to pay tax; and (b) non-resident persons liable to pay tax in Nigeria".
- Definition: ""Relevant tax authority" means Nigeria Revenue Service, the Internal Revenue Service of a State or the Federal Capital Territory in Nigeria".
- s.11(1): companies "shall file a self-assessment return with the Service". s.14(1): employer PAYE return "with the relevant tax authority ... not later than 31st January".
- Conclusion (high confidence on the text): a resident individual's annual return, including crypto gains and income (chargeable gains are expressly in s.3(2)(a)(v)), goes to the STATE (or FCT) internal revenue service, not the NRS. Exceptions routed to NRS: military/police (non-civilian), Foreign Service, non-residents. NRS also gets companies and VAT. s.3(3) lets one authority delegate to another by agreement, so a state could delegate to NRS; none found.
- Secondary corroboration: https://www.kuda.com/blog/how-to-file-personal-income-tax-returns-nigeria/ and a Lagos source say PIT goes to the state IRS (e.g. LIRS eTax at https://etax.lirs.net) [S-SUMMARY, 2026-04].
- Open point: the NRS VA Circular (para 6.1.1(4)) says individuals "shall declare such income in their annual income tax returns ... prescribed by the relevant tax authority" [P-LOCAL] without saying which; Rev360 is the NRS portal. Whether any state uses Rev360 or a state portal accepts a VA schedule: NOT VERIFIED.
- VASP returns (NTAA s.25) go to the "relevant tax authority"; VASPs are companies so in practice NRS (see 7).

## 3. Official tax calculator and whether it has an API

- Found: a Presidential Fiscal Policy and Tax Reforms Committee PIT calculator at https://fiscalreforms.ng/index.php/pit-calculator/ [S-SUMMARY from https://www.arise.tv/tinubu-urges-nigerians-to-use-new-tax-calculator-ahead-of-january-2026-reforms-2 and https://www.premiumtimesng.com/news/more-news/816059-nigerian-government-launches-personal-income-tax-calculator-to-drive-transparency.html; pages not read; launch date NOT VERIFIED]. The summary notes the site "still labels the new structure as 'proposed'". It is a web form; an API is NOT VERIFIED (none mentioned).
- NRS calculator: none found. LIRS or other state calculator: none found [S-SUMMARY]. TaxSpire offers an unofficial estimator (not official).
- Consequence: do not call any website as "the official engine"; CeeLedger must compute itself from the Nigeria Tax Act and publish its rules version, using NRS Circular 2026/21 illustrations as golden tests (already in the P1 plan).

## 4. Legal route for a vendor or accountant to submit for a taxpayer

NTAA s.33 "Accreditation of Tax Agents" [P-LOCAL]:
- s.33(1): "a taxpayer may either represent itself or be represented by a tax agent accredited by the relevant tax authority."
- s.33(2): "The requirements for accreditation shall be set out by the relevant tax authority."
- s.33(3): "No return shall be deemed as duly filed except filed by the taxpayer or an accredited tax agent on behalf of the taxpayer."
- s.33(4): returns carry a declaration; for an agent "that he has exercised appropriate technical competence, and applied the highest standard of ethics and professional conduct."
- Definition: ""Tax Agent" means any person acknowledged and duly certified by a professional body in Nigeria to represent the taxable person".
- s.32: a return furnished by or on behalf of a person is deemed furnished by that person, "and any person signing such return ... shall be deemed to be duly authorised and cognisant of all matters contained in the return". s.11(6)(b): a company's paid agent "shall be an accredited tax agent".
- Reading: "person ... certified by a professional body" points to individuals (e.g. CITN/ICAN members) [S-SUMMARY, Mondaq/SimmonsCooper, Feb 2026: https://www.mondaq.com/nigeria/tax-authorities/1741550/the-role-of-accredited-tax-agents-under-the-nigeria-tax-administration-act-2025]. A software company is not itself a "tax agent". Accreditation criteria, forms and fees: NOT VERIFIED (not published in anything I could read).
- Portal for consultants: a "Tax Consultant Portal" at tcp.nrs.gov.ng is listed on the NRS homepage per [PRIOR]; not re-verified. TaxSpire says it registers "on Rev360 as your NRS consultant and, once you authorise us by your Tax ID, take care of your registration and filing" [S-READ, 2026-11]: shows a delegation-by-Tax-ID model exists commercially; the technical/legal mechanics are NOT VERIFIED.
- Authorisation letters / POA, state-level agent rules (LIRS etc.): NOT VERIFIED.
- Software licensing: no licence or registration for tax-preparation software found. Only e-invoicing has an accreditation regime (SI/APP, 1.3). Do not assume none; ask counsel.
- Data protection duty on tax data: NTAA s.120 "Unauthorised disclosure" exists (heading only read) plus NDPA/GAID obligations [PRIOR].

## 5. TIN verification and NIN/TIN harmonisation

- Law: NTAA s.4 (register, obtain "Tax ID"), s.7(5) "A taxable person having a valid Tax ID shall not apply for, or be issued with another Tax ID", s.7(6) report multiple Tax IDs "for unification", s.8(1)(a) Tax ID "stated on a return", s.8(2) banks etc. "shall make the provision of a tax ID precondition for opening any account" [P-LOCAL].
- Change: NIN is the Tax ID for individuals, CAC/RC for companies. Quotes from search summaries [S-SUMMARY]: "the NIN issued by the National Identity Management Commission had automatically become the Tax Identification Number (TIN) for individual Nigerians" (https://nairametrics.com/2025/12/23/firs-says-nin-is-now-automatically-tax-id-for-nigerians/); and a May 2026 NRS/JRB notice (https://thenigerialawyer.com/new-tax-id-now-mandatory-nrs-jrb-say-reform-will-harmonise-taxpayer-records-replace-tin-validation-api/ ; https://nairametrics.com/2026/05/18/nrs-introduces-unified-tax-id-system-for-all-taxable-persons-in-nigeria/): the new Tax ID system "will replace the existing Tax Identification Number (TIN) Validation API currently being used by Ministries, Departments, and Agencies". TaxSpire [S-READ]: "For companies, it is tied to the RC number, and for individuals, to the NIN."
- API exists: yes for institutions, per above. Access routes per the same summary: for individuals and business names, the JRB's Standardisation and Modernisation Department; for corporate entities, the NRS Tax Automation Department. Endpoints, onboarding, eligibility (is a private app a permitted user?), cutover deadline: NOT VERIFIED. Do not assume an app like CeeLedger qualifies; it is a request to make.
- Interim: earlier note says Mono offers a TIN lookup (docs.mono.co lookup overview, 3 Aug 2026) [PRIOR]; given the TIN API replacement, confirm what it now returns.
- Privacy: an individual's Tax ID is their NIN. Treat as high-sensitivity PII (store encrypted, mask in UI, collect only for pack pre-fill).

## 6. Deadlines and penalties for individuals

Deadline:
- NTAA s.13 (individual return) states NO calendar due date [P-LOCAL]. s.34(1): "on or before the due date". s.14(1): employer returns by 31 January. s.14(3): employees file "an annual return of income from all sources". s.15: authorities may issue simplified-return guidelines for low-income/informal earners.
- NRS web pages say 31 March for employed individuals (self-employed: six months after accounting year end) [PRIOR; https://www.nrs.gov.ng/tax-information/individual-income-tax, not re-read].
- Practice in the 2026 season (2025 income): 31 March nominal deadline, extended by LIRS to 14 April (https://allafrica.com/stories/202603310343.html) and reportedly to 21 April (https://nairametrics.com/2026/04/11/lirs-extends-income-tax-filing-deadline-to-april-21/); FCT-IRS to 30 April [PRIOR]. [S-SUMMARY; titles seen, pages not read.] The 2027 date for 2026 income is NOT VERIFIED; build the calendar as "31 March default, per-state override".
- Individuals' income base: s.13(2)(b) "the amount of income from every source for the year preceding the year of assessment", with evidence of payment, and for business income an audited or attested statement of accounts [P-LOCAL].

Penalties (all [P-LOCAL] NTAA unless noted):
- s.101 failure to file or "knowingly files incomplete or inaccurate returns": "N100,000.00 in the first month ... and N50,000.00 for each subsequent month".
- s.100 failure to register: N50,000 first month, N25,000 each later month.
- s.102 failure to keep books: N10,000 for a person other than a company; N50,000 for a company.
- s.65(1): unpaid tax within the prescribed period: "a sum equal to ten percent of the amount of the tax payable shall be added", plus naira interest "at the prevailing monetary policy rate of the Central Bank of Nigeria plus spread".
- s.34(5)-(6): under-declared tax is payable "from the due date of the returns" with penalty and interest.
- s.31(5): keep records "not less than six years after the year of assessment".
- Same figures are repeated in NRS Circular 2026/21 para 13.0 [P-LOCAL]. State authorities may add their own administrative penalties: NOT VERIFIED.

## 7. Duties on digital-asset platforms (VASPs)

Law [P-LOCAL]:
- NTAA s.25(1)-(2): a VASP "shall ... submit to the relevant tax authority" monthly returns containing: description of the service; "the date of the transaction"; "the type and value of the virtual assets involved"; "the sales value"; "the name, address, telephone number, email address and Tax ID of the customer including the national identification number of the customer if he is an individual"; counterparty name, address, phone, email; other prescribed particulars. s.25(3): the authority may request more "in a prescribed form". (The gazette text skips item (f); the content of (f) is NOT VERIFIED.)
- s.79 and Fifth Schedule para 5: VASPs must "report any large or suspicious transactions ... to the Service and the NFIU"; "provide periodic reports of customer transactions to the Service, including but not limited to, exchange, sale, or transfer of virtual assets"; "maintain records ... for at least seven years". Para 1: anyone "engaging in virtual assets related activities, including the exchange, trading, custody, or issuance" registers as a VASP for tax. Para 6: collect "personal identification details (name, address, national ID, etc.)".
- s.109 penalty: N10,000,000 first month of default, plus N1,000,000 per subsequent month, or licence suspension by SEC.
- Circular 2026/21 para 12.1: VASPs must deduct tax, collect stamp duty, charge VAT, remit, "submit all returns provided in sections 11, 22, 25, 28 ..." and keep records [P-LOCAL].

Portal and format:
- NRS/JRB notice reported 2026-11: register by 30 November 2026 at VASP.nrs.gov.ng/register and "complete integration with the VASP Tax Portal by 31 December 2026" [S-SUMMARY; https://www.arise.tv/nrs-jrb-introduce-mandatory-registration-for-crypto-operators-set-november-30-deadline/ ; https://www.legit.ng/business-economy/economy/1742468-nrs-crypto-firms-traders-november-30-deadline-submit-tax-registration/ ; https://innovation-village.com/nigeria-revenue-service-sets-november-30-deadline-for-crypto-firms-to-register-on-new-tax-portal/ ]. Reported: integration "will enable transaction reporting, tax assessment and the remittance of applicable taxes collected in digital tokens"; registration is not a licence; individuals holding or trading for personal purposes are exempt; contact vasp-support@nrs.gov.ng. The primary notice was not read.
- Data format/schema: NOT PUBLISHED in anything found ("The notice does not publish technical specifications" [S-SUMMARY]). The statutory field list in s.25(2) is the only known content spec.
- CARF alignment: no source links Nigeria's portal or s.25 to the OECD Crypto-Asset Reporting Framework schema; NOT VERIFIED. s.25's fields resemble CARF-type data (customer ID, transaction type, value) but that is my observation, not a sourced statement. Whether Nigeria has committed to CARF exchange: NOT VERIFIED.
- Does this apply to CeeLedger? s.25 says "services related to the exchange, custody or management of virtual assets". A pure bookkeeping tool that never holds keys or moves assets is probably outside, but "management" is wide and the product family includes CeeSwap/CeePay/CeeGift (per summary doc). Needs counsel (already P0 item 2 in the plan).
- Useful consequence: NRS will receive per-customer transaction data from registered VASPs including NIN; an individual's own records can be cross-checked. Reconciliation to exchange statements is a core feature.

## 8. What CeeLedger can do (assessment)

| Capability | Technically | Legally | Verdict |
|---|---|---|---|
| Compute gains/income (USD-referenced, progressive bands, WHT credit) | Yes | Yes, as an informational tool | Do now |
| Generate a filing pack (PDF summary + XLSX/CSV schedules + evidence index) | Yes | Yes. s.31 books must be "consistent with the format that may be prescribed" (format not yet found) | Do now |
| Pre-fill inside Rev360 or a state portal | No public API; no template spec for VA found | n/a | Not possible today |
| Pre-fill CeeLedger's own forms; Tax ID field masked | Yes | NDPA duties | Do now |
| Assisted submission: user copies/uploads the pack into the portal themselves | Yes (guided steps, screenshots, per-state links) | Taxpayer files personally under s.33(1); fine | Do now |
| Hand-off to an accredited tax agent (agent gets read-only workspace, signs s.33(4) declaration) | Yes | Yes, if the agent is accredited; CeeLedger is a tool, not the agent | Do now, via partner firms |
| Direct submission by CeeLedger as the filer | No API | s.33(3): only taxpayer or accredited agent can validly file; vendor not a "tax agent" | Not possible; do not build |
| Scripted portal login with user credentials (automation of Rev360/state sites) | Technically fragile | Credential sharing and portal terms: NOT VERIFIED; OTP goes to registered email | Do not do |
| Tax ID verification | Via institution-grade NRS/JRB API only | Access eligibility NOT VERIFIED | Apply; interim: format check only |
| Official calculator integration | Web form only, no API found | n/a | Do not depend |
| E-invoice submission (MBS) | Only through accredited SI/APP | Accreditation by NRS/NITDA | Out of scope unless SME invoicing is added |
| VASP s.25 reporting | Portal integration spec unpublished | Only if CeeLedger is a VASP | Out of scope; flag to counsel |

## 9. Recommended phased integration plan

Phase 1 (now, no NRS dependency)
- Filing pack: per-year pack with income categories matching Circular 2026/21 (gains, staking/airdrop/DeFi income at receipt, WHT and stamp-duty credits), CBN rate and price source recorded per line, rules version and "last reviewed" date. XLSX plus CSV plus PDF.
- Receiving-authority selector: user chooses state of residence (or FCT) / "military, police, foreign service, non-resident -> NRS"; show the right portal link and deadline. Seed with LIRS (etax.lirs.net) and NRS Rev360 (selfservice.nrs.gov.ng); verify each state portal before listing.
- Deadline engine: default 31 March (flag as default), per-state override with source and date; extension banner. Penalty exposure shown as an estimate using s.100-s.102 and s.65.
- Assisted submission: step-by-step guide plus a "ready-to-enter values" view so the user keys or uploads into the portal.
- Copy: "Informational tool, not a filing channel; not an accredited tax agent" on every export.

Phase 2 (accountant channel)
- Accountant role for an accredited agent: read-only scopes, sign-off checks, agent attestation text mirroring s.33(4), record of the agent's accreditation number (entered by the agent; verified by hand).
- Partner with a few CITN/ICAN-certified firms to file from the pack; CeeLedger takes no filing role.

Phase 3 (apply for access; parallel to Phase 1-2)
- Write to NRS Tax Automation Department and JRB Standardisation and Modernisation Department for Tax ID API access and onboarding terms; write to enquiries@nrs.gov.ng asking whether a Rev360 partner API or published VA/individual import template exists and what accreditation a software vendor needs; ask the target state IRSs the same. Record answers and dates.
- Counsel review: VASP status (s.25, Fifth Schedule), NDPA data-controller status, handling of NIN as Tax ID.

Phase 4 (only if NRS or states publish a spec)
- Build a submission connector behind an accredited agent of record (the agent files; CeeLedger transmits the agent-approved payload), sandbox first, idempotent submissions, immutable audit log, receipt capture (filing receipt, TCC). Direct taxpayer-credential delegation only if NRS publishes an OAuth-style delegation.
- If SME invoicing is added: integrate with an accredited APP rather than seeking accreditation.

## 10. Not verified / next steps

- Any Rev360 API, developer portal, partner programme, or import schema for individual or VA schedules.
- Accreditation criteria for tax agents (NRS TCP and state level), POA/authorisation-letter rules.
- Tax ID validation API endpoints, eligibility for private apps, migration deadline.
- Date and legal basis of the official 31 March individual deadline for 2026 income; per-state rules.
- VASP Tax Portal technical spec, report format, CARF alignment; primary text of the 23 Nov 2026 notice.
- Whether TaxPro Max is still accepting filings.
- MBS API specification (endpoints, auth, JSON vs XML), NITDA accreditation criteria.
- fiscalreforms.ng calculator launch date, current content, and any API.
- Remaining hosts not yet readable: selfservice.nrs.gov.ng, vasp.nrs.gov.ng, taxid.nrs.gov.ng, mbs.gov.ng, communitxy.nrsmbs.com, etax.lirs.net, fiscalreforms.ng. The page bodies on nrs.gov.ng and einvoice.nrs.gov.ng are rendered by JavaScript (see section 11), so a browser-capable fetch or the NRS PDFs on /page/tax-guides-and-manuals are needed.

## 11. Retry on 2026-12-07 (curl via session proxy, plus Treg web.extract)

Method: curl to nrs.gov.ng and einvoice.nrs.gov.ng (HTTP 200 but some requests hit intermittent proxy 403 and a bot-check redirect to validate.perfdrive.com, which is not allowed), then Treg `treg.web.extract` (about $0.001 per page, 6 calls, under the $0.05 cap) via the crawl4ai and linkup providers. Downloads are in /tmp/claude-0/s/443427491454/scratchpad/research/phase2/raw/ (one directory per page: a1-a3, n_*, e_*, sm, js, js2, r1). Untrusted data; text extracted with `python -I`. I did not call any NRS internal endpoint: one probe of a front-end route was blocked by the permission system and I stopped.

What was read:
- NRS sitemap (https://www.nrs.gov.ng/sitemap.xml, 65 URLs, lastmod 2026-12-07). Content pages include /page/self-service-portal, /page/tax-consultants-portal, /page/individual-income-tax, /page/filing-and-payment-deadlines (lastmod 2025-12-07), /page/taxpayer-validation, /page/get-a-tax-id, /page/e-invoice, /page/tax-guides-and-manuals (lastmod 2026-08-31). The old paths cited in [PRIOR] (/taxpayer-services/self-service-portal, /tax-information/individual-income-tax, /compliance/filing-and-payment-deadlines) now return a "This page doesn't exist" shell, so those [PRIOR] page claims could not be re-verified.
- https://www.nrs.gov.ng/digital-services [S-READ, official, 2026-12-07]. Quotes: "Self Service Registration - Register as a taxpayer on Rev360 without visiting a tax office."; "Online Tax Filing - File your tax returns online through the Rev360 self-service portal."; "Tax ID Retrieval and Validation - Retrieve your Tax ID or confirm that a Tax ID is valid."; "Online Transaction Reporting - Report taxable transactions online."; "Online Statutory Information Returns - Submit statutory information returns online."; "Single Touch Point (Import and Export Activities) ... Link coming soon". Every service is a web service; the page lists no API, developer portal or partner programme.
- https://www.nrs.gov.ng/page/taxpayer-validation [S-READ, official, 2026-12-07]. Quote: "Enter Tax ID/TIN"; "Enter Access Code"; "Submit"; "Enter a Tax ID on the left and click 'Submit' to display their registration information." This is a human web form that needs an access code. It is not a documented API. It confirms the Tax ID is checkable by an authorised party only.
- NRS front-end JavaScript (served files under https://www.nrs.gov.ng/_next/static/chunks/) links to https://vasp.nrs.gov.ng/register, https://vasp.nrs.gov.ng/portal and https://taxid.nrs.gov.ng, with the text "vasp-support@nrs.gov.ng ... or visit the Tax ID portal at taxid.nrs.gov.ng". This corroborates the VASP portal and Tax ID portal URLs. Nothing in it states a report format.
- https://einvoice.nrs.gov.ng/ pages: static HTML is an empty single-page-app shell (3,443 bytes) and Treg returned only the tagline "A simplified solution for merchants and buyers to manage transactions, track payments, and automate invoicing". The service-provider, standards and FAQ pages could not be read, so MBS endpoints, auth and JSON-vs-XML stay NOT VERIFIED. The 2026-12-07 Firecrawl read of the menu (section 1.3) remains the only official MBS text.

What stays NOT VERIFIED after the retry (no change to the verdicts above):
- Any Rev360 API or partner programme: the official digital-services page lists only web services; absence of a published API is consistent, but the Rev360 pages themselves (selfservice.nrs.gov.ng) were not readable.
- Tax ID API notice (May 2026): primary notice not found; still only [S-SUMMARY] press reports. The official validation page needs an access code.
- 2027 individual deadline, VASP report format and CARF, tax-agent accreditation criteria: the pages that would state them (/page/filing-and-payment-deadlines, /page/tax-consultants-portal, /page/individual-income-tax, /page/tax-guides-and-manuals, VASP portal) load their text by JavaScript and returned empty bodies to curl and Treg.
- Suggested next step: fetch the PDFs linked from /page/tax-guides-and-manuals and the 23 Nov 2026 VASP notice with a JavaScript-capable browser, or ask the user to paste the page text or allow a headless browser.

## 12. Second retry on 2026-12-07 (Treg litescrape browser fetch, plus curl of one NRS PDF)

Method: `litescrape.web.fetch.post` with engine "browser", about $0.00015 per page, 7 calls. Results:
- https://www.nrs.gov.ng/taxpayer-services/self-service-portal and https://www.nrs.gov.ng/taxpayer-services/tax-consultants-portal rendered, but both are placeholder pages [S-READ, official, 2026-12-07 22:5x UTC]. Quote on each: "COMING SOON # Something Great is On Its Way! We're working hard behind the scenes to bring you a brand new experience." So NRS publishes NO descriptive text on its own site for the Rev360 self-service portal or for tax-consultant (agent) accreditation as of today. This overrides the [PRIOR] claim that these pages describe Rev360 or a "Tax Consultant Portal at tcp.nrs.gov.ng": that URL is NOT VERIFIED.
- https://www.nrs.gov.ng/compliance/filing-and-payment-deadlines, /vasp, /tax-information/individual-income-tax, /taxpayer-services/e-invoice and /taxpayer-services/tax-guides-and-manuals each returned the site's bot-protection page ("Radware Captcha Page ... your activity and behavior on this site made us think that you are a bot"). I stopped: getting past it would mean solving the CAPTCHA or rotating networks, which is not mine to do. These five pages therefore stay unread. A person can open them in a normal browser and paste the text, or NRS can allow the fetch.
- NRS Information Circular No. 2026/03, "Clarification on Ascertainment of Chargeable Gains", publication date 29 June 2026 (PDF downloaded by curl, 227 KB, saved in raw/pdf1/; URL https://www.nrs.gov.ng/uploads/INFORMATION_CIRCULAR_ON_CLARIFICATION_ON_ASCERTAINMENT_OF_CHARGEABLE_GAINS_30_05_2026_revised_165e2ffae7.pdf) [P, official, read in full via pdftotext]. Quotes:
  - "digital or virtual assets" are listed among chargeable assets (para 3.0).
  - "In the case of individuals, such gains will be included as part of chargeable income and taxed at the applicable rates band specified under the Fourth Schedule." (para 8.1)
  - "The gains accruing in 2025 is taxed at 10% on actual year basis in line with CGTA." and "Chargeable gains accruing in 2026 will be included in the income tax returns and charged at the applicable rate and filed on Preceding Year Basis (PYB)" (para 8.2): gains made in 2026 are declared in the return filed in 2027.
  - "chargeable gains accruing on or after 1 January 2026 shall be assessed and filed together with the company's corporate income tax returns." (para 10.0, companies only).
  - The circular says nothing on which authority receives an individual's return, on agents, on APIs or on due dates. It confirms the NTAA-based reading in section 2 only by silence.
- Still NOT VERIFIED after this retry: any Rev360 API or partner programme; the Tax ID API notice (primary); the 2027 individual deadline from an NRS page; VASP report schema and CARF; agent accreditation criteria; MBS endpoints.
