# Security and system review, 28 December 2026

Scope: the Django/DRF backend (`app/backend`) and the React web app (`app/frontend`) on branch `claude/week-research-build`,
checked against the OWASP Top 10 (2021), the OWASP API Security Top 10 (2023) and OWASP ASVS 5.0 at level 2, with NIST SP 800-63B
for sign-in. Method: a read of every view, the permission helper, sign-in and two-factor code, the file readers, settings and
middleware; `pip-audit` and `npm audit` for known-vulnerable packages; `bandit` (medium and high) for risky Python patterns.

## Verdict

No critical or high-severity hole was found. Workspace isolation holds: every workspace endpoint looks membership up first and
answers 404 to strangers, roles are checked on the server, and the accountant area refuses owners. Passwords are Argon2id,
two-factor codes are single-use, sessions rotate at sign-in and expire after 30 idle minutes, CSRF is on for every write,
there is no CORS, the browsable API is off, uploads are sniffed by content and capped, exports defuse spreadsheet formulas, and
the audit trail is hash-chained. Fifteen weaker points were found; fourteen are fixed on branch `claude/security-ux-preview`
and one is recorded below as an accepted risk.

## Findings and fixes

| # | Finding | Standard | Severity | Fix |
|---|---|---|---|---|
| 1 | Behind a reverse proxy every visitor shared the proxy's address, so sign-in limits hit everyone at once and the security log named the proxy | ASVS V7, V2.4 | Medium | `security.client_ip()` reads X-Forwarded-For only for the number of proxies the operator declares (`CEELEDGER_TRUSTED_PROXIES`), counting from the right, so a forged entry is ignored |
| 2 | Sign-in limits were per username and address only, so one address could try one password against many usernames (password spraying) | OWASP A07, NIST 800-63B s.3.2.2 | Medium | Also 30 tries a minute per address across all usernames |
| 3 | Wrong two-factor codes were limited to 5 per 5 minutes, about 1,400 guesses a day against a 6-digit code | NIST 800-63B s.3.2.2, ASVS V6 | Medium | At most 20 wrong codes a day per account, at sign-in and at the password re-check; past that, code checks pause for 24 hours and the event is logged |
| 4 | A signed-in session could replace a verified email or phone without the password, moving where codes and invitations go | ASVS V6 (changes to authentication factors need re-authentication) | Medium | Replacing a verified email or phone needs a password check in the last 10 minutes |
| 5 | An accountant could both record why a balance differs and attest that balance, so one person prepared and checked the same figure | Segregation of duties (maker-checker, as the sign-off already enforces) | Medium | Only the owner records the reason; the accountant attests. The screen hides the form for accountants |
| 6 | Looking up a transaction's account across all workspaces gave a different error for another customer's account than for none, revealing that it exists | OWASP API1:2023 (object-level authorisation) | Low | The account field only searches the current workspace |
| 7 | No ceiling on request size before Django read or buffered an upload to disk | OWASP API4:2023 | Medium | Requests over 12 MB are refused with 413 before they are read; JSON and form fields capped at 2 MB |
| 8 | The CBN rate-file reader (staff only) lacked the zip-bomb and row guards the statement reader has | OWASP API4:2023 | Low | Same unpacked-size and file-count checks, and at most 10,000 rows |
| 9 | No overall rate limit on signed-in API calls | OWASP API4:2023, ASVS V2.4 | Low | 300 calls a minute per person (`CEELEDGER_USER_RATE`) |
| 10 | Session cookie could be planted by a sibling subdomain | ASVS V3.3, RFC 6265bis `__Host-` prefix | Low | In production the cookie is `__Host-sessionid` (Secure, Path=/, no Domain) |
| 11 | Passwords and codes could appear in Django's error reports if one were ever enabled | ASVS V7 (no secrets in logs) | Low | `sensitive_post_parameters` on sign-in, code, re-check, password change and statement import (PDF password) |
| 12 | Access end dates were compared with the server's own date, not Lagos time, so access could end an hour early or late | Correct authorisation timing | Low | `timezone.localdate()` everywhere access dates are compared |
| 13 | A year typed in other digits (for example superscripts) crashed the filing checklist with a server error | OWASP A04 (input handling) | Low | Only four ASCII digits are accepted; anything else is a plain 400 |
| 14 | The built web app had no Content Security Policy, and the tax-office link from server data was rendered as given | OWASP A03 (XSS defence in depth) | Low | Build-time CSP (`default-src 'self'`, no inline scripts, no third-party hosts); the office link is only a link when it starts with https:// |

### Accepted, with the reason

15. **Pillow 13.0.0, CVE-2026-137940** (ImageMath integer divide can crash on a crafted TIFF). Pillow is only pulled in by
    pdfplumber and reportlab; Cee Ledger never calls `ImageMath` or opens TIFF files, so the vulnerable code is not reachable.
    No fixed release exists yet. Upgrade when one is published (`pip-audit -r app/backend/requirements.txt` shows it).

## What the operator still has to do at deployment

- Send `Content-Security-Policy: frame-ancestors 'none'` (or `X-Frame-Options: DENY`) and `Strict-Transport-Security` for the
  web app's HTML from the web server; the API already sends its own. A `<meta>` policy cannot set `frame-ancestors`.
- Set `client_max_body_size 12m` (nginx) or the equivalent, matching `MAX_REQUEST_BYTES`.
- Set `CEELEDGER_TRUSTED_PROXIES` to the number of proxies in front of the app (usually 1), and make sure the proxy overwrites,
  not appends to, any X-Forwarded-For it receives from the internet, or set the count to match.
- Use a shared cache (the database cache, already configured for production) so limits apply across worker processes.

## Not changed, because they are decisions for Ceetrine

- Nothing in the tax rules, the two-rates rule or any tax treatment was touched.
- Account lockout is per username, so a stranger who knows a username can lock it for 15 minutes. That is the trade-off OWASP
  describes; the per-address limit (fix 2) now makes it slower to do at scale. A CAPTCHA or email unlock would remove it.

## Tests

`app/backend/tests/test_security_review.py` covers each fix above (16 tests). Backend suite: 326 tests pass (305 before).
`python manage.py makemigrations --check` is clean. `bandit -ll` reports nothing. `npm audit` reports no vulnerabilities.
