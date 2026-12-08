# Cee Ledger: what to add to make it work, stay safe and sell

Combined from three research passes (security and privacy, product and launch, engineering foundation) and the earlier tax-law, NRS, ICAN, Koinly and integration research. The full reports are in `docs/research/`. Every number below is either from a cited source in those reports or marked as a recommendation to test.

## 0. Read this first: how far to trust this

- Most pages were read through search summaries or Treg extracts. Firecrawl credits ran out, NRS pages sit behind a CAPTCHA (not bypassed), and the ICAN site was unreachable. Claims that could not be confirmed are tagged `UNSOURCED`, `UNVERIFIED` or `[SEARCH]` in the reports.
- No connector has been checked against a live exchange. Today: 17 fixture-tested, 4 CSV-only, 0 verified live.
- Prices, targets, exit criteria and the NGN 1,600 per USD rate are recommendations to test, not findings.
- Legal items are research for a lawyer, not legal advice. Tax figures need sign-off by a chartered accountant before any end user sees them.

## 1. The ten decisions that matter most

| # | Decision | Why |
|---|---|---|
| 1 | Build the product as software only: not a tax agent, not a licensed crypto business, not a filing channel. Get a lawyer's written view before any beta. | Individual returns go to state revenue services and vendors cannot file. Claiming more creates liability. Keep any swap or custody product in a separate company. |
| 2 | Serve the accountant and the P2P trader or small merchant first. | P2P and bank-leg reconciliation is the clearest gap Koinly leaves. USDT freelancers are the self-serve entry point. Salaried holders come last. |
| 3 | Tax rules are versioned data with a citation, effective date and document hash on every value. Two chartered accountants sign off the golden test cases. | This is the difference between "looks right" and "provably right". It is also what makes a rule change a data release, not a code release. |
| 4 | Show an honest status on every figure: Verified, Unverified (review by a professional), or Assumed. | Several figures (certified NTA/NTAA section numbers, state deadlines, CBN rate source) are not confirmed yet. Hiding that is the biggest trust risk. |
| 5 | Exchange keys are encrypted per secret, write-only, read-only enforced, and used from published static IPs. | A stolen key from a tax app is the worst failure this product can have. |
| 6 | Three layers of data: raw records never edited, a per-asset journal, and recomputable reports. Money is integers; tax dates are computed in Africa/Lagos. | Lets you restate a year when a rule changes without losing history. A disposal at 23:30 UTC on 31 December is 1 January in Lagos and falls in the next tax year. |
| 7 | Accountant workflow is a first-class product: scoped, time-boxed access, a second person approves filing packs, full edit log. | Accountants are both the distribution channel and the trust anchor. |
| 8 | Charge for the filing pack per tax year, in naira, by bank transfer. Preview is free. | Matches how Nigerians already pay for tax help. Comparable prices: KeepAm NGN 2,500 to 7,500, Zoho Books NGN 3,600 to 4,300 a month, Koinly about NGN 78,000 a year. |
| 9 | Private beta in Q1 2027 with a hard gate: no tax numbers shown to end users unless the golden suite is signed off by 31 January 2027. Otherwise run accountant-only. | Wrong tax numbers cost more than a late launch. |
| 10 | Set kill criteria now, before emotion sets in. | See section 8. |

## 2. Security and privacy

The agent's 30-item backlog is in `docs/research/phase3/security-privacy.md` section 10. The highest-value items:

**Before launch**
1. Envelope encryption: one data key per exchange secret (AES-256-GCM), master key in a cloud KMS, only the connector worker can decrypt.
2. Secrets are write-only: the API never returns them, and a CI test plants a fake secret and fails if it appears in any log or response.
3. Enforce read-only at onboarding and on every sync; refuse trade, withdraw or transfer keys. Quidax and Breet documentation show no scoped keys, so do not store live keys for them until that is confirmed in writing.
4. No free `base_url`. Hard-coded host table, no redirects, resolved-IP pinning, private ranges blocked, egress limited to exchange domains. (The connector library now does the first and second part, see section 9.)
5. Publish static egress IPs so users can restrict their keys to them. Binance requires this for any non-read permission.
6. Passkeys plus authenticator codes, never SMS or email alone; step-up re-authentication for key changes, exports, bank links and accountant invites.
7. Accountants get scoped, time-boxed grants and can never see secrets. A second person approves filing packs (maker-checker).
8. Append-only, hash-chained audit log in a separate store, no secrets or personal data in entries.
9. File uploads: allow-list types, size and decompression limits, sandboxed parsing, and escape spreadsheet formulas on export.
10. Nigerian data protection: register with the NDPC (plan for the highest tier, about NGN 250,000 one-off plus NGN 500,000 or more a year), appoint a certified data protection officer, file the impact assessment before processing starts, and rehearse the 72-hour breach clock.

**Claims to never make:** "NDPC approved", "bank-grade security", "100% compliant". GAID Art 48(2) says registration does not prove compliance. Say what you do, not what you are.

**Later:** hardware keys for firm admins, a local sync agent so the secret never reaches your servers, ISO 27001 then SOC 2, a bug bounty.

## 3. Engineering foundation

From `docs/research/phase3/engineering-foundation.md`:

- **Stack:** Django modular monolith, Postgres-backed job queue (Procrastinate), Vite + React + TypeScript, one Postgres. Skip Next.js for the core, and skip TigerBeetle, Temporal and a search engine for the first version.
- **Money:** integer minor units stored as `numeric(78,0)` (an 8-byte integer overflows at about 9.2 tokens for 18-decimal assets). Use exact fractions inside the lot engine and round once at the report line.
- **Restatement:** every tax run is frozen with its rule-pack and rate-set versions. A rule change creates a new run plus a before-and-after report.
- **Two year labels:** `disposal_year` and `year_of_assessment`.
- **Ingestion:** persisted sync jobs, cursors per data kind, declared rate-limit budgets, a quarantine path for records that cannot be parsed, daily canary calls and drift alerts.
- **Region:** build so a region move is a restore. Put the primary database in Nigeria before bank feeds open to the public. Test each exchange from the production IP.
- **Integrations:** Standard Webhooks spec with thin payloads, API money as `{amount, asset, scale}` strings, reports carry a hashed data bundle and a verification page. Export Xero journals as drafts. Defer signed PDFs.
- **Build order:** ledger, rules and golden tests; then three connectors plus CSV; then review and reconciliation; then the app; then reports; then accountant access and API.
- **Cut for now:** machine-learning matching, offline writes, other languages, direct NRS filing.

## 4. Tax correctness and compliance

What is established and what is not (details in `docs/research/phase2/`):

- **Filing:** direct automated submission to NRS is not available to software today. Individual returns go to the state revenue service. Build an accountant hand-off pack, not a submit button. Apply to NRS for partner access and ask what accreditation a vendor needs.
- **Calculator:** no public NRS calculator API was found. Build your own engine and publish the rules, with citations, so it can be checked.
- **Rates:** the progressive bands in the prototype match the bands verified so far.
- **Unconfirmed, needs the certified texts:** exact NTA and NTAA section numbers, 2026 state filing deadlines, the CBN or NAFEM rate definition, the approved-aggregator list, WHT rows for digital assets, the CBN virtual-asset regulations of November 2026.
- **Obligations to track for business users:** VASP registration, portal integration and local-presence deadlines, record retention (six years after the year of assessment for ordinary taxpayers, Nigeria Tax Administration Act 2025 s.31(5); seven years after the last transaction for VASPs, Fifth Schedule para 6(f)), 7.5% VAT on fee lines (unverified).

How to get those texts without breaking site rules: paste the text from the NRS pages (filing deadlines, individual income tax, VASP, the acts), or share certified PDFs, and the engine rows can move from Unverified to Verified.

## 5. Functionality and ease of use

**For people who do not understand tax**
- First 10 minutes: connect or import, then see a naira tax range and the top three fixes ranked by naira impact. Ask three questions, apply safe defaults, explain every default in one sentence.
- Plain-English mode by default. Show "why this number" with the exact lots used for any disposal.
- A review queue sorted by naira impact: missing cost basis, unmatched transfers, unmatched P2P credits.
- Deadline reminders, a "remaining zero-band" meter, a set-aside planner (note: KeepAm already has one for fiat income, so this is table stakes).

**For accountants**
- Client list with a status per client, a review queue, an evidence locker, an edit log, a signed-off filing pack, and an engagement-letter kit.
- Rule-change impact simulator: before a new rule version applies, show each client's naira change.
- Comparison view against what an exchange reports about the client (the "NRS mirror", depends on exchange export fields).

**Features worth building from the 20 ideas** (full table in `docs/research/phase3/product-and-launch.md` section 11):
- Small effort: stablecoin depeg flag, VAT-on-fees capture, remaining zero-band meter, VASP readiness tracker.
- Medium effort, high value: source-of-funds pack for bank queries, proof-of-foreign-income letter, freelance payout import (Payoneer, Wise, PayPal), forward-to-ledger capture through WhatsApp or email, gift-chain basis tracker.
- Large, do later: cited Q&A over official texts, browser extension to capture P2P orders (check platform terms first).

**Koinly lessons already applied:** a guide per source, one clear setup path, a transaction review list, and honest status per integration. Where to beat it: P2P bank-leg matching, naira and NRS reports, an accountant seat, and visible rule citations.

## 6. Product, pricing and launch

- **Positioning:** "Know your naira crypto tax, fix what is missing, hand your accountant a clean pack."
- **Pricing to test:** free preview; Lite NGN 6,000 to 8,000 and Plus NGN 15,000 to 25,000 per tax year; accountants free seat plus pay per client. Test these, they are not findings.
- **Distribution:** accountants first (recruit an ICAN or CITN adviser, run CPD webinars, no cash commissions until the advisers clear it), then Telegram and WhatsApp P2P communities, then content around the 2026 reform, then exchange partnerships.
- **Support:** in-product help written from the official texts, a named human for filing season, public changelog of number changes.
- **Analytics:** self-hosted, no session replay on ledger screens, no amounts or ids in events.
- **Metrics to track:** time to first reconciled report, unresolved naira value at export, post-export correction rate, free-to-paid conversion among users with an estimate.

## 7. Roadmap with gates

| Phase | When | Gate |
|---|---|---|
| 0. Foundations | now to about 22 Jan 2027 | Golden suite signed off by two accountants; lawyer says "software only" holds; two advisers; data impact assessment done; 15 interviews do not trigger the stop rules |
| 1. Private beta | about 25 Jan to 30 Apr 2027 | Correction rate under 2%; 25 packs signed off; zero security incidents |
| 2. Public beta | May to Oct 2027 | 2,000 registered users; correction rate under 1%; support targets met |
| 3. Full season | Nov 2027 to Apr 2028 | Revenue at plan; no regulatory notice |

Plan B if Phase 0 slips: skip end-user beta, run accountant-only workpaper mode in Q1 2027, public beta in May 2027.

## 8. Risks and kill criteria

- Global stop rule: fewer than 500 paying filers plus a correction rate above 1% after public beta.
- Biggest risks: wrong tax numbers, a leaked exchange key, a regulator treating the product as a tax agent or crypto business, rules changing mid-season, exchanges changing APIs without notice.
- Mitigations map to sections 1 to 3. The full list with kill rules is in the product report section 10.

## 9. Code changes made while writing this

Committed to `claude/keen-pasteur-adzis5`; 501 tests pass.

- **Unparseable amounts no longer vanish.** Fourteen connectors turned a corrupt amount into "missing", which later counted as zero. They now raise `ParseError`.
- **API host pinned.** A custom `base_url` must be https on the connector's own host or a listed official host (Busha and Yellowcard sandboxes, Blockstream for Bitcoin). The CLI never exposed this option.
- **No redirects.** The HTTP transport no longer follows redirects, so signed headers cannot be forwarded elsewhere.
- **Documented, not changed:** the duplicate-detection key is unique only inside one connection. The app must also key by its own connection id.

Not yet addressed from the engineering report: quarantine path for records that fail to parse, persisted sync jobs, per-kind cursors, daily canary calls.

## 10. What I need from you

1. **Ceetrine logo:** paste the Figma link that holds it. I could not find it from here.
2. **Certified tax texts or pasted NRS pages** (section 4) to move Unverified items to Verified.
3. **Real read-only exchange keys** for a live check of any connector (never paste them in chat; the CLI prompts hidden).
4. **Decide the next build step:** extend the prototype page with the accountant and review-queue screens, or start the real application in the Django and React stack from section 3.
