# Koinly teardown for CeeLedger (research date 2026-12-07)

## 0. Method, confidence and limits (read first)

- Primary sources I could read in full: koinly.io/pricing, the Koinly help article "Missing purchase history for XYZ", the Koinly blog "Finding missing crypto transactions with the Ledgers page", an accountant's review (cryptotaxmadeeasy.com) and a competitor's review (moonscape.app).
- Firecrawl quota ran out mid-session. WebFetch could not resolve support.koinly.io or intercom.help. The rest of the findings come from web-search summaries that cite the URLs given. Treat those as SECONDARY: the URL is real and was returned by search, but I did not read the full page. These are tagged [S].
- Vendor-authored comparison pages are marked [VENDOR]. moonscape.app, coinledger.io, koinx.com and awaken.tax all sell competing products.
- Any claim with no URL is labelled UNSOURCED.
- Nigerian tax rules came only from secondary summaries and sometimes conflict. They must be checked against the Nigeria Tax Act 2025 and the NRS circulars before any of them is hard-coded.
- No Reddit page was read in full. One r/CryptoTax thread surfaced as a search hit (https://www.reddit.com/r/CryptoTax/comments/1v3ave0/does_anyone_have_a_solution_with_koinly/). Its snippet reads: "I'm a high volume meme coin trader with over 100,000+ transactions on 20+ wallets ... imported them all onto koinly only for my tax report to show 0 ...". Trustpilot pages were not read in full. Quotes from them come via moonscape.app, which is a competitor.

---

## 1. Onboarding and first-sync flow

**Koinly**
- The flow is Add Wallet, search for the exchange or chain by name, choose API or CSV, wait for calculation, then check the Tax Reports page. [S] https://support.koinly.io/en/articles/9489951-getting-started-with-koinly
- Everything is a "Wallet": exchange, hardware wallet, mobile wallet or service. [S] same article.
- Four import routes exist (API, CSV, public address/xpub, manual). [S] https://support.koinly.io/en/articles/9489972-how-do-i-add-transactions
- The free plan is the conversion hook. The pricing page says "Koinly is free to use until you need a report. Connect your wallets, import your transactions, and preview your tax summary – no credit card, and no commitment." https://koinly.io/pricing/
- Gains are visible for every year before purchase: "See your full gains and income summary across every year and every transaction in the Tax Reports page. It's free." https://koinly.io/pricing/
- Pre-flight advice is to "import all your wallets/exchanges, covering all years" and "not to add deposit addresses for centralized exchanges". [S] https://support.koinly.io/en/articles/9489953-how-to-ensure-your-tax-report-is-accurate
- Balance-mismatch flags only work for API imports. [S] (same article's video guide, per search summary)
- A migration path exists from other tools, but Koinly recommends reconnecting blockchain wallets over importing the old tool's files. [S] https://support.koinly.io/en/articles/10031928-migrating-to-koinly-from-another-tax-calculator

**Weakness.** An accounting firm says "it is not always obvious where to start, which is part of why so many DIY users hit a wall" and calls Koinly "not the most beginner friendly option". https://cryptotaxmadeeasy.com/koinly-review/ Koinly has no guided "what year / which country / which exchanges did you use" interview that I could find.

**Competitor onboarding**
- CoinLedger frames the flow as three stages: Import, Review, Reports. Import routes are CSV, wallet address, API keys or manual entry. Reports must be bought. [S] https://help.coinledger.io/en/articles/9174597-i-m-a-first-time-coinledger-user-how-do-i-get-started
- CoinLedger has one help article per exchange CSV, with warnings such as "don't open or edit the file before upload". [S] https://help.coinledger.io/en/articles/4935722-binance-us-file-import-guide
- Awaken is said to take "under 20 minutes" in one user quote, and offers "Awaken Bridge" to migrate full history, edits and notes from other tools. [S][VENDOR-ish] search summary of https://awaken.tax/media/article/coinledger-alternatives and Trustpilot

---

## 2. Import pipeline

### 2a. Sources
- **API and public address.** For blockchains Koinly needs only the public "receive" address. Each chain or L2 is a separate wallet. UTXO chains need an x/y/zpub or you "will only see 1 or 2 transactions". [S] https://support.koinly.io/en/articles/9489982-how-to-import-data-from-blockchains-bitcoin-ethereum-solana-etc
- **Exchange APIs, CSV and manual entry.** Same article family as above.
- **Coverage claims.** The pricing page lists "EVM chains auto-sync", "Solana, Cardano & others", "20,000+ cryptocurrencies" and "8+ years of historical spot prices". https://koinly.io/pricing/ The accountant review says "800+ exchanges, wallets, and blockchains". https://cryptotaxmadeeasy.com/koinly-review/
- **Rate limits.** The accountant review says Koinly "has historically struggled with very high transaction accounts, applying rate limits on import that cause missing data". https://cryptotaxmadeeasy.com/koinly-review/

### 2b. Duplicates
- Koinly treats only exactly identical transactions as duplicates and skips them with reason "Duplicate". Timezone-shifted CSV rows slip through, so it advises UTC. [S] https://support.koinly.io/en/articles/9789363-how-duplicate-detection-works-in-koinly
- Mixing API and CSV in one wallet produces "duplicate transactions, missing purchase history errors, and balance discrepancies". Staff advise using one method only. [S] forum threads, e.g. https://discuss.koinly.io/t/both-synced-and-uploaded-csv-unable-to-rectify-duplicates/24391
- Known integration bugs exist, for example Binance auto-invest imported twice. [S] https://feedback.koinly.io/apicsv-issues-public/p/binance-api-auto-invest-trades-are-imported-twice-duplicated
- A resync after manual edits can create duplicates. [S] (support article cited in the search result for the xpub page)

### 2c. Transfer matching
Rules, per Koinly help [S] https://support.koinly.io/en/articles/9490024-how-koinly-handles-transfers-between-your-own-wallets:
- Same currency on both sides.
- Deposit not more than 20% smaller than the withdrawal; the difference becomes the fee. The search summary gives the example 0.10 BTC to 0.08 BTC merges but 0.15 ETH to 0.05 ETH does not.
- Timestamps must be sane: the deposit must not precede the withdrawal.
- Both wallets must be added with complete data.
- Fallback: "Mark as transfer" then "Own Wallet", or a manual merge. https://support.koinly.io/en/articles/9490066-transfers-between-my-own-wallets-are-showing-gains-or-losses [S]
- Default failure mode, per the accountant review: "Every withdrawal is treated as a disposal" and "Every incoming transaction is treated as a purchase", so unmatched own-wallet moves create phantom gains. https://cryptotaxmadeeasy.com/koinly-review/
- A 2023 press release called matching "AI"-based, but the help centre describes deterministic rules. [S] https://markets.financialcontent.com/pennwell.laserfocusworld/article/marketersmedia-2023-2-2-koinly-crypto-tax-match-transfers-for-investors-ai-record-software-update

### 2d. Missing cost basis ("missing purchase history" / negative balance)
Verbatim from the help article https://support.koinly.io/en/articles/9490037-missing-purchase-history-for-xyz:
- Definition: "you are selling more than you owned at the time of the disposal (based on transactions imported)."
- Behaviour: "Koinly assumed that its cost basis is $0 - that it's a lot that was acquired 'for free'".
- Causes listed: missing history, gaps, duplicates, wrong-timezone CSVs, missing airdrops/forks/bonuses, double-counted fees, unneeded manual transactions.
- Fix ladder: (1) check for spam tokens and address poisoning, (2) resync, (3) delete and re-add, (4) delete and re-add using CSV only.
- Hard limit: "You can't set the cost basis manually. Cost basis is calculated automatically based on previous transactions imported".
- Hide option: add a manual $0 deposit "1min before the transaction that shows this warning", with Worth set to $0. This clears the negative ledger balance but keeps the $0 basis.
- Rationale: "Assuming $0 cost in such cases, like Koinly does, is the most compliant way of handling data discrepancies".
- A separate setting hides small errors via a dust threshold: "Use this setting only to hide errors you don't want to fix". [S] https://support.koinly.io/en/articles/15551703-settings-dust-value-threshold
- Debugging aid: the Ledgers page, reached from a "Review history" link on the error. https://koinly.io/blog/new-ledgers-page/
  - Its limit, quoted: "Koinly can only show you the transaction that is resulting in the negative balance - the actual missing transaction can only be found by manually comparing the transactions on Koinly with the transactions on the exchange."
  - The user is told to open the exchange's balance ledger and compare line by line.
- Holdings dashboard shows "the balance Koinly calculated" against "the balance the API actually reported" per wallet. https://cryptotaxmadeeasy.com/koinly-review/ The accountant calls this Koinly's "quiet superpower".
- Forum guidance on the cost of $0 basis: the Tax Reports page shows a "We have assumed a cost of zero for some assets" section. https://support.koinly.io/en/articles/9490035-we-have-assumed-a-cost-of-zero-for-some-assets [S]

**P2P and fiat gaps (directly relevant to Nigeria).** Forum users report the Binance API skips purchases made via credit card, bank transfer or P2P, and misses fiat deposits, leaving a negative fiat balance. Koinly staff suggest CSV-only. [S] https://discuss.koinly.io/t/binance-fiat-deposits/5072 and https://discuss.koinly.io/t/binance-transactions-are-missing-purchase-history/3583. CoinTracker's board separately lists "Binance P2P Transactions Not Importing". https://feedback.cointracker.io/bugs/p/binance-p2p-transactions-not-importing

---

## 3. Review / "needs attention" queue

- Koinly shows a "Review needed" label and per-transaction warnings. Staff say it "is just a prompt to double-check your data, not a blocker". [S] https://discuss.koinly.io/t/tax-report-review-needed/25732
- Users report that dust items persist under "Review needed". [S] https://discuss.koinly.io/t/resolve-missing-dust-transactions-in-purchase-history/22641
- There is no native "mark as reviewed". Users requested checkboxes and a way to "review only unchecked transactions after new imports". [S] https://feedback.koinly.io/feature-requests/p/add-checkbox-for-reviewed-transactions and https://feedback.koinly.io/feature-requests/p/mark-transaction-as-reviewed
- An AI-assisted fix request is on the roadmap board. [S] https://feedback.koinly.io/feature-requests/p/integrate-ai-to-help-users-review-and-fix-errors-with-transactions
- Koinly's accuracy checklist walks users through DeFi/NFT tagging, unclassified deposits and withdrawals, missing market prices and the tax review page. [S] https://support.koinly.io/en/articles/9489953-how-to-ensure-your-tax-report-is-accurate
- Design philosophy, from the accountant: "When it is not sure, it leaves the transaction unlabeled so you know to look at it, rather than burying a mistake inside a pile of transactions that look 'reviewed.'" https://cryptotaxmadeeasy.com/koinly-review/
- The same review says unlabelled staking and airdrops "can dramatically understate what you owe" and that Koinly "won't automatically track DeFi loans".
- Spam handling: "Koinly does apply some global spam rules, but ... much lighter than what Summ and Awaken do". https://cryptotaxmadeeasy.com/koinly-review/ Spam-flagged transactions do not count toward the plan limit. [S] https://support.koinly.io/en/articles/9489958-how-pricing-works-in-koinly

**Why it keeps non-experts moving (inference).** Gains are previewed free and nothing blocks the report. Warnings are advisory. The fallback $0 basis is conservative, so the user can always proceed. The cost is that non-experts can file inflated or deflated numbers without understanding why.

---

## 4. Cost basis, pricing sources, reports, accountant access, audit trail

- **Methods.** FIFO, LIFO, ACB, HIFO, LCFO, Specific ID, LGUT. [S] https://koinly.io/blog/calculate-cost-basis-crypto-bitcoin/ The pricing page lists "FIFO, LIFO, Average Cost & more" and "Wallet-based cost tracking (Spec ID)". The method defaults to the home country chosen at signup and can be overridden per year. [S] https://support.koinly.io/en/articles/9489992-settings-cost-basis-method
- **Prices.** Aggregators such as CoinGecko and CoinMarketCap, synced hourly. The transaction detail shows the source. Missing prices raise a "Missing market price" warning. Users can import custom prices. [S] https://support.koinly.io/en/articles/9489964-how-koinly-sets-the-market-price-for-your-transactions and https://support.koinly.io/en/articles/10413509-settings-custom-prices. I found no document on how it chooses between the two aggregators.
- **Reports.** The pricing page lists Form 8949, Schedule D, "International tax reports", "Comprehensive audit report" and "Export to TurboTax, TaxACT". The Complete Tax Report is also offered as PDF, and a Transaction History CSV exists. [S] https://support.koinly.io/en/articles/9490074-koinly-tax-reports
- **Countries.** "over 100 countries" per help. [S] https://support.koinly.io/en/articles/9489962-which-countries-does-koinly-calculate-taxes-for. Whether NGN or Nigeria is a supported home currency or country: UNCONFIRMED. I found no source listing it. A web search for "Koinly Nigeria" returned nothing from Koinly.
- **Accountant access.** An invited accountant has full edit rights and can add and delete transactions. A forum user asked for read-only. [S] https://support.koinly.io/en/articles/9489967-how-can-i-invite-my-accountant and https://discuss.koinly.io/t/read-only-access-for-third-party/5109. Koinly also runs a separate multi-client accountant platform; accountant licences "cost less than individual plans". [S] https://support.koinly.io/en/articles/9762437-how-to-join-koinly-s-cpa-platform. The search summary says Coinpanda defaults to view-only sharing [S] https://coinpanda.io/?p=36807. Unverified beyond that.
- **Bulk editing.** Spreadsheet-based bulk edit and Google Apps Script automation. https://cryptotaxmadeeasy.com/koinly-review/ This is the main reason accountants like it: "the platform accountants actually know".
- **Audit trail of user edits.** I found NO documented per-transaction edit history or sign-off in Koinly. The "audit trail" Koinly documents is infrastructure logging (Graylog, CloudTrail, StreamAlert) and certifications (SOC 2 and ISO 27001 as claimed by Koinly). [S] https://support.koinly.io/en/articles/9489966-is-koinly-secure and https://koinly.io/blog/security-and-compliance-update/. The "Comprehensive audit report" is a tax-report artefact (opening and closing balances), not an edit log. [S]
- **Expert Review.** Paid add-on, one per tax year, "dynamic pricing" in peak months (Jan to Apr, Oct), no discount codes. A third-party review lists $999 (possibly out of date). Another source says 4 to 6 weeks. [S] https://support.koinly.io/en/articles/9489961-what-is-an-expert-review

---

## 5. Pricing model and conversion drivers

Source: https://koinly.io/pricing/ unless noted.
- Free: unlimited wallets, portfolio tracking, "Capital gains preview", tracks up to 10,000 transactions.
- Newbie $49 (100 txns), Hodler $99 (1,000), Trader from $199 (3,000+), Pro for 10,000, then top-ups of 1,000 at a time with no stated price.
- Moonscape (competitor) lists Pro at $299 and notes Trader/Pro were about $20 higher than in 2025. https://moonscape.app/koinly-review
- One-time payment per tax year, "No subscription". 7-day refund if no report was generated. Self-funded: "We're self-funded. No investors".
- Pay by card or crypto (BTC, ETH, DAI, USDC). Upgrades cost only the difference.
- Drivers of conversion (my reading of the page):
  1. See the number before paying.
  2. Pay only when you need the report.
  3. No auto-renewal fear.
  4. Paywall at the point of maximum anxiety (download).
  5. Sunk effort in imported wallets.
- Account-wide counting rule: "All plans combined need to cover all transactions", with a free margin of 1,000. [S] https://support.koinly.io/en/articles/9489958-how-pricing-works-in-koinly. A competitor argues that long history plus a quiet current year pushes users to a bigger plan. https://moonscape.app/koinly-review
- Pricing is USD-denominated. Whether Koinly accepts NGN: UNSOURCED (it lists card and crypto only).
- Competitors:
  - CoinLedger: $49 / $99 / $199, free tracking. [S] https://pricingsaas.com/companies/coinledger
  - CoinTracker: reported $59 / $199 / $599 tiers. [S] https://comparedge.com/tools/cointracker
  - Awaken: sources disagree (entry reported at $89 to $99). [S][VENDOR] https://coinledger.io/compare/awaken-tax-alternative; full-service from $3,000.
  - TaxBit ended its consumer product in late 2023. https://taxbit.com/blog/taxbit-consumer-platform-update/ [S]
  - Accointing was sold by Glassnode to Blockpit in Nov 2023. [S] https://www.benzinga.com/markets/cryptocurrency/23/11/35653975/glassnode-sells-crypto-tax-platform-accointing-to-blockpit
  - Cryptio and Bitwave are enterprise accounting products with ERP focus. [S] https://www.rfp.wiki/vendors/cryptio/bitwave. One thin source cites a $5,000 Cryptio setup fee. Unverified.
- Koinly cut 16 staff (about 14%) at some point. [S] https://blockworks.com/news/crypto-tax-startup-koinly-cuts-staffers-just-in-time-for-tax-season (date not confirmed).

---

## 6. Top 15 recurring complaints (and what rivals are said to do better)

| # | Complaint | Evidence |
|---|---|---|
| 1 | Wrong or inflated gains with no way to trace why. "my portfolio is completely wrong over the past 5 years" | https://moonscape.app/koinly-review (quoting Trustpilot, Aug 2026) |
| 2 | $0 cost-basis fallback silently raises tax; users cannot set basis manually | https://support.koinly.io/en/articles/9490037-missing-purchase-history-for-xyz |
| 3 | Locating the real missing transaction is manual, comparing against the exchange ledger | https://koinly.io/blog/new-ledgers-page/ |
| 4 | Missing data on large accounts; import rate limits; weak Solana | https://cryptotaxmadeeasy.com/koinly-review/ |
| 5 | API plus CSV creates duplicates; dedupe only catches exact matches | [S] https://support.koinly.io/en/articles/9789363-how-duplicate-detection-works-in-koinly |
| 6 | Own-wallet transfers treated as sales unless matched; strict matching rules | https://cryptotaxmadeeasy.com/koinly-review/ ; [S] help article |
| 7 | Unlabelled staking and airdrops under-report income; DeFi loans not tracked | https://cryptotaxmadeeasy.com/koinly-review/ |
| 8 | Light spam filtering; spam can still count toward plan size | https://cryptotaxmadeeasy.com/koinly-review/ |
| 9 | Not beginner friendly; hard to navigate after a break | https://cryptotaxmadeeasy.com/koinly-review/ ; [S] Trustpilot summary https://ca.trustpilot.com/review/koinly.io |
| 10 | Email-only support, days between replies, looping AI assistant, stalled Expert Review: "I get one email every 2-3 days" | https://moonscape.app/koinly-review (quoting Trustpilot) |
| 11 | Pricing complexity: the account-wide transaction rule and unpublished top-up price | https://moonscape.app/koinly-review ; [S] https://support.koinly.io/en/articles/9489958-how-pricing-works-in-koinly |
| 12 | DeFi, NFT and liquidity-pool handling needs manual work: "Koinly's software is just plain bad when it comes to these types of transactions" | https://moonscape.app/koinly-review ; [S] G2/SourceForge via search |
| 13 | Dashboard figures differ from tax report figures | [S] https://discuss.koinly.io/t/tax-report-wildly-different-from-numbers-shown-in-dashboard-but-gains-still-the-same-koinly-support-awol/12374 |
| 14 | Accountant invite grants full edit rights (no read-only) | [S] https://support.koinly.io/en/articles/9489967-how-can-i-invite-my-accountant |
| 15 | No "mark as reviewed" state; warnings persist for dust | [S] https://feedback.koinly.io/feature-requests/p/add-checkbox-for-reviewed-transactions |

Extra: P2P, bank and card fiat legs missing from exchange APIs (see 2d); session timeouts [S] https://ca.trustpilot.com/review/koinly.io; missing token prices needing support tickets [S] https://support.koinly.io/en/articles/9490067-market-prices-for-xyz-are-missing; billing surprises were reported for CoinTracking, not Koinly (https://ie.trustpilot.com/review/cointracking.info?page=8).

**Counter-evidence on Koinly.**
- Trustpilot score about 4.5 from about 2K reviews with 100% reply rate. [S] https://ca.trustpilot.com/review/koinly.io
- Moonscape (a rival) concedes Koinly "replied to all 22 of its one and two star Trustpilot reviews" in the year to Sep 2026. https://moonscape.app/koinly-review
- Accountants call its filters and balance tools "the best we have used for finding and fixing errors fast". https://cryptotaxmadeeasy.com/koinly-review/

**What users or rivals say others do better** (mostly VENDOR claims):
- Awaken: heavier automatic spam stripping, better on Solana-heavy portfolios. https://cryptotaxmadeeasy.com/koinly-review/ (the firm is a partner of Koinly, Awaken and Summ, per its disclosure).
- CoinLedger: claims better capture of gas and protocol fees [VENDOR] https://coinledger.io/tools/koinly-vs-cointracker; many Trustpilot reviewers praise named human support. [S] https://www.trustpilot.com/review/coinledger.io?page=8
- CoinTracker: praised for Coinbase read-only connection and TurboTax import; criticised on price and complex DeFi. [S] https://cryptoslate.com/crypto-tax-software/cointracker-review/
- Moonscape: shows "which purchases every sale was matched to" (lot tracing) and a human reply within one business day. [VENDOR] https://moonscape.app/koinly-review
- KoinX (India): 1% TDS (s.194S) summary and AIS reconciliation, i.e. localisation for the tax authority's own data. [VENDOR] https://www.koinx.com/blog/koinx-vs-koinly

---

## 7. Engineering details

All from job ads unless stated. Aggregated via search [S].
- Pure Rails backend: "pure Ruby on Rails backend, no language sprawl, no over-engineering". https://careers.koinly.io/jobs/5669734-senior-ruby-engineer-remote-first-europe-only-crypto-tax and https://jobs.rubyonrails.org/jobs/14778-senior-backend-ruby-on-rails-engineer-koinly
- An older tech-lead ad describes the stack as "Heroku, PG, Redis". https://jobs.rubyonrails.org/jobs/1048-tech-lead-ror-react-crypto-koinly
- Sidekiq-style background jobs; a Staff ad lists RabbitMQ, Sentry and Rust. https://careers.koinly.io/jobs/8155175-backend-staff-engineer
- Postgres tuning and "billions of financial transactions" scale. https://careers.koinly.io/jobs/6627832-staff-software-engineer
- Frontend is TypeScript and React. https://careers.koinly.io/jobs/7476220-frontend-product-engineer-typescript-reac
- Integrations are staffed as a dedicated Ruby role. https://careers.koinly.io/jobs/5758423-ruby-developer-integrations
- Data model facts from the product itself:
  - "Double-entry ledger for every asset", "Auto balance verification" and "Negative balance warnings" (https://koinly.io/pricing/).
  - Per-wallet ledgers and balance history (Ledgers page).
  - Raw API payload viewable per transaction (blog: "you can even look at the data we received from the API").
  - Manual edits stored in the same ledger as synced data; delete-wallet destroys manual edits (S).
- INFERENCE (not sourced): every tax result is a recomputation over the ordered ledger, which explains why (a) the account-wide transaction counting rule exists ("needs to process all your past-year transactions") and (b) no per-lot manual basis override is allowed.
- No public talk or engineering blog about the calculation engine was found. Search found only founder interviews on tax policy (https://news.bitcoin.com/how-to-easily-prepare-your-crypto-taxes-koinly-founder-robin-singh-explains).

**What makes Koinly efficient (synthesis).**
1. Wide integration coverage with a free preview.
2. Double-entry per-asset ledger as the single truth, so errors surface as negative balances.
3. Conservative defaults ($0 basis, unlabeled when unsure).
4. Strong bulk edit and filters for professionals.
5. A tidy one-time payment tied to the report.
6. Public feedback boards for roadmap (feedback.koinly.io).

---

## 8. 25 features and design ideas for CeeLedger

Nigeria-specific rules to be verified before shipping. Per secondary sources: Nigeria Tax Act 2025 in force 1 Jan 2026; digital asset gains are chargeable; NRS guidance reportedly requires the gain to be computed in USD and converted at the CBN/NAFEM rate on the disposal date; the individual rate is disputed between sources (25% vs 30%); 6-year record retention; 1% WHT on crypto sales with stablecoin sales exempt. Sources: https://www.pwc.com/ng/en/assets/pdf/tax-alert-taxing-the-intangible.pdf, https://techcabal.com/2025/10/06/nigeria-crypto-tax-2026-law-firs-oyedele/, https://techcabal.com/2026/02/26/crypto-startups-report-transactions-to-the-nrs/, https://thepaypers.com/crypto-web3-and-cbdc/expert-views/nigerias-new-tax-rules-for-virtual-assets (the last one is noted by search as conflicting). The adjacent tools NaijaTrax Vault, TradePal AI and Caesar exist; their quality is unverified (https://nairametrics.com/2026/01/15/new-tax-law-will-expose-compliance-loopholes-in-crypto-tradepal-ai-co-founders/).

**A. Nigeria-native tax logic**
1. **CBN/NAFEM rate stamped on every disposal, with the rate source and date shown on the line item.** Beats Koinly, whose price layer is aggregator spot in the user's home currency with no official-rate concept found (https://support.koinly.io/en/articles/9489964-how-koinly-sets-the-market-price-for-your-transactions).
2. **USD-first gain, then NGN conversion mode, toggleable against naira-native FIFO.** Shows both so the user and accountant can see the depreciation effect. Beats generic tools that compute only in one home currency.
3. **Rule pack versioning**: each report records which NRS circular version and rate table it used, so a 2026 report can be regenerated if guidance changes. Beats Koinly's silent defaults ("local rules still deserve a second look").
4. **Per-sale WHT/stamp-duty ledger**: record the 1% WHT deducted by the platform as a tax credit and reconcile to platform reports. Parallels KoinX's TDS reconciliation (https://www.koinx.com/blog/koinx-vs-koinly) for a country Koinly does not localise.
5. **Stablecoin-exempt flag** with the reason, so exempt disposals stay visible but are not taxed. Beats tools that treat all disposals alike.
6. **Annual "filing pack" for the NRS portal** (TaxPro Max): figures in the order the form asks, plus a cover note. Beats a US-centric Form 8949 export.

**B. P2P and bank reconciliation (the Nigerian gap)**
7. **Bank-credit matching for P2P**: ingest bank statements (CSV/PDF/open-banking where available) and pair each naira credit with the crypto release on the P2P order by amount, time window and counterparty name. Beats Koinly and CoinTracker, whose exchange APIs reportedly skip P2P and fiat legs (see 2d).
8. **P2P order import from the screenshot/receipt** (OCR the order page, then reconcile with bank credit). Beats a negative-fiat-balance error for a user with no CSV.
9. **Counterparty risk tags**: flag credits that arrive from third-party names or reversed or held payments, so the bookkeeping shows the real disposal date versus the bank date. No competitor evidence found: UNSOURCED novelty.
10. **Effective NGN rate per trade** (P2P price versus the CBN rate) to display the premium or discount; this feeds an "implied rate" audit view. Beats tools that only know market spot.
11. **Business mode for P2P merchants**: running inventory of USDT, margin per ad, daily cash position, books exportable to accountants. Targets the segment TradePal AI serves, with a consumer-grade UI.

**C. Import and own-wallet detection**
12. **Own-wallet auto-detection from the address graph**: if a withdrawal address on exchange A equals a deposit address on a connected wallet (or both belong to a user's labelled set), pre-link and ask once. Beats Koinly's strict rules (20% tolerance, same currency, ordered timestamps).
13. **Fuzzy, explainable matching with a confidence badge** ("matched: same txid" versus "probable: amounts within fee, 4 min apart") and one-tap confirm. Beats Koinly's all-or-nothing auto-merge followed by manual "Mark as transfer".
14. **Source-aware dedupe** keyed on tx hash, exchange order id and normalised timestamp (timezone-aware), so API plus CSV do not collide. Beats exact-match-only dedupe and the "never mix API and CSV" instruction.
15. **Import-completeness meter per account**: compare reported balance from the API/statement with the computed one and show "complete from <date> to <date>", flagging gaps before any report. Extends Koinly's Holdings calculated-versus-reported view into a first-class completeness score.

**D. Missing cost basis and guidance for non-experts**
16. **"Fix this" wizard for negative balances** that proposes ranked candidate causes (missing deposit from named exchange, unmatched transfer, duplicate, wrong timezone, P2P not imported) and shows the exact date window to look in, rather than telling users to compare ledgers by hand (https://koinly.io/blog/new-ledgers-page/).
17. **Explicit basis-assumption choices** per gap: (a) $0, (b) acquisition at an estimated market price with a note, (c) user-supplied basis with an upload attachment. Records the choice and shows the tax effect side by side. Beats Koinly's "You can't set the cost basis manually".
18. **Plain-language "why is my tax X" panel** with a lot-by-lot trace (which purchase each sale matched). Moonscape markets lot tracing as a differentiator; Koinly forum complaints show demand (complaint #1).
19. **Guided triage queue, ordered by naira impact**, with "reviewed", "accepted assumption" and "ignore as dust" states that survive new imports. Beats Koinly's advisory "Review needed" label and absent reviewed-state (complaint #15).
20. **First-run interview**: which exchanges, whether P2P, which years, whether business or personal, then a checklist of exactly what to export. Beats "Add Wallet, search the name" (complaint #9).

**E. Accountant and audit tools**
21. **Read-only, comment-only and approve roles for accountants**, with an immutable change log (who changed which transaction, before and after, reason). Beats Koinly's full-edit invite and no documented edit history.
22. **Accountant workspace for many clients** with a work queue ranked by unresolved naira exposure, and a sign-off stamp on the final report. Beats Koinly's separate CPA platform in simplicity; matches the Cryptio and Bitwave audit orientation without enterprise pricing.
23. **Evidence locker**: attach bank statements, P2P order screenshots and exchange CSVs to the exact transactions they support; export a six-year-retention bundle. Beats tools with no source-document trail.

**F. Pricing and trust**
24. **Free preview of the full naira tax figure plus the unresolved-risk range** ("your tax is between N X and N Y until 3 issues are fixed"). Beats Koinly's single number with a $0-basis assumption buried in a section. Charge in NGN, per year, pay by bank transfer/card/USDT, with a refund window. Beats USD card/crypto-only payment and the account-wide transaction count rule.
25. **Human help in Nigerian business hours with a published SLA, plus a public changelog and feedback board**; start with a priced "review" with fixed fees rather than Koinly's dynamic Expert Review price. Beats email-only support complaints (complaint #10) and unpublished Expert Review pricing.

**Risks and open verification items**
- Verify Nigerian rules (rate, retention, WHT, stablecoin treatment, rate source) against primary NRS text before encoding.
- Confirm whether Koinly lists Nigeria or NGN, and its current P2P handling, by reading https://support.koinly.io/en/articles/9489962 and the Binance integration page directly (blocked in this session).
- The accountant-review and moonscape pages are partner or competitor content; confirm their quantitative claims independently.
- Bank-statement ingestion raises data-protection obligations. UNSOURCED, needs legal review.
