# CeeLedger Phase 2 research: accountant tooling teardown and design language

Date: 2026-12-07. No code changed. Scope: Part A (practitioner tooling), Part B (visual/interaction polish, Nigerian context, design brief).

## 0. Method, confidence and gaps (read first)

- Firecrawl MCP tools were loaded, but the daily credit allowance was exhausted after 4 searches. Every later search and scrape returned an "insufficient credits" error (allowance resets 2026-12-08T21:34Z).
- WebFetch could not reach any vendor host. DNS failed for www.xero.com, quickbooks.intuit.com, support.koinly.io, www.pennylane.com, linear.app, techcabal.com and medium.com. These hosts need to be allowed in the session network settings before primary pages can be read.
- Everything below therefore comes from WebSearch result summaries. These are secondary: they paraphrase vendor pages, help centres, forums and reviews. I name the URL each summary cited, but I did not open any page myself. Treat every claim as "reported by the search summary", not "verified on the page".
- Source quality tags: [V] vendor or official page (via summary), [R] third-party review/forum/aggregator, [T] third-party reverse-engineered design write-up (not official; hex values and font names often conflict), [U] UNSOURCED (my own judgement or recollection, must be validated).
- Where a requested dimension (for example Kuda's type scale) had no findable source, I say so. I did not invent specifics.

---

## PART A. Practitioner tooling teardown

### A1. Tool-by-tool findings (what accountants actually lean on)

**Xero Partner Hub (formerly Xero HQ) and Practice Manager**
- Redesigned client list: sort, filter, group, export to Excel/CSV; shows differing financial year-ends so year-end work can be scheduled ahead. [V] https://blog.xero.com/2020/09/xero-hq-new-look-client-list/ and https://www.xero.com/au/xero-hq
- Tax manager dashboard: active clients and upcoming due dates across tax types, a "Filed" tab, sort by due date, client, reference, type, status. [V] https://blog.xero.com/product-updates/new-tax-manager-in-xero-hq/
- Practice Manager: assign jobs to team members, deadlines, progress tracking, a daily view of today's jobs and time. [V] https://apps.xero.com/us/app/xero-practice-manager
- Workpapers (reported as beta): dashboard of active client workpaper packs with status and due dates. Document Packs: collate engagement letters and get client e-signatures. [V] https://blog.xero.com/us/accountants-bookkeepers/next-gen-practice-workflows
- Reported that Practice Manager and Partner Hub merge into one platform from mid-June 2026. [R, single mention in summary; verify] https://www.xero.com/us/accountants-bookkeepers/partner-hub/practice-management/
- Lock dates: a period lock date (blocks everyone except Adviser role) and an adviser lock date (blocks all users including advisers). [R] https://help.dext.com/en/s/article/how-to-use-xero-lock-dates-in-dext-prepare ; integrations under the Adviser role can still post into a locked period. [R] https://www.chargebee.com/docs/billing/2.0/kb/accounting/xero-lock-dates ; users ask for separate sales-tax vs accounting locks and for advisers to override. [R] https://productideas.xero.com/forums/967136-banking-chart-of-accounts/suggestions/49408478-lock-date-separate-lock-dates-for-sales-tax-and . A third-party tool (Precision) adds a lock-date history view, implying no native one was found. [R, low confidence]
- Reconciliation: JAX uses four methods named Rule, Match, Memory, Prediction. [V] https://www.xero.com/uk/accounting-software/bank-reconciliation/ . Users still request bulk "OK", filters for bank-rule matches, and better Find & Match (date filters, cheque numbers). [R] https://productideas.xero.com/forums/967136-banking-chart-of-accounts/suggestions/44988634-reconciliation-bulk-ok-for-reconciling-bank-tr . A Chrome extension adds a Ctrl/Cmd+Enter reconcile shortcut, which suggests no native one. [R] https://chrome.google.com/webstore/detail/okay-xero/kgnhcajopcajjgiclnknhkbopcjmhljo/reviews

**QuickBooks Online Accountant**
- Client list "Bookkeeping" tab with a "Books review" status column; the icon expands to finished vs open tasks. [V] https://quickbooks.intuit.com/learn-support/en-global/help-article/manage-client/review-clients-books-quickbooks-online-accountant/L4GubaqKy_ROW_en
- Books review tabs: transaction review flags uncategorised transactions, missing payees, unapplied payments; a Wrap-up tab prepares reports, sends the report package and closes the books (per client, not bulk, as far as results show). [V] https://quickbooks.intuit.com/learn-support/en-us/help-article/manage-client/month-end-reviews-finish-clients-open-tasks/L4GubaqKy_US_en_US
- Reclassify transactions: run a P&L, pick the account, filter, select, apply new account/class/location. Limits: cannot change the bank/card account; payroll is excluded. [V] https://quickbooks.intuit.com/learn-support/en-us/help-article/reclassify-transactions/reclassify-move-multiple-transactions/L249lPKyg_US_en_US
- Audit log: cannot be turned off; filter by user, date, event; 150 records per page; 2-year retention; app/system changes show as "System Administration"; accountants can tell which firm changed something. [V] https://quickbooks.intuit.com/learn-support/en-us/help-articles/learn-about-the-audit-log/00/238833 and https://quickbooks.intuit.com/learn-support/en-us/audit-log/how-clients-and-accountants-view-the-audit-log/00/369477

**Zoho Books**
- Transaction locking, all or by module (sales, purchase, banking), plus period locking that reopens select date ranges for exceptions; bulk update; files attachable to accounts; bank feed categorise/match. [V] https://www.zoho.com/books/accounting-software/accountants-module/
- Adding a client creates a new organisation with the accountant as Accountant and the client as Admin; "My Clients" lists pending tasks per client, filtered by the Accountant role's permissions. [V] https://www.zoho.com/books/help/accountant/manage-clients.html
- Comments on transactions and documents; user activity tracking. [V] https://www.zoho.com/books/accounting-software/collaboration/ . No accountant-facing audit trail was confirmed in the summaries.

**Sage (Accountant Edition)**
- See all clients from one place; dashboard widgets for client info, action items, P&L and banking; client management, payroll bureau dashboard; unlimited internal users. [V] https://www.sage.com/en-za/accountants/products/accountants-edition/ and https://www.sage.com/en-za/accountants/products/client-management/
- Nigeria specific: Accountant Edition limited to "Accounting Qualified Advisers". [V] https://www.sage.com/en-ng/accountants/products/accountants-edition/

**Pennylane (France)**
- Accountant features page lists: client collaboration with tracking of receipt requests and one-click reminders; portfolio tracking of client onboarding, volume of flows to process, review progress, VAT and corporate tax filings; dashboards/data sharing for client reporting. [V] https://www.pennylane.com/fr/toutes-nos-fonctionnalites
- Business and accountant share the same data and can comment on specific transactions; clients upload receipts via mobile app; automated reminders reported to reduce missing documents. [R] https://hayot-expertise.fr/en/blog/pennylane-and-accountant-a-transformed-customer-relationship

**TaxDome**
- White-labelled client portal, unlimited e-signatures, customisable organizers, file requests, workflow pipelines, task management with subtasks and deadlines. Reviewers say pipelines/automations need setup time. [V/R] https://taxdome.com/e-signature , https://www.g2.com/products/taxdome/features , https://www.capterra.com/p/186749/TaxDome/reviews/7226032/

**Karbon**
- "Triage": a shared inbox that also gathers @mentions, assigned work and client activity; email to task; delegation while away; client emails on a timeline; workflow templates, recurring work, deadline tracking, client tasks with automated requests and reminders; Kanban. [V] https://karbonhq.com/en-GB/solution/email-management/ and https://www.capterra.com/p/156181/Karbon/reviews/391910/
- Criticism: email integration confusing; some simple tasks need many clicks. [R] https://www.g2.com/survey_responses/karbon-review-7652596

**Koinly for Accountants**
- Multiple client portfolios under one account; invite clients or be invited to existing portfolios; team members; unlimited report downloads; dedicated support. [V] https://support.koinly.io/en/articles/9762437-koinly-for-accountans
- Cost basis methods: FIFO, LIFO, HIFO, Average Cost, Share Pooling. [V] https://koinly.io/accountant/
- Missing cost basis: calculated from imported history, cannot be set arbitrarily; fix by importing history; fall back to zero basis; Koinly advises fixing, not hiding the warning; trace via "Cost Analysis" and "Ledger" tabs. [V] https://support.koinly.io/en/articles/9946539-how-to-troubleshoot-cost-basis-calculations . Report flagged "Review needed" with per-exchange missing-history counts. [R] https://discuss.koinly.io/t/tax-report-review-needed/25732 . Expert Review is an add-on. [V] https://intercom.help/koinly/en/articles/9489961-what-is-an-expert-review

**CoinLedger (tax professional tool; "CoinLedger Pro" not found under that name)**
- Clients self-import through a guided flow; professional sees results and downloads reports; forms populate on the professional dashboard; flags missing cost basis; multiple clients under one account. [V] https://coinledger.io/crypto-tax-accountant-tool and https://wundertrading.com/journal/en/what-is-coinledger

**Cryptio**
- Reconciliation engine does multi-way matching across on-chain and off-chain sources; flags breaks with asset and amount; automated alerts, materiality controls, break assignment with sign-off history. [V] https://cryptio.co/solutions/reconciliation
- Labelling: label rules (from counterparty or saved filters) first, manual bulk labelling for exceptions, and a "Transactions without label" queue to review regularly. [V] https://cryptio.support.site/article/understanding-and-using-labels-in-cryptio
- Internal controls page lists audit trail and segregation of duties; journal entries sync to NetSuite, SAP, QBO, Xero; SOC 1/SOC 2 claims. [V/R] https://cryptio.co/solutions/internal-controls , https://milkroad.com/reviews/cryptio/

**Bitwave**
- Journal-level sync to NetSuite, QuickBooks, Xero, Sage Intacct with memo-level visibility; "immutable audit trail" is a marketing claim; third parties say exception tracing is not fully self-service and re-syncing changed transactions can need manual steps. [V/R] https://www.bitwave.io/partner/netsuite , https://www.rfp.wiki/crypto/compliance-analytics/crypto-tax-accounting-enterprise/bitwave/ledgible

**Lukka**
- Tax-lot tracking, exchange/wallet imports, accounting exports, multi-entity; SOC 1 Type 2 claim from a 2020 vendor PDF; lot-level audit trail granularity not confirmed. [V/R] https://www.cpa.com/sites/cpa/files/2020-01/Lukka_Tax_for_Professionals.pdf , https://www.goodfirms.co/software/lukka

**Tres Finance**
- Classifies transactions, multiple cost-basis methods, ERP-ready journal entries; daily balance snapshots reconciled to custodian/internal records across 220+ chains; Xero listing says wallet addresses, transaction hashes and timestamps are written into Xero records; custom categorisation rules; SOC 1/SOC 2 Type II claimed. [V] https://apps.xero.com/us/app/tres-finance-web3-accounting , https://www.fireblocks.com/products/financial-data

**TaxBit Pro**
- No product called "TaxBit Pro" surfaced. TaxBit advertises a CPA-designed tax engine and "full audit trail", with a partner programme for professional services firms. [V] https://taxbit.com/become-a-partner/ . The closest professional-dashboard analogues: Ledgible Crypto Tax Pro (preparers see every client and their progress through the filing workflow; SOC 1/2 claims) https://tax.thomsonreuters.com/en/accounting-solutions/ledgible-crypto-tax-pro and CoinTracker Tax Pro dashboard (invite clients, buy premium on client's behalf). [V] https://support.cointracker.io/hc/en-us/articles/19171193529105

**Ramp (adjacent: accounting automation)**
- AI codes, reviews and syncs transactions; ERP sync with an audit log of receipts so humans review only what needs judgement; "Accounting Agent" checks submission completeness, coding certainty and vendor history. [V] https://ramp.com/accounting-automation-software

**Mercury (adjacent: accountant access)**
- A dedicated Bookkeeper role gets categorisation and Xero sync settings without seeing balances or routing details. [V] https://apps.xero.com/us/app/mercury

### A2. Twenty specific features to copy or beat

TS = table stakes (accountants will refuse the product without it). DIFF = differentiator (few do it well, especially for crypto).

| # | Feature | Evidence | Class | CeeLedger implication |
|---|---|---|---|---|
| 1 | Multi-client list that sorts, filters, groups and exports, with year-end column | Xero client list (A1) | TS | Practice view is the accountant's home. Group by "needs review", year-end, tax year. |
| 2 | Deadline/obligation dashboard with a Filed tab | Xero tax manager | TS | Nigerian equivalents are UNSOURCED here (see section C for what the NTA circular reportedly covers); build a configurable obligations list rather than hard-coding dates. |
| 3 | Per-client review status column with expandable open/finished checks | QBOA Books review | TS | Status chip plus counts ("14 to review, 2 blocking"). |
| 4 | Exceptions list: uncategorised, missing counterparty, unapplied items | QBOA transaction review | TS | Crypto exceptions are different: unclassified transfers, missing cost basis, unmatched wallet-to-wallet transfers, unpriced tokens. |
| 5 | Wrap-up / close workflow (prepare reports, send package, close) | QBOA Wrap-up tab | DIFF for crypto | One guided "Close period" checklist that ends in lock plus a signed pack. |
| 6 | Filtered bulk reclassify with preview and limits | QBOA reclassify | TS | Bulk reclassify with dry-run preview and an automatic audit entry. |
| 7 | Two-tier period lock with role-gated override | Xero period vs adviser lock | TS | Add what Xero users ask for and Precision adds: lock history, mandatory reason on unlock, separate tax-year lock. |
| 8 | Lock by module/date range with controlled reopen | Zoho | TS | Allow lock of "imports" vs "classification" vs "reports" separately. |
| 9 | Audit log: who, when, original value; filter by user/date/event; system actor labelled; retention stated | QBOA audit log | TS | Show before/after, source (manual, rule, import, AI suggestion) and a "firm" identity. Retention period visible. |
| 10 | Threaded comments on a transaction or document | Zoho, Pennylane | TS | Comment anchored to a ledger row and exportable into the working paper. |
| 11 | Request-for-information to client with tracking and one-click reminders | Pennylane features page, Karbon client tasks, TaxDome file requests | DIFF in crypto | Requests specific to crypto: "export CSV from exchange X", "confirm wallet 0x.. is yours", "source of funds". |
| 12 | Portfolio tracker: onboarding progress, volume to process, review progress, filing status | Pennylane | DIFF | Practice dashboard columns that no crypto tool offers well. |
| 13 | Client portal with organizers, e-signature and file requests | TaxDome | TS for practice mgmt | Lightweight: sign-off of the pack and engagement letter; do not rebuild a full CRM. |
| 14 | Unified triage inbox: mentions, assignments, client activity | Karbon Triage | DIFF | "My queue": things waiting on me vs waiting on client. |
| 15 | Reconciliation suggestions labelled by method (Rule / Match / Memory / Prediction), with an explanation | Xero JAX | DIFF if explained | Always show why a match was suggested; confidence band. |
| 16 | Break management: materiality threshold, assignee, sign-off history | Cryptio | DIFF | Wallet vs exchange balance breaks with tolerance and named owner. |
| 17 | Label rules plus saved filters turned into rules; "unlabelled" review queue | Cryptio | DIFF | Rule builder with rule-hit counts and conflict warnings. |
| 18 | Warnings that explain cause and trace path (missing cost basis) and discourage hiding | Koinly | DIFF in tone | Each exception has "why", "fix", "what it does to the number if ignored" (Koinly zero-basis effect). |
| 19 | Cost-basis method selector (FIFO, LIFO, HIFO, average, pooling) | Koinly, Tres | TS in crypto | Offer only methods valid for Nigeria; make method choice a locked, logged policy. Which methods Nigerian rules permit is UNSOURCED here; confirm with the NRS circular. |
| 20 | Journal export to the ERP/GL with tx hash, address and timestamp in the memo; plus keyboard-first tables | Tres Xero listing; Bitwave memo-level; Linear command menu (https://linear.app/changelog/2019-12-18-new-command-menu); Xero gaps (bulk OK, shortcuts) | TS (journal) and DIFF (keyboard) | CSV/XLSX journal plus Xero/QBO/Zoho/Sage export; row-level keyboard actions: j/k move, e edit, a approve, c comment, ? help. |

Also noted but not in the top 20:
- Role-scoped access that hides balances from bookkeepers (Mercury, https://apps.xero.com/us/app/mercury). TS for a regulated product.
- Control attestations (SOC 1/2) as a buying criterion at the high end (Cryptio, Tres, Lukka, Ledgible). Not realistic day one; plan a control narrative instead.
- Working-paper packs: Xero's Workpapers dashboard of packs with status and due dates (https://blog.xero.com/us/accountants-bookkeepers/next-gen-practice-workflows). No crypto tool surfaced a polished pack. CeeLedger opportunity: a one-click PDF/XLSX pack per client-period with lot schedule, wallet ownership evidence, exception log, sign-off page.
- Expert Review add-on (Koinly) shows accountants are also a revenue channel. Possible CeeLedger "request a review" flow.

### A3. Where incumbents are weak (opportunity)
- No bulk OK or native keyboard reconcile in Xero per user requests (see A1 sources). Keyboard-first is open space.
- Bitwave exception tracing "not fully self-service" and resync can be manual. [R] https://www.rfp.wiki/crypto/compliance-analytics/crypto-tax-accounting-enterprise/bitwave/ledgible
- Karbon complaints about extra clicks; TaxDome setup burden. (A1 sources)
- Lock history is not native in Xero by the evidence found.
- UNSOURCED: I found no crypto tool that treats the client requests loop (request, remind, receive, attach to ledger row) as a first-class workflow. Validate with a hands-on trial of Koinly, CoinLedger, Cryptio.

---

## PART B. Visual and interaction polish

### B1. Design-language notes per product

Reliability warning: official design documentation was rare. Many "type scale" claims below come from reverse-engineered style sites [T] whose values conflict with each other. I list them only to show what is claimed, not as fact.

| Product | Observable or reported choices | Source quality |
|---|---|---|
| Mercury | Custom type family reported as Arcadia (body/UI) plus ArcadiaDisplay (headings, odd 480 weight); another source says "Mercury Grotesque". Indigo CTA reported #5266eb; avoids alarming reds, green for growth. Sidebar balances paired with spacious cards. Cited as the benchmark for editorial typography and balance views, with Stripe cited as stronger for tables (right-aligned figures, drill-downs). Bookkeeper role and one-way/enriched accounting sync. | [T] https://www.shadcn.io/design/mercury ; https://kombai.com/gallery/inspirations/mercury/ ; https://adminlte.io/blog/fintech-dashboard-design-examples/ ; [V] https://apps.xero.com/us/app/mercury |
| Ramp | Design-systems job post names typography, hierarchy, density, motion, responsive behaviour, accessibility and states beyond the happy path. Agency-built "Bento box" graphic grid flexes between low- and high-density visuals. Inter/4px grid claims are reverse-engineered. | [V] https://www.builtinnyc.com/job/design-systems-lead/11443346 ; https://bakkenbaeck.com/case/ramp ; [T] https://styles.refero.design/style/b38702a0-75ab-474c-9106-00b624535825 |
| Stripe Dashboard | Colour system rebuilt in perceptually uniform CIELAB so every hue hits equal contrast; text/icon colours pass WCAG 2.0 thresholds, including on the lightest tint. Empty states get the same care as populated ones, e.g. an empty Payments page with the API snippet for a test charge. Stripe Apps docs say link directly to the needed Dashboard page. Violet CTA #533afd and Sohne are reported by third parties. Tabular figures are recommended for numeric columns (generic guidance, not Stripe's statement). | [V] https://stripe.com/blog/accessible-color-systems ; https://edge-docs.stripe.com/stripe-apps/patterns/empty-state ; [R] https://www.925studios.co/blog/stripe-dashboard-design-breakdown ; [T] https://styles.refero.design/style/48e5de76-05d5-4c4e-a269-c7c245b291ec |
| Wise | Custom display face Wise Sans by Ragged Edge and Luke Prowse, extended to Greek/Cyrillic. 2023 system rework removed placeholder clutter, cut the number of colours, increased padding to reduce cognitive load; VoiceOver supported on every iOS component except snackbars. Reverse-engineered: Black 900 for display, 0.85 line height. No source found for Wise number formatting. | [V] https://medium.com/transferwise-design/creating-a-wise-typographic-set-1052503f9f01 ; https://medium.com/transferwise-design/wise-sans-refined-expressive-by-default-51b019b700af ; https://medium.com/@therealstephsmith/accessible-but-never-boring-part-2-e188db299bd0 ; [T] https://www.shadcn.io/design/wise |
| Linear | Inter Display for headings, Inter for the rest; theme generator moved from HSL to LCH and now drives the main light/dark themes; refresh targeted hierarchy, balance and density; icons pared back; shipped in five milestones with percentage rollout; another refresh in March 2026. Command menu is core; searchable shortcuts help via "?"; command bar highlights modifier keys already pressed. | [V] https://linear.app/blog/how-we-redesigned-the-linear-ui ; https://linear.app/changelog/2026-03-12-ui-refresh ; https://linear.app/changelog/2019-12-18-new-command-menu ; https://linear.app/changelog/2021-03-25-keyboard-shortcuts-help ; [R] https://gunpowderlabs.com/2024/12/22/linear-delightful-patterns |
| Brex | Mobile redesign: improved typography for contrast and readability, redesigned components, reworked colour system, rebuilt critical flows; whole new app built within a quarter. A third-party audit says the web navigation is dense and hard for new users to orient in. Orange #ff5900 as the only filled button is reverse-engineered. | [V] https://www.brex.com/journal/a-redesigned-brex-mobile-experience-for-the-everywhere-workforce ; [R] https://contra.com/p/WPcAqseN-numera-fin-tech-dashboard-design ; [T] https://www.shadcn.io/design/brex |
| Cash App | Reported single custom family "Cash Sans" and a mono variant for money figures; very saturated green with conflicting hex values (#00e013, #00d54b, #00D632); refreshed system covers typography, motion and 3D imagery; brand site documents motion principles. Unofficial. | [T] https://www.shadcn.io/design/cashapp ; https://www.buck.co/work/cash-app-visual-identity ; https://cms.abduzeedo.com/node/88974 |
| Kuda | No design write-up found. TechCabal 2025: clean UX and free transfers differentiate it; onboarding ease is a key evaluation factor. Reviews mix praise with complaints about accounts "under review" and card delivery. Redesign case studies (e.g. 22% fewer sign-up drop-offs) are self-reported portfolio pieces. | [R] https://techcabal.com/2025/09/19/comparing-online-banking-apps-in-nigeria/ ; https://contra.com/p/gvqAArRY-reduced-signup-drop-off-by-22percent |
| Moniepoint | Founding designer: agents cared about which services were working, when they could use their money again, and what to tell a customer whose payment failed, more than navigation. Redesign goal: one app for personal and business users; bottom nav limited to 5 icons (Rewards vs Loans trade-off). Job posts ask for accessibility and inclusive design. Accessibility case study aimed at older users. | [R] https://contra.com/p/B2Pr336P-moniepoint-or-designing-pos-and-web-banking-in-nigeria ; https://teamapt.atlassian.net/wiki/spaces/MC1/pages/1740767335/Comparison+of+Rewards+on+Dashboards ; https://job-boards.eu.greenhouse.io/moniepoint/jobs/4612209101 |
| Cowrywise | 2018 review praised a minimalist onboarding explaining how the app works, but wanted a "returns vary" disclaimer; rate calculator shows interest before saving; goal-based plan types (Emergency, Circle, custom goals). Portfolio case study notes many users shied away from mutual funds and tested onboarding copy tone. Funding delays are a recurring complaint. | [R] https://technext.ng/2018/10/26/small-size-big-efficiency-cowrywise-app-is-as-cool-you-like/ ; https://nairametrics.com/a-review-of-the-cowrywise-app/ ; https://contra.com/p/qekv2klc-cowrywise-mutual-funds |
| PiggyVest | Recent redesign with cleaner interface focused on balances and frequent payments (PocketApp rebuild), plus Kids and Joint accounts; plan names are plain products (Flex, Safelock, Investify). Agency showcase claims card-based modular layout, white space, bold hierarchy (self-reported). One review quotes a user's security worry. | [R] https://innovation-village.com/piggyvest-unveils-new-app-kids-and-joint-accounts/ ; https://www.designrush.com/best-designs/apps/piggyvest-app-design ; https://nairametrics.com/2022/09/13/review-piggyvest-simplifies-savings-and-investment/ |
| Paystack Dashboard | First rebuild in about 10 years (v2, May 2026) on the in-house Pax design system. Research found filters behaving unexpectedly, exports failing and inconsistent interactions. Added dark mode (framed as accessibility) and reported fuller mobile functionality; rolled out progressively starting with core payments. Older docs: red "TEST MODE" / green "LIVE MODE" indicator at top right; CSV export covers only what is filtered on screen; filters by status, channel, amount, receipt number, customer. | [V] https://paystack.com/blog/product/introducing-the-new-paystack-dashboard-rebuilt-for-the-first-time-in-10-years ; https://support.paystack.com/en/articles/2129922 ; https://support.paystack.com/en/articles/2130050 ; [R] https://hapakenya.com/2026/05/21/paystack-just-overhauled-its-dashboard-for-the-ai-era/ |

Cross-product patterns that are actually supported by two or more sources above:
1. Contrast and accessibility treated as a colour-system problem, not a QA pass (Stripe LAB, Linear LCH, Brex contrast, Wise colour reduction).
2. Hierarchy and density tuned by removing decoration (Linear removes icons, Wise removes placeholder clutter).
3. Dedicated, designed empty and failure states (Stripe, Ramp job spec, Moniepoint agent research).
4. Test/live or mode clarity via colour-coded label (Paystack).
5. Data-heavy products pair a distinctive display face with a neutral UI face (Linear Inter Display/Inter; Mercury Arcadia/ArcadiaDisplay [T]; Wise Sans for display).

Dimensions I could not source for any product, so I give no claims: exact type scale in px, row heights, number formatting rules (Wise, Cash App, Mercury), motion durations, onboarding step counts for Kuda/Moniepoint/PiggyVest. If these matter, they need a hands-on teardown with screenshots (cannot be done without page access).

### B2. Nigerian-context UX requirements

**Low bandwidth and low-end Android**
- Data cost is a design constraint: a HackerNoon piece claims a crypto app costs about 133 naira in data plus 50 naira fees versus 10 naira via USSD, and that 89% of Nigerian users rely on feature phones or low-end Androids. The 89% figure could not be verified. [R] https://hackernoon.com/what-feature-phones-teach-us-about-solving-nigerias-financial-inclusion-problem
- Android above 85% of the Nigerian mobile market (StatCounter 2023 via Techeconomy). [R] https://techeconomy.ng/?p=181815
- A 2026 Vanguard report says some users are going back to feature phones because of data and airtime costs. [R] https://www.vanguardngr.com/2026/06/dial-back-to-palasa-nigerians-abandon-android-smartphones-for-basic-feature-phones/amp/
- Precedents for "lite" products: eNaira Speed App Lite https://support.enaira.gov.ng/index.php?p=lite-app ; Bet9ja Mobile Lite https://focusgn.com/africa/bet9ja-rolls-out-mobile-lite-to-expand-betting-access-across-nigeria ; Facebook Lite https://techpoint.africa/news/the-facebook-lite-app-for-android-uses-way-less-data/
- Guidance: test on the exact devices and networks users have; slim the UI; compress data. [R] https://techeconomy.ng/?p=159182 and https://nannews.ng/article/why-low-data-web-design-still-matters-in-a-mobile-first-nigeria/ . Offline-first patterns: https://dev.to/zikarelhub/offline-first-mobile-architecture-building-for-nigerian-network-conditions-152c
- Recommendations [U]: ship an installable PWA with a budget (set a hard transfer budget per screen, e.g. under 150 KB of JS for the first view, validated on a throttled mid-range Android); system font stack fallback and subset the display font; skeletons not spinners; paginate ledgers with cursor loading; queue writes offline and show "saved on this phone, not yet synced"; one-tap "Data saver" toggle that disables charts, avatars and token icons; never autoplay motion; compress CSV export server-side.

**Naira formatting and kobo precision**
- Symbol is ₦; ICU CLDR en_NG data gives "₦" and inherits from en_001. [R] https://fuchsia.googlesource.com/third_party/icu/+/94d87ba24b0f6ea84f1e8970192b8b0af8edc43c/source/data/curr/en_NG.txt . Subunit is 0.01 (100 kobo). [R] https://handwiki.org/wiki/Finance:Nigerian_naira
- The exact Intl.NumberFormat output for en-NG and font coverage of U+20A6 were not confirmed by any result. Test in target browsers and fonts. [U]
- Recommendations [U]: always show ₦ with two decimals in ledgers, statements and exports (₦1,250,000.00); abbreviate (₦1.25m) only on overview tiles and always expose the exact value on hover/long-press and in the row; tabular, right-aligned figures; use negative signs in the UI and offer parentheses in accountant exports; never use the letter "N" as a symbol substitute; store money as integer kobo; store crypto at asset precision (up to 18 decimals for EVM tokens) and show a fixed visible precision with a "show full" affordance; show the FX rate source, timestamp and rule (spot, daily close) next to every naira valuation of a crypto movement, because valuation basis is a tax-relevant fact.

**Plain-English copy for non-experts**
- Kuda is positioned as "speaks your language" (Contra write-up title) https://contra.com/p/qkcoL7Rm-making-banking-better-how-kudas-app-speaks-your-language ; Cowrywise portfolio work tested rewording onboarding to help users understand funds (link in B1). Moniepoint's agent research favoured answers to "when can I use my money" over navigation. These suggest copy that states consequence and time.
- Recommendations [U]: lead with the outcome ("You sold ₦480,000 of BTC. This probably creates a taxable gain."); put jargon behind an inline "What's this?" with an example in naira; offer "Plain / Accountant" language toggle that swaps labels (Disposal vs Sale; Cost basis vs What you paid); reading-grade target around grade 7 for first-time flows; consider Nigerian Pidgin and Yoruba/Hausa/Igbo only for key trust and safety messages after user research [U].

**Trust cues: CBN, SEC, NDPC and security**
- NDPA 2023: controllers/processors of major importance must register with the NDPC; classification is contested and a court reportedly invalidated parts of the 2024 guidance notice; consent can be written, oral, electronic or by action; breach reporting to NDPC within 72 hours is encouraged under s.40(2) (Chambers); GAID 2025 issued. [R] https://ndpc.gov.ng/faqs/ ; https://assets.kpmg.com/content/dam/kpmg/ng/pdf/2024/03/Nigeria%20Data%20Protection%20Commission%E2%80%99s%20Guidance%20Notice%20on%20Registration%20of%20Data%20ProcessorsControllers%20of%20Major%20Importance.pdf ; https://ndpc.gov.ng/wp-content/uploads/2025/07/NDP-ACT-GAID-2025-MARCH-20TH.pdf
- SEC/ISA 2025: virtual and digital assets are securities in the statute, SEC oversees exchanges, VASPs, custody; in force from 25 March 2025; amended digital asset rules effective 30 June 2025 with the ARIP route; reported VASP registration fee N30,000,000 and CAC incorporation; licensing reported as slow (TechCabal Nov 2025). [R] https://chambers.com/practice-guides/guides/blockchain-crypto-assets-2026/nigeria/law-and-practice ; https://techcabal.com/2025/11/06/crypto-licence-freeze-is-frustrating-industry-operators/
- CBN: the December 2023 circular lifting the bank-account restriction was NOT confirmed by any result. [U] Do not state it in product copy until verified from the CBN source.
- Tax context relevant to what the product computes: Nigeria Tax Act 2025 reportedly taxes gains from digital/virtual assets at 30% (older source says 25%; earlier regime 10%); losses offset only similar-asset gains; NRS Information Circular 2026/21 "Guidelines on the Taxation of Virtual Assets" dated 31 July 2026 sets valuation principles. Stamp duty/withholding details conflict between sources. [R] https://taxsummaries.pwc.com/nigeria/individual ; https://kpmg.com/ng/en/insights/2026/10/taxing-the-digital-frontier.html ; https://www.mondaq.com/nigeria/capital-gains-tax/1751296/capital-gains-tax-under-the-nigeria-tax-act-2025-no-longer-business-as-usual . Product must make rates, rules and effective dates data-driven, versioned and cited, because sources already disagree.
- Recommendations [U]: only show a regulator mark you can prove, with a link to the register entry and date checked; a "Trust" page stating what CeeLedger is (bookkeeping and tax software, not an exchange or custodian) and what it does not hold; read-only connections by default (API keys without withdrawal rights; show the permission scope explicitly); plain statement of what data is stored and for how long; data-subject requests and consent receipts in settings; security cues at the moment of need (next to the "paste API key" field), not in a footer; 2FA and passkeys; session list; export-my-data and delete-my-data. If CeeLedger wants SOC 2 later, note that competitors use it as a sales badge (Cryptio, Tres, Lukka, Ledgible, see A1).

**Accessibility**
- Precedents: Stripe contrast built into colour system (WCAG 2.0 thresholds); Wise VoiceOver on all iOS components; Paystack dark mode framed as accessibility; Moniepoint hiring for A11y and an older-user accessibility case study. (B1 sources)
- Recommendations [U]: target WCAG 2.2 AA; never rely on colour alone for gain/loss or status (pair with icon and text); minimum 44 px touch targets on mobile; respect OS text scaling up to 200% without clipping tables (switch tables to stacked cards); reduced-motion setting; screen-reader announcements for sync progress and exceptions count; test with TalkBack on a low-end Android, not only VoiceOver.

---

## PART C. CeeLedger design brief

### C1. Twelve principles

1. **The number is sacred.** Every figure is traceable in two taps to a source row (exchange record, tx hash, FX rate, rule). Basis: Tres/Bitwave memo-level journals, Koinly Ledger/Cost Analysis tracing (A1).
2. **Two voices, one truth.** Same data, a Plain mode and an Accountant mode; toggling changes labels and density, never the numbers. (B2 plain English; Pennylane shared-data model.)
3. **Exceptions first.** Home is "what needs a decision", not a portfolio chart. (QBOA review status, Cryptio unlabelled queue.)
4. **Explain every warning with cause, fix and consequence.** Never a bare red badge. (Koinly cost-basis guidance.)
5. **Nothing silently changes.** Every edit, rule firing, import and AI suggestion lands in an audit log with actor, source, before and after; locked periods refuse change by default. (QBOA audit log; Xero lock tiers.)
6. **Calm density.** Dense by default for accountants, spacious for beginners, same components. Remove decoration before adding features. (Linear, Wise.)
7. **Colour carries meaning and passes contrast by construction.** Build the palette in a perceptual space and test every pairing; status never colour-only. (Stripe, Linear LCH.)
8. **Keyboard and command first on desktop, thumb first on mobile.** Command menu, shortcut help, row-level actions; mobile uses bottom sheet actions and no hover dependence. (Linear; Xero shortcut gaps.)
9. **Design for the 2G moment.** Every screen has a loading, partial, offline and failed state, and a data-saver mode. (B2 low bandwidth; Moniepoint failed-payment research.)
10. **Naira precision is a feature.** Kobo exact in ledgers, rounded only where labelled, valuation basis always visible. (B2 formatting.)
11. **Earn trust at the point of risk.** Security and compliance cues sit beside the sensitive action; claims are only what can be proven; regulatory content is versioned and cited. (B2 trust.)
12. **Designed empty, error and first-run states.** Each empty state teaches the next step with a real action, like Stripe's code-snippet empty state. (Stripe, Ramp job spec.)

### C2. Component inventory

Foundations: colour tokens (neutral ramp, accent, gain/loss/neutral, warning, info, with light/dark and a high-contrast variant), type tokens (UI face plus tabular numeric, optional display face), spacing 4 px base [U], radius, elevation, motion tokens (durations and a reduced-motion alias).

Data and money:
- MoneyAmount (naira kobo-exact, abbreviated variant, signed, with currency; crypto amount with asset precision), FXRateTag (rate, source, timestamp), DeltaBadge (gain/loss with icon and text), AssetChip (symbol, chain, network), AddressPill (truncate, copy, verify ownership state), TxHashLink.
- DataTable (sortable, resizable, sticky header, column chooser, saved views, row selection, bulk bar, inline edit, keyboard navigation, density toggle, export current view, virtualised), CardList (mobile fallback of the same data).
- LotSchedule table, CostBasisMethodSelector, JournalPreview (debit/credit balanced check), TrialBalance, GainsSummary.

Workflow:
- StatusChip set (Needs review, Waiting on client, Ready to approve, Approved, Locked, Error), ReviewQueue with tabs and counts, ExceptionCard (cause, fix, consequence, action), BulkActionBar with dry-run preview, RuleBuilder with hit count, ReconciliationBreakRow (asset, amount, tolerance, assignee, sign-off), PeriodCloseChecklist, LockBanner and UnlockDialog (reason required), SignOffBlock (name, role, date, statement), ProgressStepper.
- CommentThread (anchored to row/doc, @mention, resolve), RequestForInformation card (what, due, status, reminder, attachment), AttachmentDrop, ActivityTimeline, AuditLogTable (before/after diff, actor, source), NotificationItem, MyQueue inbox.

Practice:
- ClientList (group/filter/export), ClientHealthRow (status, open exceptions, last import, year-end, tax year), PortfolioSummary, TeamAssignment, RoleBadge/PermissionMatrix, InviteFlow (client invites accountant and reverse).

Connectivity and onboarding:
- ConnectionCard (exchange/wallet, scope shown, last sync, health), ApiKeyForm with scope explainer, CSVImportMapper with preview, SyncProgress (resumable, offline-aware), ImportErrorList.

Global:
- CommandMenu, ShortcutHelp ("?"), Toast/Snackbar, ModeBanner (Plain/Accountant; Sandbox/Live like Paystack's test/live), DataSaverToggle, LanguageToggle, EmptyState (with primary action), ErrorState, OfflineBanner, SkeletonSet, TrustBadge row, ConsentReceipt, Tooltip/Popover glossary ("What's this?"), Bottom navigation (max 5 items, per Moniepoint's constraint), Sheet (mobile actions), Dialog, FormField set with inline validation.

### C3. First-time user vs professional accountant, screen by screen

| Screen | First-time user (non-expert, likely mobile, low data) | Professional accountant (desktop, many clients) |
|---|---|---|
| Sign-up and onboarding | Three questions: "Do you hold crypto?", "Which exchange or wallet?", "Which year?" Offers import by CSV or read-only API; each step says what is stored and why; progress saved offline. | Choose "I'm an accountant": firm name, team, role, engagement letter template; invite or add clients; CSV bulk client import. |
| Home | A single sentence status ("3 things need you before your 2025 return is ready"), one primary action, plain-language tax estimate with a range and caveat. | Practice home: clients table with status, open exceptions, last sync, year-end; "My queue" of items waiting on me vs on client. |
| Connections / imports | Guided connect, plain "read-only, cannot move your money" label, sync progress that survives network loss. | Connections health matrix across clients; failed-sync list with retry all; key scope audit. |
| Transactions ledger | Card list grouped by day, plain labels ("You sent BTC to your own wallet"), one-tap "this is mine / not mine". | Dense table, filters and saved views, bulk classify, keyboard row actions, source columns (tx hash, exchange ID), rule-applied indicator. |
| Review queue (exceptions) | "Fix these 4 to improve accuracy" with a progress ring and one-question flows. | Queue by exception type and materiality, assignee, bulk resolve with preview, break sign-off. |
| Transaction detail | What happened, in naira, with the valuation used and a "Ask my accountant" button. | Full ledger entry: lots consumed, cost basis, FX source/time, journal lines, audit trail, comments, evidence attachments. |
| Tax and gains | Simple summary: total gains, estimated tax, what moves the number; links to explanation. | Lot-level schedule, method selector (policy locked per client-year), rate/rule version and citation, reconciliation to ledger. |
| Requests and comments | Inbox of "Your accountant asked for X" with exact instruction and upload; reminders by WhatsApp/SMS/email [U channel choice]. | Create requests from an exception in one click, track status, one-click reminders, attach replies to the ledger row. |
| Reports and export | "Download my tax summary" (PDF) and share link to accountant. | Working-paper pack (lot schedule, exceptions log, wallet evidence, sign-off page), journal export (CSV/XLSX, ERP formats), per-period lock before export. |
| Period close and lock | Hidden until needed; shown as "Lock my 2025 so nothing changes after you file". | Close checklist, sign-off, lock with reason on unlock, lock history. |
| Audit log | "History" with plain sentences ("You changed X on 3 Mar"). | Filterable log with before/after diff, actor, source (manual, rule, import, AI), exportable, retention shown. |
| Settings, security, privacy | Security checklist, data we hold, delete my data, consent receipts. | Roles and permissions, team seats, client access scopes (bookkeeper role without balances), SSO later, NDPA registers/DSR handling. |
| Mobile | Primary experience; bottom nav (5 max); thumb actions; data saver. | Review-on-the-go: approve/comment/request only; heavy editing stays on desktop. |

---

## Top gaps and next steps
1. Re-run Part B teardown with hands-on screenshots (Mercury, Ramp, Stripe, Wise, Linear, Brex, Cash App, Kuda, Moniepoint, Cowrywise, PiggyVest, Paystack): needs page access or restored Firecrawl credits. The missing numeric specs (type scale, row height, motion durations) can only come from that.
2. Verify the CBN December 2023 circular and the NRS Circular 2026/21 from primary sources before any product copy relies on them.
3. Test ₦ glyph coverage and Intl en-NG output on target Android WebView versions.
4. Trial Koinly, CoinLedger, Cryptio hands-on to confirm whether a client requests loop and period lock exist (A3 claim is UNSOURCED).
