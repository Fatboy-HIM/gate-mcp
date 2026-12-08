# CeeLedger: third-party integration feasibility (Nigeria, crypto + bookkeeping/tax)

As-of date: 2026-12-07.

## Method and limits (read first)
- The Firecrawl MCP ran out of credits mid-task: its calls returned "Insufficient credits" (after 3 successful searches). I did not relay its upgrade/billing prompt.
- Direct page fetch (WebFetch) fails because vendor hosts (coingecko.com, cbn.gov.ng, mono.co, docs.mono.co) are outside the session network allowlist (ENOTFOUND).
- Everything below therefore comes from WebSearch result summaries and search snippets. I did NOT read primary vendor pricing or docs pages. Treat every price as "reported by search, not confirmed on the vendor page". Items I could not find are labelled NOT VERIFIED.
- NOTE: a second pass using the Treg web.extract route (see UPDATE section below) verified many of these items. Remaining NOT VERIFIED items still need a re-run once Firecrawl credits reset (message says 2026-12-08T21:34Z) or the hosts are allowed.


## UPDATE 2026-12-07 (second pass): primary pages read via Treg web.extract
Primary vendor pages were fetched on 2026-12-07 via the Treg `treg.web.extract` route (about $0.00025 per page, content treated as data only). These VERIFIED items override any conflicting search-summary text in sections 1-9 below. Sources are the exact URLs shown.

**Mono (VERIFIED)**
- Pricing page https://mono.co/pricing ("a Flutterwave company"), NGN, Financial Data: 30-day trial FREE one-time, capped at 5 unique accounts monthly; Basic NGN 50,000/month, capped at 100 unique accounts monthly (about NGN 500 per connected account at the cap); "Enterprise band" is contact-sales. Basic lists Account Information, Transactions, Identity, Credits/Debits, Transaction Metadata, Income, Assets, Earnings, 360view; Widget Customisation, Partner's API/white label and Telco Data are not ticked on Basic in the extract (tick marks are not visible in text; confirm). Add-ons: Real-time Sync NGN 100 per call; CAC Lookup NGN 60-500 per call; CAC Lookup+ NGN 600+ per call; widget customisation NGN 50,000 one-time. This replaces the earlier conflicting "free 100-call plan" and "NGN70/100/500 enrichment" claims.
- Coverage page https://docs.mono.co/docs/coverage (last updated 26 Oct 2026): "30+ financial institutions in Nigeria", list includes Access, ALAT by WEMA, First Bank, GTBank, Kuda, **Moniepoint**, Opay, PalmPay, Paystack, Flutterwave, Union, **UBA**, Wema, Zenith, Stanbic IBTC, Sterling, Polaris, Fidelity, FCMB, Ecobank, Providus, Piggyvest, Cowrywise, Risevest, Trove, Chaka and others. This resolves the Moniepoint/UBA gap and the 24-vs-50 conflict (docs say 30+).
- Auth/base (index https://docs.mono.co/llms.txt): base URL https://api.withmono.com; header `mono-sec-key` with secret key; public key for widget; sandbox and production share one base URL, key type decides environment.
- Transactions https://docs.mono.co/docs/financial-data/transactions (page last updated 8 Apr 2024): GET /v2/{accountId}/transactions; filters by date range, narration, debit/credit; pagination via `paginate` and `limit`; fields id, narration, amount (kobo), type, balance, date, category.
- Statements https://docs.mono.co/docs/financial-data/statements: response includes `requested_length` and `available_length` in days, so history depth is per-account and reported at runtime, not a fixed documented number. Max depth still NOT VERIFIED; the earlier "12 months" claim is from Mono Statement Pages marketing (third-party), not this API page.
- Webhooks https://docs.mono.co/docs/financial-data/webhook-introduction (updated 10 Nov 2025): POST to your URL, verify `mono-webhook-secret` header, return 2xx, retries on failure; events listed: Auth (Connection), Account Update (Balance), Unlink (Disconnection).
- Still NOT VERIFIED: personal-use vs business-only terms (CeeLedger must be a Mono dashboard customer; no KYB text read), end-user policy/data-retention terms (https://mono.co/legal not read), maximum history depth.

**CoinGecko (VERIFIED) https://www.coingecko.com/en/api/pricing**
- Demo free: 10k credits/mo, 100 req/min, 1 year daily history, no commercial licence, attribution required. Basic $35/mo billed yearly in one toggle view and $29 in another (page shows both; use $35 as the higher figure): 100k credits, 300 req/min, 2 years daily. Analyst $129 (or $103.20): 500k credits, 500 req/min, daily history from 2013, hourly from 2018. Lite $499 (or $399.20), Pro $999 (or $799.20). Basic through Pro+ = Commercial licence.
- Licence terms (same page FAQ): attribution "Data provided by CoinGecko" with link required; you may charge for products that incorporate the data; you may NOT sell, rent, sub-license, redistribute or syndicate API access. The 2013 vs 2018 conflict is resolved: daily from 2013, hourly from 2018.
- As of 2026-12-07. Credit-per-call numbers: 10 years of daily prices = 1 credit via the range endpoint (page's own comparison table).

**CBN rates (VERIFIED partial) https://www.cbn.gov.ng/rates/ExchRateByCurrency.html**
- Fetch returned the table header only (Date, NFEM Rate, Highest, Lowest, Closing, Simple Average, Interbank Turnover, deals, Total Turnover, deals) and the line "NFEM rate is derived at Volume Weighted Average and stands as the official exchange rate for the day." Rows are not in the static HTML, so they are loaded by script. Implication: no plain HTML table to parse; use the page's Excel/CSV export or find the underlying JSON call with a browser, or use a headless fetch. No API, no terms of use text on the page. Reuse licence still NOT VERIFIED.

**Paystack (VERIFIED) https://paystack.com/pricing, 2026-12-07**
- Local 1.5% + NGN 100 (NGN 100 waived under NGN 2,500), capped NGN 2,000; international 3.9% + NGN 100; transfers NGN 10 / 25 / 50 by size; DVA 1% capped NGN 300; T+1 settlement; free integration; "Collect one-time and recurring payments" listed. No separate subscription fee or Direct Debit price on the page (Direct Debit rate stays NOT VERIFIED).

**Flutterwave (VERIFIED) https://flutterwave.com/ng/pricing, 2026-12-07**
- Local, all methods: 2% per transaction (1.4% transaction fee + 0.6% platform fee); international 4.8%; transfers NGN 10/25/50; 7.5% VAT on fees; no cap shown on the page; recurring-payment pricing not shown.

**Dojah (VERIFIED partial) https://dojah.io/pricing, 2026-12-07**
- "Starting Out": as low as $0.06 per API call; "Optimizing": as low as $0.04 per API call. No per-lookup naira rate for BVN/NIN/TIN on the page; sales-quoted. **Smile ID** https://usesmileid.com/pricing redirects to a "Talk to Sales" form: no public price (VERIFIED absence).

**Xero (VERIFIED) https://developer.xero.com/pricing, 2026-12-07**
- Starter free (5 connections, 1,000 calls/day per org); Core AUD 35/mo (50 connections, 10 GB egress, 5,000/day); Plus AUD 245/mo (1,000 connections, 50 GB); Advanced AUD 1,445/mo (10,000 connections, 250 GB); Enterprise on application. Overage AUD 2.40/GB. Ex tax.
- **Critical:** "Journals Endpoint, XPM API, and bulk connections" are listed as Included only on Advanced and Enterprise, and "requires a security assessment and approval"; Advanced also needs app certification and a security assessment (initial and annual). Plus and below need app certification. Consequence: posting manual journals to Xero at scale costs AUD 1,445/month plus a security assessment. Note the line is the Xero "Journals" endpoint; whether the ManualJournals endpoint is gated the same way is NOT VERIFIED (the page names "Journals Endpoint" only). CSV export remains the sensible first path.

**Zoho Books (VERIFIED) https://www.zoho.com/books/api/v3/journals/**
- Create journal: POST https://www.zohoapis.com/books/v3/journals?organization_id=... , scope `ZohoBooks.accountants.CREATE`; also list (READ), update (UPDATE), get. Regional domains (Nigerian data-centre mapping) and rate limits were not extracted (NOT VERIFIED).

**Etherscan (VERIFIED) https://docs.etherscan.io/resources/rate-limits and https://etherscan.io/api/pricing, 2026-12-07**
- Free 3 calls/s, 100,000 calls/day, selected chains only, no PRO endpoints; Lite 5/s, 100k/day; Standard 10/s, 200k/day; Advanced 20/s, 500k/day; Professional 30/s, 1M/day; Pro Plus 30/s, 1.5M/day. From 3 Nov 2026 requests are blocked at the daily limit unless overage is enabled (paid tiers only: $0.00003 per call). Plan prices are rendered by script and were not captured (NOT VERIFIED).
- Licence: "Personal & Research use" excludes "use by or for a company, client, organization, internal business system, production service, or revenue-generating application". Commercial use requires "Advanced or higher" plans. So CeeLedger cannot ship on the free key. Etherscan API V2 is one key for 50+ EVM chains (docs.etherscan.io). Relevance: on-chain wallet import for users who self-custody.

**Net changes to recommendations**
1. Mono moves up: Moniepoint, UBA, Opay, Kuda, GTBank, Zenith, Access, First Bank all listed; pricing is public and small (NGN 50,000/month for 100 accounts). Still budget NGN 500/account; at 10,000 users that needs the Enterprise band.
2. CoinGecko Analyst ($129/mo yearly-billed, or $103.20) is confirmed for 2013+ daily history with a commercial licence; Basic is not enough (2 years).
3. Xero journals export is expensive (Advanced tier + security assessment): demote Xero behind Zoho Books and CSV.
4. Etherscan needs a paid plan for a commercial app; add on-chain import only after exchange and bank import.
5. CBN NFEM: no static table; the export/underlying JSON call must be found with a browser before building the ingestion job.

## 1. Bank-data aggregation (Nigeria)

| Provider | Status / finding | Source |
|---|---|---|
| Mono (Connect) | Live. Acquired by Flutterwave (announced Jan 2026; value reported $25-40m or undisclosed; Mono said to remain standalone). Reported to cover about 12% of Nigeria's banked population. | https://techcrunch.com/2026/01/05/flutterwave-buys-nigerias-mono-in-rare-african-fintech-exit ; https://nairametrics.com/2026/01/05/flutterwave-acquires-mono-in-deal-valued-at-up-to-40-million/ |
| Okra | Dead. Shut down May 2025; assets bought by UK firm Kernel; API stopped responding, no data handover. Do not build on it. | https://thepaypers.com/fintech/news/okra-refunds-investors-as-it-closes-nigerias-open-banking-api ; https://techlabari.com/nigerian-open-banking-startup-okra-quietly-shut-in-may-2025/ |
| Stitch | Financial Data API (GraphQL, OAuth2 client credentials); Nigeria launch in 2021 was a payments product. Nigeria data-aggregation coverage and pricing NOT VERIFIED. Docs: https://docs.stitch.money (not opened). | https://apis.io/providers/stitch/ ; https://techcabal.com/2021/11/09/stitch-lands-in-nigeria-with-new-payments-product/ |
| Certus, Pelfin | Search returned nothing on either. NOT VERIFIED (may be defunct or mis-named). | n/a |
| Direct bank APIs (CBN open banking) | CBN framework 2021, operational guidelines Mar 2023 (consent re-validated annually or after 180 days unused; NIBSS runs the Open Banking Registry and consent system). Announced go-live Aug 2025 slipped; reports through Dec 2026 show no confirmed nationwide launch. Conflicting report (allbusiness.africa) claims an Aug 2025 go-live; the CBN official said Oct 2025 it had not launched. Do not plan on it. | https://www.cbn.gov.ng/Out/2023/CCD/Operational%20Guidelines%20for%20Open%20Banking%20in%20Nigeria.pdf ; https://techcabal.com/2025/10/16/nigerias-open-banking-still-in-the-works/ ; https://brandspurng.com/?p=206614 |

Mono specifics (all from search summaries, NOT confirmed on docs.mono.co):
- Endpoints: base api.withmono.com; transactions and statements under /v2 (https://apis.io/apis/mono-co/mono-co-transactions-and-statements-api/ ; https://apis.io/apis/mono-africa/mono-africa-financial-data-api/). The OpenAPI listings say the schemas are modeled, so verify against the live reference.
- Auth: secret key header plus hosted Connect widget for account linking (apis.io listing). Exact header name NOT VERIFIED.
- Banks: Open Banking Tracker lists Access, ALAT/Wema, First Bank, GTBank, Kuda, Opay, Union, Zenith, others (24 institutions) and warns real coverage varies (https://www.openbankingtracker.com/mono-co). Mono marketing claims 50+ banks. Moniepoint and UBA were NOT confirmed in any result.
- History depth: Statement product reportedly up to 12 months (https://www.positioniseverything.net/tools/mono/, third-party). Connect transaction depth NOT VERIFIED. Crypto users with 2+ years of history may need statement-PDF upload as a fallback.
- Webhooks: NOT VERIFIED here.
- Pricing: conflicting. apis.io says sales-led, no public tiers (https://apis.io/plans/mono-co/mono-co-plans-pricing/); apispine lists a free developer plan of 100 calls/month and 10 connections (https://apispine.com/mono); an undated Mono blog lists enrichment at NGN70 categorization, NGN100 metadata, NGN500 statement insights per call (https://withmono.vercel.app/blog/introducing-mono-data-enrichment-api). Treat as NOT VERIFIED; get a written quote.
- Personal vs business: NOT VERIFIED. Mono's Lookup product is limited to registered businesses (Mono FAQ via search: https://withmono.vercel.app/blog/simplify--identity-verification-with-mono-lookup), so assume CeeLedger must be a registered business integrator even though end users are individuals.
- Consent/data protection: end-user consent in the Connect widget; CeeLedger is then a data controller under the NDPA (see section 7). Mono's own data-processing terms NOT VERIFIED.

## 2. Official FX (CBN NFEM)
- CBN page states: "NFEM rate is derived at Volume Weighted Average and stands as the official exchange rate for the day." https://www.cbn.gov.ng/rates/ExchRateByCurrency.html
- Machine-readable feed: I found NO official API. The page offers an export option for Excel/CSV per a search summary (https://www.cbn.gov.ng/Rates/ExchRateByCurrency.asp, unverified), and yearly monthly-average pages exist at https://www.cbn.gov.ng/rates/exrate.asp?year=YYYY (results showed 2004-2021; later years NOT VERIFIED). Plan: a daily scraper/CSV pull stored in CeeLedger's own table, with date-stamped provenance.
- Licensing/terms of reuse: NOT VERIFIED (CBN site terms not read). Ask CBN in writing before redistributing.
- Third-party redistributors of CBN rates (unofficial, paid history): allratestoday.com (free latest table, history paid; sources disagree on depth) https://allratestoday.com/central-bank-rates-api/cbn/ ; Apify "West Africa FX Rates" actor, pay-per-use from $0.10/snapshot, claims NFEM source and history from 1996 https://apify.com/malmon/west-africa-fx-rates . Both are single-vendor, unaudited; use as fallback only.
- Why it matters for tax: NRS Information Circular 2026/21 (31 Jul 2026) reportedly requires gains computed in USD, then converted to naira at the CBN/NFEM rate on disposal date; default cost-basis FIFO, weighted-average allowed if elected consistently and not switched retroactively (per PwC/KPMG summaries, not the circular itself; cost-side conversion mechanics NOT VERIFIED; commencement date unclear). Sources: https://www.pwc.com/ng/en/assets/pdf/tax-alert-taxing-the-intangible.pdf ; https://kpmg.com/ng/en/insights/2026/10/taxing-the-digital-frontier.html ; https://digitalpolicyalert.org/event/42593-nigeria-revenue-service-adopted-information-circular-no-202621-on-the-taxation-of-virtual-assets . Read the circular before coding the engine.
- Non-official fallbacks (market rate, not tax-authoritative): Wise/Xe/Revolut consumer charts have no developer API (allratestoday summary). ExchangeRate-API / Open Exchange Rates NGN coverage NOT VERIFIED.

## 3. Crypto price history (cost basis)
| Provider | Finding (as of 2026-12-07, per search summaries) |
|---|---|
| CoinGecko | Tiers: Demo (free, 10k credits/mo, attribution-only, not commercial), Basic, Analyst, Lite, Pro, Pro+, Enterprise. Yearly-billed snapshots disagree: Basic $35 vs $29/mo; Analyst $129 vs $103.20/mo. Demo history 1 year (github issue: free API limited to past 365 days https://github.com/portfolio-performance/portfolio/issues/3896). CoinGecko's own AI-agents FAQ says Analyst+ gets daily history back to 2013 via /coins/{id}/market_chart/range and OHLC to 2018 (https://www.coingecko.com/en/api/ai-agents). Commercial licence from Basic up, no resale. Pricing page: https://www.coingecko.com/en/api/pricing (not opened). |
| CoinMarketCap | Basic free: 15,000 credits/mo, 50 req/min, 1 year daily history; Startup about $95/mo ($79 yearly), 450k credits, 3 years daily per Academy article; pricing table implies "from 2010" on a higher tier. Commercial-use status of free Basic is contradictory. https://coinmarketcap.com/api/pricing ; https://coinmarketcap.com/academy/article/understanding-crypto-api-subscription-models-for-traders-in-2026 |
| CoinDesk Data (ex-CryptoCompare) | Free Personal plan non-commercial, 365 days daily; Startup reportedly $79/yr or $95/mo, daily OHLCV from 2010, 450k credits (third-party claim; NOT VERIFIED). https://data.coindesk.com/trade-data |
| Kaiko | Enterprise, quote-based, tick trades back to 2011; too costly for an early product. https://docs.kaiko.com/explore-our-data/data-dictionary ; https://www.lseg.com/en/data-analytics/financial-data/pricing-and-market-data/kaiko-crypto-data |
| Exchange public candles (Coinbase, Gate, etc.) | Free public OHLC endpoints exist (e.g. Coinbase candles via Firecrawl catalog); terms for commercial redistribution NOT VERIFIED. Good for supplementing, not primary. |
Recommendation: CoinGecko Analyst (or CoinDesk Startup) for history; cache every price fetched with source and timestamp so the paid subscription is not needed for each user. Check licence allows caching/derived display (NOT VERIFIED).

## 4. Identity and TIN verification
- NRS/JRB: new unified Tax ID system launched May 2026. Organisations needing validation/integration are told to contact the JRB Standardisation and Modernisation Department (individuals, enterprises, business names) or NRS Tax Automation Department (companies) for API access. No public NRS/TaxPro Max TIN API found. https://nairametrics.com/2026/05/18/nrs-introduces-unified-tax-id-system-for-all-taxable-persons-in-nigeria/ ; https://www.premiumtimesng.com/business/business-news/880686-nrs-jrb-to-implement-tax-id-system.html . Action: write to JRB/NRS now.
- Vendor TIN lookups (FIRS-era data, may lag new system): Dojah https://docs.dojah.io/docs/nigeria/validate-firs-tin.md ; Facephi POST /kyc/nga/tin with x-api-key https://docs.facephi.com/docs.facephi-en/rest-api/identity-api/identity-api-reference/onboarding/kyc/nigeria/tax-verification/tin-verify ; MetaMap https://docs.metamap.com/reference/govchecks-nigeria-tin
- Dojah: pay-as-you-go wallet, naira funding with NGN50,000 minimum (from an AI-generated summary page; low confidence); BVN/NIN lookup 1 credit; plans "as low as $0.06 per call" (third-party). Naira price per lookup NOT VERIFIED. https://dojah.io/blog/kyc-pricing-nigeria
- Smile ID: no public per-check price found; pay-as-you-go plus enterprise. https://usesmileid.com/pricing
- Prembly/IdentityPass: pricing not public (custom enterprise; Slashdot lists $0.5/call start, unverified). TIN price NOT VERIFIED.
- Benchmark: Monnify publishes BVN NGN10 and NIN NGN60 per check, name enquiry free. https://monnify.com/products/verification-service
- Legal basis: NIMC says NIN verification only through licensed partners, and NINAuth requires the holder's explicit consent; there is reported controversy about the licence-holder path allowing queries without consent (https://www.thecable.ng/?p=985018 summary). BVN access is CBN-approved and via NIBSS; fintechs reportedly cannot store BVN for later use (TechCabal, secondary). NDPA lawful basis for these checks NOT VERIFIED. Design: use a licensed vendor, collect explicit consent, avoid storing raw NIN/BVN (store only verified flag and masked suffix). Strong caution: June 2024 reporting on unlicensed sites selling NIN/BVN data (https://techcabal.com/2024/06/21/anyverify-nigerian-data-leak/); do not use cheap unlicensed resellers.
- Context: NTA 2025 in force 1 Jan 2026; NTAA requires VASPs to register and report; identity-linked crypto oversight (https://invezz.com/news/2026/01/13/nigeria-enforces-identity-linked-crypto-oversight-under-new-tax-law/). Individuals' NRS obligations on crypto gains per NRS circular 2026/21 above.

## 5. Accountant-side exports
| Platform | Journal API | Cost/limits | Nigeria fit |
|---|---|---|---|
| QuickBooks Online | POST /v3/company/{realmId}/journalentry (min 2 lines, debits = credits); limits 10 req/s per realm and app, 500/min batch (https://developer.intuit.com/app/developer/qbo/docs/learn/rest-api-features). Intuit App Partner Program fees exist; amounts NOT VERIFIED (https://radar.apideck.com/blog/quickbooks-api-pricing-and-the-intuit-app-partner-program.md) | OAuth2 | Low Nigerian usage; QBO Nigeria availability NOT VERIFIED |
| Xero | Manual journals endpoint (detail NOT VERIFIED). Tiered app pricing from 2 Mar 2026: connection caps 5/50/1,000/10,000/unlimited at free/AUD35/AUD245/AUD1,445/POA per month; egress figures conflict (https://developer.xero.com/pricing ; https://developer.xero.com/faq/pricing-and-policy-updates) | OAuth2 | Moderate Nigerian SME use; NOT VERIFIED |
| Zoho Books | Journals create, scope ZohoBooks.accountants.CREATE (https://www.zoho.com/books/api/v3/journals); about 100 req/min per org per third-party guides | OAuth2 | Zoho is popular with Nigerian SMEs; no Nigeria data centre in the listed regions (search summary) |
| Sage | Journals endpoint exists but Nigeria not listed in availability docs (https://developer.sage.com/accounting/guides/regional-considerations) | OAuth2 | Poor |
Recommendation: ship generic journal CSV/XLSX export first (no vendor lock, no fees), then Zoho Books and Xero, QuickBooks last.

## 6. E-signature / tax-agent mandate capture
- Evidence Act s.93 recognises electronic signatures per commentary; the 2023 amendment adding "digital signature" is reported but in-force status NOT VERIFIED (https://www.mondaq.com/nigeria/trials-appeals-compensation/1138936/electronic-and-digital-evidence---admissibility-of-esignatures-in-nigeria-limits-burdens-and-opportunity ; https://www.zoho.com/sign/electronic-signatures/legality/nigeria.html ; https://www.docusign.com/how-it-works/legality/global/nigeria).
- Whether NRS/TaxPro Max accepts an e-signed agent authorisation: NOT VERIFIED. Ask NRS.
- Vendors: Zoho Sign API, no subscription, 5 credits per envelope (about $0.50, bundles of 500) per a search summary (https://zoho.com/sign/pricing-api.html); DocuSign API about $920-4,500/mo annual; Dropbox Sign API about $1,500-2,500/mo (comparison-site figures, low confidence). Simplest viable path: build in-app consent capture (typed name, timestamp, IP, OTP to verified phone, PDF mandate with hash, audit log) and only add a vendor if an accountant or NRS demands it.

## 7. Hosting and data residency
- NDPA 2023 Part VIII: s.41 basis for transfer, s.42 adequacy, s.43 other bases (per the Act's table of contents; some commentary mislabels numbering, so check the text). Routes: NDPC adequacy decision, NDPC-approved Cross-Border Data Transfer Instrument under GAID 2025 Schedule 5, or narrow s.43 exceptions. https://www.legal500.com/developments/thought-leadership/cross-border-data-transfers-an-overview-of-legal-requirements-and-compliance-mechanisms-in-nigeria/ ; https://assets.kpmg.com/content/dam/kpmg/ng/pdf/nigeria-data-protection-act2023.pdf ; https://ndpc.gov.ng/wp-content/uploads/2025/07/NDP-ACT-GAID-2025-MARCH-20TH.pdf
- GAID 2025 effective 19 Sep 2025; registration and compliance audit returns for Data Controllers/Processors of Major Importance; thresholds and fees NOT VERIFIED (https://privacymatters.dlapiper.com/2025/06/nigeria-ndpc-issues-gaid-key-compliance-insights/ ; https://www.mondaq.com/nigeria/data-protection/1734060/what-you-should-know-about-the-new-data-protection-compliance-audit-regime-in-nigeria).
- CBN data localisation circular (15 Jun 2026): payment/financial transaction data generated in Nigeria to be stored in Nigeria by 1 Jan 2027; obligors are licensed payment participants, unlicensed tech firms not expressly named (Mondaq analysis). CeeLedger holds bank transaction data via an aggregator, so expect indirect pressure from Mono/Paystack/banks. https://www.mondaq.com/nigeria/fin-tech/1722826/how-nigerias-data-localization-regime-shapes-fintechs-handling-of-financial-identity-and-transaction-data ; https://www.pwc.com/ng/en/assets/pdf/cbn-data-localisation-and-market-structure-rules.pdf ; https://businessday.ng/technology/article/cbn-ends-offshore-payment-processing-as-banks-fintechs-face-2027-data-localisation-deadline/
- Nigerian hosting: no AWS/Azure/GCP region in Nigeria; AWS Lagos Local Zone extends Cape Town; Rack Centre (Lagos, CloudOnGround marketplace), MainOne/Equinix, Galaxy Backbone (government), MTN Cloud, Layer3, Lineserve LOS1, Nobus. https://www.lineserve.net/blog/cloud-providers-in-nigeria ; https://rack-centre.com/cloud/ . Prices NOT VERIFIED.
- Recommendation: primary datastore (bank data, identity flags, ledgers) in a Nigerian provider from launch; offshore only for non-personal or pseudonymised workloads, with CBDTI in place.

## 8. Naira subscription payments
- Paystack: local 1.5% + NGN100, NGN100 waived under NGN2,500, capped NGN2,000 (https://paystack.com/pricing, via search summary). Subscriptions/recurring supported (card authorisation re-charge); Direct Debit rate conflicting (0.5% capped NGN1,000 in an old article vs 1.5% + NGN100). Confirm with Paystack. https://support.paystack.com/hc/en-us/articles/360009881920-What-are-Paystack-s-transaction-charges
- Flutterwave: older 1.4% capped NGN2,000; 2026 review says 2% (1.4% + 0.6% platform fee), cap unclear; recurring fees NOT VERIFIED. https://kolonell.com/en/blog/paystack-vs-flutterwave-pricing-nigeria-2026 (third-party). Note Flutterwave now owns Mono, so there is a vendor-concentration angle.
- Business-only: both need a registered business and settlement account.

## Master table
Build order: 1 first.

| # | Integration | Official docs URL | Auth | Cost (as of 2026-12-07, unverified unless noted) | Personal vs business | Risk | Recommend | Build order |
|---|---|---|---|---|---|---|---|---|
| 1 | Manual statement/CSV import (bank PDFs, exchange CSVs) | n/a (own build) | none | engineering only | personal | Low | Yes | 1 |
| 2 | CBN NFEM daily rate (scraped/CSV, own store) | https://www.cbn.gov.ng/rates/ExchRateByCurrency.html | none | free; reuse terms NOT VERIFIED | either | Medium (no API, page changes, licence) | Yes | 2 |
| 3 | CoinGecko price history | https://docs.coingecko.com | API key | VERIFIED: Analyst $129/mo (or $103.20 in the other toggle view), daily from 2013 | business licence needed | Low-Medium (depth 2013 vs 2018 conflict) | Yes | 3 |
| 4 | Exchange APIs (Quidax docs.quidax.com; Luno, Busha, Binance NOT VERIFIED) | https://docs.quidax.com/docs/overview | user API key (read-only) | free | personal | Medium (key custody, per-exchange effort) | Yes, read-only keys | 4 |
| 5 | Mono Connect | https://docs.mono.co | `mono-sec-key` header + widget | VERIFIED: NGN 50,000/mo for 100 accounts (Basic), free trial 5 accounts, Real-time Sync NGN100/call; Enterprise band by quote | CeeLedger as business; users personal | Medium-High (pricing, depth, Flutterwave ownership, consent, localisation) | Yes, after quote | 5 |
| 6 | Paystack subscriptions | https://paystack.com/docs | secret key | 1.5% + NGN100, cap NGN2,000 | business | Low | Yes | 6 (needed before paid launch) |
| 7 | TIN/NIN/BVN via Dojah (or Smile ID, Prembly) | https://docs.dojah.io | app id + secret | per-call, naira NOT VERIFIED; BVN NGN10/NIN NGN60 benchmark | business | Medium-High (NIMC licensing, consent, storage limits) | TIN only first; skip NIN/BVN storage | 7 |
| 8 | NRS/JRB Tax ID API | none public | NOT VERIFIED | NOT VERIFIED | business | Unknown | Pursue by letter | parallel |
| 9 | Journal export: CSV, then Zoho Books, Xero, QuickBooks | https://www.zoho.com/books/api/v3/ ; https://developer.xero.com ; https://developer.intuit.com | OAuth2 | Xero free to AUD35/mo tier; QBO fees NOT VERIFIED | business (accountant) | Low-Medium | Yes: CSV first | 8 |
| 10 | E-signature vendor (Zoho Sign) | https://www.zoho.com/sign/api | OAuth2/API key | about $0.50/envelope | either | Low | Defer; in-app consent first | 9 |
| 11 | Okra | n/a | n/a | n/a | n/a | Dead | No | n/a |
| 12 | Stitch, Certus, Pelfin | https://docs.stitch.money | OAuth2 (Stitch) | NOT VERIFIED | business | Unknown | Not recommended until Nigeria coverage proven | n/a |
| 13 | Kaiko | https://docs.kaiko.com | key | enterprise quote | business | Cost | No | n/a |
| 14 | CoinMarketCap / CoinDesk Data | https://coinmarketcap.com/api ; https://data.coindesk.com | key | free tiers limited to 1 year, licence unclear | business | Medium | Backup price source | optional |

## Top 5 that most reduce effort for a Nigerian crypto user
1. Exchange trade-history import (CSV first, then read-only API keys for Quidax and others): crypto trades are the core tax input.
2. Mono bank-statement/transaction connection (naira on/off-ramp and P2P legs), with PDF/CSV fallback because bank coverage and history depth are unconfirmed.
3. Automatic USD price history (CoinGecko Analyst) so cost basis and disposal values appear with no manual lookups.
4. CBN NFEM daily rate store, since NRS circular 2026/21 reportedly converts USD gains at the NFEM rate on disposal date.
5. TIN validation/prefill (vendor now, NRS/JRB API when granted), so filing-ready profiles need no manual TIN entry.
Next: accountant journal export (CSV first), then Paystack for billing.

## Highest-priority open verifications
1. Mono: written quote, history depth, webhooks, bank list (Moniepoint, UBA), personal-use terms.
2. CBN: reuse licence for NFEM data and any bulk/API route.
3. NRS circular 2026/21 text: cost-side FX conversion and commencement.
4. CoinGecko Analyst depth (2013 vs 2018) and caching licence.
5. NDPC DCPMI thresholds/fees and NIMC/NIBSS licensing for identity checks.
