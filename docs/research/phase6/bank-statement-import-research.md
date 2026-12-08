# Phase 6 research: bank statement import and bank-to-crypto matching

Researched 2026-12-08. Evidence only; no code was changed.

Labels: **VERIFIED** = read in a primary or clearly authoritative source (official page, statute text, PyPI metadata, source code). **SECONDARY** = blog, news, forum, aggregator, or a search-engine paraphrase of a page I did not open myself. **UNVERIFIED** = inference or general engineering knowledge, no source read.

Method notes. WebFetch and the shell could not reach most hosts (only pypi.org). Page text was read through a Treg scraper (crawl4ai) and PyPI JSON. Firecrawl was out of credits. Several official bank pages could not be read at all; where that is true the section says so rather than guessing.

## 0. Repo state (read-only observation)

`app/backend/ledger/statements.py` and `tests/test_statements.py` already exist. They read CSV/XLSX/PDF into rows, sniff type by magic bytes, cap size (10 MB, 20,000 rows, 300 PDF pages, 60 MB unpacked xlsx), take a PDF password, fall back to text-position tables, parse bracket and Dr/Cr amounts, Excel serial dates, and flag running-balance breaks. `requirements.txt` already lists `openpyxl>=3.1,<4`, `defusedxml>=0.7`, `pdfplumber>=0.11`. The recommendations below are therefore gap-checks against that module, not a greenfield design. Gaps found are marked **[GAP]**.

## 1. Statement formats from Nigerian banks and money apps

### 1.1 What I could actually find

| Provider | Export formats (evidence) | Columns / layout (evidence) | Password (evidence) |
|---|---|---|---|
| GTBank | Internet banking: My Account > Account Statement, choose account and period, Generate, then export as stamped/signed PDF or Excel; emailed statement goes to the email profiled on the account. SECONDARY (search-engine paraphrase of https://gtbank.com/help-centre; I could not open the page). | Excel export read by the open-source `ng-bank-parser` gem with headers `Trans Date`, `Reference`, `Debit`, `Credit`, `Balance`, `Remarks`; debit and credit are separate columns; date parsed as `%d-%b-%Y`. VERIFIED as code, but the code is 2015-2018: https://raw.githubusercontent.com/devcenter-square/ng-bank-parser/dev/lib/ng-bank-parser/parsers/gtb-excel-parser/helpers.rb . The same code treats a legacy `.xls` as an **HTML table** (`table#dgtrans`, columns by position: date, ref, (3rd unknown), debit, credit, balance, remarks). | None found. A third-party converter says the GTBank Excel export "does not normally require a PDF password" (SECONDARY, https://taxfetchindia.com/tools/bank-statement/gtbank-nigeria-bank-statement-analyzer). |
| UBA | PDF parsed by `ng-bank-parser` (README lists `uba`: pdf). UBA Ghana's notification service can email a PDF or Excel statement: SECONDARY, Ghana not Nigeria (https://www.ubaghana.com/?p=131). | PDF text starts with "Statement of Transactions", lines "Start Date:", "End Date:", "Account Number:", "Currency"; table headers `Date`, `Description`, `Chq. No`, `Val Date`, `Debit`, `Credit`, `Balance`; transaction date string is 10 characters. VERIFIED as code (era 2015-2018): https://raw.githubusercontent.com/devcenter-square/ng-bank-parser/dev/lib/ng-bank-parser/parsers/uba-pdf-parser/constants.rb | None found. |
| First Bank | PDF (README lists `firstbank`). | Header lines "Account No:", "Account Name:", "For the Period of:"; dates like `dd-Mon-yy` (regex `\d\d-[a-zA-Z]{3}-\d\d`), period parsed `%d-%b-%Y`; columns split on runs of 2+ spaces (text layout, no ruling lines); parser drops rows "Balance B/F", "END OF STATEMENT" and lines starting "Page". VERIFIED as code (old): https://raw.githubusercontent.com/devcenter-square/ng-bank-parser/dev/lib/ng-bank-parser/parsers/firstbank-pdf-parser/helpers.rb | The gem unlocks encrypted PDFs given a user-supplied password; it states no convention. |
| Access Bank | PDF (parser exists in the repo though not in the README list). | Single `Amount` column, not separate debit/credit: the parser infers credit or debit from whether the running balance rose. Header row starts with `Date`; row cells: date, (second date column, unnamed), description, optional reference, amount, balance; date `dd-Mon-yy`; statement range `dd/mm/yyyy`; ref sometimes absent (5 vs 6 cells). VERIFIED as code (old): https://raw.githubusercontent.com/devcenter-square/ng-bank-parser/dev/lib/ng-bank-parser/parsers/accessbank-pdf-parser/helpers.rb | None found. |
| Kuda | PDF or Excel, requested in app (profile > Statements & Reports > timeframe and format > Get), **sent to the email linked to the account**; a "signed statement" option can also go to an extra email address; Spend Account, Savings Pocket, or both. VERIFIED: https://help.kuda.com/en/articles/8947801-get-your-account-statement | No column list published on that page. | Page does not mention a password. |
| Moniepoint | Business app/dashboard: PDF or Excel; **Standard** vs **Extended** statement. Extended adds charges, commissions, source and destination information. Also "Daily Business Summary" (gross, net, charges, transfers per day). VERIFIED: https://moniepoint.com/blog/account-statement-export-made-easier . A support page also lists CSV (SECONDARY, search snippet of https://support.moniepoint.com/topics/how-do-i-download-my-statement-of-account-155). | Column names not published in what I read. | Not mentioned. |
| OPay | Third-party guides describe either an in-app emailed statement (menu > statement > period > email > PIN) or Export in Transaction History as PDF; they disagree. SECONDARY (e.g. https://www.androidpols.com.ng/2026/01/how-to-check-account-statement-on-opay.html). No official OPay page found. | No real OPay layout found. A converter site shows a demo table (Date, Description, Debit, Credit, Balance) but that is **its own output with illustrative rows, not OPay's native layout**. UNVERIFIED. | Only "use the password supplied with your OPay statement, if protected" (https://taxfetchindia.com/tools/bank-pdf-to-excel/opay-bank-statement-pdf-to-excel). No convention stated anywhere I could read. |
| PalmPay | Nothing found on statement export. | Nothing found. | Nothing found. |
| Wema / ALAT | App store listings mention statements in transaction history (ALAT for Business). Wema's Get Statement API is for authorised third parties with customer consent given in the app (https://playground.alat.ng/product-get-statement-service), SECONDARY. | Nothing found. | Nothing found. |
| Zenith, Stanbic IBTC, Fidelity, Sterling, Union, Polaris, FCMB | **No Nigerian-specific statement format or password page found for any of these.** Search returned only Indian banks or other countries. | Not found. | Not found. |

I deliberately do not state any password convention for any bank: no Nigerian bank document I could read gives one.

### 1.2 Regulatory facts that shape statements (VERIFIED, CBN Guide to Charges)

Source: https://www.cbn.gov.ng/Out/2026/CCD/Signed%20Guide%20to%20Charges%20April%202026.pdf (41 pages, says it supersedes the 2020 guide). Status caveat: TechCabal calls the April 21, 2026 version a draft (https://techcabal.com/2026/04/27/why-transfers-above-%E2%82%A610000-will-cost-%E2%82%A660/); Legit.ng says changes took effect May 1, 2026 (SECONDARY). Confirm against the CBN circular before hard-coding dates.

- 3.4.1 Mandatory monthly statement (printed or electronic): no charge. 3.4.2 special request e-statement for personal use: no charge. 3.4.3 e-statement delivered to third parties: N200. 3.4.4 special printed statement: up to N20 per page.
- Guidance Note 2.2: any transaction alert or receipt for a charge "shall contain a description of the charge". This is why narration text can be used to classify charge rows.

### 1.3 Cross-cutting layout facts (from the code above, otherwise UNVERIFIED)

- Debit/credit: separate columns (GTB, UBA); single signed or unsigned Amount with direction implied by the balance (Access). Do not assume one convention.
- Dates seen: `dd-Mon-yyyy` (GTB), `dd-Mon-yy` (First Bank, Access), `dd/mm/yyyy` (Access period, UBA 10-character dates). Two bank code paths even disagree between `-` and `/` inside the same gem, so accept both.
- Value date vs transaction date: UBA shows both (`Val Date`); Access appears to show two date columns; GTB (xls HTML) has an unnamed third column. For matching use the transaction date and keep value date as a secondary field. Which of the two a given bank prints first is UNVERIFIED without a sample.
- Running balance: present in every layout above. Opening and closing balance lines exist ("Balance B/F" on First Bank).
- Multi-line narration: First Bank and Access are text-layout PDFs split on runs of spaces, so wrapped narration becomes extra short lines. Documented as a generic failure in SECONDARY sources (https://dev.to/martin_pdfexcel/how-to-convert-bank-statement-pdfs-to-excel-a-bookkeepers-complete-guide-2049).
- NIBSS NIP session ID: the user's note says 30 digits. **UNVERIFIED**: searches found no public NIP session-ID specification (NIBSS NIP docs appear to be participant-only). Treat it as an opaque string in the reference column, stored as text (never a number, since 30 digits overflow float and Excel shows 15 significant digits). Ask for a real sample.

## 2. Libraries and a safe upload handler

All versions and dates are from PyPI JSON on 2026-12-08 (VERIFIED). "Vulns" = advisories PyPI lists per release (OSV/GHSA/PYSEC data).

| Library | Latest | Licence | Pure Python? | Security / maintenance |
|---|---|---|---|---|
| openpyxl | 3.1.5 (2024-06-28) | MIT | yes (dep: et-xmlfile) | No advisories listed for 17 releases checked (3.0.0 to 3.1.5). Docs: "By default openpyxl does not guard against quadratic blowup or billion laughs xml attacks. To guard against these attacks install defusedxml." VERIFIED: https://openpyxl.readthedocs.io/en/stable/index.html . Local check: with defusedxml installed `openpyxl.xml.DEFUSEDXML` is True. No release in 29 months (slow maintenance). |
| defusedxml | 0.7.1 (2021-03-08) | PSF | yes | Stable, no new stable release since 2021 (only 0.8.0 release candidates, 2023). |
| pdfplumber | 0.11.11 (2026-11-21) | MIT | wheel is pure, but pins `pdfminer.six==20260107`, needs `Pillow>=13`, `pypdfium2>=5.15.2` (binary) | Active. No advisories on latest. |
| pdfminer.six | 20260107 | MIT | yes (needs cryptography, charset-normalizer) | Two advisories fixed late 2025: CVE-2025-64512 (fixed 20251107) and CVE-2025-70559 (fixed 20251230), both unsafe `pickle` loading of CMap data from a crafted PDF or filesystem. 20260107 is listed clean. Keep >= 20260107. |
| pypdf | 7.3.1 (2026-12-08) | BSD-3 | yes | **Heavy advisory history**: 67 distinct CVEs across releases >= 5.0, mostly crafted-PDF infinite loops and memory exhaustion, fixes landing as late as 6.21.4. The installed copy in this environment is 6.17.0, which is inside several affected ranges (fixed in 6.18.0 to 6.21.4). Not needed if pdfplumber is used. |
| PyMuPDF | 2.2 | **AGPL-3.0 or commercial** | no (binary wheels, cp311+) | Licence risk for a closed-source SaaS. One advisory, CVE-2026-3029, fixed in 1.26.7. Avoid. |
| camelot-py | 2.2.0 | MIT | wheel pure, but pulls numpy, pandas, opencv-python-headless, pypdfium2 | Heavy dependency tree for little gain over pdfplumber text strategy. |
| tabula-py | 2.11.0 | MIT | yes | Wraps tabula-java, so needs a JVM (general knowledge, UNVERIFIED here). Avoid. |
| pandas | 3.1.2 | BSD-3 | no | Not needed; stdlib `csv` plus openpyxl is enough. |
| xlrd | 2.0.2 | BSD | yes | Reads legacy `.xls` only (general knowledge). Only needed for real OLE `.xls`. |
| python-calamine | 0.10.0 | MIT | no (Rust wheels) | Optional fast reader for xls/xlsx; not needed. |

Python/Django: Django 5.2.20 (2026-12-02) declares support for Python 3.10 to 3.14 (PyPI classifiers). This sandbox runs Python 3.13.18, so I could not test 3.12 directly; PyPI shows cp312 or abi3 wheels for pandas, Pillow, pypdfium2, python-calamine and PyMuPDF. Every pure-Python library above declares `requires_python` of 3.8 to 3.11 minimum, so all install on 3.12.

### Smallest sensible set
`openpyxl` + `defusedxml` (XLSX), `pdfplumber` (PDF, brings pdfminer.six and pypdfium2), stdlib `csv`/`zipfile`/`decimal`. This is exactly what `requirements.txt` already lists. Add upper bounds or hash-pinning for `pdfplumber` because it pins `pdfminer.six` exactly. Do **not** add pypdf, PyMuPDF, camelot, tabula or pandas.

### What a safe upload handler should do
Sources: OWASP File Upload Cheat Sheet (VERIFIED, https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) and Python zipfile docs (VERIFIED, https://docs.python.org/3/library/zipfile.html).
- Allowlist extensions; do not trust `Content-Type` ("can be spoofed"); generate your own storage filename; set a filename length limit and a size limit. (OWASP)
- Check file signature, but OWASP warns it "should not be used on its own". The module already sniffs `%PDF-`, `PK\x03\x04`, OLE header, NUL bytes.
- ZIP/XML bombs are listed attack paths; the size limit "should be considered after file decompression". Python docs: decompression bombs "can cause disk volume exhaustion". The module already sums `ZipInfo.file_size` (cap 60 MB, 500 entries). Declared sizes come from the archive header and are attacker-controlled, so also cap actual bytes read per member (inference, UNVERIFIED as a documented exploit).
- Reject macro workbooks: look for `xl/vbaProject.bin` or macro content types, and never evaluate formulas (`data_only=True`, `read_only=True`). General knowledge, UNVERIFIED.
- Django: `FILE_UPLOAD_MAX_MEMORY_SIZE` only switches memory/temp-file handling; `DATA_UPLOAD_MAX_MEMORY_SIZE` applies to POST data, not files (SECONDARY: https://code.djangoproject.com/ticket/35289 and forum threads). Check `UploadedFile.size` before `.read()`. A 2026 advisory CVE-2026-5766 concerns `DATA_UPLOAD_MAX_MEMORY_SIZE` in the memory upload handler on ASGI (SECONDARY, SUSE patch listing); stay on the latest 5.2.x.
- Run PDF/XLSX parsing with a timeout and memory cap (separate worker process) because crafted PDFs have a record of causing hangs (pypdf advisories above). Never store the PDF password; the module already takes it per request.
- **[GAP]** Legacy GTBank `.xls` can be an HTML table, not OLE (ng-bank-parser, 2015-2018 code). `sniff()` would send it to the CSV path. Detect `<html`/`<table` in the first bytes and either parse with an HTML parser (defused) or tell the user to re-export.
- **[GAP]** Text-layout PDFs with wrapped narration: the module uses pdfplumber's text strategy fallback; confirm it merges continuation lines (a line with no date belongs to the previous row).

## 3. The matching problem for Nigerian crypto users

### 3.1 How P2P proceeds look in a bank statement

What I could verify:
- Binance P2P policy (VERIFIED, https://www.binance.com/en/support/faq/detail/360041066751): payer name must equal the buyer's verified Binance name; the seller's receiving account name must equal their verified name; payments from third parties are prohibited and a buyer who sends third-party payment bears the loss; fiat fees are borne by both parties unless agreed and "the sending amount should be inclusive of the transaction costs"; after confirming receipt the seller must release crypto within 15 minutes; prices of established orders are final.
  - Implication: the bank credit narration normally carries the **buyer's** name (a stranger to the user), which is not the user's own name. Policy also says it should equal the buyer's Binance name, but credits through processors (Flutterwave, Paystack, fintech wallets) show the processor, and some traders refuse these (TechCabal, SECONDARY, https://techcabal.com/2025/03/03/how-p2p-traders-navigate-daily-scams-fraud-and-frozen-accounts/).
  - Timing: crypto release follows seeing the credit, so for sells the bank credit time is at or before the crypto-out time, typically minutes (inference from the policy; real distributions UNVERIFIED).
- Amount equals price x quantity of the order, to the kobo. Traders ask buyers to send exact odd-kobo amounts (e.g. N100,000.57 not N100,000.00) to avoid bank scrutiny (TechCabal, SECONDARY). So exact kobo matching on the order's fiat total is feasible; differences more likely come from fees.
- Binance P2P takers pay zero fees; makers pay 0% to 0.35% depending on market (2023 announcement, SECONDARY snippet of https://www.binance.com/en-NZ/support/announcement/binance-p2p-offers-zero-maker-fees-in-usd-market-5b40650c699f4424be11218c461abf2e). Whether the fee is taken in crypto or fiat: not stated in anything I read.
- Reversals and holds: TechCabal (SECONDARY) describes chargeback fraud (bank reverses a credit after crypto released), buyers paying with "glitch money" with the seller's bank later asking consent to reverse, and traders who "immediately move funds to another account after every transaction". Expect credit followed by a reversal debit, and a credit followed by a same-day own-account transfer.
- Exchanges that are not P2P: Quidax bank withdrawal fee N200 and Breet 1% to 2% spread with 5 to 30 minute payouts are blog claims that conflict between sources (SECONDARY: https://nairacompare.ng/blogs/how-to-cash-out-crypto-to-your-bank-account-in-nigeria-quidax-guide, https://techpoint.africa/insight/breet-state-of-p2p-in-nigeria/). No source found for how Quidax, Breet or Busha label the sender or narration.
- Bybit P2P, Paxful, NoOnes: **nothing gathered**. Paxful and NoOnes behaviour is UNVERIFIED.
- Multiple partial payments for one order, one credit covering several orders, split-bank payments: no source found. UNVERIFIED but plausible; the engine should support one-to-many and many-to-one from day one.
- Purchases (user pays naira, receives crypto) appear as a debit to a third party's name; the same name-matching policy applies in reverse (Binance policy above). Amount equals the order total; a bank charge and stamp duty may appear as separate debit lines (3.2).
- Own-account transfers: debit in account A, credit in account B, same amount and day. Within the **same bank** the stamp duty exemption applies; **across banks** it does not (see below), so the sending side can show an extra N50 debit while the receiving side shows exactly the transferred amount.

### 3.2 Charges commonly seen (with rule and source)

| Charge | Rule | Source / label |
|---|---|---|
| Stamp duty on electronic transfers | N50 fixed duty on an "Electronic receipt or Transfer of N10,000 upwards"; person liable: **Transferor** (the sender); exemption column: money paid into one's own account or transferred between accounts of the same owner **within the same bank**. Section 185(i): exempt are electronic transfers or receipts below N10,000, transfers for salary payment, and intra-bank self-transfers. Section 124 imposes duty at Eighth Schedule rates (item 48). | VERIFIED, Nigeria Tax Act 2025 text (PDF hosted by Africa Check: https://africacheck.org/sites/default/files/media/documents/2025-07/NIGERIA-TAX-ACT-2025.pdf ; check against the gazetted copy). Bank notices say it applies from 2026-01-01 and is charged to the sender, separate from the transfer fee (SECONDARY, https://nairametrics.com/2025/12/31/bank-transfers-senders-to-pay-n50-stamp-duty-from-january-1-2026). Boundary: Act says "below N10,000" exempt, so exactly N10,000 is charged. |
| Pre-2026 equivalent (EMTL) | N50 on transfers of N10,000 and above, usually deducted from the **receiver** | SECONDARY (Nairametrics link above). So 2025 statements can show a N50 debit on a P2P credit; 2026 statements should not, because the sender pays. How the line is worded: UNVERIFIED. |
| Who the CBN says collects it | Governor said banks only collect and remit a tax that "emanates from the tax authorities" (2026-05-20) | SECONDARY (https://www.legit.ng/business-economy/industry/1711001-cbn-alerts-nigerians-federal-government-tax-labelled-stamp-duty/) |
| Inter-bank transfer (NIP) fee | Intra-bank: no charge. Inter-bank: >N0 to N5,000 no charge; >N5,000 to N50,000 N10; >N50,000 N50. Bills payment not more than N100 payable by the sender. | VERIFIED, CBN Guide s.7.2 and 7.4 (link in 1.2). Before this guide: N10 / N25 / N50 for the same bands, per TechCabal chart (SECONDARY). |
| Combined sender cost, 2026 | e.g. N10 fee + N50 duty = N60 on N10,000 to N50,000; N50 + N50 = N100 above N50,000 | SECONDARY (TechCabal, link in 1.2); arithmetic follows from the two verified rules |
| SMS alert fee | Mandatory SMS: customer-induced transactions "cost recovery", bank-induced "no charge"; email alerts free. Earlier cap of N4 per SMS (2017), then cost recovery (2019). | VERIFIED for the current rule (CBN Guide s.10.14); the N4 and 2019 history is SECONDARY (https://nationaldailyng.com/cbn-caps-transaction-alert-fees-to-n4-per-sms/). A claimed rise to N6 in 2025 is UNVERIFIED (single source). |
| VAT on bank charges | A separate "SMS alert VAT" style line has been reported on GTBank statements; the CBN guide does not mention VAT. Rate not verified here. | SECONDARY (https://technext.ng/2021/01/26/gt-bank-comes-under-fire-over-excessive-sms-and-sms-alert-vat-charges/). 7.5% is UNVERIFIED in this research. |
| Account maintenance (current accounts only) | Negotiable up to N1 per mille, set at N0.5 per mille in 2026 and N0 in 2027; applies only to customer-induced debits to third parties and transfers to the customer's account in another bank. | VERIFIED, CBN Guide s.3.1 and Guidance Note 2.1. |
| Card fees | Naira debit/credit card maintenance: no charge; regular card issuance/replacement N1,500; virtual cards no charge. | VERIFIED, CBN Guide s.8. |
| ATM | Other-bank ATM: N100 per N20,000 on-site; off-site adds a surcharge, disclosed before the withdrawal. | VERIFIED, CBN Guide s.9; summarised at https://www.legit.ng/business-economy/economy/1708374-cbn-scraps-card-maintenance-fees-email-alerts-free-4-banking-charges-effect/ (SECONDARY) |

### 3.3 Anything that affects tax treatment
- Nigeria Tax Act 2025 s.4(1) lists "profits or gains from transactions in digital or virtual assets" as taxable income (VERIFIED, same Act PDF). A loss on digital-asset transactions "shall only be deductible in determining the profits from the business relating to digital or virtual assets" (s.27(6), which sits in the company-profit provision; whether it applies identically to individuals is not verified here). I did not read a primary source for the rate; see the existing `docs/research/phase5/nrs-virtual-asset-guidelines.md`.
- A bank credit is not income by default. Own-account transfers, loan receipts, reversals and refunds must be excluded; stamp duty, NIP fees and card/ATM fees are costs whose deductibility or inclusion in cost basis is UNVERIFIED and should go to a tax adviser. Keep each charge as its own typed row (stamp duty, NIP fee, SMS fee, VAT, maintenance) rather than netting it into the main credit or debit, so the tax engine can decide later.
- Stamp duty exemption wording ("within the same bank") means an own-account transfer between two banks is a taxable transfer for duty purposes; that is why own-account detection must not net away the N50.

## 4. Matching-engine design guidance (credible sources)

- Exact by default; tolerances are opt-in. Oracle's rule engine: a rule with no date or amount tolerance requires an exact match. VERIFIED (Oracle docs, https://docs.oracle.com/en/cloud/saas/account-reconcile-cloud/suarc/trans_match_setup_match_rule_tolerance_date_about.html).
- One-to-one vs grouped. Oracle does not allow amount tolerance in one-to-many, many-to-one or many-to-many rules; grouped matches should be validated by total. Workday requires a date tolerance on the statement line for 1-to-many. VERIFIED/SECONDARY (https://docs.oracle.com/en/cloud/saas/financials/25d/fairp/overview-of-tolerance-rules.html, https://doc.workday.com/admin-guide/en-us/financial-management/cash/bank-account-reconciliation-setup/tef1559243782527.html).
- Date window is directional and anchored on one side (Oracle anchors on the source and computes the range forward). Strict date equality creates false breaks.
- Ambiguity goes to a human: Ramp routes matches outside tolerance, groupings with more than one possible combination, and items without a reference to an accountant (SECONDARY, https://ramp.com/answers/account-reconciliation/match-bank-transactions-amounts-dates-differ).
- Scoring: a reference implementation auto-accepts at score >= 85, sends 60 to 84 to review, and records a `score_breakdown` on every auto-match for audit; another write-up uses a 3-day default window and a 0.90 score for amount plus date inside the window (SECONDARY, https://wangzitian0.github.io/finance_report/ssot/reconciliation/ and https://dev.to/kingsleyonoh/the-matching-problem-no-one-talks-about-3cee). These numbers come from single example configs, not standards.
- Strictest rule first, then looser rules in sequence (SECONDARY, USPTO patent text found via search).
- Practical rules for Cee Ledger: never auto-link when two candidates tie or a candidate set can be combined more than one way; show score breakdown; make links reversible; store who confirmed; one bank row may link to many crypto rows and vice versa only with an explicit group and total check; process in order exact, one-to-one-with-fees, grouped, own-account.

## 5. What would break a naive parser

From code and reports (code-sourced items are VERIFIED, rest labelled):
1. Page furniture on every PDF page (repeated header row, "Page n of m", "END OF STATEMENT") must be dropped: First Bank parser filters "END OF STATEMENT", "Balance B/F", "Page..." rows. VERIFIED (code). Repeated headers are a standard complaint, SECONDARY (https://dev.to/martin_pdfexcel/how-to-convert-bank-statement-pdfs-to-excel-a-bookkeepers-complete-guide-2049).
2. Opening/closing balance lines posing as transactions ("Balance B/F"). VERIFIED (code).
3. Wrapped narration: continuation lines have no date and must be appended to the previous row. SECONDARY (same guide). A text-layout PDF split on 2+ spaces breaks when narration contains double spaces (First Bank and Access parsers rely on this split, so it is fragile by construction).
4. Single Amount column with direction implied by the balance change (Access). VERIFIED (code). Use the running balance to assign sign, with a tolerance for opening-balance error.
5. File extension lies: legacy GTBank `.xls` is an HTML table. VERIFIED (code, 2015-2018 era; re-check against a current export).
6. Mixed date formats within one bank family (`dd-Mon-yyyy`, `dd-Mon-yy`, `dd/mm/yyyy`) and day/month ambiguity. VERIFIED (code). The existing module already warns when every date is <= 12.
7. Opaque long IDs (NIP session IDs) corrupted by number parsing; store as text. UNVERIFIED (inference).
8. Brackets for negatives, thousands separators, "Dr"/"Cr" suffixes, non-breaking spaces, Unicode minus; Excel dates as serial numbers (module already handles 20000-80000 serials) or text; CSV delimiter and encoding (BOM, cp1252) variation. General engineering knowledge, UNVERIFIED for Nigerian files; module handles most.
9. Overlapping statement periods produce duplicate rows. UNVERIFIED (inference). Dedupe key suggestion: (account, date, signed amount, balance-after, normalised narration, reference); the running balance makes duplicates detectable.
10. Scans or photos: no text layer. The module already rejects these.
11. Password-protected PDFs: accept a per-upload password, never store it.

## Recommendations

### First formats and column mappings
1. Ship in this order: **CSV and XLSX** (all columns reliable, no layout guessing), then **text-layout PDF** with per-bank fixtures. Evidence: Kuda, Moniepoint, GTBank, UBA all offer Excel or CSV export, and PDF parsing is the main source of failure (section 5).
2. Canonical mapping (already mostly in `_ALIASES`): `Trans Date`/`Date`/`Tran Date` -> date; `Val Date`/`Value Date` -> value_date; `Remarks`/`Description`/`Narration`/`Particulars` -> description; `Reference`/`Ref`/`Chq. No`/`Session ID` -> reference (text); `Debit`/`Credit` -> two columns; `Amount` -> signed using the balance when no Dr/Cr marker; `Balance` -> running balance.
3. Add fixtures only from real samples; I could not obtain a current sample for any bank.
4. Add the HTML-table `.xls` path (**[GAP]**) only if a real GTBank sample shows it.

### Default matching tolerances (starting points, to be tuned on real data)
- **Amount:** exact to the kobo for the base match (evidence: traders deliberately use odd-kobo order totals; Oracle: tolerance off by default). Second pass, one-to-one only: allow a difference up to the sum of identifiable charges on that row (NIP fee N0/N10/N50 and stamp duty N50 on the sender side; N200 for a Quidax bank withdrawal), listing the difference as a charge rather than hiding it. No percentage tolerance on grouped matches; require exact total.
- **Date window:** same calendar day in WAT as the first pass, then +/- 1 day (crypto exports are usually UTC while bank statements are local time, so midnight rows shift; UTC vs WAT behaviour is UNVERIFIED), and +/- 3 days only as a suggested-but-not-auto tier (one write-up uses 3 days, SECONDARY). Direction: for sells, bank credit time <= crypto release time by up to minutes (Binance 15-minute release rule).
- **Auto-link:** only when exactly one candidate passes the exact-amount and 0 to 1 day tests and the counterparty name or reference is not contradictory. Everything else is suggested and needs a click. Never auto-link ties.
- **Own-account detection:** two rows in different owned accounts, opposite signs, same amount, same day, optionally the second row preceded by a N50 stamp-duty debit on the sender side (cross-bank) or none (same bank).

### Open questions that need a real sample statement from the user
1. Exact current column headings, date and number formats, and sheet layout for each bank the user actually uses (GTBank, Access, Zenith, UBA, First Bank, Opay, Kuda, Moniepoint, PalmPay), for both PDF and Excel/CSV.
2. Is the GTBank Excel export an HTML-in-`.xls`, OLE `.xls`, or `.xlsx` today?
3. Do PDFs arrive password-protected, and what does the delivery email or bank page say the password is built from? (No document I could read states it.)
4. Where the NIP session ID appears (reference column vs narration), its true length and whether it is wrapped across lines.
5. How a P2P credit is worded (buyer name, "NIP/FT" prefix, processor name) and whether the buyer's name matches the Binance counterparty.
6. How stamp duty, NIP fee, SMS fee and VAT lines are worded on 2025 vs 2026 statements, and whether they are separate rows or netted.
7. Whether partial payments, one-credit-many-orders and reversals actually occur in the user's data, and how reversals are labelled.
8. Value date vs transaction date: which column each bank prints, and how often they differ.
9. Time zone of crypto exports vs statement timestamps.
10. Confirmation of the CBN Guide's final effective date and any later amendment, and the rate the user wants applied to digital-asset gains (not researched here).
