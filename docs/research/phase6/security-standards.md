# Security standards review (December 2026)

Sources read in full or in the relevant part, through Treg (total research spend this phase under $0.02):
Cloudflare OWASP API Top 10 and rate-limiting best practices; OWASP Session Management cheat sheet; Django 6.1 deployment checklist and CSP how-to (the app pins Django 5.2, so no 6.1-only API was used); NIST SP 800-63B-4 password appendix. A second pass then read ASVS 5.0.0 chapters V6 and V7 (primary text from the OWASP GitHub repository) and the NDPC GAID 2025 PDF (Treg, $0.00015). See "Second pass" below.

| Source requirement | State in the app |
| --- | --- |
| Session ID from the framework's CSPRNG, cookie only, HttpOnly, Secure (OWASP) | Already met (Django sessions). |
| SameSite Strict preferred; `__Host-` prefix recommended for session IDs (OWASP) | **Added**: Strict, and `__Host-sessionid` in production. CSRF cookie stays `csrftoken` and Lax because the web app reads it. |
| Renew session ID on privilege change (OWASP) | Already met (`login()` cycles the key; password change ends other sessions, tested). |
| Idle and absolute timeouts (OWASP) | Already met (30 min idle, 8 h absolute). |
| No tokens in localStorage (OWASP) | Already met: the web app uses cookie sessions only. |
| Length-first passwords, no composition rules, common-password check (NIST 800-63B-4) | **Raised to 15 characters** (NIST's floor for password-only sign-in) plus Django's common-password list. Not done: a check against breached-password databases, because that sends hashes to a third party; left as a decision for you. |
| Rate limit login by client and count failures only (Cloudflare) | Existed but keyed on `REMOTE_ADDR`. **Bug fixed**: behind Railway or Cloudflare that is the proxy's address, so everyone shared one bucket and the security log recorded the proxy. Now `netutil.client_ip` counts from the right of X-Forwarded-For using `CEELEDGER_PROXY_HOPS`, so a caller cannot forge it (tested). |
| Unrestricted resource consumption, OWASP API4 | **Added** global per-user and per-address throttles, request size caps; statement uploads were already capped (10 MB, row, page and zip-expansion limits). |
| Security headers: CSP, nosniff, Referrer-Policy, Permissions-Policy, COOP/CORP, HSTS | **Gap fixed**: headers were set in a middleware that sits below WhiteNoise, so the web app's own pages (index.html) never received them. New `SecurityHeaders` middleware sits above it. Page CSP: `script-src 'self'`, no eval, no external hosts. Checked in a real browser against the built app: zero CSP violations. Styles still allow `'unsafe-inline'` because React writes style attributes. |
| Object, property and function level authorization (OWASP API1, 3, 5) | Existing tests cover stranger 404s, role checks, workspace scoping. Not re-audited line by line this round. |
| SSRF, unsafe API consumption (OWASP API7, 10) | The app makes no outbound requests from user input. |
| `SECRET_KEY` rotation, `check --deploy`, DEBUG off, HTTPS, secure cookies (Django) | `check --deploy` run with production settings: no Django warnings, only the app's own two (email and SMS must be configured). Added `SECRET_KEY_FALLBACKS`. |
| Dependency vulnerabilities | `pip-audit` on requirements.txt: none known. The frontend was not audited this round. |

## Tax-rule changes from the NRS circular review

New transaction kinds: paying with crypto, income in crypto, liquidation, gift out and in, and wrapped or bridged conversion, plus a nil-cost airdrop note and a dated note on the 1 January 2027 stablecoin withholding exemption (scope unsettled, so the app still expects 1%). Gifts and conversions are never counted as disposals and need no exchange rate. DB constraints now also reject NULL units or amounts, which the old checks silently allowed.

## Not done, and why

- Exchange importers (Binance, Bybit, Binance P2P): the real column layouts are unverified; I will not guess. Send redacted sample files.
- Holding-period tracking, VAT-on-fees split, connected-party fair-value flag: not modelled.
- Cloudflare configuration itself (needs your account); steps are in `app/DEPLOY-RAILWAY.md`.
- The Docker image and a live Railway deploy are still untested from here.

## Second pass (verification)

- **Authorization audit**: all 55 routes checked. Every route with a workspace id goes through `member`, `owner_member`, `accountant_member` or `require_staff`, and sub-object ids (account, member, invitation) are looked up inside the workspace. No gap found. This is a read of the code plus the existing stranger-gets-404 tests, not a penetration test.
- **Frontend dependencies**: `npm audit` (including dev dependencies) reports 0 vulnerabilities. Backend `pip-audit`: 0.
- **ASVS 5.0.0 V6 (passwords, authentication)**: 6.2.1 (15+), 6.2.3, 6.2.5 (no composition rules), 6.2.8, 6.2.9 (84-character password accepted, tested), 6.3.1 (lockout and throttles), 6.3.8 (tested: same message and status for a real and a missing username, median 63 ms against 58 ms, within noise), 6.4.2 (no secret questions) met. **6.2.12 (breached-password check, Level 2) is not met**, by choice, see above.
- **ASVS V7 (sessions)**: 7.2.2 to 7.2.4, 7.3.1 and 7.3.2 (idle and absolute timeouts), 7.4.1, 7.4.3, 7.5.1 (fresh password check before sensitive changes) met. **7.5.2 (see and end other sessions) was missing**: added "Sign out all other devices" (needs a fresh password check, logged, tested). Still not met: listing individual sessions (7.5.2 asks for view as well), 7.4.5 (an administrator ending one user's sessions).
- **NDPC GAID 2025** security-measure checklist (S.39, Art. 30): personalised passwords, two-factor and multi-factor sign-in, encryption at rest (phone numbers, authenticator secrets and tax IDs are field-encrypted; the database volume's own encryption is Railway's), encryption in transit (HTTPS, HSTS). Not applicable to code: anti-ransomware, anti-malware, locational security. The 72-hour breach notice to the Commission already has a register with a late-reason rule. A formal compliance opinion still needs a Nigerian lawyer.
- Still open: exchange importers (no real sample files), holding period, VAT split on fees, connected-party flag, Docker image build and live Railway run.

## Third pass (closing the gaps the second pass listed)

- **ASVS 6.2.12 breached passwords**: added `BreachedPasswordValidator`, on by default in production (`CEELEDGER_BREACHED_PASSWORD_CHECK=0` turns it off). It uses the Have I Been Pwned k-anonymity range API: only five hash characters leave the server, and if the service is down the password is accepted. Tested with a stubbed lookup; **not tested against the live service**, because this sandbox cannot reach that host.
- **ASVS 7.5.2 and 7.4.5**: signed-in devices are now listed (device, address, last active) with per-device and all-others sign-out; staff can end every session of one user. Session handles are a hash, never the session key.
- **ASVS 6.3.5**: an email goes out when someone signs in from a browser not seen before on that account (not for the first sign-in ever).
- **Container**: the image now runs as a non-root user and ignores `.env` and database files. **The image still has not been built**: no Docker daemon is available here, so the Dockerfile remains untested.
- **What "industry standard" means here**: the app was checked against OWASP ASVS 5.0 chapters 6 and 7, the OWASP session and API Top 10 guidance, Cloudflare's rate-limit guidance, Django's deployment checklist, NIST 800-63B-4 and the NDPC GAID checklist. It has not had an independent penetration test, an ASVS audit by a third party, or SOC 2 or ISO 27001 certification, so it should not be described as certified to any of them. For a product handling people's tax records, commission a penetration test before public launch.
