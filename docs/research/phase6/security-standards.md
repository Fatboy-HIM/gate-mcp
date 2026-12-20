# Security standards review (December 2026)

Sources read in full or in the relevant part, through Treg (total research spend this phase under $0.02):
Cloudflare OWASP API Top 10 and rate-limiting best practices; OWASP Session Management cheat sheet; Django 6.1 deployment checklist and CSP how-to (the app pins Django 5.2, so no 6.1-only API was used); NIST SP 800-63B-4 password appendix. Search hits for OWASP ASVS 5.0 and the NDPC GAID 2025 were located but **not read in full**; they are not claimed as verified.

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
