# CeeLedger Phase 3: how to develop and launch the product properly

Research date: 2026-12-08. No code was changed. This builds on the Phase 2 files in `/tmp/claude-0/s/443427491454/scratchpad/research/phase2/` (cited below as P2-KOINLY, P2-ACCT, P2-NRS, P2-LAW, P2-ICAN, P2-INTEG) and `/tmp/claude-0/s/443427491454/scratchpad/research/sources/00-popularity-ranking.md` (P2-RANK). I did not redo that work. Where a fact comes from those files I cite the file and, where useful, the original URL it carried.

## 0. Method, evidence tags, and limits (read first)

- **Evidence tags.**
  - [READ] = I read the whole page myself, via the Treg `treg.web.extract` route.
  - [SEARCH] = taken from a WebSearch result summary; the URL is real and was returned by search, but I did not read the page. Treat as secondary. Where two summaries disagreed I say so.
  - [P2] = taken from the Phase 2 files above (they carry their own grading).
  - UNSOURCED = my own knowledge or inference. Verify before relying on it.
  - **Recommendation** = my opinion, not a fact.
- **Fetch limits.** WebFetch could not resolve techcabal.com, nairametrics.com or most other hosts in this session (`getaddrinfo ENOTFOUND`, so those hosts are outside the session network allowlist). I stopped retrying them. Only four pages were read in full: Zoho Books Nigeria pricing, the BusinessDay write-up of the Quidax/IFS report, the Tradepal AI launch article, and (after the coordinator confirmed Treg is authorised for all web search and scraping) the TechCabal KeepAm article. Everything else is search-summary level. I did not call Firecrawl (credits may be exhausted).
- **No primary customer research exists yet.** Nothing here replaces interviews. Section 1 ends with the interviews that would falsify my segment choice.
- **Exchange rate used for naira arithmetic.** UNSOURCED assumption of about NGN 1,600 per USD. It matches the rate NRS Circular 2026/21 Illustration 3 uses [P2-LAW] and one salary article's statement that the naira moved from about 800 to about 1,600 since early 2024 [SEARCH] https://mctaba.com/learn/nigeria/software-developer-salaries-nigeria . Re-do every conversion at the live CBN rate before publishing.
- **Legal topics are research, not legal advice.** Section 5 lists what counsel must confirm.
- **Date context.** Today is 2026-12-08. The first filing season under the Nigeria Tax Act is for 2026 income, filed in 2027 on the preceding-year basis [P2-LAW section 16, from NRS Information Circular 2026/03]. The default individual deadline is 31 March; states override (LIRS extended the 2026 season to 14 April and reportedly 21 April; FCT-IRS to 30 April) [P2-NRS section 6]. The 2027 date is NOT VERIFIED. That is about 16 weeks away, which drives the roadmap in section 9.

---

## 1. Target segments and jobs-to-be-done

### 1.1 What the market evidence says (applies to all segments)

| Fact | Source | Tag |
|---|---|---|
| About 26.3 million Nigerians use or have used crypto; survey of 1,850 respondents by Quidax with IFS Insights | https://businessday.ng/technology/article/85-of-crypto-investors-in-nigeria-earn-below-n250000-monthly-report/ | [READ] |
| About 85% of retail crypto investors report monthly income below NGN 250,000; students are 43% of the investor base; "many others are self-employed professionals and freelancers" | same | [READ] |
| Stablecoins are the most commonly used cryptocurrencies | same | [READ] |
| Median monthly gain about USD 103 (headline) | https://techcabal.com/2025/10/28/nigerians-save-and-invest-with-crypto-should-regulation-follow/ | [SEARCH] |
| A different cut says over 60% of surveyed traders earn less than USD 50 a month, with USD 10 to 50 the most common range | https://intelpoint.co/insights/over-60-of-surveyed-nigerian-crypto-traders-earn-less-than-50-per-month-with-10-50-the-most-common-profit-range-36/ | [SEARCH] (conflicts with the USD 103 median; different definitions, not reconciled) |
| Over 65% of surveyed users transact below NGN 50,000; under 3% move above NGN 1 million | https://intelpoint.co/insights/over-65-of-surveyed-nigerian-crypto-users-transact-below-%e2%82%a650000-less-than-3-move-above-%e2%82%a61-million/ | [SEARCH] |
| Freelancers and gig workers are about 5.6% of surveyed users | https://intelpoint.co/?p=7678 (summary page of the Quidax data) | [SEARCH], page identity not confirmed |
| International exchanges plus informal WhatsApp/Telegram P2P are about 90% of the centralised market; informal channels process more than several local exchanges combined | https://techpoint.africa/news/binance-dominate-nigeria-crypto/ | [P2-RANK] |
| The first NGN 800,000 of income is taxed at 0%, then 15%, 18%, 21%, 23%, 25% above NGN 50m; gains are aggregated with other income | https://taxsummaries.pwc.com/Nigeria/Individual/Taxes-on-personal-income | [P2-LAW] |
| Every taxable person must file a return "whether or not liable to pay tax" (NTAA s.13(1)(a)) | [P2-NRS section 2] | [P2] |
| Failure to file or filing incomplete returns: NGN 100,000 first month, NGN 50,000 each later month (NTAA s.101) | [P2-NRS section 6] | [P2] |

**What this means (inference).** The mass market is young, low-income and low-volume. Most users will owe little or no tax because of the NGN 800,000 zero band, but they still have a filing duty and a record-keeping duty (6 years, NTAA s.31(5) [P2-NRS]). The ability to pay is concentrated in a minority: high-volume traders, merchants, USD-paid freelancers, salaried professionals with real crypto positions, and businesses. A product that only sells "your tax bill" to the median user sells to someone who owes nothing. Value for that user is proof, nil-return confidence and an accountant hand-off.

### 1.2 Segment cards

| | P2P trader | Salaried holder | Crypto freelancer paid in USDT | Small crypto business | Accountant serving them |
|---|---|---|---|---|---|
| **Situation** | Buys and sells USDT for naira on Binance/Bybit P2P, WhatsApp/Telegram groups, or in-app buy/sell; many small trades; bank credits arrive from third-party names | Has a salary with PAYE; holds BTC/USDT as savings or hedge; few trades a year | Foreign client pays USDT (TRC20/BEP20) or via exchange; converts to naira in bursts | OTC desk, P2P merchant operating as a business, crypto payment or remittance startup, merchant accepting USDT | Practice with 20 to 500 clients; some clients now have crypto; must sign a return or advise |
| **Core job** | "Show me my real profit and cash position per day, prove each naira credit matched a crypto release, and give my accountant clean books." | "Tell me in plain words whether my crypto adds to my tax, how much, and what to put in my return." | "Turn my USDT receipts into a naira foreign-income statement at the official rate, and tell me what to set aside." | "Keep audit-ready books, reconcile bank and wallet, and know what the NRS will see from my VASP counterparties." | "Take a client's messy history, get it reconciled fast, defend the numbers, and sign off once." |
| **Current workaround** | Spreadsheet, WhatsApp chat history, bank app screenshots (UNSOURCED) | Nothing, or an accountant at year end (UNSOURCED) | Notes app or nothing; foreign payers do not withhold, so no PAYE slip | Spreadsheets, an accountant, or Tradepal AI-type tools | Excel; Koinly or CoinLedger if the client is foreign-style (UNSOURCED for Nigerian practice) |
| **Hard data problem** | P2P has no API on most venues; Binance API reportedly skips P2P/fiat legs and exposes only about 6 months of P2P history [P2-KOINLY section 2d; P2-RANK] | Low: one or two exchange CSVs | Low: public-address import for TRC20/BEP20 | High: multi-wallet, multi-bank, staff payments | Aggregated problem across clients |
| **Legal hooks** | CBN rules of 5 Nov 2026 require licensing for P2P services and name-matching of bank account to KYC (secondary: https://daya.co/blog/cbn-stablecoin-rules-nigeria-2026 [P2-RANK]); NRS Circular 8.2: off-platform P2P means annual self-assessment | Gains stack on salary bands (NTA s.28(2)); rent relief 20% up to NGN 500,000 (s.30) [P2-LAW] | Worldwide income taxed; foreign earnings declared in naira at the official CBN rate; self-filing because foreign payers do not deduct [SEARCH] https://www.legit.ng/business-economy/economy/1676708-fg-explains-how-remote-workers-nigerians-taxed-rules and https://techcabal.com/2025/09/29/remote-workers-nigeria-income-tax-2026/ | NRS VASP notice: register by 30 Nov 2026, integrate with the VASP Tax Portal by 31 Dec 2026 [P2-NRS section 7; P2-LAW row 30]; SEC local-presence and capital hard stop 30 June 2027 [SEARCH] https://chambers.com/practice-guides/guides/blockchain-crypto-assets-2026/nigeria/trends-and-developments | NTAA s.33: a return is duly filed only by the taxpayer or an accredited tax agent; s.33(4) declaration of competence [P2-NRS section 4] |
| **Signal of ability to pay** | Medium to high for high-volume merchants; low for casual traders | Medium to high | High (USD income) but sample is small: about 5.6% of surveyed users [SEARCH] | High (business expense, penalty exposure up to NGN 10m a month for VASPs, NTAA s.109 [P2-NRS section 7]) | High per client but price-sensitive per head; buys per-client licences (Koinly sells accountant licences in packs starting at 5, one licence per client per year) https://support.koinly.io/en/articles/9490087-accountant-licenses [SEARCH] |
| **Main risk** | Fear of surveillance and drift to informal P2P: stakeholders warned the tax regime could push traders to unlicensed P2P https://nairametrics.com/2025/12/03/crypto-tax-may-push-nigerian-traders-to-p2p-stakeholders-warn-ahead-of-2026/ [SEARCH] | Low urgency, low willingness to pay for a few trades | Small segment; may be served by generic freelancer tax apps like KeepAm | Sales cycle, regulatory complexity (VASP status), competitor Tradepal AI (USD 50,000 pre-seed, targets OTC traders) https://www.nigeriastartupact.ng/tradepal-ai-launches-tax-compliance-platform-for-nigerias-new-tax-regime/ [READ] | Crypto competence is uneven; CITN's 2024 mandatory training included one session "Taxing Crypto Assets" https://portal.citn.org/wp-content/uploads/2024/03/Summary-of-2024-MPTP-Topics-Dates-and-Locations-corrected.pdf [SEARCH] |

Practitioner pool size (for sizing the accountant channel, not for revenue claims): CITN membership reported at 35,130 https://businessday.ng/?p=1141740 [SEARCH, undated]; ICAN total reported at 74,379 after an induction of 2,374 https://abokiforex.app/show-news/ican-inducts-2-374-warns-against-unethical-practices-punch [SEARCH, undated, unconfirmed]; ICAN inducted over 2,000 new members in Nov 2025 https://freelanews.com/ican-new-members-induction/ [SEARCH]. Overlap between the two bodies is UNSOURCED. The share of members who serve crypto clients is UNSOURCED and probably small.

### 1.3 Who to serve first (recommendation)

**Recommendation: build the beachhead around the accountant plus the P2P trader or small crypto merchant as one paired customer, and acquire self-serve users through USDT freelancers. Serve salaried holders last, through the free tier.**

Why:
1. **P2P and fiat-leg reconciliation is the clearest gap Koinly does not close** [P2-KOINLY section 2d, with Koinly forum links]. It is also the hardest data problem, which is a moat if solved and a death trap if started cold. Doing it with an accountant in the loop gives the product a human safety net while the matcher matures.
2. **Accountants solve three launch problems at once**: trust (a chartered professional vouches), correctness (they review numbers; NTAA s.33 means they or the taxpayer must file anyway) and distribution (each brings clients). It also supplies the golden-test reviewers needed in section 8.
3. **High-volume merchants have recurring needs** (monthly books, VASP-counterparty reconciliation), so they support subscriptions, whereas a casual holder needs one report a year.
4. **USDT freelancers are the fastest "aha"**: a public wallet address, no API keys, few transactions. They are the cheapest self-serve acquisition and the best word-of-mouth loop in remote-worker communities. KeepAm (offline-capable web app for remote workers and creators; Pro NGN 2,500, Business NGN 7,500; bank linking on the paid plan) already targets them with a generic tax-records tool that, per the article, has no crypto features https://techcabal.com/2026/02/03/nigerian-gig-workers-struggle-with-tax-rules-keepam-wants-to-guide-them/ [READ]. Differentiate on crypto depth and CBN-rate proof, and expect KeepAm-style users to compare you against a NGN 2,500 price.
5. **Salaried holders are numerous but low-urgency** (assumption). Give them the free preview and a "stack on your salary" band view, and let accountants and employers' HR channels bring them in.

**What would prove me wrong (run before Phase 1):** 15 interviews (5 accountants, 5 P2P traders or merchants, 5 freelancers). Kill the P2P-first bet if fewer than 3 of 5 traders will hand over bank statements to a new startup; if so, flip to freelancers-first and add P2P in public beta. Kill the accountant-first bet if fewer than 3 of 5 accountants say they currently have crypto clients they cannot serve.

### 1.4 Who else is already in the Nigerian tax-app space (competitors to track)

| Product | Notes | Source |
|---|---|---|
| Tradepal AI | Launched Jan 2026; compliance for individuals, SMEs and OTC traders; auditor read access; USD 50,000 pre-seed | https://www.nigeriastartupact.ng/tradepal-ai-launches-tax-compliance-platform-for-nigerias-new-tax-regime/ [READ] |
| KeepAm | Launched Jan 2026; web app that works offline and installs to the home screen; income and expense logging, receipt scans, invoices, tax plan and a "how much to set aside monthly" figure, deadline countdowns; PDF reports with unique IDs; free basic (20 entries), Pro NGN 2,500, Business NGN 7,500; paid plan enables bank linking via open banking; no crypto features mentioned; no user numbers given | https://techcabal.com/2026/02/03/nigerian-gig-workers-struggle-with-tax-rules-keepam-wants-to-guide-them/ [READ] |
| MiTax | Free tier; Business tier NGN 8,000 (individual price unclear) | https://mitax-website.pages.dev/pages/pricing.html [SEARCH] |
| AkountFly | AI bookkeeping for businesses, from NGN 11,500 a month, Growth NGN 30,000, Pro NGN 80,000 | https://nairametrics.com/2026/11/23/akountfly-unveils-ai-bookkeeping-app-to-help-nigerian-businesses-keep-tax-ready-records/ [SEARCH] |
| TaxStreem | Embeds tax compliance into business workflows for companies | https://nairametrics.com/2026/03/19/taxstreem-launches-to-embed-tax-compliance-into-everyday-business-workflows-for-nigerian-companies/ [SEARCH] |
| TaxFixNG, TaxEaseNG | App Store listings; contents not reviewed | https://apps.apple.com/mx/app/taxfixng/id6757308901 ; https://apps.apple.com/mx/app/taxeaseng/id6756018546 [SEARCH] |
| PwC Tax247 | Large-firm app; scope not reviewed | https://www.pwc.com/ng/tax247 [SEARCH] |
| Zoho Books Nigeria Edition | Naira pricing, VAT and e-invoicing, free plan for micro businesses | https://www.zoho.com/en-ng/books/pricing/ [READ] |

I found no evidence that any of these ingest crypto exchange history with P2P/bank reconciliation. That is an absence of evidence in a few searches, not proof. Verify by trialling each.

---

## 2. Value proposition, the first-session "aha", and onboarding for people who do not understand tax

### 2.1 Value proposition (recommendation)

**One line:** "Know your naira crypto tax, prove it, and hand it to your accountant."

Four pillars, each tied to something Koinly structurally does not do in Nigeria (see P2-KOINLY sections 2d, 4, 6 and 8):
1. **Nigerian rules built in.** USD-first gain converted at the CBN/NAFEM rate on the disposal date, shown on every line, with a switchable straight-naira method and the rule version used [P2-LAW section 4.2].
2. **P2P and bank reconciliation.** Match each naira credit to the crypto release.
3. **Every number explained.** Lot-by-lot trace, an assumptions list, and the naira effect of each unresolved issue.
4. **Accountant-ready.** Read-only workspace, evidence locker, sign-off, filing pack.

Plus a commercial pillar: **pay in naira, by transfer, per tax year, with no surprise top-ups.**

### 2.2 The first-session aha (recommendation)

The aha is not "we imported your data." It is: **"Here is your 2026 tax position in naira, here is how sure we are, and here are the three things that would change it most."**

Concrete definition: within the first session, ideally under 10 minutes, the user sees (a) a tax estimate shown as a range, (b) the count of unresolved issues ranked by naira impact, and (c) one fix that visibly moves the number. The "range then narrow" pattern follows the conservative-default design Koinly's accountant reviewer praises ("when it is not sure, it leaves the transaction unlabeled") https://cryptotaxmadeeasy.com/koinly-review/ [P2-KOINLY], while fixing Koinly's weakness that the zero-basis assumption sits buried in a report section.

Per-segment aha:
- Freelancer: paste a TRC20 or BEP20 address; see "7 payments, USD 4,200, NGN X at CBN rates on each date, proof attached."
- P2P trader: drop a Binance/Bybit P2P CSV and a bank statement; see "142 trades, 131 matched to bank credits, 11 need you, NGN Y at stake."
- Salaried holder: pick "I have a salary"; see which band the crypto gain lands in.
- Accountant: invite a client; see their exceptions queue ranked by naira exposure.

### 2.3 Onboarding flow for non-experts (recommendation)

Principles: ask three questions, apply safe defaults, never demand tax vocabulary, show consequences in naira, defer decisions.

| Step | Screen | What happens | Design rule |
|---|---|---|---|
| 0 | Landing and sign-up | Phone or email OTP; no card; no BVN or NIN at this stage | The NIN is also the individual's Tax ID, so it is high-sensitivity PII [P2-NRS section 5]; collect only for pack pre-fill later |
| 1 | Three questions | "Do you hold or trade crypto?" "Which year?" "Do you do it for a living?" (personal or business) | Mirrors the first-run interview in P2-KOINLY feature 20 and P2-ACCT section C3 |
| 2 | What do you have? | Choose: exchange export, wallet address, bank statement, "nothing yet, show me a sample" | Each option states what is stored and what is never stored; read-only keys only; show key scopes (P2-ACCT B2) |
| 3 | Import with a live "found so far" counter | Resumable; offline-aware; explains each skipped row | Show failures as fixable tasks, not errors |
| 4 | First result | Range, assumptions list, top 3 fixes by naira impact | Outcome-first copy ("You sold NGN 480,000 of BTC. This probably creates a taxable gain.") per P2-ACCT B2 |
| 5 | Fix one thing | Guided fix (missing deposit, unmatched transfer, P2P credit) | One tap to apply and watch the range tighten |
| 6 | Three decisions with defaults | Tax year label, cost method (FIFO default per Circular 9.3.3), who files | FIFO default and no retrospective switching are from NRS Circular 2026/21 [P2-LAW section 4.2] |
| 7 | Share or export | "Send to my accountant (read-only)" or "Get filing pack" (paywall here) | Paywall at the point of maximum value, as Koinly does https://koinly.io/pricing/ [P2-KOINLY section 5] |
| 8 | Season plan | "Your deadline is X for your state; here is what you still need" | Per-state override; default 31 March flagged as default [P2-NRS section 9] |

**Trust fear is an adoption barrier.** Reporting says trades are tied to TIN and NIN https://techcabal.com/2026/01/12/nigeria-crypto-tax-tin-nin/ and commentators say this "kills the privacy that drew many to crypto" https://businessday.ng/news/article/tax-overhaul-turns-crypto-from-escape-hatch-to-tax-base/ [SEARCH]. Put a plain statement on step 2: CeeLedger does not file anything for you, does not share data with any authority, and holds no funds (all three must be true before it is said; see section 5). A law-firm analysis questions the lawfulness of NRS tracking powers under the NDPA https://vlex.com/vid/nigeria-s-new-tax-1114840992 [SEARCH]; do not take a public position on that in the product.

---

## 3. Pricing and packaging

### 3.1 What price points the Nigerian market shows

| Benchmark | Price | Source | Tag |
|---|---|---|---|
| Koinly Newbie (100 txns), per tax year | USD 49, about NGN 78,400 at 1,600 | https://koinly.io/pricing/ | [P2-KOINLY] |
| Koinly Hodler (1,000 txns) | USD 99, about NGN 158,000 | same | [P2-KOINLY] |
| Zoho Books Nigeria Standard | NGN 4,320 a month, NGN 3,600 billed annually; Professional NGN 9,120 / 7,600; Free plan up to USD 50k revenue | https://www.zoho.com/en-ng/books/pricing/ | [READ] |
| KeepAm Pro / Business | NGN 2,500 / NGN 7,500 (period not stated in the article) | https://techcabal.com/2026/02/03/nigerian-gig-workers-struggle-with-tax-rules-keepam-wants-to-guide-them/ | [READ] |
| MiTax Business | NGN 8,000 | https://mitax-website.pages.dev/pages/pricing.html | [SEARCH] |
| AkountFly Starter / Growth / Pro | NGN 11,500 / 30,000 / 80,000 a month | https://nairametrics.com/2026/11/23/akountfly-unveils-ai-bookkeeping-app-to-help-nigerian-businesses-keep-tax-ready-records/ | [SEARCH] |
| Naira-denominated pricing is a deliberate hedge against currency swings (Zoho introduced naira pricing in 2020) | | https://guardian.ng/?p=2560262 | [SEARCH], vendor-friendly |
| Minimum wage | NGN 70,000 a month | https://taxsummaries.pwc.com/Nigeria/Individual/Taxes-on-personal-income | [P2-LAW], single source |
| 85% of retail crypto users earn under NGN 250,000 a month | | https://businessday.ng/technology/article/85-of-crypto-investors-in-nigeria-earn-below-n250000-monthly-report/ | [READ] |
| How Nigerians pay online: bank transfer 58% of Paystack transactions in 2023 (up from 28%), cards 36% | | https://techcabal.com/2024/05/14/paystack-bank-transfers/ | [SEARCH] |
| CBN data: web transfers about 51% of online payments | | https://techcabal.com/2024/12/27/everyone-does-transfers/ | [SEARCH] |
| Paystack local card fee 1.5% plus NGN 100, cap NGN 2,000 | | https://paystack.com/pricing [P2-INTEG] | [P2] |

**Arithmetic (inference):** Koinly's cheapest tier is about NGN 78,000, roughly 31% of the NGN 250,000 monthly income ceiling that 85% of users fall under. It is also USD-priced and card or crypto only, so a naira-native price is a real wedge. Local business SaaS sits at NGN 2,500 to 11,500 a month.

### 3.2 Models compared

| Model | Pros | Cons | Fit |
|---|---|---|---|
| Koinly-style: free preview, one-time paid report per tax year | Proven; see the number before paying; no subscription fear; paywall at the download moment [P2-KOINLY section 5] | Revenue is one lump per year; seasonal cash flow; per-transaction tiers create "pricing complexity" complaints (account-wide counting rule) [P2-KOINLY complaint 11] | Good for casual users |
| Monthly subscription | Smooth revenue; fits merchants and accountants who need monthly books | Subscription fatigue; failed recurring card charges (cards fail more often; transfers dominate) [SEARCH above] | Good for business tier |
| Pay-per-report with per-client licences for accountants | Matches how Koinly sells to accountants (one licence per client per year, packs from 5) https://support.koinly.io/en/articles/9490087-accountant-licenses | Accountants want predictable cost | Good for the practice tier |
| Freemium with usage limits only | Highest signup volume | Freemium conversion benchmarks are low: median 8% across products, "good" 3 to 5% and "great" 8 to 12% for freemium https://chartmogul.com/reports/saas-conversion-report/ ; another source puts freemium at 2.6% https://firstpagesage.com/seo-blog/saas-free-trial-conversion-rate-benchmarks/ [SEARCH both] | Needs a paywall tied to the report, not to features |
| Success fee (percent of tax saved) | Aligned | Disincentive risk and ethical problems; looks like tax-avoidance selling (UNSOURCED) | Reject |

### 3.3 Recommended packaging (all naira; numbers are recommendations anchored on the comparables above, not research findings)

**Principles:** free preview of the full tax figure and the risk range; charge when the user needs the filing pack or accountant hand-off; price per tax year, not per transaction count where possible; accept bank transfer, USSD or card, and optionally USDT; 7-day refund if no pack was generated (the Koinly norm [P2-KOINLY section 5]); publish every price including any top-up.

| Plan | Who | Includes | Suggested price per tax year (starting hypothesis to test) |
|---|---|---|---|
| Free | Everyone | Unlimited wallets and imports, tax estimate range, issues queue, 1 accountant read-only invite, 100 transactions of evidence storage | NGN 0 |
| Personal Lite | Salaried holder, freelancer, casual trader | Filing pack (PDF and XLSX), lot trace, evidence index, up to about 300 transactions | NGN 6,000 to 8,000 |
| Personal Plus | Active trader, freelancer with many payers | Same, up to about 3,000 transactions, bank-statement matching | NGN 15,000 to 25,000 |
| Trader / Merchant | High-volume P2P, small crypto business | Unlimited transactions, monthly books, multi-operator roles, daily cash position | NGN 15,000 to 40,000 a month, or about NGN 120,000 to 300,000 per year (hypothesis) |
| Practice | Accountant | Free practice seat and unlimited internal users; per active client per year: NGN 5,000 to 12,000 with volume bands; starter pack of 5 clients | See below |

Reasoning for the anchors: Zoho Books Standard at NGN 3,600 to 4,320 a month and KeepAm Pro at NGN 2,500 show what a Nigerian small user will pay monthly; an annual NGN 6,000 to 8,000 is roughly two months of that. The first-month late-filing penalty is NGN 100,000 [P2-NRS section 6], so a NGN 15,000 to 25,000 pack is 15 to 25% of one month's penalty, which is a defensible value frame. **Test price with a Van Westendorp-style survey or a landing-page smoke test in the private beta; do not trust these numbers.**

**Accountant per-client pricing (recommendation):** Koinly's model is licence packs (starter pack 5) with licences that expire if not assigned within 2 years, and the accountant platform is described as costing less than individual plans https://support.koinly.io/en/articles/9490087-accountant-licenses and https://support.koinly.io/en/articles/9762437-how-to-join-koinly-s-cpa-platform [SEARCH]. I could not find Koinly's accountant price list. Copy the structure, not an unknown price: seat free, pay per active client per tax year, let accountants resell at their own fee, and allow the client to pay instead. Never charge accountants for read-only invitees.

**Naira mechanics:**
- Bank transfer and USSD first; cards second. Bank transfers were 58% of Paystack's 2023 volume (above).
- Prices in naira, reviewed once a year with a published notice. Be ready for inflation; Zoho raised Nigerian prices in 2024 after four years https://techpoint.africa/news/zoho-price-increase-nigerians/ [SEARCH].
- Do not accept payments from unverified third parties in ways that look like crypto-for-fiat exchange (VASP perimeter, section 5).

**Unit-economics sanity check (inference):** at an average NGN 15,000 per paid filer, 1,000 payers is NGN 15 million, roughly USD 9,400. A lean team costs far more (section 9.4). Break-even needs on the order of 8,000 to 12,000 paid filers or a mix with merchant and practice plans. As a share of the 26.3 million users reported by Quidax that is about 0.03 to 0.05% [READ, arithmetic mine], so reachable, but not from consumers alone. This is why merchants and accountants matter.

---

## 4. Distribution

### 4.1 Accountant and tax-practitioner channel (ICAN, CITN, ANAN)

Facts:
- CITN states in secondary sources that it is the only body authorised to regulate tax practice and that only its members may practise taxation https://profexams.blogspot.com/2016/09/chartered-institute-of-taxation-of.html [SEARCH, blog; the Act text itself was not read: https://placng.org/lawsofnigeria/view2.php?sn=66]. CITN issues practising licences https://portal.citn.org/?p=910 and https://dailytrust.com/?p=1920646 [SEARCH]. NTAA defines a tax agent as a person certified by a professional body [P2-NRS section 4].
- CITN runs a Mandatory Professional Tax Programme (MPTP) with annual topic lists; the 2024 list included "Taxing Crypto Assets: An Insight for Tax Stakeholders" https://portal.citn.org/wp-content/uploads/2024/03/Summary-of-2024-MPTP-Topics-Dates-and-Locations-corrected.pdf [SEARCH].
- CITN's exam syllabus was updated effective October 2026 to the Nigeria Tax Act 2025 https://portal.citn.org/wp-content/uploads/2026/07/CITN-2026-UPDATED-2025-SYLLABUS.pdf [SEARCH]; whether digital assets feature: NOT VERIFIED.
- CITN signed a two-year MoU with ACCSA Global on digital skills in Oct 2026 https://www.thisdaylive.com/2026/10/28/citn-accsa-agree-on-framework-to-equip-tax-professionals-for-digital-era/ [SEARCH]. This shows the institute partners with technology and training providers.
- ICAN requires continuing education: reported as 40 credit hours a year, though sources differ (some say 90 hours over three years, others 120) https://www.learnsignal.com/blog/ican-nigeria-cpd-requirements-2026/ [SEARCH]. Confirm with ICAN.
- Phase 2 found no ICAN, CITN or Deloitte publication on crypto tax [P2-LAW section 0; P2-ICAN]. That is a content vacuum CeeLedger can fill.

Plan (recommendation):
1. **Advisory seat first.** Recruit one ICAN fellow and one CITN fellow as paid advisers (section 9.3). Their names on the product are the single strongest trust asset.
2. **CPD webinars.** Offer a free, practitioner-led session "Taxing virtual assets under NRS Circular 2026/21: worked examples" to CITN and ICAN district societies and ask for CPD or MPTP recognition. The recognition process, fees and criteria are UNSOURCED; ask each institute's education department.
3. **Pilot cohort.** 10 to 15 firms for the Season 0 private beta, offered a free practice seat, white-label cover page and a direct line to the product team.
4. **Practice-friendly mechanics.** Read-only by default, client-pays or firm-pays, no commission paid to accountants without an ethics check. Koinly's published affiliate rate is 20% (third-party directories say "up to 40%") https://koinly.io/affiliate/ and CoinLedger advertises 25% recurring for life https://help.coinledger.io/en/articles/5968702-how-can-i-join-the-affiliate-program [SEARCH]. Whether ICAN or CITN codes restrict accepting referral commissions from a vendor is UNSOURCED; ask the advisers before offering any revenue share. A safe alternative is free licences and CPD content instead of cash.
5. **Do not position CeeLedger as competing with accountants.** The software computes and evidences; the accountant signs.

### 4.2 Community: Telegram and WhatsApp

- DataReportal counted 107 million internet users in Nigeria in January 2025 https://datareportal.com/reports/digital-2025-nigeria [SEARCH]. WhatsApp was used by over 95% of Nigerian internet users aged 16+ in Q3 2024 per a Statista survey https://www.statista.com/statistics/1176101/leading-social-media-platforms-nigeria/ [SEARCH]; Statista's absolute-user projection (about 15 million) and another snippet (51 million) conflict, so use the survey share, not a head count.
- About 8 million Nigerians use Telegram (Check Point, via Nairametrics) https://nairametrics.com/2026/03/19/telegram-users-face-rising-cyber-threats-despite-43-5m-takedowns-report/ [SEARCH]; African crypto Telegram groups grew 183% from 2023 per a Bitget study (an exchange, so not independent) https://decrypt.co/289132/african-telegram-crypto-bitget [SEARCH].
- Informal WhatsApp/Telegram P2P is where a large share of trading happens [P2-RANK], so it is both the audience and the hardest data source.
- **Security warning for community marketing.** The Check Point/Nairametrics item above reports rising Telegram cyberattacks. Because CeeLedger asks users to connect exchange keys, phishing is a direct risk. Rule: never ask for keys in chat, publish one verified handle, and pin a "we will never DM you first" notice.

Tactics (recommendation):
- Tax clinics inside trader and freelancer groups with the group admin as partner; free calculators and worked examples.
- A WhatsApp number for support and capture (section 7 and feature ideas 1 and 2). WhatsApp Business messaging is charged per message; rates in search results conflict (utility about USD 0.0067 or 0.0101; marketing about USD 0.0516 or 0.062 for Nigeria from 1 Oct 2026). Check Meta's current rate card https://developers.facebook.com/docs/whatsapp/pricing ; third-party summaries: https://chatmaxima.com/whatsapp-api-pricing/nigeria/ and https://www.legit.ng/business-economy/technology/1727481-whatsapp-charge-nigerian-businesses-message-october-1-what-companies-know/ [SEARCH].

### 4.3 Exchange partnerships

- Under NTAA s.25 VASPs must file monthly returns including customer name, Tax ID and NIN, transaction type and value [P2-NRS section 7]. They therefore have a reason to give customers a tidy export. An "Export to CeeLedger" button costs them little and helps them answer customer tax questions.
- SEC rules: the Chambers 2026 guide says offshore VASPs targeting Nigeria must set up a capitalised local subsidiary or white-label with a NGN 2 billion local exchange, with a hard stop of 30 June 2027 https://chambers.com/practice-guides/guides/blockchain-crypto-assets-2026/nigeria/trends-and-developments [SEARCH]. SEC lists only Busha and Quidax in the ARIP exchange category [P2-RANK]. **Inference:** local registered exchanges are the durable partners; some global exchanges' Nigerian availability may change.
- I found no evidence that Quidax, Busha or Luno offer a downloadable tax report today (search returned nothing specific). NOT VERIFIED.
- Recommendation: start with local exchanges and the P0 connectors in P2-RANK (Binance, Bybit, Quidax, Luno). Do not take pay-per-trade affiliate money from exchanges at launch; it compromises neutrality and invites questions about CeeLedger acting as a referrer for investment products (see section 5.3). Co-marketing and listing in "How to export your history" guides is enough.

### 4.4 Content around the 2026 tax reform (recommendation)

Demand signal: Nigerian media have run extensive coverage of the reform's effect on freelancers and crypto (TechCabal, Techpoint, BusinessDay, Legit; see links above). No search volume data was retrieved: UNSOURCED.

Priority content, each tied to a free tool:
1. "Crypto tax in Nigeria 2026" explainer that walks through NRS Circular 2026/21 using its own Illustrations 1 to 3 as interactive examples [P2-LAW].
2. Free calculators: gain at the CBN rate; late-filing penalty (NGN 100,000 then NGN 50,000 a month [P2-NRS]); "do I even owe anything" against the NGN 800,000 band.
3. "What your exchange reports to the NRS" explainer (NTAA s.25 fields).
4. Freelancer guide: worldwide income, USDT receipts, foreign payers do not withhold.
5. Accountant pack: one-page cheat-sheets and a CPD webinar.
6. Honest "what is still unsettled" page: USD method vs naira method, 1% WHT and 1.5% stamp duty on tokens contested [P2-LAW section 12]. This is a trust builder with accountants.
7. A public changelog (section 8).

### 4.5 Referral mechanics (recommendation)

- **Pay on a qualifying event, not on signup.** Moniepoint's personal-banking referral pays when referred users transact, with terms changeable at its discretion https://businesspost.ng/banking/moniepoint-introduces-refer-and-earn-programme/ [SEARCH]. For CeeLedger the qualifying event is "referee generated a filing pack", rewarded with a credit against the referrer's next pack.
- **Accountant to client:** accountant invites a client; client gets the first import free; the accountant gets licence credit after the client's pack is signed off.
- **Referral fraud limits:** one reward per unique verified phone; no reward for self-referral; no paid-ad-sourced referrals (CoinLedger bars these and coupon sites) https://help.coinledger.io/en/articles/5968702-how-can-i-join-the-affiliate-program [SEARCH].
- **Compliance:** any referral reward is a promotion; check Nigerian advertising and consumer-protection rules before launch (UNSOURCED).
- **Coupons:** avoid stackable discounts that train users to wait for deals (Koinly runs "no discount codes" on Expert Review [P2-KOINLY section 4]).

---

## 5. Trust and regulatory positioning

### 5.1 What CeeLedger is and is not (recommendation: software only)

| Question | Position | Basis | What would change it |
|---|---|---|---|
| Tax agent? | **No.** A software tool for taxpayers and for accredited agents. | NTAA s.33: taxpayer may represent self or be represented by a tax agent accredited by the relevant tax authority; no return is duly filed except by the taxpayer or an accredited agent; "Tax Agent" means a person certified by a professional body [P2-NRS section 4]. Vendor is not a tax agent. | Filing on behalf of users, holding their portal credentials, or signing declarations |
| VASP? | **No, if it never holds, moves, exchanges or issues assets.** | NTAA Fifth Schedule para 1: those engaging in "exchange, trading, custody, or issuance" must register as VASPs; NRS FAQ: individuals buying, holding, selling, or moving their own assets do not register [P2-LAW section 15]; s.25 refers to services "related to the exchange, custody or management of virtual assets" and "management" is wide [P2-NRS section 7]. A pure bookkeeping tool that never holds keys is "probably outside" per P2-NRS; that needs counsel. | Any swap, payment, wallet, gift-card or custody feature in the same entity (P2-NRS notes the CeeSwap/CeePay/CeeGift family). Keep those in a separate legal entity, or do not build them. |
| Financial adviser? | **No.** Information and computation only; no buy, sell or hold recommendations. | ISA 2025 brings virtual and digital assets into the definition of securities; investment business is described as including dealing, arranging, management and advice, with SEC oversight https://www.pwc.com/ng/en/publications/summary-key-changes-investments-securities-act-2025.html and https://cryptoslate.com/crypto-laws/nigeria-investments-securities-act-2025-virtual-digital-assets/ [SEARCH]. How "advice" is defined, and whether information tools are out of scope, was NOT retrieved. SEC proposed rules on digital asset operations exist https://sec.gov.ng/for-investors/proposed-rules-digital-and-virtual-assets-operations-custody-and-markets/ [SEARCH]. | "Should you sell now to save tax?" nudges, tax-loss harvesting suggestions, or referral commissions from exchanges. A what-if view that only shows consequences, with no recommendation, is the line I propose; counsel must confirm. |
| Data controller / processor? | **Yes, likely both** (controller for its own users; processor for accountant clients). | GAID 2025: fintech is Ultra-High tier, registration fee NGN 250,000, annual Compliance Audit Return through a licensed DPCO (NGN 500,000 for under 25,000 data subjects), DPIA mandatory for financial services and cross-border transfer, breach notice to NDPC within 72 hours, DPO may be outsourced [P2-ICAN section 5]. Classification contested [P2-ACCT B2]. | Counsel to confirm tier |
| Filing channel? | **No.** No public Rev360 or state portal API; scripted login with user credentials is rejected. | [P2-NRS sections 1.2, 8] | NRS publishes a partner API (apply anyway, P2-NRS phase 3) |

### 5.2 Disclaimers and in-product statements (recommendation)

Put these where decisions happen, not only in terms:
1. On every export: "Prepared with CeeLedger rules version X (effective date), CBN rate source Y. Informational software output, not tax advice. CeeLedger is not an accredited tax agent and does not file returns." [P2-NRS phase 1 copy]
2. Beside the headline estimate: "Estimate range. Based on NRS Circular 2026/21 (administrative guidance). Legal status of parts of it is contested." Link to the unsettled-issues page [P2-LAW section 12].
3. Switchable method note (USD-referenced default vs straight-naira) showing both figures [P2-LAW section 4.2].
4. Assumption log with per-assumption naira effect (zero cost basis etc.).
5. For accountant sign-off: attestation text mirroring NTAA s.33(4), the accountant enters their own accreditation number; CeeLedger records it but does not vouch for it [P2-NRS phase 2].
6. State of what is stored, read-only key scopes, and what is never stored (no withdrawal-capable keys).

### 5.3 Professional review required (recommendation)

| Review | By whom | When | Output |
|---|---|---|---|
| Rule specification sign-off | Chartered accountant with tax qualification (ICAN and/or CITN fellow) | Before each rule-set version ships | Signed spec and golden-case sign-off (section 8) |
| Legal opinion on VASP, tax agent, ISA advice, NDPA tier and cross-border transfer | Nigerian fintech and securities counsel; data protection counsel | Before private beta | Written memo, re-checked before public beta |
| Security review | Independent pen test and architecture review | Before private beta (light) and before public beta (full) | Report and fix log |
| Content review of explainers | Chartered accountant | Before publishing | "Reviewed by, date" on each article |
| DPIA | Certified DPO (outsourced allowed) | Before private beta | Signed DPIA (GAID requires a DPIA for financial services and cross-border transfer, vetted by a certified DPO [P2-ICAN section 5]) |

### 5.4 Should there be an accuracy promise? (recommendation, later)

TurboTax's "100% Accurate Calculations Guarantee" reimburses penalties and interest caused by its own calculation errors but not the underlying tax, and it is limited by terms https://turbotax.intuit.com/corp/guarantees/ [SEARCH]. A bounded version (reimburse penalties and interest caused by a proven CeeLedger calculation error, capped, for filing packs signed off by an accountant) would be a powerful trust signal. Do not offer it before section 8's controls have run through one filing season and professional indemnity insurance is in place (insurance availability and cost: UNSOURCED).

### 5.5 Other trust items

- Only show regulator or certification marks you can prove, with a link and date checked (P2-ACCT B2). Koinly claims SOC 2 and ISO 27001 [P2-KOINLY section 4]; CeeLedger should publish a control narrative first and certify later (costs in section 9.4).
- Data location: primary datastore in Nigeria from launch; offshore only for non-personal or pseudonymised work with a CBDTI in place [P2-INTEG section 7]. The CBN localisation circular of 15 June 2026 applies by 1 Jan 2027 to licensed payment participants; indirect pressure through aggregators is expected [P2-INTEG].
- Breach plan: 72-hour NDPC notice [P2-ICAN section 5].

---

## 6. Product metrics and analytics privacy

### 6.1 Metric definitions and starting targets (targets are recommendations)

| Metric | Definition | Starting target | Notes |
|---|---|---|---|
| Activation | Share of new sign-ups who see a first tax estimate within their first session | 50% (private beta), 60% (public beta) | Counts only estimates built from a real import, not the sample |
| Time to first reconciled transaction (TTFRT) | Minutes from sign-up to the first transaction that is classified and balanced with no open flag | p50 under 10, p90 under 30 | Report separately per source type: wallet address, CSV, P2P plus bank |
| Import success rate | Imports completing with no row-level fatal errors, divided by import attempts, per connector | CSV for P0 exchanges 90% or higher; public address 95% or higher | Track "complete" (balance matches reported) separately from "partial" |
| Import completeness | Computed balance equals reported balance, per account | Report the share of accounts fully complete | Extends Koinly's calculated-vs-reported view [P2-KOINLY feature 15] |
| Unresolved-review rate | Open flagged transactions at export time: by count and by naira value | Under 5% by count and under 1% by naira value | Anti-gaming: reviewed states must record a reason; an "accepted assumption" is not "resolved" |
| Auto-match precision and recall | Human-verified sample of transfer and P2P-to-bank matches | Precision 98% or higher on auto-confirmed matches | Never auto-confirm below the confidence threshold |
| Post-export correction rate | Reports reissued because of a CeeLedger error | Under 1% of packs | The most important anti-vanity metric |
| Free-to-paid | Paid packs divided by users who reach an estimate | Aim for 3 to 5% overall, higher among users with 100+ transactions | Benchmarks: freemium 3 to 5% good, 8 to 12% great https://chartmogul.com/reports/saas-conversion-report/ ; trials with card 25 to 35% [SEARCH]. Different markets; use as order of magnitude only |
| Accountant sign-off rate | Packs with accountant sign-off divided by packs generated | Track from private beta | Proxy for trust |
| Accountant client activation | Clients invited who reach an estimate | 60% | |
| Support load | Contacts per 100 active users in season, first-response time, resolution time | Publish SLA | |
| Retention | Season-over-season for paid users; monthly for merchant plans | Track by cohort and tax year | Seasonality will distort monthly numbers |
| North-star candidate | Naira value of transactions that are reconciled and signed off | | Ties growth to correctness |

### 6.2 Analytics privacy (recommendation)

- **Legal frame.** NDPA and GAID: lawful basis required (consent, contract, legal obligation, legitimate interest); retention only as long as necessary; DPIA for financial services; cross-border transfer rules [P2-ICAN section 5].
- **Never put into analytics events:** amounts, wallet addresses, counterparty names, NIN or Tax ID, bank details, free text. Use event names plus coarse buckets (for example transaction count bands) and internal pseudonymous IDs.
- **No session replay on ledger or report screens.** Replay captures what is on screen; one review notes PostHog replay "inherently captures user behavior and potentially personal data visible on screen" https://posthog.com/blog/best-open-source-analytics-tools [SEARCH].
- **Self-host.** Plausible CE is cookieless, AGPL-3.0, no personal data, suited to marketing pages https://plausible.io/docs/self-hosting ; PostHog self-host is recommended only up to about 300,000 events a month and needs consent management for richer use https://posthog.com/blog/best-open-source-analytics-tools [SEARCH, vendor-authored comparison]. Licence statements conflict across sources; check the repositories.
- **Server-side events from our own backend**, so ad blockers and consent banners do not distort funnel data and no third-party SDK receives data.
- **Separate product analytics from accountant-client data.** An accountant's view of a client's data is never usable for CeeLedger's analytics beyond aggregate counts.
- **Document retention**: tax records 6 years (legal obligation) versus analytics retention of 13 months or less (UNSOURCED figure; set with counsel). Note the tension in P2-ICAN section 5 between the 6-year retention duty and data-minimisation.

---

## 7. Support model

**Recommendation: three layers, staffed for the January to April peak.**

1. **In-app, contextual (target deflection of most tickets).** Every exception shows why it happened, how to fix it and what it does to the number if ignored (P2-ACCT feature 18). Exchange-specific export guides with screenshots (CoinLedger runs one help article per exchange CSV [P2-KOINLY section 1]). A search that answers "what does this mean for my tax" with a cited line from the rule set, never with improvised advice.
2. **WhatsApp as the human channel.** Rationale: WhatsApp reaches most Nigerian internet users (Statista survey above). Mechanics: user-initiated chats; a bot that handles status, "what do I still need", and "send my pack"; hand-off to a human with context. Cost: per-message charges apply to business-initiated messages; user-initiated service windows are reported free for 24 hours [SEARCH, conflicting rates, see 4.2]. Keep sensitive data (amounts, keys, NIN) out of chat; send a secure link instead.
3. **Email and ticket system for complex cases**, with the tax content owner (a chartered accountant) answering rule questions in writing. Boundary: support explains what the software computed and why; it does not give personal tax advice (section 5).

**Published SLA (recommendation):** first response within 4 business hours in Lagos hours during season, 1 business day otherwise; weekend cover Jan to Apr. This answers Koinly's biggest service complaint, "I get one email every 2-3 days" and a looping AI assistant (complaint 10 in P2-KOINLY, quoting Trustpilot via a competitor), balanced by the counter-evidence that Koinly replies to all low-star Trustpilot reviews [P2-KOINLY].

**Staffing:** UNSOURCED ratio; start with 1 agent per about 1,500 active users in season and measure. Two agents plus the tax content owner for a 150-user private beta is generous on purpose.

**Accountant marketplace (phase 3, recommendation):**
- Do not build before there are 50 or more vetted practitioners who have used the practice tier. Start as a directory of firms who opted in, with fixed-fee quotes.
- Eligibility: CITN or ICAN member in good standing and, where applicable, an accreditation number entered and checked by hand; CeeLedger does not vouch for their advice.
- Fixed, published fee bands, in contrast to Koinly's "dynamic pricing" in peak months and 4 to 6 week turnaround [P2-KOINLY section 4].
- Revenue: a flat listing fee or a take rate is UNSOURCED; test both. Check with the advisers whether referral fees from a vendor to a practitioner are allowed.
- Risk: facilitating tax advice may create duty-of-care exposure; use clear independent-contractor terms and counsel review. The CITN claim of exclusivity over tax practice (secondary) argues for using only licensed members.

---

## 8. Quality assurance for tax numbers

### 8.1 What good practice looks like (sources)

- **IRS Direct File** separated a standalone tax-logic engine (the Fact Graph, with a Fact Dictionary of rules) from the app; testing layers were scenario tests (apply a scenario, check the expected tax), fact-dictionary tests, post-submission tests, all tests on pre-merge, and manual subject-matter-expert testing https://forge.niblock.tech/oss/direct-file/src/branch/main/docs/adr/tax-logic-testing-strategy.md [SEARCH, mirror of repo docs]; official repositories https://github.com/IRS-Public/direct-file and https://github.com/IRS-Public/fact-graph [SEARCH]. Direct File was reportedly shut down in 2025, so the code is archived [SEARCH].
- **IRS MeF Assurance Testing System (ATS)**: developers must pass published scenarios per tax type before acceptance, scenarios are republished each year, and passing ATS "does not cover every condition" so developers self-test beyond it https://irs.gov/e-file-providers/modernized-e-file-mef-assurance-testing-system-ats and https://www.irs.gov/pub/irs-pdf/p5078.pdf [SEARCH]. There is no equivalent in Nigeria (the NRS publishes no scenario suite as far as P2-NRS found), so CeeLedger must build its own and publish it.

### 8.2 CeeLedger QA design (recommendation)

1. **Rules as data, not code.** A versioned rule set (YAML or JSON) holds bands, rates, rate-source policy, cost-method policy, category treatments (Circular tables), each with a citation (document, paragraph, URL, date read), an effective date range and a status (statute, administrative guidance, contested). The engine takes `(ledger, rule_set_version, options)` and returns numbers plus a trace.
2. **Immutable versions.** Never edit a released rule set; publish a new version with an effective-from date and migration note. Every report stores the version and rate-table hash, so a 2026 pack can be regenerated byte-for-byte [P2-KOINLY feature 3].
3. **Golden test cases signed off by a chartered accountant.**
   - Seed with the NRS Circular 2026/21 illustrations: Illustration 1 (stamp duty on 1 BTC, 1.5% leaves 0.985 BTC), Illustration 2 (cost NGN 1,000,000 at NGN 1,000 per USD gives USD 1,000; proceeds NGN 1,970,000 at NGN 1,500 gives USD 1,313.33; gain USD 313.33; taxable NGN 470,000), Illustration 3 (swap 2 ETH with cost USD 3,000, FMV USD 4,000, rate NGN 1,600 gives NGN 1,600,000; 1% WHT equals 0.02 ETH) [P2-LAW section 4.2].
   - Add cases per category: stablecoin disposal, own-wallet transfer, gift (NTA s.36(2)), airdrop and fork with and without FMV, staking income, wrapped tokens, loss ring-fencing (s.28(3)(b) proviso), FIFO versus weighted average, P2P category A/B/C, WHT credit, pre-2026 disposals under the old 10% regime (Circular 2026/03), year boundary (31 Dec disposals), salary stacking over the bands, rent relief.
   - Each case file: inputs, expected outputs, the paragraph that justifies each expected number, the reviewer's name, credential, and date.
   - **Two-reviewer rule:** one accountant derives the expected result independently in a spreadsheet before seeing engine output (blind derivation); a second signs off the case. A case is "golden" only after both.
4. **Regression suites.** Run on every change, pre-merge (Direct File pattern): golden cases; property tests (holdings never negative after matching; lot quantities conserve; gain equals proceeds minus basis minus costs; FIFO order is stable under re-import; currency conversions use the stated date and rate); metamorphic tests (shuffling input order does not change results; splitting a trade into two equal halves changes nothing material); idempotent re-import; snapshot tests of exported packs.
5. **Differential check.** For beta clients, the accountant reproduces the figure by hand or spreadsheet; discrepancies become new golden cases.
6. **Release gate.** No rule-set version reaches users without: all golden cases green; signed change record; legal note if the change depends on contested guidance; changelog entry; rollback plan.
7. **Public changelog and known-issues page.** Publish each rule change, each bug that changed a number, who reviewed, and the effect size. Koinly runs public feedback boards for roadmap [P2-KOINLY section 7]; a numbers changelog goes further. When a bug changes a user's number, notify the user and the accountant and show before and after.
8. **Official-text drift watch.** The sources are moving: certified NTA/NTAA wording not yet read, WHT regulations (reported effective 1 Jan 2027), CBN regulations, NRS circular amendments [P2-LAW section 13]. Assign a named owner to check NRS, CBN, SEC and state portals weekly in season and monthly otherwise, and file a dated log entry each time.
9. **Rate and price data QA.** CBN/NAFEM rate series: check against a second source; flag gaps; store rate source and fetch time per line. Which "NAFEM rate" (buy, sell, mid, closing) the NRS means is NOT VERIFIED [P2-LAW section 13]; make it a configured, sourced setting and ask the NRS in writing. Prices must come from an aggregator "approved by the Service" (Circular 9.2(2)); the approved list was not found [P2-LAW section 13].
10. **Incident process.** Severity levels; any wrong-number incident gets a written post-mortem and a new golden case.

---

## 9. Roadmap, team, costs

### 9.1 Phased plan with exit criteria

Dates assume work starts mid-December 2026. The first NTA filing season (2026 income) runs roughly January to April 2027. Realistically CeeLedger can run a controlled pilot in that season, not a full launch.

| Phase | Window | Scope | Exit criteria (all must hold; numbers are recommendations) |
|---|---|---|---|
| **0. Foundations** | 8 Dec 2026 to about 22 Jan 2027 | Counsel memos (section 5); advisers signed; DPIA; rules engine v0 with Circular illustrations 1 to 3 as golden cases; ledger core; CSV importers for Binance, Bybit, Quidax, Luno (P0 in P2-RANK); CBN rate store; Nigerian hosting decided; security baseline; interviews (section 1.3) | Golden suite signed off by two accountants and green; legal memo says "software only" is defensible or names the change; two advisers on contract; DPIA signed; interview results do not trigger the kill rules in section 1.3 |
| **1. Private beta ("Season 0")** | about 25 Jan to 30 Apr 2027 | Invite-only: 10 to 15 firms and about 100 to 150 end users; concierge support; estimate plus filing pack; no direct filing; accountant sign-off flow; manual bank-statement matching for P2P | Post-export correction rate under 2%; all golden and differential-check discrepancies resolved or documented; import success 90% or higher on P0 CSVs; unresolved naira value under 2% at export for at least 70% of packs; 60% or more of firms say they would pay; at least 25 packs signed off by accountants; zero security incidents; pen test (light) fixes closed. **Gate:** if golden cases are not signed off by 31 Jan 2027, do not show tax figures to end users; run accountant workpaper-only mode |
| **2. Public beta** | May to Oct 2027 | Self-serve open; paywall on; Paystack billing (needed before paid launch, P2-INTEG); Mono bank connection after a quote [P2-INTEG]; P1 connectors (OKX, KuCoin, Gate, Bitget, on-chain USDT); late-filer campaign (those who missed the first deadline face NGN 100,000 then NGN 50,000 a month, so demand may extend into April to June); full pen test; support SLA live; public changelog | 2,000+ registered users; activation 55%+; TTFRT p50 under 10 minutes; free-to-paid 3%+ among users with an estimate; post-export correction rate under 1%; support first response within SLA 90% of the time; NPS or CSAT target set from beta baseline; 30+ firms active; at least one local exchange partnership; legal memo refreshed |
| **3. First full filing season** | Nov 2027 to Apr 2028 (2027 income) | Season launch; state calendar with overrides; accountant marketplace pilot; merchant plan; SOC 2 Type 1 or control narrative published; "NRS mirror" report (feature idea 3) if data allows; accuracy promise decision | Paid filers and practice revenue at or above plan (section 3 sanity check); correction rate under 1%; support SLA kept through the peak; no regulatory notice; zero customer-data incident |

**Plan B (recommended if Phase 0 slips):** skip Season 0 for end users, run accountant-only workpaper mode in Q1 2027, and target a May 2027 public beta, keeping the same exit criteria.

### 9.2 Dependencies and open verifications that gate the plan

- Certified NTA/NTAA wording, state deadline for 2026 income, CBN/NAFEM rate definition, approved-aggregator list, WHT Regulations 2026 digital-asset rows, CBN Non-Security Virtual Assets Regulations text [P2-LAW section 13].
- NRS partner or Tax ID API access (apply by letter) and accreditation rules for vendors [P2-NRS section 10].
- Mono quote and bank coverage; Binance P2P history depth [P2-INTEG; P2-RANK].

### 9.3 Team roles

| Role | Phase needed | Engagement | Why |
|---|---|---|---|
| Founder or product lead | 0 | Full time | Decisions, interviews |
| **ICAN or CITN adviser** (fellow, ideally with state or federal revenue-service experience) | 0 | Paid retainer; named advisory seat | Rule sign-off authority, credibility; also checks ethics of accountant incentives |
| Tax content owner (chartered accountant, ACA or ACTI) | 0 | Full time by Phase 1 | Owns rule sets, golden cases, explainers, support escalations |
| **Legal counsel** (fintech, securities, data protection) | 0 | Retainer plus project fees | VASP, tax-agent, ISA advice and NDPA questions (section 5) |
| **Security lead** | 0 | Fractional at first, full time by Phase 2 | Key custody (read-only exchange keys, bank data), NDPA breach duties, pen tests, control narrative |
| DPO | 0 | May be outsourced; GAID says the DPO may fulfil tasks on a service contract [P2-ICAN section 5] | Registration, DPIA, CAR via DPCO |
| Backend and ledger engineers (2) | 0 | Full time | Ledger, rules engine, matching |
| Integrations engineer (1) | 0 | Full time | Exchange CSV and API, wallets, rate store |
| Frontend and mobile engineer (1) | 0 | Full time | PWA with data budget (P2-ACCT B2) |
| QA and tax-rules engineer (1) | 1 | Full time | Golden suite, property tests, release gate |
| Designer | 0 | Contract then full time | Plain-language and accountant UX (P2-ACCT part C) |
| Support lead and 1 to 2 agents | 1 | Seasonal scaling | Section 7 |
| Partnerships and community lead | 1 | Full time | Institutes, exchanges, communities |
| Data and analytics | 2 | Fractional | Metrics and privacy |

### 9.4 Rough costs where sources exist

All figures are budgeting orders of magnitude. Rows marked UNSOURCED have no source and need quotes.

| Item | Figure | Source | Tag |
|---|---|---|---|
| Penetration test, small scoped web, API or SaaS | USD 5,000 to 10,000 to start; typical commercial USD 10,000 to 35,000 | https://www.blazeinfosec.com/post/how-much-does-penetration-testing-cost/ | [SEARCH] vendor |
| SOC 2 Type 1 audit | USD 7,500 to 15,000 for small and mid-size; lean first-year all-in USD 15,000 to 40,000 | https://drata.com/learn/soc-2/cost (range via search) and another source | [SEARCH] vendor |
| ISO 27001, consultant-led | USD 20,000 to 60,000 | https://www.probo.com/hub/iso27001-certification-cost | [SEARCH] vendor |
| NDPC registration, Ultra-High tier for fintech | NGN 250,000 | GAID 2025 Schedule 7 [P2-ICAN section 5] | [P2] |
| NDPC Compliance Audit Return, tier C (under 25,000 data subjects) | NGN 500,000 a year, filed via a DPCO | GAID Schedule 10 [P2-ICAN section 5] | [P2] |
| Mono Connect Basic (100 accounts) | NGN 50,000 a month; Real-time Sync NGN 100 per call | https://docs.mono.co [P2-INTEG] | [P2] |
| CoinGecko Analyst plan for price history | USD 129 a month | https://docs.coingecko.com [P2-INTEG] | [P2] |
| Paystack local card fee | 1.5% plus NGN 100, cap NGN 2,000 | https://paystack.com/pricing [P2-INTEG] | [P2] |
| Software developer pay in Nigeria | Payscale average base about NGN 1.5m a year (all levels); Levels.fyi Lagos median total compensation about NGN 5.6m, 75th percentile about NGN 12.3m, the data conflict in basis | https://www.payscale.com/research/NG/Job=Software_Developer/Salary ; https://www.levels.fyi/t/software-engineer/locations/lagos-nga | [SEARCH] |
| Currency risk on USD-priced costs | Naira roughly halved against the dollar since early 2024 | https://mctaba.com/learn/nigeria/software-developer-salaries-nigeria | [SEARCH] |
| Nigerian hosting (Rack Centre, MainOne, etc.) | Not published | https://rack-centre.com/cloud/ [P2-INTEG] | UNSOURCED price |
| Counsel retainer, adviser retainer, professional indemnity insurance, WhatsApp BSP fees | none found | | UNSOURCED |

**Back-of-envelope annual run rate (UNSOURCED aggregation of the sourced unit numbers above):** a core team of 8 to 10 at Levels.fyi 75th-percentile Lagos pay (about NGN 12m each) is about NGN 100m to 120m a year, which is roughly USD 60,000 to 75,000 at 1,600; add advisers, counsel, insurance, tools and certifications and plan for about USD 120,000 to 200,000 for the first 12 months. A salary survey is not a quote; confirm with real offers.

---

## 10. Risks and kill criteria

| # | Risk | Evidence | Mitigation | Kill or pivot criterion (recommendation) |
|---|---|---|---|---|
| 1 | **Rules change or are struck down.** The NRS Circular is administrative guidance with no stated effective date; the 1% WHT and 1.5% stamp duty on tokens are contested; the USD method is not in the statute | [P2-LAW sections 1, 5, 12] | Rules as data, dual-method display, drift watch (section 8) | If a court or NRS invalidates the USD-referenced method and the replacement is unclear for more than a season, freeze packs and run estimate-only mode |
| 2 | **Wrong numbers cause user penalties** | Late or inaccurate return penalty NGN 100,000 then NGN 50,000 a month [P2-NRS section 6] | Section 8; accountant sign-off; accuracy promise only after a season | Post-export correction rate above 3% for two consecutive weeks in season: halt new exports until fixed |
| 3 | **Regulatory perimeter (VASP, adviser, tax agent)** | NTAA s.25, Fifth Schedule; ISA 2025 [P2-NRS; SEARCH] | Software-only design; separate entity for any custody or swap product; counsel | Counsel says core features fall inside a regulated activity and a licence is unattainable in 12 months: remove or restructure those features; if that gutting is necessary, stop |
| 4 | **Data protection and breach** | GAID duties, 72-hour notice; NIN as Tax ID [P2-ICAN; P2-NRS] | Nigerian hosting, minimisation, read-only keys, pen tests | Any breach exposing identity or bank data: freeze new imports until root cause is fixed and NDPC notified; two breaches in a year: pause |
| 5 | **Users will not pay or will not connect bank data** | 85% under NGN 250,000 a month [READ]; surveillance fears [SEARCH] | Free preview, naira pricing, accountant-paid licences | Private beta: under 20% of invited users complete a bank-statement upload, or under 3% of estimate-viewers pay by end of Phase 2: switch to accountant-led B2B2C only |
| 6 | **Drift of P2P to informal channels or a collapse in P2P volume** | https://nairametrics.com/2025/12/03/crypto-tax-may-push-nigerian-traders-to-p2p-stakeholders-warn-ahead-of-2026/ [SEARCH]; CBN P2P licensing from 5 Nov 2026 [P2-RANK]; closures of Paxful and NoOnes [P2-RANK] | Keep manual and CSV paths; serve freelancers and holders too | Merchant segment under 200 active accounts after Phase 2: deprioritise P2P matching |
| 7 | **Competition** (Tradepal AI, KeepAm, MiTax, global tools adding Nigeria, exchanges bundling tax reports) | Section 1.4 | Depth in P2P reconciliation, accountant channel, explain-every-number | A global tool or an exchange ships a free, accurate Nigerian pack with P2P support: narrow to accountant workspace |
| 8 | **Data access**: no P2P API, Binance P2P history about 6 months, bank aggregator coverage and cost unconfirmed | [P2-RANK; P2-INTEG] | CSV, statements, capture tools (feature ideas 1, 2, 20, 21) | Import success under 80% on P0 CSVs after Phase 1: stop adding features, fix imports |
| 9 | **Accountants do not adopt** | Unknown crypto demand in practices; CITN training had one crypto session in 2024 | Pilot firms, CPD, white-label | Fewer than 10 firms active by end of Phase 2: reassess B2B2C thesis |
| 10 | **Cash runway and naira volatility** | Naira roughly halved since 2024; USD-priced vendor costs [SEARCH] | Naira revenue, naira costs where possible, annual price review | Less than 6 months of cash with Phase 2 exit criteria unmet: stop and return to concierge model |
| 11 | **Founder and staff liability, ethics** (accountant commissions, advice boundary) | UNSOURCED | Advisers, written policies | Adviser objects to a commercial practice: change it |
| 12 | **Phishing and impersonation** around API keys | Telegram attack reporting [SEARCH] | Verified channels, never ask for keys in chat | Credential-theft campaign using CeeLedger's name: pause key-based connections until mitigated |

**Global stop rule (recommendation):** after Phase 2, if there are fewer than 500 paying filers plus practice licences, a correction rate above 1%, and no signed exchange or institute partner, do not proceed to a full-season marketing push. Pivot to an accountant workspace sold per firm, or stop.

---

## 11. Twenty new feature ideas (not in Phase 2 lists)

I checked P2-KOINLY (25 ideas), P2-ACCT (20 features, UX brief) and P2-NRS/P2-INTEG for overlap. Offline PWA, plain-English toggle, Pidgin and language options, deadline reminders, evidence locker, read-only roles, explainable matching and basis-assumption choices are already covered, so they are excluded. Effort: S is under 2 engineer-weeks, M about 2 to 8, L over 8 (my estimate).

| # | Idea | Who benefits | Effort | Why it is new and what it rests on |
|---|---|---|---|---|
| 1 | **Forward-to-ledger capture**: forward a bank credit alert, exchange email or P2P order screenshot to a WhatsApp number or email address; OCR creates a draft transaction for review | P2P traders, salaried holders | M | Binance exposes only about 6 months of P2P history and many P2P venues have no API [P2-RANK]; P2-KOINLY #8 covers screenshot OCR inside the app, not forwarding from where users already are |
| 2 | **One-line trade logging bot** on WhatsApp or Telegram ("sold 200 USDT at 1,650 to Ade") | Informal P2P traders and merchants | M | Informal WhatsApp/Telegram P2P has no export [P2-RANK] |
| 3 | **NRS-mirror report**: estimate what each VASP counterparty has reported about you (name, Tax ID, type, value per NTAA s.25) and flag mismatches against your records | All users, accountants | L | NTAA s.25 fields [P2-NRS section 7]; P2-NRS notes cross-checking but proposes no feature. Depends on exchange export fields |
| 4 | **Proof-of-foreign-income letter**: dated, CBN-rate-stamped summary of USDT receipts by client and invoice, for banks, embassies and landlords | USDT freelancers | M | Not in earlier lists; rests on foreign earnings being declared in naira at the official rate [SEARCH] |
| 5 | **Freelance payout import** (Payoneer, Wise, PayPal, Deel, Upwork exports) converted at CBN rates alongside USDT | USDT freelancers | M | Worldwide income applies to all sources, not only crypto [SEARCH above]; none of the earlier lists import fiat payout platforms |
| 6 | **Tax set-aside planner**: a running "hold back NGN X" figure based on year-to-date estimate, including unrealised crypto exposure | Freelancers, traders | S | New relative to Phase 2, but KeepAm already shows a monthly set-aside figure for fiat income [READ], so this is table stakes for freelancers, not a differentiator; the crypto-aware version is the new part. Wording must avoid advice (section 5) |
| 7 | **Accountant engagement kit**: engagement letter template for crypto clients, scope, fee, evidence checklist, and a declaration modelled on NTAA s.33(4) | Accountants | M | P2-ACCT notes Karbon and TaxDome engagement-letter packs; no crypto-specific kit proposed |
| 8 | **CPD micro-lessons** accredited for CITN MPTP or ICAN MCPE hours, built from the worked examples | Accountants | M | Depends on accreditation (UNSOURCED process); CITN MPTP and ICAN continuing education exist [SEARCH] |
| 9 | **Rule-change impact simulator**: when a rule version changes, show each client's before and after naira delta and who is affected, before applying | Accountants, users | M | P2-KOINLY #3 versions reports; it does not preview the delta across a client book |
| 10 | **Cited Q&A over official texts** (Circular, NTA, NTAA, CBN rules) that quotes the paragraph and refuses when unsure | Everyone, support team | L | Reduces tickets and gives a clear boundary against advice; requires strict retrieval and refusal evaluation |
| 11 | **Gift-chain basis tracker**: record gifts given and received with the donor's basis carried to the donee (NTA s.36(2); Circular table item 15) with documents | Salaried holders, families | M | Gifts defer the gain to the recipient [P2-LAW section 11 row 32]; no earlier feature tracks the chain |
| 12 | **Stack-on-salary band view and rent-relief capture**: show which band crypto gains land in after salary and the 20% (max NGN 500,000) rent relief | Salaried holders | M | Gains aggregate with other income and rent relief exists [P2-LAW section 3]; earlier work covers the engine, not this explanation view |
| 13 | **Remaining zero-band meter**: how much of the NGN 800,000 zero band is left this year (display of facts, no recommendation) | Salaried holders, casual traders | S | Zero band confirmed [P2-LAW]; keep copy informational |
| 14 | **Crypto payroll helper**: record staff paid in USDT at FMV on the payroll date using the monthly CBN rate, with employee and PAYE lines | Small crypto businesses | M | Circular 6.1.1(3) and table items 6 and 7 [P2-LAW section 4.2] |
| 15 | **VASP and OTC readiness tracker**: checklist of NRS registration (30 Nov 2026), portal integration (31 Dec 2026), SEC local-presence deadline (30 June 2027), record retention (7 years) with uploads and status | OTC desks, merchants, accountants | S | Dates in [P2-NRS section 7] and [SEARCH Chambers]; tracking only, not legal advice |
| 16 | **Operator roles for multi-agent P2P merchants**: owner, trader, cashier with limited views and shift reconciliation | Small crypto businesses | M | P2-ACCT roles are accountant-centred; merchants with staff are not covered |
| 17 | **Stablecoin depeg flag**: tag disposals where the stablecoin price deviates from 1 beyond a set tolerance and show the gain impact | All users, accountants | S | Circular treats stablecoin gains as "nil or negligible" measured against the pegged fiat [P2-LAW section 4.2]; depegs break that assumption |
| 18 | **VAT-on-fees capture**: separate fee lines subject to 7.5% VAT (exchange, custody, brokerage fees) for businesses | Small crypto businesses, accountants | S | Circular 6.2(2) [P2-LAW section 5]; P2-KOINLY #4 covers WHT and stamp duty, not VAT on fees |
| 19 | **Source-of-funds pack**: chain-of-custody summary for a given naira credit or withdrawal (origin, path, bank match) for bank queries | P2P traders, freelancers | M | CBN rules of Nov 2026 require bank-name and KYC matching [P2-RANK]; none of the earlier lists produce a per-credit provenance document |
| 20 | **P2P order capture extension** (browser extension or share-sheet) that saves the order confirmation as the user completes a trade | P2P traders | L | Binance P2P API covers only about 6 months [P2-RANK]. Fragile and terms-of-service sensitive; counsel and platform terms review first |

---

## 12. Top recommendations (summary)

1. Make the accountant plus P2P trader or merchant the private-beta beachhead; acquire self-serve users through USDT freelancers; salaried holders via the free tier (section 1.3). Validate with 15 interviews first.
2. Position as software only: not a tax agent, not a VASP, not an adviser, not a filing channel; get counsel's written view before beta (section 5).
3. Aha = a naira tax range with the top three fixes ranked by naira impact, inside 10 minutes (section 2.2).
4. Free preview, paid filing pack per tax year, naira pricing, pay by transfer; test NGN 6,000 to 8,000 Lite and NGN 15,000 to 25,000 Plus; accountants free seat plus per-client licence (section 3).
5. Recruit an ICAN or CITN adviser and run CPD webinars; no cash commissions to accountants until the advisers clear it (section 4.1).
6. Rules as versioned data; golden cases from NRS Circular 2026/21 illustrations, blind-derived and signed by two chartered accountants; public changelog (section 8).
7. Run a controlled "Season 0" private beta in Q1 2027; do not show numbers to end users if the golden suite is not signed off by 31 Jan 2027 (section 9.1).
8. Measure post-export correction rate and unresolved naira value, not just conversion (section 6).
9. Privacy-first analytics: self-hosted, no replay on ledger screens, no amounts or identifiers in events (section 6.2).
10. Set kill criteria now and stick to them (section 10).

## 13. Gaps and verification list

- No primary interviews; all willingness-to-pay figures are hypotheses.
- Quidax/IFS report read only through press summaries; freelancer share and median gain figures conflict across summaries.
- ICAN and CITN membership figures are undated and unconfirmed; ICAN CPD hours conflict.
- Whether CITN or ICAN accept CPD recognition from vendors, and whether either restricts vendor referral commissions: UNSOURCED.
- WhatsApp Business rates conflict; confirm on Meta's rate card.
- ISA 2025 definition of advice and its treatment of information tools: not retrieved. SEC proposed digital asset rules not read.
- Koinly's accountant licence prices and Nigeria support: not found.
- Whether any competitor handles P2P and bank reconciliation: not verified (trial each product).
- Competitor pricing for TaxFixNG, TaxEaseNG, TaxStreem, PwC Tax247: not retrieved.
- All Phase 2 open items about certified statute text, CBN rate definition, approved aggregators and WHT regulations still stand [P2-LAW section 13; P2-NRS section 10].
