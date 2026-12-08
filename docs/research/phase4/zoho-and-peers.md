# Zoho Books and peers: features worth taking for Cee Ledger
Researched 2026-12-08. Prepared for the Cee Ledger product team.

## How to read the tags
Every claim carries a tag. [READ Sx] means I fetched and read the page itself. [SNIPPET Sx] means I saw only the search-result excerpt. UNVERIFIED means my inference or recall, not seen on a page. Sx maps to a URL in the source key at the bottom (kept short to save space). Effort sizes (S/M/L) are my own guesses, not measured, so treat them as UNVERIFIED.

---------------------------------------------------------------------
## ONE-PAGE SUMMARY

Coverage, stated honestly. Pages read in full: 6 (Zoho Books US home, Zoho "Match & Categorize" help, Zoho "Transaction Rules" help, Zoho Nigeria pricing, Xero "Reconcile your bank account", QuickBooks "AI-powered banking page" including its Review Signals tables). About 55 further results were seen as snippets only (Zoho Practice, approvals, locking, Nigeria edition, Xero HQ and Hubdoc, Cryptio, Bitwave, Lukka, Koinly, KeepAm, Capterra and Reddit complaints). Not researched at all, so no claims below: Wave, FreshBooks, Sage, CoinTracker, TaxBit product pages, Taxfy, Brass, Bumpa, Paystack Books, Kuda, Moniepoint. zoho.com/ng/books returned 404 and zoho.com/books geo-redirected to the US edition; the Nigeria edition lives at zoho.com/en-ng/books.

What matters most:
1. The best bank-match UI today is QuickBooks' new Pending tab. It shows a colour-coded "Review Signal" (green, blue, orange) per suggestion, with a "why" panel, a Match/Categorize switch per row, pair badges for transfers, and a "Ready to post" bar that posts all high-confidence rows at once [READ S4]. Cee Ledger's P2P-to-bank matcher should copy this almost exactly, with naira amounts on the signals.
2. Xero's ladder is the cleanest mental model: (1) existing match, (2) bank rule, (3) memory of past entries, (4) ML prediction shown in italics; the accountant presses OK or uses Find & Match, Create, Transfer, Discuss [READ S5]. Copy the ladder and the labelling of where each suggestion came from.
3. Zoho is the weakest of the three at matching. Its own help shows a flat "Possible Matches" list with a manual Select and a running amount check [READ S1]. Capterra and Reddit reviewers call its smart matching weak and the screen clunky [SNIPPET S9, S10]. Copy Zoho for plumbing (multi-select with a re-fetch step, "Create New Transaction" adjustment for fees, transaction rules with Recognized vs Categorized mode), not for UX.
4. Accountant tooling pattern: a client console with status columns (Xero HQ, Zoho Practice), approvals plus custom approver roles, transaction locking, and an audit trail [SNIPPET S6, S7, S8]. Crypto-native peers add immutable audit of manual valuation changes, balance attestations, break logs and maker-checker [SNIPPET S11, S12].
5. Competitive facts for Nigeria: Zoho launched a Nigeria edition around 17-18 Sep 2026 with VAT, withholding VAT, reverse charge and e-invoicing [SNIPPET S13]. Its Nigeria price list (archived page, seen 2026-12-08) starts at NGN 0 Free, Standard NGN 3,600/month billed annually, and Professional NGN 7,600 [READ S3]. Zoho does nothing for crypto cost basis, so the gap Cee Ledger fills is real. KeepAm targets freelancers with a naira tax calculator and record keeping at NGN 12,000/year [SNIPPET S14].
6. Most valuable new ideas (full list of 25 in section 2): confidence signals with a "why" popover on each match; "Ready to confirm" batch bar showing total naira; missing-counterpart warning; multi-select match with a remaining-naira counter and one-click fee adjustment; practice board with status columns; override approvals; immutable edit history; balance attestation per exchange; disposal lineage view; free accountant seat; demo company with a Nigerian P2P trader.
7. Do not copy: invoices/bills/AR/AP plumbing, a chart-of-accounts-first onboarding, "match to an existing document" as the only mental model (P2P has no documents), auto-apply rules without review, and Zoho's plan-gated basics (transaction locking sits on Standard, approvals and custom roles on Professional [READ S3]); accountants should get these from day one.

---------------------------------------------------------------------
## 0. PER-PRODUCT FINDINGS (concrete and relevant features only)

### Zoho Books
- Plans, Nigeria, NGN ex-tax, seen 2026-12-08 from an archived cache copy so may be stale [READ S3]: Free NGN 0 (1 user + 1 accountant, bank reconciliation, customer portal, payment reminders, receipt autoscans, 50+ reports); Standard NGN 4,320 monthly or 3,600 billed annually (3 users; e-invoicing, bank feeds, VAT returns, transaction period locking, API access, custom reports); Professional NGN 9,120 or 7,600 (5 users; multi-currency, sales/purchase approvals, workflows, custom user roles); Premium NGN 13,920 or 11,600 (10 users; custom functions, custom modules, validation rules). Elite NGN 61,920 or 51,600; Ultimate NGN 119,520 or 99,600.
- Limits worth noting [READ S3]: free plan stays free while annual revenue is under USD 50K; scheduled reports 5/50/200 by tier; instant export 5,000 PDF rows and 20,000 CSV/XLS rows, larger exports run asynchronously with a notification; receipt autoscans 50 (Free) / 200 (Std, Pro) / 1,000 (Premium+) per month, add-on NGN 3,840 per 50 scans.
- Bank matching UX [READ S1]: Uncategorized Transactions tab; "Match found" tag when criteria met; click Match after verifying; otherwise open the row and a side pane lists best possible matches; select several until the selected total equals the statement amount, then Match. Filter on Possible Matches by amount range, date range, customer/vendor, type, reference; tick "Include Withdrawals" to match a deposit against outflows.
- Adjustment while matching [READ S1]: "+ Create New Transaction" at the bottom of the pane (example given: payment-gateway fee) with Apply To, Date, Account, Amount, Reference; the balance remaining is shown under the amount.
- Multi-select & Match [READ S1]: toggle to select several statement lines, a banner lists the selection (Show/Hide all, delete one, Clear Selection), then "Click here to re-fetch the matching transactions", select, Match; differences can be posted as a new transaction.
- Unmatch and Uncategorize buttons on All Transactions; unmatch returns the line to Uncategorized [READ S1].
- Transaction rules [READ S2]: per bank account; Deposits or Withdrawals; "all criteria" or "any criteria"; fields Payee, Description, Reference Number, Amount; operators is / contains / starts with / is empty, and = > >= < <= for amount; "Record As", account, payment mode; reference taken from statement or entered; mode "Recognized" (suggest, human clicks Categorize) vs "Categorized" (Zoho posts automatically, requires an opt-in tick). Categorized rules cannot be deleted until switched back to Recognized. Advanced search over rules by account, name, deposit/withdrawal, mode, type.
- Accountant features [SNIPPET S6]: "Manage Clients" console in the accountant edition lists client organisations with pending tasks; Zoho Practice is a separate product for client work, tasks, deadlines [SNIPPET S6]; a CA-firm blog says the console is "useful above about twenty clients" [SNIPPET S6, third-party, opinion].
- Approvals [SNIPPET S7]: enable per module; staff submit transactions for approval; approvers accept or reject; a dedicated approver role can be created.
- Locking [SNIPPET S8]: lock individual modules or lock all transactions; API exposes lock scopes.
- Nigeria edition [SNIPPET S13]: VAT by item type and customer, withholding VAT (due to FIRS by the 21st of next month per the help page excerpt), reverse charge, WHT for residents and non-residents, e-invoice submission to the "Nigeria Revenue Service portal". The names FIRS and NRS both appear; check current naming before copying copy text. Launch dated 17-18 Sep 2026 across several Nigerian news sites.
- Home page claims [READ S0]: "Zia" assistant answers plain-English questions; "CoCreate Agent" drafts invoices from prompts; anomaly spotting; mobile apps (iOS, Android) and a desktop app; Accountant Program and "Find an accountant" directory; free migration from Xero and QuickBooks; 14-day trial; vendor portal and customer portal; demo account with a banking widget showing statuses "Matched" and "Categorized".
- Complaints, all snippets: "smart matching of bank items is non existent except where a payment matches an invoice exactly, you can't tick multiple at once" [SNIPPET S10, Capterra, Oct 2026 listing]; accountant complains reporting dates cannot switch from calendar month to fiscal year [SNIPPET S9]; Reddit migrator "Zoho is a bit clunky (search is difficult, ... hard to match receipts to existing transactions)" [SNIPPET S15]; duplicates arise when someone records a payment by hand and the feed then brings it in [SNIPPET S16].

### Xero
- Reconcile screen [READ S5]: bank statement lines on the left, Xero transactions on the right; Compact view switch; filter by date and amount range, search; counts like "Reconcile N items".
- Suggestion ladder [READ S5]: (1) existing transaction with most similarities, ties broken by closest due date, plus "N other possible matches found"; (2) bank rule; (3) "Suggest previous entries" memory from similar payee/particulars/reference; (4) machine-learning prediction of contact and account, shown in italics so it is distinguishable from memory. OK button accepts; "Don't apply rule" rejects a rule; "Add details" edits before creating. A checkbox turns memory and predictions off.
- Tabs on each line [READ S5, SNIPPET S17]: Match, Create, Transfer, Discuss; Find & Match for manual search with checkboxes to pick several documents, including part payments with Split [SNIPPET S17]; Xero will not reconcile until the split equals the line [SNIPPET S17 reconcileiq, third party].
- Transfers [READ S5]: create the transfer in one account only; Xero creates the mirror entry and the other side is just OK'd.
- Discuss [READ S5]: comments on a statement line to talk with an advisor or other users.
- Mobile [READ S5]: the same flow on phone with "N to match", OK / Create new / See other matches / Find and match / Transfer / Add a note.
- Bank rules [SNIPPET S18]: conditions on payee, description, reference or "Any text field".
- Practice tools [SNIPPET S19]: Xero HQ (renamed Partner Hub in some pages) lists all clients with sort, filter, group, export and assigned staff; Xero Practice Manager covers compliance tasks, projects, deadlines, workloads; Hubdoc captures receipts and bills with extracted fields ready to code and publish.
- Complaints [SNIPPET S20]: a Reddit thread titled "Xero: A Problematic Reconciliation Process" exists; content not read. Duplicates caused by feed plus manual entry are a recurring theme [SNIPPET S21].

### QuickBooks Online
- AI-powered banking page [READ S4]: Pending, Posted, Excluded tabs. Each pending row autofills From/To and Category/Match with up to two Review Signals (green check = clear pattern, blue info = some variation or new payee suggestion, orange alert = little data). Clicking a signal shows why; "More info" opens a Suggestions panel with history of similar transactions and alternate categories.
- Match confidence [READ S4]: match suggestions show green (high-confidence one-to-one) or blue (lower) signals; "Missing Matching Warnings" fire when you normally match a bank item to an invoice or bill but the form does not exist yet.
- Row actions [READ S4]: Match/Categorize switch per row; pair badge for transfers and card payments (posting one side posts the other); split and exclude from the actions menu without opening the row; edit in the row, then Post.
- Ready to post [READ S4]: Accounting AI (Essentials and above) groups high-confidence rows (mostly green on both payee and category); banner "Review"; bottom action bar posts all in one step, or edit, exclude, or "send a request for more info".
- Requests for more information [READ S4]: communicate with accountant, bookkeeper or client from a transaction; clients can start questions from their portal; Intuit Assist can auto-reply to gather details; the thread stays in the product, not email.
- Bank rules [SNIPPET S22]: rules apply to the For review tab; a Facebook group post advises setting rules to suggest and avoiding Auto-apply [SNIPPET S22, opinion].
- Pricing and other QBO features were not captured.

### Crypto peers (all snippets, none read in full)
- Cryptio [SNIPPET S11]: reconciliation with balance attestations, break logs, roll-forwards "ready for Big 4 auditors"; "immutable audit trail of manual valuation changes"; accrual journal entries and mark-to-market adjustments with audit trail.
- Bitwave [SNIPPET S12, S23]: workflow for categorizing, journaling and reconciling; comparison table lists "full audit trails plus maker-checker" (that table is from a third-party comparison by a financial-services firm, so treat as opinion).
- Lukka [SNIPPET S23]: audit-ready, multi-entity reconciliation; ERP delivery via API/SFTP.
- Koinly [SNIPPET S24]: "Review needed" section on tax reports (missing purchase history, assumed zero cost); troubleshooting by "following the trail of transactions"; free gain preview before paying; an accountant platform and "portfolio sharing"; "Expert Review" service; plan chosen automatically by billable transaction count.
- Not researched: CoinTracker, TaxBit, Accointing.

### Nigerian tools
- KeepAm [SNIPPET S14]: web app for freelancers, creators, small businesses; log income as it comes, attach expenses, store receipts; calculator with 2026 brackets, NGN 800,000 tax-free threshold, rent relief (20% of rent, max NGN 500,000); NGN 12,000/year positioned against hiring an accountant for income under NGN 25M. No crypto content seen.
- Not researched: Taxfy, Brass, Bumpa, Paystack Books, Kuda, Moniepoint, Wave, FreshBooks, Sage.

---------------------------------------------------------------------
## 1. FEATURE MATRIX: Zoho Books features for Cee Ledger
Verdicts: COPY = copy as is, ADAPT = adapt for crypto, SKIP.

### Reconciliation
| Zoho feature | Verdict | Why |
|---|---|---|
| "Match found" tag and one-click Match [READ S1] | COPY | The core accept action; pair with confidence signals |
| Side pane of possible matches with Select and running total [READ S1] | ADAPT | Show P2P trade and bank credit candidates, with fee and rate difference in naira |
| Filter by amount, date range, party, reference [READ S1] | ADAPT | Add counterparty, exchange, asset, narration text |
| "+ Create New Transaction" adjustment while matching [READ S1] | ADAPT | Becomes "record fee/short-pay/rounding difference" with a reason code |
| Multi-select & Match with re-fetch [READ S1] | ADAPT | Bank often pays one lump for several trades, or splits one trade into two credits |
| Include Withdrawals toggle to match deposit against outflow [READ S1] | SKIP | Rare in P2P; covered by a refund/reversal flow |
| Unmatch / Uncategorize [READ S1] | COPY | Must be reversible with reason and logged |
| Transaction rules, Recognized vs Categorized modes [READ S2] | ADAPT | Keep suggest-only default; auto-apply only after N confirmed matches |
| Rule operators is/contains/starts with/amount compare [READ S2] | COPY | Needed for bank narrations |
| Rule delete blocked while auto mode is on [READ S2] | COPY | Good safety pattern |
| Bank feeds (Standard plan) [READ S3] | SKIP for now | Nigerian bank-feed access is UNVERIFIED; statement upload first |
| Manual statement import [SNIPPET S1-related] | COPY | Core of Cee Ledger's bank-credit side |

### Accountant tools
| Zoho feature | Verdict | Why |
|---|---|---|
| Accountant edition with Manage Clients console [SNIPPET S6] | ADAPT | Client board with crypto-specific status columns |
| Zoho Practice (tasks, deadlines) [SNIPPET S6] | ADAPT | Keep it light; deadlines tied to tax-year milestones |
| Transaction locking [SNIPPET S8] | ADAPT | Lock by tax year and by filing pack; unlock needs reason |
| Journal templates and manual journals [READ S3] | SKIP | Cee Ledger is sub-ledger; export journals instead |
| Accountant program and "Find an accountant" [READ S0] | ADAPT | Referral loop for traders without an accountant |
| Free plan includes 1 accountant seat [READ S3] | COPY | Removes adoption friction for accountants |

### Client collaboration
| Zoho feature | Verdict | Why |
|---|---|---|
| Customer portal [READ S3] | ADAPT | Read-only, expiring "client view" for the trader and their bank/embassy |
| Collaborate (chat, voice, video, screen share) [READ S3] | SKIP | Heavy; comments on rows suffice |
| Payment reminders [READ S3] | ADAPT | Reminders to clients for missing statements and unanswered questions |
| Receipt autoscans with monthly quota [READ S3] | ADAPT | Read payment screenshots and bank alerts |

### Automation
| Zoho feature | Verdict | Why |
|---|---|---|
| Workflows and custom functions (Pro, Premium) [READ S3] | SKIP | Too much surface; ship rules and scheduled packs |
| API access (Standard) [READ S3] | ADAPT | Read-only export API for accountants' tools |
| Recurring invoices/expenses [READ S3] | SKIP | Not the product |
| Custom fields [READ S3] | ADAPT | Free-text tags on trades (client, project) only |

### Reporting
| Zoho feature | Verdict | Why |
|---|---|---|
| 50+ reports, scheduling (5/50/200) [READ S3] | ADAPT | 6-8 crypto-relevant reports; schedule monthly pack |
| Async export above 5,000/20,000 rows with notification [READ S3] | COPY | Big exchange histories are normal |
| Custom reports [READ S3] | SKIP for now | Saved filters and CSV is enough |
| Fiscal-year vs calendar default [SNIPPET S9 complaint] | COPY the lesson | Make tax year the default report period |

### Compliance (Nigeria)
| Zoho feature | Verdict | Why |
|---|---|---|
| VAT tracking and returns, withholding VAT, reverse charge [SNIPPET S13] | SKIP, then ADAPT | Cee Ledger is personal income tax on gains first; VAT only for fees and merchant revenue |
| e-Invoicing to the tax portal [READ S3, SNIPPET S13] | SKIP | Out of scope for the first users |
| WHT for residents and non-residents [SNIPPET S13] | SKIP | Not a trader concern |
| Naira as base currency and multi-currency [READ S3] | COPY | Naira base with USDT and other assets as foreign units |

### Mobile and offline
| Zoho feature | Verdict | Why |
|---|---|---|
| iOS and Android apps, desktop app [READ S0] | ADAPT | Mobile web review queue first, no native app |
| Offline [UNVERIFIED for Zoho] | SKIP | Not verified; not needed for review work |

### Integrations
| Zoho feature | Verdict | Why |
|---|---|---|
| Marketplace and payment gateways [READ S0, general] | ADAPT | Exchange and P2P imports are Cee Ledger's marketplace |
| Free migration from Xero and QuickBooks [READ S0] | ADAPT | Offer "export to Zoho/QBO/Xero" so accountants stay in their tool |

### Security and permissions
| Zoho feature | Verdict | Why |
|---|---|---|
| Approvals per module and approver role [SNIPPET S7] | ADAPT | Approval on overrides and filing packs |
| Custom user roles (Professional) [READ S3] | ADAPT | Fixed roles (owner, accountant, reviewer, read-only) in v1 |
| Audit trail [READ S0 home art, SNIPPET S6] | ADAPT | Per-field before/after with naira effect |
| Two-factor auth and SSL [READ S3] | COPY | Table stakes |

### Onboarding and help
| Zoho feature | Verdict | Why |
|---|---|---|
| Demo account [READ S0] | COPY | Nigerian P2P demo dataset |
| 14-day trial, free plan [READ S3] | ADAPT | Free preview of gains, pay at export |
| Help docs with step lists and "Pro Tip" callouts [READ S1] | COPY | Tips inline at the moment of need |
| "Explore with AI" / Copy for LLM on help pages [READ S1] | SKIP | Not needed |
| Plain-English assistant (Zia) [READ S0] | ADAPT | Already planned as plain-English mode; keep answers sourced to ledger rows |

---------------------------------------------------------------------
## 2. THE 25 NEW IDEAS (none duplicate your existing list)
Effort: S under 2 engineer-weeks, M 2 to 8, L over 8 (my estimates, UNVERIFIED). "From" says the source product or "new".

| # | Idea | Who benefits | Effort | From / why | Screen, one line |
|---|---|---|---|---|---|
| 1 | Confidence signals (green/blue/orange) with a "why" popover on every P2P-bank match | Accountants, traders | S | QuickBooks Review Signals [READ S4] | Row shows a coloured dot beside the suggested bank credit; click opens a popover listing why (amount, time gap, name, past matches) |
| 2 | "Ready to confirm" bar: batch-accept all green matches | Merchants with many trades | S | QuickBooks Ready to post [READ S4] | Sticky banner "42 matches ready, NGN 18.4M total" with Review and Confirm all buttons |
| 3 | Missing-counterpart warning | Merchants, accountants | S | QuickBooks Missing Matching Warnings [READ S4] | Amber chip on a sell trade: "You normally get a bank credit within 2h; none found yet" |
| 4 | Request-more-info thread on one transaction, sent to the client, answer stays on the row | Accountants and clients | M | QuickBooks Requests for more information [READ S4]; Xero Discuss [READ S5] | Row side panel with a "Ask client" box, status (asked, answered), and attachment slot |
| 5 | Per-line Discuss tab with @mentions | Teams, accountant plus client | S | Xero Discuss tab [READ S5] | Tab beside Match/Create showing comments and mentions with a count badge |
| 6 | Multi-select match with a remaining-naira counter and one-click difference entry (fee, short-pay, rounding) | Merchants | M | Zoho multi-select and Create New Transaction [READ S1] | Basket at the bottom: selected trades/credits, "Remaining NGN 1,250", button "Record as fee" with reason list; also warns about possible double entry |
| 7 | Pair badge for own-account transfers (exchange to wallet, wallet to exchange) | All traders | S | QuickBooks pair badge [READ S4]; Xero transfers [READ S5] | Two linked rows with a chain icon; confirming one confirms both, and no gain is computed |
| 8 | Suggestion provenance labels: "rule", "your past choice", "guess" (italic), plus "Don't apply rule" | Accountants | S | Xero suggestion ladder [READ S5] | Small label under each suggestion; Don't apply rule button next to OK |
| 9 | Rule modes: suggest-only vs auto-apply, auto locked behind an opt-in and a trial count | Accountants | S | Zoho Recognized vs Categorized [READ S2] | Rule form with a mode switch and a checkbox "allow Cee Ledger to confirm automatically" |
| 10 | Practice board: client rows with status columns (unmatched count, months stale, tax-year stage), sort/filter/group/export | Accountants | M | Xero HQ [SNIPPET S19]; Zoho Manage Clients [SNIPPET S6] | Table of clients; columns: open items, naira at risk, last import, filing stage; bulk export |
| 11 | Locks scoped by tax year or filing pack, unlock needs a reason that is logged | Accountants | S | Zoho transaction locking [SNIPPET S8] | Padlock on the year header; unlock dialog asks "why" and shows who is notified |
| 12 | Approval for risky overrides (manual cost basis, manual rate, rule change) | Accountant firms | M | Zoho approvals and approver role [SNIPPET S7]; Bitwave maker-checker [SNIPPET S23] | Override opens as "pending approval" with approver name and a diff of naira effect |
| 13 | Immutable field-level change history for manual edits | Accountants, auditors | S | Cryptio "audit trail of manual valuation changes" [SNIPPET S11] | History tab: field, old, new, who, when, reason, effect on gain in naira |
| 14 | Balance attestation per exchange and wallet with a break log | Accountants, merchants | M | Cryptio balance attestations and break logs [SNIPPET S11] | Table per asset: opening, in, out, closing vs exchange-reported balance; red rows are breaks with notes |
| 15 | Missing-purchase-history card with fix links | Salaried holders, freelancers | S | Koinly "Review needed" [SNIPPET S24] | Card at the top of the gains report: "3 sales have no purchase record", each with Add transfer/Import link |
| 16 | Disposal lineage view: which lots fed this sale, from which transactions | Accountants | M | Koinly "follow the trail" [SNIPPET S24] | Sale row expands into a tree: lot A (date, source) to lot B to original buy, with naira basis at each hop |
| 17 | Free gain preview, pay when exporting a filing pack | Everyone, adoption | S | Koinly free preview [SNIPPET S24] | Paywall appears only on the Export button; the preview shows totals and flags |
| 18 | Compact view and keyboard accept (A to accept, J/K to move) | Power reviewers | S | Xero Compact view [READ S5] | Switch in the queue header; footer shows shortcuts |
| 19 | Screenshot and receipt reader for payment proofs and bank alerts | Merchants | M | Zoho autoscans [READ S3]; Hubdoc [SNIPPET S19] | Drop images on a trade; fields (amount, name, time) prefill and need one tap to confirm |
| 20 | Scheduled monthly pack emailed to client and accountant | Accountants, clients | S | Zoho report scheduling limits [READ S3] | Settings list: report, recipient, day of month, last sent status |
| 21 | Expiring read-only share link with access log | Traders needing bank/embassy proof | M | Zoho customer portal [READ S3] | "Share" dialog: scope, expiry date, revoke button, list of views |
| 22 | Journal export in Zoho, QuickBooks and Xero import formats | Accountants | M | Cryptio/Lukka push to accounting systems [SNIPPET S11, S23] | Export dialog with three target logos and a mapping preview of account codes |
| 23 | Free accountant seat on every plan, including the free one | Accountants | S | Zoho Free "1 User + 1 Accountant" [READ S3] | Invite box on Team page: "Accountants are always free" |
| 24 | Demo company: a sample Nigerian P2P trader with messy data | New users, accountants evaluating | S | Xero demo company [READ S5]; Zoho demo [READ S0] | "Try with sample data" button on the empty home page; a banner marks it as demo |
| 25 | Nigerian bank narration normaliser (NIP/USSD/POS, wallet apps) to counterparty name | Merchants, accountants | M | New (no peer seen); response to Nigerian statement formats | Statement row shows raw narration and cleaned name; one tap to fix and teach the rule |

Notes on overlap with your list: #7 and #14 touch "source-of-funds" but only on the ledger side; #11 is separate from maker-checker (it freezes data, not signs a pack); #13 feeds your evidence locker rather than replacing it.

---------------------------------------------------------------------
## 3. RECONCILIATION: how the three present bank matching

### Side-by-side
| Aspect | Zoho Books | Xero | QuickBooks Online |
|---|---|---|---|
| Layout | List of statement lines; click a row opens side pane [READ S1] | Statement lines on left, Xero transactions on right; compact view [READ S5] | Pending table with inline editable cells; suggestions panel on right [READ S4] |
| Auto-suggest | "Match found" tag when criteria met [READ S1] | Suggested match with "N other possible matches" [READ S5] | Autofilled payee and category, match suggested for lookalikes [READ S4] |
| Confidence | No score shown in docs [READ S1] | No score; provenance shown (rule, memory, italic prediction) [READ S5] | Green/blue/orange signals plus "why" [READ S4] |
| Rules | Transaction rules per account, Recognized vs Categorized [READ S2] | Bank rules; apply when no document match [READ S5, SNIPPET S18] | Bank rules apply to For review [SNIPPET S22] |
| Split | Select several documents until amounts equal; difference via Create New Transaction [READ S1] | Find & Match with checkboxes and Split; cannot finish until equal [SNIPPET S17] | Split from actions menu without opening [READ S4] |
| Create new from statement | Categorize button, prefilled when Recognized [READ S1] | Create tab, or accept prediction [READ S5] | Categorize on the row; edit in table and Post [READ S4] |
| Find and match | Filter icon on Possible Matches (amount, date, party, type, reference) [READ S1] | Find & Match search by name, amount, reference [READ S5, SNIPPET S17] | Not captured |
| Batch | Multi-select & Match toggle [READ S1] | Cash coding for bulk categorisation (hides lines with suggested matches by default) [SNIPPET S25] | Ready to post, one-click for many [READ S4] |
| Transfers | Not captured | Create once; mirror made automatically [READ S5] | Pair badge, posting one posts both [READ S4] |
| Collaboration | Not captured | Discuss tab [READ S5] | Request more info, client auto-reply [READ S4] |
| Undo | Unmatch / Uncategorize [READ S1] | Not captured | Excluded tab [READ S4] |

### What the best UI for Cee Ledger's P2P-to-bank matcher should be (my synthesis, UNVERIFIED as design)
1. Queue order: by naira impact, then age. One row = one P2P trade (or one bank credit if bank-first). Right pane = ranked candidates.
2. Each candidate shows a QuickBooks-style signal plus a one-line reason ("amount within NGN 50, 11 minutes later, same first name").
3. Provenance label per suggestion, Xero-style: rule, past choice, guess.
4. Primary buttons: Confirm, Not this one (opens Find and match), Split, Record difference (Zoho adjustment pattern). Secondary: Ask client, Exclude with reason.
5. Basket for many-to-one: running remaining naira; Confirm only enabled when remaining is zero or reasoned.
6. Bottom bar: "Ready to confirm N" batch.
7. Unmatch always available and logged; locked years block it.

### What accountants complain about (mostly snippets)
- Smart matching is weak and cannot tick multiple at once (Zoho vs QuickBooks review, Capterra) [SNIPPET S10]. Lesson: many-to-one must be first-class.
- Zoho search is hard and receipts are hard to match to existing transactions [SNIPPET S15]. Lesson: global search on amount, name, narration, hash.
- Duplicates when a manual entry and a feed entry both exist; advice is to delete the cleared, feed-originated one [SNIPPET S16, S21, S26]. Lesson: detect and offer "merge" before the user hits it; never let manual and imported both count.
- Excluded transactions hard to find when the documented dropdown is missing (UK small-business thread) [SNIPPET S27]. Lesson: Excluded is a visible tab with reasons.
- QuickBooks Auto-apply is discouraged by practitioners; suggest-only rules preferred [SNIPPET S22, opinion].
- Fixed reporting periods irritate accountants (calendar month vs fiscal year) [SNIPPET S9]. Lesson: tax year default.
- Not found: a G2 summary page; I did not read any G2 content.

---------------------------------------------------------------------
## 4. ACCOUNTANT-FACING WORKFLOW PATTERNS
| Pattern | Seen at | What to take |
|---|---|---|
| Client list with status and staff assignment, sort/filter/group/export | Xero HQ [SNIPPET S19]; Zoho Manage Clients [SNIPPET S6] | Board columns: unmatched items, naira at risk, last import date, missing wallets, filing stage |
| Practice management (tasks, deadlines, workloads) | Xero Practice Manager [SNIPPET S19]; Zoho Practice [SNIPPET S6] | Light task list per client with due date; do not build a full practice suite |
| Period close checklist | Not seen on any page I read | UNVERIFIED idea: checklist per tax year (all sources imported, all P2P matched, FX rates reviewed, breaks cleared, pack signed) with a live count |
| Task assignment | Xero HQ assigns staff to clients [SNIPPET S19] | Assign client and also assign single review rows |
| Comments | Xero Discuss [READ S5]; QuickBooks Requests [READ S4] | Row-level thread, client-facing and internal-only modes (internal mode is my addition) |
| Approvals | Zoho approvals and approver role [SNIPPET S7] | Approvals on overrides and on filing packs |
| Sign-off | Cryptio and Bitwave maker-checker language [SNIPPET S11, S23] | Pack sign-off with named signer, date, hash of data at sign time |
| Locked periods | Zoho module lock and lock-all [SNIPPET S8] | Lock by tax year; changes after lock create a dated adjustment instead |
| Audit log views | Cryptio immutable manual-change trail [SNIPPET S11]; Zoho demo "Audit Trail" widget with versions V1, V2, V3 [READ S0] | Version list per record, who/when/old/new/effect |
| Roles | Zoho custom roles on Professional [READ S3] | Owner, accountant, reviewer, read-only; no custom roles yet |
| Report scheduling | Zoho limits 5/50/200 [READ S3] | Monthly pack to client and accountant |

---------------------------------------------------------------------
## 5. ONBOARDING AND HELP PATTERNS THAT HELP NON-EXPERTS
- Demo data and a free forever tier let people look before they commit: Zoho Free plan, 14-day trial, demo account [READ S0, S3]; Xero demo company with "most of the features" [READ S5].
- Prepare-first checklist before the main task: Xero's reconcile page opens with "Step 1: Prepare to reconcile" (enter all transactions, check opening balance) [READ S5]. For Cee Ledger: import all sources, confirm opening holdings, then match.
- Numbers as entry points: Xero's home widget shows "Reconcile N items"; mobile shows "N to match" [READ S5]. Show "N trades to match, NGN X" on home.
- One-sentence "why" next to suggestions (QuickBooks signal popover) builds trust faster than a percentage [READ S4].
- Help written as numbered steps with "Pro Tip" callouts and screenshots at the moment of need [READ S1].
- Inline escape hatches: "Don't apply rule", "Add details", "See other matches" instead of dead ends [READ S5].
- Free preview that flags problems before payment (Koinly) and "Review needed" with plain wording ("we assumed a cost of zero") [SNIPPET S24].
- Free migration help and import of existing data (Zoho free migration from Xero and QuickBooks) [READ S0].
- Plain-language assistant for questions (Zoho Zia) [READ S0]; keep answers tied to ledger rows.
- Local relevance: KeepAm leads with a calculator on its home page and bakes in 2026 brackets and the NGN 800,000 threshold, so "Know what you owe" is the first screen [SNIPPET S14].

---------------------------------------------------------------------
## 6. WHAT NOT TO COPY
1. Document-first matching. Zoho, Xero and QuickBooks all match statement lines to invoices, bills and payments [READ S1, S5, S4]. P2P trades are not documents; forcing an "invoice" metaphor would confuse merchants.
2. Chart-of-accounts-first onboarding and jargon like "Record As", "Paid Via", "Categorize" [READ S2]. Beginners do not know accounts. Use "Where did this money come from?" language.
3. Auto-categorising rules on by default. Practitioners advise against auto-apply [SNIPPET S22]; in tax work a wrong silent rule changes gains.
4. Plan-gating of safety features. Locking is Standard, approvals and roles are Professional [READ S3]. Gate volume, not controls.
5. Deleting a rule being blocked while in auto mode, with the only route being a switch of mode [READ S2]. Surprising; show a clear message instead.
6. Matching by "closest due date" as a tie-breaker [READ S5]. P2P has no due date; use time proximity and counterparty.
7. "Include Withdrawals" cross-direction match toggles [READ S1]. Adds clutter; handle reversals as their own case.
8. Heavy collaboration suites (voice, video, screen share) [READ S3]. Comments are enough.
9. Fixed calendar-month reporting default [SNIPPET S9]. Use the tax year.
10. Per-org invoice counts and expense counts as limits (Free 1,000, Standard 5,000 per year [READ S3]). Wrong unit for crypto; Cee Ledger's natural unit is transactions or connected sources.
11. Price anchoring on VAT and e-invoicing [SNIPPET S13]. These attract bookkeeping users but are not the first target.
12. Percent-only confidence numbers. QuickBooks uses three colours and a reason instead [READ S4].
13. Peer cost basis blind spots from other crypto tools: the "assumed zero cost" fallback [SNIPPET S24] is dangerous for a naira tax estimate; block the export and prompt instead.

---------------------------------------------------------------------
## 7. OPEN QUESTIONS (not verified, worth a second pass)
- Zoho Practice pricing and features; Xero HQ plan limits; QuickBooks bank-rule UI details (only snippets).
- Current Nigerian tax authority naming in Zoho copy (FIRS vs NRS) [SNIPPET S13].
- Whether any Nigerian bank statement feed exists for Zoho users; UNVERIFIED.
- Nigerian competitors beyond KeepAm; none read.
- The archived Zoho Nigeria pricing page may predate recent changes.

## Source key
S0  https://www.zoho.com/books/ (served as /us/books/ edition)
S1  https://www.zoho.com/books/help/banking/matching-transactions.md
S2  https://www.zoho.com/books/help/banking/transaction-rule.md
S3  https://www.zoho.com/en-ng/books/pricing/
S4  https://quickbooks.intuit.com/learn-support/en-us/help-article/matching-rules/learn-updates-new-ai-powered-banking-page/L0hR7A9Zf_US_en_US
S5  https://central.xero.com/0/article/Reconcile-your-bank-account
S6  https://www.zoho.com/us/books/help/accountant/manage-clients.html ; https://www.zoho.com/practice/ ; https://kcshah.com/blog-zoho-books-for-ca-firms-outsourced-bookkeeping
S7  https://zoho.com/us/books/help/transaction-approval ; https://zoho.com/us/books/help/transaction-approval-new-flow/users-and-roles.html
S8  https://zoho.com/us/books/help/accountant/transaction-lock.html
S9  https://capterra.com/compare/120109-163115/Xero-vs-Zoho-Books
S10 https://capterra.com/compare/163115-189398/Zoho-Books-vs-QuickBooks-Online
S11 https://cryptio.co/solutions/reconciliation ; https://cryptio.co/solutions/accounting-tax ; https://blog.cryptio.co/reconciliation-gaps-the-hidden-killer-of-audit-efficiency-and-operational-trust
S12 https://www.bitwave.io/solutions/accounting-software-for-blockchain-crypto
S13 https://techtour.com.ng/zoho-launches-nigeria-edition-of-zoho-books-to-boost-vat-e-invoicing-compliance ; https://thenationonlineng.net/zoho-launches-nigeria-edition-of-books-to-simplify-tax-compliance/ ; https://zoho.com/en-ng/books/help/settings/withholding-vat.html
S14 https://keepam.ng/features ; https://keepam.ng/why-keepam ; https://keepam.ng/compare/keepam-vs-hiring-accountant
S15 https://reddit.com/r/Bookkeeping/comments/1m3uqup/i_moved_some_clients_from_qbo_to_zoho_books_six
S16 https://www.reddit.com/r/Zoho/comments/1ycilva/how_can_businesses_avoid_duplicate_entries_in/
S17 https://central.xero.com/0/article/Reconcile-a-bank-statement-line-using-Find-Match ; https://central.xero.com/0/article/Record-a-part-payment-during-reconciliation ; https://reconcileiq.com/blogXeroReconciliation
S18 https://central.xero.com/0/article/About-bank-rules
S19 https://xero.com/us/xero-hq?xtid=hubdoc ; https://xero.com/us/partner-toolkit/switch-to-xero/start-using-hubdoc ; https://xero.com/uk/accountant-bookkeeper-guides/using-xero-to-simplify-compliance-and-improve-efficiency
S20 https://www.reddit.com/r/Bookkeeping/comments/bbrt52/xero_a_problematic_reconciliation_process/
S21 https://www.reddit.com/r/Bookkeeping/comments/1n04in4/duplicates_in_register_after_reconciling/
S22 https://quickbooks.intuit.com/learn-support/en-us/help-article/banking/set-bank-rules-categorize-online-banking-online/L0mjJl0nD_US_en_US ; https://www.facebook.com/groups/1482892029758541/posts/1939893104058429/
S23 https://ridgewayfs.com/crypto-accounting-software-comparison ; https://tres.finance/finos-crypto-accounting-software/top-5-accounting-software-for-crypto-companies/
S24 https://support.koinly.io/en/articles/9490035-we-have-assumed-a-cost-of-zero-for-some-assets ; https://support.koinly.io/en/articles/9946539-how-to-troubleshoot-cost-basis-calculations ; https://cryptoslate.com/crypto-tax-software/koinly-review ; https://coinbureau.com/analysis/cointracking-vs-koinly-vs-coinledger
S25 https://central.xero.com/0/article/Reconcile-using-cash-coding-US
S26 (same as S21)
S27 https://reddit.com/r/smallbusinessuk/comments/1c0oa2x/is_it_me_or_is_all_the_accounting_software
