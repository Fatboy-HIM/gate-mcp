# Phase 4: brand, accountant workspace, Cloudflare security, Zoho and peers

Date: 2026-12-08. Status of every claim below is stated; nothing here is certified tax or legal advice.

## 1. Brand
- Source: Ceetrine-WebApp-MVP Figma file, the golden "plane/wings" mark. Figma holds it as a transparent PNG only (no vector), so the files in `brand/` are PNG exports: `ceetrine-logo-full.png`, `ceetrine-mark.png`, `ceetrine-wordmark.png`, `favicon-32.png`, `apple-touch-icon.png`, `icon-512.png`.
- The mark's gradient ends in black, so the prototype places it on a light tile (it would vanish on the black rail).
- If the team wants a real vector for print or very large use, ask the designer for the original SVG or AI file.

## 2. Prototype v3 (`prototype/v3/`)
- `index.html` is the built single file (published as a private artifact). `ext.jsx` holds the new components, `patch.py` assembles v3 from `base.html` (the v2 file), `test_e2e.js` is the Playwright check.
- Added: review queue, accountant workspace (Clients, Sign-off, Rules, Access and audit), owner/accountant role switch, maker-checker (the preparer cannot approve), pack fingerprint (SHA-256 of a canonical snapshot), tamper-evident audit chain, period lock/reopen guards, CSV export with formula-injection escaping, simulated step-up confirmation, and a rule-status label on every tax rule (Verified, NRS position, Secondary source, Not verified, Unresolved).
- Local test result (vendored React/Babel, Chromium): logo renders at 240x86, queue shows 8 items, approval stays disabled until rules are reviewed, audit chain verifies across 15 entries and reports the exact edited entry after a tamper, no horizontal overflow on the four new pages.
- Not checked: the real viewer. The viewer check here blocks cdnjs, so React could not load and the page stayed blank. That is a limit of the check, not evidence about the page.
- Everything in the prototype is simulated: no real sign-in, no real step-up, no real server-side enforcement. Role and lock rules must be enforced on the server in the real build.

## 3. Connector hardening (`ceeledger_sources/`)
`strict_decimal`/`ParseError`, host-pinned `base_url` with `extra_allowed_hosts`, and no redirects. 501 tests pass.

## 4. Research
- `docs/research/phase4/cloudflare-security.md`: 31 Cloudflare pages (30 read in full, 1 partial). Includes a Free / Pro-Business / Enterprise checklist.
- `docs/research/phase4/zoho-and-peers.md`: 6 pages read in full, about 55 snippets; 25 new feature ideas with effort guesses (unverified).

### Cloudflare, the short version
Free-plan first: proxy every hostname and hide the origin IP; Full (strict) TLS with an origin certificate; Authenticated Origin Pulls or a Tunnel; TLS 1.2 minimum plus HSTS; managed ruleset and leaked-credential detection; one rate-limit rule on login; Turnstile on signup, login, reset and upload, validated server-side; DNSSEC and DMARC; `Cache-Control: private, no-store` on authenticated pages and exports.
Caveats: Cloudflare has a Lagos data centre but its Data Localization Suite has no Nigeria or Africa-wide region (South Africa only), so request bodies can be decrypted outside Nigeria; whether that meets the Nigeria Data Protection Act is a question for counsel (not researched). Cloudflare does not fix broken access control, business-logic abuse or stolen sessions. API Shield is mostly Enterprise or entitlement-gated. Plan prices were not on the fetched pages.

### Zoho and peers, the short version
Copy QuickBooks' colour-coded confidence signals with a "why" panel and its "ready to post" batch bar, and Xero's suggestion ladder (existing match, rule, memory, prediction). Take Zoho's plumbing (multi-select with a remaining amount, fee adjustment, rule modes) but not its UX. Do not copy invoice-first matching, auto-apply rules on by default, or plan-gating of safety controls. Zoho's Nigeria edition has no crypto cost basis, which is the gap Cee Ledger fills. Not researched: Wave, FreshBooks, Sage, CoinTracker, TaxBit, Taxfy, Brass, Bumpa, Paystack Books.

## 5. Open items
- Certified Finance Act / NRS texts (rule section numbers are deliberately left out until read).
- Read-only exchange keys for live connector checks.
- Decision to start the real Django + React build.
- Follow-ups not yet built: Reconcile "Ready to confirm" bar and confidence popovers, per-sale lot lineage, missing-purchase card, unlock-reason prompt, balance attestation, rate-limit and quarantine work in the connectors.
