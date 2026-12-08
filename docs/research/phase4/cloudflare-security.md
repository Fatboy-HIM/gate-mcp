# Cloudflare security measures for Cee Ledger (research, 2026-12-08)

Method: pages fetched with Treg `treg.web.extract`. 31 pages: 30 read in full, 1 partial (mTLS page returned only a 4-item digest). 0 claims rest on search snippets only. Tags: [READ url] = seen on the fetched page; UNVERIFIED = not seen, from general knowledge only, check before relying on it. Base for all URLs: https://developers.cloudflare.com unless shown in full.

Plan names: Free, Pro, Business, Enterprise. "plan not confirmed" = page did not state it.

---------------------------------------------------------------------
## 0. One-page summary and prioritised checklist
---------------------------------------------------------------------

Reality check first (read this):
- Cloudflare has a Lagos, Nigeria data centre, but the Data Localization Suite (Enterprise add-on) has NO Nigeria region and no Africa region except South Africa. You cannot contractually pin TLS termination or log storage to Nigeria. See section 12.
- Cloudflare reduces noise (DDoS, bots, known exploits, credential stuffing). It does not fix broken access control, business-logic abuse, stolen sessions, or SSRF in your own workers. See section 16.
- API Shield (schema validation, mTLS, sequence rules) is mostly Enterprise or entitlement-gated. Do not plan around it on Free/Pro.

### Tier A: Free plan (do first)
1. Proxy (orange-cloud) every web/API hostname; never expose the origin IP. Audit DNS-only records (SPF/TXT/MX) for origin IP leakage; rotate origin IP after onboarding. [READ /fundamentals/security/protect-your-origin-server/]
2. SSL/TLS mode = Full (strict) with a Cloudflare Origin CA cert (or public CA cert) on the origin. [READ /ssl/origin-configuration/ssl-modes/, /ssl/origin-configuration/origin-ca/]
3. Authenticated Origin Pulls (zone-level, own certificate) plus firewall allowlist of Cloudflare IPs; better, Cloudflare Tunnel with no inbound ports. [READ /ssl/origin-configuration/authenticated-origin-pull/, /fundamentals/security/protect-your-origin-server/]
4. Minimum TLS 1.2 (zone), HSTS on (start short, then 12 months). [READ min-tls and HSTS pages]
5. Enable Cloudflare Free Managed Ruleset (on by default concept; verify) and leaked-credentials detection (`password_leaked` field is on all plans). [READ /waf/managed-rules/, /waf/detections/leaked-credentials/]
6. One rate-limit rule (Free = 1 rule, 10 s window, 10 s block, IP only, Path only): put it on the login path. [READ /waf/rate-limiting-rules/]
7. Turnstile (free, up to 20 widgets) on signup, login, password reset, upload form; always validate the token server-side. [READ /turnstile/, /turnstile/plans/]
8. Bot Fight Mode on (but see caveat: it cannot be skipped by custom rules and may challenge API clients). [READ /bots/get-started/bot-fight-mode/]
9. DNSSEC on (DS record at registrar), DMARC Management on (all plans), registrar lock and CAA (UNVERIFIED, see 14). [READ /dns/dnssec/, /dmarc-management/]
10. Cache: confirm `Cache-Control: private, no-store` on authenticated pages and exports; do not add any "cache everything" rule matching `/api/*` or `/exports/*`. [READ /cache/concepts/default-cache-behavior/]
11. Client-side security: script monitoring (Free). [READ /client-side-security/]
12. Audit logs v2 (automatic, 18 months); Logpush job for audit logs to your own storage. Account security: enforce 2FA on Cloudflare accounts (UNVERIFIED). [READ /fundamentals/account/account-security/audit-logs/]
13. DDoS L3/4/7 is automatic and unmetered on all plans; nothing to enable. [READ /ddos-protection/about/]

### Tier B: Pro or Business (about USD 20-25 and USD 200-250 per month list price, UNVERIFIED, prices not on fetched pages)
1. Pro: Cloudflare Managed Ruleset + OWASP Core Ruleset (Pro and above). [READ /waf/managed-rules/]
2. Pro: `username_and_password_leaked` field. [READ leaked-credentials page]
3. Pro: Super Bot Fight Mode (per-category actions, exceptions via Skip rules). [READ /bots/get-started/super-bot-fight-mode/]
4. Pro gets 2 rate-limit rules (windows up to 1 min); Business gets 5 rules, windows up to 10 min, blocks up to 1 day, plus Method/Source IP/User-Agent fields and custom counting expression. [READ rate-limiting page]
5. Business: client-side security connection and cookie monitoring, new-resource alerts. [READ /client-side-security/]
6. Business: Per-hostname min TLS needs Advanced Certificate Manager (add-on, any plan). [READ min-tls page]

### Tier C: Enterprise (contact sales)
- API Shield (schema validation 2.0 profile, sequence rules, discovery, JWT validation, up to 5 custom mTLS CAs): entitlement-based. [READ schema-validation page, mTLS partial]
- Client-Side Security Advanced (malicious script and code-change detection, 5 content security rules, Logpush). [READ /client-side-security/]
- Data Localization Suite (Regional Services, Geo Key Manager, Customer Metadata Boundary). No Nigeria region. [READ]
- Sensitive Data Detection WAF ruleset (response phase). [READ /waf/managed-rules/]
- Advanced Rate Limiting (body/JSON/header counting keys, 100 rules). [READ]
- Magic Transit, Network Interconnect, Smart Shield Advanced dedicated egress IPs. [READ /fundamentals/security/protect-your-origin-server/]
- Username-leaked / similar-password-leaked fields, `cf.waf.auth_detected`. [READ leaked-credentials page]

Top gap: HTTP request log export (Logpush `http_requests`) plan is "plan not confirmed" on the pages I read.

---------------------------------------------------------------------
## 1. WAF managed rules, OWASP, custom rules, leaked credentials
---------------------------------------------------------------------

What it is. Managed rulesets are pre-built rules (zero-days, OWASP Top 10 techniques, stolen credentials, sensitive-data extraction), updated regularly, each with a default action; you can override action per rule/tag and create exceptions (skip rules). [READ /waf/managed-rules/]
- Cloudflare Managed Ruleset: Pro, Business, Enterprise (not Free).
- Cloudflare OWASP Core Ruleset: Pro and above. Scoring model: each matched rule adds to a cumulative threat score; action fires when score exceeds threshold. Larger bodies raise the score, so file uploads can cause false positives.
- Free Managed Ruleset: all plans; "safe to deploy on most applications"; unnecessary if the full Managed Ruleset is deployed.
- Exposed Credentials Check ruleset: Pro+, now deprecated; Cloudflare recommends leaked credentials detection instead.
- Sensitive Data Detection: Enterprise only, response phase, monitors downloads of financial/PII data. Relevant to export endpoints, but Enterprise.
- Body inspection cap: Free 1 MB; Enterprise 128 KB; other paid plans "lower by default" (contact support). Content past the cap is not fully analysed. Use `http.request.body.truncated` in a custom rule if your plan includes body fields. Consequence for Cee Ledger: CSV/XLSX uploads are partly uninspected; validate in Django.
- Execution order: DDoS (ddos_l7), then Custom Rules, then Rate Limiting, then Managed Rules. A terminal Block/Challenge earlier stops later phases. WAF exception skip rules must sit before the execute rules they skip.

Why it matters. SQLi/XSS/known CVE exploit attempts against the Django API and the SPA host are blocked before your origin.

Recommended settings.
- Free: deploy Free Managed Ruleset. Pro+: deploy Managed Ruleset and OWASP Core. Start OWASP at a lenient paranoia level/threshold in Log mode for 1-2 weeks against real upload and tax-export traffic, then move to Block. (Paranoia level and threshold names: [READ /waf/managed-rules/ only mentions "threshold" and "threat score"; specific level names UNVERIFIED.])
- Add a WAF exception only for the upload route if OWASP false-positives on CSV content; keep the exception narrow (path equals `/api/v1/imports/upload`).
- Custom rules (plan limits for count not confirmed on pages read). Suggested expressions (my drafting, standard rules language): block or challenge `/admin/` and `/django-admin/` from outside your allowlist (better: put behind Access, section 8); block requests where `http.host` is not one of your hostnames; challenge `/api/auth/*` when `cf.waf.credential_check.password_leaked`.

Leaked credentials detection. [READ /waf/detections/leaked-credentials/]
- Scans requests for username/password pairs against a database built from the Have I Been Pwned matched-passwords dataset (passwords only), Cloudflare-collected usernames, and leaked pairs.
- Fields: `cf.waf.credential_check.password_leaked` (all plans); `username_and_password_leaked` (Pro+); `username_leaked`, `username_password_similar`, `cf.waf.auth_detected` (Enterprise).
- Default scan covers common apps (WordPress, Drupal, etc.) plus generic patterns. Cee Ledger's own JSON login needs a custom detection location, e.g. username `lookup_json_string(http.request.body.raw, "email")`, password `lookup_json_string(http.request.body.raw, "password")`. If you use passkeys as primary login the password path matters only for the fallback.
- Managed transform "Add leaked credentials checks header" adds `Exposed-Credential-Check` to the origin request: value 1 = pair leaked, 2 = username leaked, 4 = password leaked (page says "for example"). Use it in Django to force a reset or step-up, rather than blocking at the edge.
- Use the fields in a custom or rate-limiting rule to challenge, not hard-block (a legitimate user may reuse a leaked password).

Plan: see above. Source: /waf/managed-rules/, /waf/detections/leaked-credentials/.

---------------------------------------------------------------------
## 2. Rate limiting
---------------------------------------------------------------------

What it is. Rules with expression, characteristics (what to count by), period, requests per period, mitigation duration, action. [READ /waf/rate-limiting-rules/]

Plan limits (verbatim from table). [READ]
| | Free | Pro | Business | Ent. w/ app security |
|---|---|---|---|---|
| Rules | 1 | 2 | 5 | 100 |
| Counting period | 10 s | up to 1 min | up to 10 min | up to 65,535 s |
| Mitigation timeout | 10 s | up to 1 h | up to 1 day | up to 1 day |
| Counting characteristic | IP | IP | IP, IP with NAT support | + headers, cookie, ASN, JA3/JA4 (needs Bot Mgmt), JSON field, body (Advanced RL) |
| Expression fields | Path, Verified Bot | Host, URI, Path, Full URI, Query, Verified Bot | adds Method, Source IP, User Agent | general request and header fields |
| Custom counting expression | No | No | Yes | Yes |

Caveats from the page.
- Counters are per data centre (page points to "per-data-center scope"); delay of a few seconds means excess requests can still reach the origin. Not a precise quota.
- Free plan: a 10 s block is a speed bump, not brute-force protection. One Free rule, so you must choose between login, reset, key-verify and export.

Recommended for Cee Ledger.
- Free (one rule): `http.request.uri.path eq "/api/auth/login"` (adjust to real path), period 10 s, about 5-10 requests, block or managed challenge, duration 10 s.
- Pro (2 rules): login+password-reset combined by path in one expression and second rule for key-verify/export.
- Business (5 rules): separate rules for login, password reset, exchange key verify (`/api/connections/*/verify`), exports (`/api/exports/*`), signup. Use POST-only (Method field is Business+).
- Always do per-account and per-API-key throttling in Django too: Cloudflare Free/Pro counts by IP only, and accountants/users behind a shared NAT (Nigerian mobile carrier-grade NAT) would be lumped together. "IP with NAT support" is Business+.
- Do not rate limit verified bots broadly (SEO); irrelevant for an authenticated app.

---------------------------------------------------------------------
## 3. Bots, Super Bot Fight Mode, Turnstile
---------------------------------------------------------------------

Bot Fight Mode (BFM). Free, simple on/off. Issues computationally expensive challenges. Limitations: cannot be bypassed or skipped by WAF custom rules or Page Rules (separate pipeline); JavaScript Detections forced on; may challenge API traffic; CSP must allow `/cdn-cgi/challenge-platform/` and nonces are recommended over `unsafe-inline`. [READ /bots/get-started/bot-fight-mode/]
- Risk for Cee Ledger: your own connector workers, webhook receivers and monitoring hitting the API from fixed IPs could be challenged. On Free you cannot exempt them except IP Access rules (page says BFM does not trigger if an IP Access rule matches first). Recommendation: leave BFM on for the web hostname only if the API sits on a different hostname/zone without BFM, or use Pro and Super Bot Fight Mode.

Super Bot Fight Mode (SBFM). Included in Pro, Business, Enterprise (Enterprise without the Bot Management add-on gets "SBFM for Business"). Per-category actions (Definitely automated, Likely automated, Verified bots), static resource protection, JS detections, Skip-rule exceptions because it runs in phase `http_request_sbfm` after custom rules. [READ /bots/get-started/super-bot-fight-mode/]
- Setting: Definitely automated = Block; Likely automated = Managed Challenge; Verified bots = Allow; add a custom Skip rule for your egress IPs/service-token path so your own workers are not challenged.
- Enterprise Bot Management (JA3/JA4, scores) is a paid add-on: plan not priced on page.

Turnstile. [READ /turnstile/, /turnstile/plans/]
- Privacy-friendly CAPTCHA alternative; runs non-interactive JS challenges (proof-of-work, proof-of-space, browser API probing); works without sending site traffic through Cloudflare; page says it "processes only the data strictly necessary" and does not access form entries. Widget types: Managed (recommended), Non-interactive, Invisible. WCAG 2.2 AA per the overview page (the plans table claims AAA; the two pages disagree, so state "WCAG 2.2 AA" only).
- Free plan: free, unlimited challenges, up to 20 widgets, 10 hostnames per widget, 7-day analytics. Enterprise: no China coverage on Free ("Turnstile in China: No"), ephemeral IDs, off-label branding removal, 200 hostnames, 30-day analytics.
- Pre-clearance: lets Turnstile issue a clearance cookie for SPAs.
- Use on: signup, login, password reset request, file upload form, "verify exchange key" submit. Use Managed widget; for SPA (Vite React) render the widget explicitly per form; the server (Django) must call the siteverify endpoint with the token and secret key before acting. (Siteverify URL and token expiry: UNVERIFIED, not on pages read.) A token that is not verified server-side protects nothing.

---------------------------------------------------------------------
## 4. API Shield
---------------------------------------------------------------------

Plans page. [READ /api-shield/plans/] "To subscribe to API Shield, upgrade to an Enterprise plan." Resource limits by zone plan (saved endpoints / enabled uploaded schemas / combined size / rule action): Free 100 / 5 / 200 KiB / Block only; Pro 250 / 5 / 500 KiB / Block only; Business 500 / 10 / 2 MiB / Block only; Enterprise without API Shield 3000 / 10 / 5 MiB / Log or Block; Enterprise with API Shield 10,000 / 10 / 10+ MiB / Log or Block.

Schema validation. [READ /api-shield/security/schema-validation/]
- Upload OpenAPI 3.0 (YAML/JSON; 3.1 only with 3.0-compatible semantics). Detection is always on after upload; field `cf.schema_validation.uploaded.violated`; does NOT mitigate by itself, review in Profile Analysis then enforce with a custom rule. Fallthrough rule template "Mitigate API requests to unidentified endpoints" (`cf.api_gateway.fallthrough_detected`).
- Validates only `application/json` and simple form-urlencoded; other content types (e.g. multipart CSV upload, XLSX) pass without body validation. Responses not validated. Keep media ranges specific.
- Body size default limits: Free 1 KiB, Pro 8 KiB, Business 8 KiB, Enterprise 128 KiB.
- Availability line on the same page says access is for customers with the "API Security entitlement" and a closed beta for invited Enterprise customers. That conflicts with the plans page limits for Free/Pro/Business. Free-plan availability of Schema Validation 2.0 is therefore plan not confirmed. Do not rely on it.
- Practical advice: generate an OpenAPI spec from Django (drf-spectacular) anyway, and enforce the same schema in Django. Use Cloudflare enforcement only if the plan allows.

mTLS. [READ, partial: digest only] Page digest: "All Cloudflare plans can set up mTLS with a Cloudflare-managed certificate authority (CA). Enterprise customers can upload up to five non-Cloudflare CAs." Also supports gRPC. Rest of the page not retrieved.
- Use: protect an inbound webhook path (e.g. Quidax/Breet callbacks) only if the sender can present a client cert (unlikely for third-party exchanges; use signature verification instead). For your own connector worker calling your API, mTLS with a Cloudflare-managed CA is feasible on any plan per the digest, but the connector can also reach the API privately, bypassing Cloudflare (see section 6).

Sequence rules, API discovery, JWT validation: only a link to /api-shield/security/jwt-validation/ was seen. Sequence-rule and discovery details and plans: UNVERIFIED / plan not confirmed.

---------------------------------------------------------------------
## 5. TLS
---------------------------------------------------------------------

Encryption modes. [READ /ssl/origin-configuration/ssl-modes/]
- Options: Automatic SSL/TLS (default; Recommender probes origin and ramps traffic 1% then 10% steps), or Custom: Off, Flexible, Full, Full (strict), Strict (SSL-Only Origin Pull). Cloudflare "strongly recommends" Full or Full (strict).
- Full (strict) validates the origin cert; it can be a public CA cert (Let's Encrypt) or a Cloudflare Origin CA cert. API value `strict`.
- Recommended: Custom SSL/TLS -> Full (strict). Opt out of Automatic mode (`ssl_automatic_mode` = `custom`) so a future auto-change cannot lower it; confirm by API.
- Never use Flexible: plain HTTP between Cloudflare and origin, wrong for financial data.
- Note: Cloudflare to origin traffic is an extra hop that decrypts at the edge. Acceptable only if you trust that; see section 12.

Origin CA certificates. [READ /ssl/origin-configuration/origin-ca/] All plans. Up to 200 SANs, single-level wildcards, RSA or ECC, trusted only by Cloudflare (browsers will distrust it if you ever grey-cloud the host). Install on the origin, set Full (strict). Choose the ECC type and a validity you can rotate; set a calendar reminder (certificate validity options not captured).

Minimum TLS. [READ /ssl/edge-certificates/additional-options/minimum-tls/] Free to Enterprise, zone-level via dashboard Edge Certificates or API `min_tls_version`. Per-hostname setting needs Advanced Certificate Manager (API only). Recommended: `1.2` (example value in docs). TLS 1.3 is referred to as "if enabled" with a link; its toggle page and default were not read: UNVERIFIED. Test with `curl --tls-max 1.1`.

HSTS. [READ /ssl/edge-certificates/additional-options/http-strict-transport-security/] All plans. Settings: max-age (1 to 12 months, or 0 to disable), includeSubDomains, Preload, No-Sniff (`X-Content-Type-Options: nosniff`). Warnings: do not later switch DNS to DNS-only, pause Cloudflare, move nameservers or serve invalid certs; subdomains without HTTPS become inaccessible; preload "can make a website without HTTPS completely inaccessible". Recommended rollout: 1 month, no preload; after a clean month, 12 months with includeSubDomains; preload only when you are certain every subdomain (including email-related) is HTTPS. Turn on No-Sniff.

Authenticated Origin Pulls. [READ /ssl/origin-configuration/authenticated-origin-pull/] All plans; requires Full or Full (strict). Three levels: Global (shared Cloudflare certificate, proves "from Cloudflare network" but not "from your account"); Zone-level (your uploaded certificate, applies to whole zone, takes precedence); Per-hostname (your certificate, precedence over zone and global). Recommendation: zone-level or per-hostname with your own client certificate, configured in nginx/Caddy/Gunicorn proxy with `ssl_verify_client on`. Note the page says per-hostname/zone support ML-DSA post-quantum certificates; ignore for now.

Always Use HTTPS, Automatic HTTPS Rewrites, TLS 1.3 toggle, Opportunistic Encryption: UNVERIFIED (pages not read). Standard practice: enable Always Use HTTPS and, at the origin, redirect nothing (Cloudflare handles it).

---------------------------------------------------------------------
## 6. Protecting the origin
---------------------------------------------------------------------

Page: "Protect your origin server". [READ /fundamentals/security/protect-your-origin-server/] Cloudflare's own ranking of controls:
- DNS: proxy records; audit DNS-only records (SPF, TXT) for origin IPs; keep mail on a separate server (bounces reveal origin IP); rotate origin IPs after onboarding because historical DNS is public.
- Application layer: Cloudflare Tunnel (HTTP/WebSockets), rated "Very secure", all customers, needs `cloudflared` on the origin. Secret HTTP header validation: "Moderately secure". JWT validation: very secure, "some customers".
- Transport: Authenticated Origin Pulls: "Very secure", all customers, needs Full/Full (strict), and "for more strict security, you should upload your own certificate".
- Network: allowlist Cloudflare IP ranges: "Moderately secure", all customers, "vulnerable to IP spoofing". Magic Transit, Network Interconnect, dedicated CDN egress IPs (Smart Shield Advanced): Enterprise only.
- Monitoring: Notifications for Origin Error Rate and Passive Origin Monitoring; standalone health checks.

Cloudflare Tunnel. [READ /cloudflare-one/networks/connectors/cloudflare-tunnel/] `cloudflared` creates outbound-only connections; you can block all inbound traffic to the origin so nothing but the tunnel reaches it. Plan: page does not state a plan; the origin-protection page says "All customers" for HTTP tunnels.
- For Nigeria hosting: if the database/app sits in a Nigerian data centre without a static public IP or with a restrictive firewall, Tunnel is the best fit: outbound 443/7844 only. (Port numbers UNVERIFIED.)
- Combine layers: Tunnel (or AOP plus IP allowlist) plus Full (strict). Origin must never answer on its public IP for the app hostnames.

Background workers calling exchanges from fixed egress IPs: that traffic does NOT go through Cloudflare, so none of this applies to it. Protect it by egress allowlisting at your own firewall (Cloudflare gives nothing here unless you adopt Zero Trust Gateway/WARP, not researched).

Cloudflare IP list page (/fundamentals/concepts/cloudflare-ip-addresses/): linked, not read. UNVERIFIED: fetch the list programmatically and refresh the firewall allowlist on a schedule.

---------------------------------------------------------------------
## 7. DDoS
---------------------------------------------------------------------
[READ /ddos-protection/about/] "Unmetered and unlimited" DDoS protection at layers 3, 4 and 7 on all plans, enabled via the Autonomous Edge; managed rulesets expose dynamic rules; Adaptive DDoS Protection learns your traffic patterns; Advanced DDoS Protection (stateful TCP/DNS) is separate. The page does not state the plan for Adaptive or Advanced: plan not confirmed (treat as Enterprise/Advanced add-on).
Action for the team: nothing to turn on. Optionally tune managed ruleset sensitivity only after observing false positives (UNVERIFIED how on Free). Keep origin behind the proxy; the L7 protection only applies to proxied traffic.

---------------------------------------------------------------------
## 8. Zero Trust Access (admin panel, internal tools)
---------------------------------------------------------------------
Policies. [READ /cloudflare-one/access-controls/policies/]
- Actions: Allow, Block, Bypass, Service Auth. Access is deny-by-default. Order of execution: Service Auth and Bypass first, then Block and Allow top to bottom; first Allow/Block match stops evaluation.
- Rule types: Include (OR), Require (AND), Exclude (NOT). Every policy needs an Include.
- Selectors include Emails, Emails ending in, IP ranges, Country, Service Token, Valid Certificate, Common Name, Login Methods, Authentication Method (MFA), IdP group, Device posture, WARP, Gateway. Device posture, IP, country, service token are "checked continuously" (every request); email and IdP-group are checked at login only. User Risk Score is Enterprise.
- Documented misconfigurations that let anyone in: Include "Everyone"; Include Login Methods = "One-time PIN" (any valid email). Avoid both.
- Bypass: Cloudflare does not recommend permanent Bypass for internal apps. Bypass with device-posture rules fails when Zaraz is on or a Worker intercepts the request; use Service Auth instead.

Session management. [READ /cloudflare-one/access-controls/access-settings/session-management/]
- Global session duration: 15 minutes to 1 month, default 24 h. Application and policy session durations: immediate timeout to 1 month, default 24 h. Order: Cloudflare One Client session, policy, application, global.
- Recommendation for admin panel: application and policy session 1-4 h (`0s` for immediate), global 8-12 h; independent MFA enabled with a short MFA session duration (MFA session is separate; plan for independent MFA not read, UNVERIFIED).
- Revoke: per-application "Revoke existing tokens", per-user revoke; revoked users blocked for up to 1 minute; user logout via `/cdn-cgi/access/logout`. Disable the user at the IdP too, or they can log in again.
- SPA/AJAX: send `X-Requested-With: XMLHttpRequest` to get 401 instead of redirect on expiry.

Service tokens. Selector exists ("Service Token", "Service Token Tag", "Any Access Service Token") and requires the Service Auth action. [READ policies page] Details (rotation, expiry, headers `CF-Access-Client-Id/Secret`): UNVERIFIED. Use for: connector workers or CI calling an internal-only endpoint; never put service-token secrets in the SPA.

Plan for Access itself (Free tier seat limits, price): plan not confirmed (not on pages read). Logpush for Access requests needs a paid Zero Trust plan. [READ /logs/logpush/]

Validate the Access JWT in Django if the admin is behind Access, rather than trusting the header (JWT validation listed as "very secure" origin protection). [READ protect-your-origin page] Do not rely on Access alone: keep Django admin staff auth with passkeys plus TOTP.

Not applicable to accountant/customer login: Access is for staff. Customer and accountant sessions stay in Django.

---------------------------------------------------------------------
## 9. Client-side security (Page Shield), CSP, Zaraz
---------------------------------------------------------------------
[READ /client-side-security/] (formerly Page Shield; "available on all plans").
| Feature | Free | Pro | Business | Enterprise | Advanced add-on |
|---|---|---|---|---|---|
| Script monitoring | Yes | Yes | Yes | Yes | Yes |
| Connection and cookie monitoring | No | No | Yes | Yes | Yes |
| Page attribution, new-resource and new-domain alerts | No | No | Yes | Yes | Yes |
| Malicious script, code-change, malicious-connection detection | No | No | No | No | Yes |
| Content security rules (positive blocking) | 0 | 0 | 0 | 0 | 5 |
| Logpush jobs | 0 | 0 | 0 | 0 | 4 |
Note the Advanced tier cell shows enforcement (content security rules) only on the add-on. Your own CSP header, set by Django/Vite host, is free and enforces blocking regardless of Cloudflare.
- Recommendation: Free now: enable script monitoring to inventory third-party scripts. Make a strict CSP header in the app (script-src 'self' with nonces; connect-src limited to your API; no inline scripts; frame-ancestors 'none'), deployed first as `Content-Security-Policy-Report-Only`. Cloudflare's CSP reporting endpoint and Zaraz: UNVERIFIED (not read). Policy rule: ship no analytics/chat third-party scripts on pages that show ledgers or keys.
- If Bot Fight Mode or JS Detections is on, CSP must permit `/cdn-cgi/challenge-platform/` and use nonces. [READ bot-fight-mode page]

---------------------------------------------------------------------
## 10. Caching of sensitive responses
---------------------------------------------------------------------
[READ /cache/concepts/default-cache-behavior/]
- Cloudflare does not cache when Cache-Control is `private`, `no-store`, `no-cache` or `max-age=0`, when Set-Cookie is present, or when the method is not GET. It caches when Cache-Control is `public` with max-age > 0 or Expires is in the future.
- Default: caching is by file extension, not MIME type; HTML and JSON are not cached by default. Default cached extensions include CSV, PDF, XLS, XLSX, ZIP, DOC, DOCX, JS, CSS, images. This matters: a tax-pack download at a URL ending `.csv` or `.pdf` or `.xlsx` is in the default cacheable-extension list; it is cached only if the origin also sends cacheable headers (the page says Cloudflare respects origin headers unless a Cache Rule overrides). Edge TTL defaults when no headers: 200/206/301 for 120 min, 302/303 20 min, 404/410 3 min.
- Free/Pro/Business have Origin Cache Control on by default, so origin headers are respected. [READ]
- Recommended settings: (1) Django: for every authenticated response set `Cache-Control: private, no-store` (plus `Vary: Cookie` or `Authorization`); for exports `Cache-Control: private, no-store, max-age=0` and `Content-Disposition: attachment`; (2) generate export URLs without static extensions or serve them from `/api/exports/<id>/download` (no extension); (3) add a Cache Rule: if URI path starts with `/api/` or `/exports/` or `/admin/` then Bypass cache; (4) never create a "Cache Everything" rule on the app hostname; cache only hashed static assets under `/assets/` with long TTL; (5) test with `curl -I` and look for `cf-cache-status: DYNAMIC` or `BYPASS`. (`cf-cache-status` header name: UNVERIFIED on pages read, but widely used.)
- Upload limits via Cloudflare: Free/Pro 100 MB, Business 200 MB, Enterprise up to 5 GB; CSV/XLSX imports well below this. [READ]

---------------------------------------------------------------------
## 11. Workers and Secrets Store (only if relevant)
---------------------------------------------------------------------
[READ /secrets-store/] Secrets Store: "open beta" account-level encrypted secrets, "stored across all Cloudflare data centers", compatible with Workers and AI Gateway only for now.
Recommendation: do NOT put exchange API keys, their decryption keys or the app's field-encryption key at the edge. No Cloudflare page I read documents a safe pattern for third-party exchange credentials, and the page says the secrets are replicated across all data centres, which conflicts with a Nigeria-centred residency goal and enlarges blast radius. Keep encrypted exchange keys in your Postgres, decrypt only in the connector worker, with the master key in a KMS/HSM or sealed secret on your own infrastructure.
Acceptable edge use: Turnstile secret key and low-value config only if you add a Worker, which Cee Ledger does not need. Workers secrets (non-Store) were not read: UNVERIFIED.

---------------------------------------------------------------------
## 12. Data localisation, Nigeria and Africa
---------------------------------------------------------------------
Nigerian presence. [READ https://www.cloudflare.com/network/] The data-centre list for Africa includes "Lagos, NG" along with Abidjan, Accra, Addis Ababa, Algiers, Cairo, Cape Town, Dakar, Dar Es Salaam, Durban, Johannesburg, Kampala, Kigali, Kinshasa, Luanda, Maputo, Mombasa, Nairobi, Tunis and others. Page: 348 cities, "Every service runs in every data center", "95% of the world's Internet-connected population is within 50 ms". Lagos means Nigerian users terminate TLS and hit WAF/Turnstile/cached assets locally; it does not tell you which ISPs peer there, or that cache, Tunnel entry or Argo for your origin is in Lagos (the Tunnel connector goes "to the nearest Cloudflare data center", so a Nigerian origin should connect to Lagos or a nearby site; routing from specific Nigerian ISPs is UNVERIFIED). Measure real latency with speed.cloudflare.com and Cloudflare's `cf-ray` suffix (airport code, e.g. LOS) in responses.

Data Localization Suite. [READ /data-localization/] "Enterprise-only paid add-on".
- Geo Key Manager: where TLS private keys are stored. 
- Customer Metadata Boundary: logs and analytics stay in one region. Only US and EU boundaries exist. [READ /data-localization/region-support/]
- Regional Services: which data centres may decrypt and process HTTPS traffic. Regional Hostnames assign a managed region to a proxied hostname. [READ /data-localization/regional-services/regional-hostnames/]
- Managed regions available (full list read): Australia, Austria, Brazil, Canada, EU, France, Germany, Hong Kong, India, Italy, Japan, Netherlands, Russia, Saudi Arabia, Schengen, Singapore, South Africa, South Korea, Spain, Switzerland, Taiwan, Turkey, UAE, UK, USA, US states (CA, FL, TX), plus compliance/energy regions. Africa: ONLY South Africa. NO Nigeria region. NO Africa-wide region. Geo Key Manager has no African region at all.
- Custom regions (set up via account team) exist only for Regionalized Spectrum Applications and IP Bindings, not Regional Hostnames. Whether Cloudflare would build a custom Nigeria/West Africa region: UNVERIFIED, ask sales.
- Default (no DLS): TLS terminates at the nearest data centre worldwide, and logs/analytics are stored in Cloudflare's chosen locations; no residency guarantee for Nigerian data.

What this means: even with Lagos available and a Nigerian database, Cloudflare proxying means request bodies (including passwords, API-key-verify calls, CSV data) are decrypted at Cloudflare edge sites that may be outside Nigeria. Mitigate by: (a) never sending exchange secrets from the browser unless needed (key-add flow could use an unproxied hostname, with its own WAF at origin, only if your legal analysis demands it); (b) minimal logging of request bodies; (c) tell users in the privacy notice that Cloudflare processes traffic; (d) Legal question for counsel: whether NDPA (Nigeria Data Protection Act) cross-border rules are met by this processing. I did not research Nigerian law; this report does not cover compliance conclusions.

---------------------------------------------------------------------
## 13. Logging and detection
---------------------------------------------------------------------
Audit logs v2. [READ /fundamentals/account/account-security/audit-logs/]
- Automatic account-level logs of user and system actions across API and dashboard (~95% of products), 18-month retention, dashboard queries limited to the last 90 days; API `GET /accounts/{account_id}/logs/audit` (requires `since` and `before`); Logpush dataset `audit_logs_v2`; beyond 18 months via Logpush "Enterprise customers can use Logpush to store audit logs beyond 18 months". Resource History shows diffs of config changes. Each entry has actor, IP, auth context (dash/api_token/oauth), `cf_ray_id`.
- Recommendation: create a Logpush job (or a nightly API pull) of audit_logs_v2 into your own append-only store, so a compromised Cloudflare account cannot erase config history. Alert on WAF/SSL setting changes. Use API tokens scoped per zone with minimum permissions (UNVERIFIED how), and 2FA for all Cloudflare users.

Logpush. [READ /logs/logpush/] Delivers logs in batches to storage/SIEM; page lists Availability Free through Enterprise "Yes", with limit of 1,000 jobs per account for Free/Pro/Business. Dataset availability depends on products: plan for the `http_requests` (edge request) dataset is plan not confirmed on this page. Zero Trust datasets (Access Requests, Gateway) require a paid Zero Trust plan. Workers Trace Events Logpush needs Workers Paid. Volume: an HTTP Requests record is about 1.5-3 kB; 1M requests/day is about 1.5-3 GB/day uncompressed. Billing is by uncompressed bytes delivered; rates on /logs/logpush/pricing/ (not read).
Security Analytics: leaked-credential detections feed it. [READ leaked-credentials page] SBFM and BFM events appear under Security > Analytics > Events with the Service label. [READ bot pages]
Notifications: Origin Error Rate Alerts and Passive Origin Monitoring are available. [READ protect-origin page] Notification types for WAF, DDoS, Page Shield alerts: Page Shield alerts documented ([READ client-side-security]); others UNVERIFIED.
Security Center: not read; UNVERIFIED.
Feeding an audit trail: keep two trails: (1) Cloudflare config changes (audit logs v2 -> your storage); (2) app-level audit (login, key add/verify, accountant grant/revoke, export download) in Postgres with hash chain. Cloudflare logs hold IP/path/rule results only, not user IDs. Add a request-ID header in Django and log `cf-ray` alongside it for correlation (Cf-Ray header exists, and audit logs map to Ray IDs: [READ audit-logs page] for the config side).

---------------------------------------------------------------------
## 14. Domain: email, DNSSEC, registrar, CAA
---------------------------------------------------------------------
DMARC Management. [READ /dmarc-management/] "Available on all plans". Explains SPF (authorised senders), DKIM (cryptographic signature), DMARC (policy: reject, quarantine, none). The tool tracks all senders and shows DMARC reports. Recommended values from Cloudflare: not on this page. My (UNVERIFIED, standard industry) starting point: SPF `v=spf1 include:<your-mail-provider> -all`; DKIM 2048-bit keys from the provider; DMARC `v=DMARC1; p=none; rua=mailto:<reports address>` for 2-4 weeks, then `p=quarantine`, then `p=reject; adkim=s; aspf=s`. Also publish null SPF/DMARC (`v=spf1 -all`) on parked domains. Separate transactional (app) mail from marketing; SPF 10-lookup limit.
Origin leak tie-in: SPF TXT records must not list the origin server's IP; send mail via a provider. [READ protect-origin page: audit SPF/TXT; do not host mail on the protected server]

DNSSEC. [READ /dns/dnssec/] Click Enable DNSSEC in DNS Settings; Cloudflare signs the zone and gives a DS record; add DS at the registrar (algorithm 13, ECDSA P-256 SHA-256). If onboarding an existing domain, disable DNSSEC at the registrar first or you get connectivity errors. Rollback: remove DS at registrar, keep signing until DS TTL expires. Registrar must support Algorithm 13. Nigerian TLD registrars (.ng, .com.ng via NiRA): DNSSEC support UNVERIFIED; check before choosing .ng.
Registrar lock, 2FA at registrar, CAA records: not read. UNVERIFIED general guidance: enable registrar transfer lock, 2FA, and CAA records limiting issuance to your CAs (Cloudflare edge certs use public CAs; Origin CA is not publicly trusted so no CAA issue). Test CAA against the CAs Cloudflare uses before enforcing, since a wrong CAA blocks certificate issuance/renewal.

---------------------------------------------------------------------
## 15. Fintech / security checklist pages
---------------------------------------------------------------------
I did not retrieve a Cloudflare page specific to securing financial or fintech apps, nor a generic "security checklist" page (I did not search for one). Cloudflare's own "Protect your origin server" guide is the closest operational checklist and is covered above. [READ] The learning path "Secure your website" (/learning-paths/application-security/account-security/) is linked from that page and was not read. Treat fintech guidance as a gap (section 17).

---------------------------------------------------------------------
## 16. What Cloudflare does NOT protect against
---------------------------------------------------------------------
Stated by Cloudflare pages:
- Rate limiting is not precise; excess requests can reach the origin; counters are per data centre. [READ rate-limiting page]
- BFM/SBFM "may challenge API or mobile app traffic" and cannot be tuned per endpoint. [READ]
- WAF inspects only up to a body-size cap; content beyond is not fully analysed. [READ managed-rules page]
- Schema validation checks structure only: no response validation, other content types pass unvalidated, and detection alone does not block. [READ]
- Allowlisting Cloudflare IPs is "vulnerable to IP spoofing" and global AOP only proves "from the Cloudflare network", not from your account. [READ]
- Access session controls do not cap how long a SaaS or SSH session lasts after login; revoking at Cloudflare does not stop a user whose IdP account is still active. [READ]
- Turnstile verifies a client; a missing server-side check makes it decorative (principle; siteverify details UNVERIFIED).

My reasoning (not stated by Cloudflare in the pages read, no tag needed beyond "analysis"):
- Broken access control / IDOR (user A reading user B's ledger, accountant scope bypass): the WAF sees a perfectly valid request. Fix in Django: object-level permissions, tenant scoping on every query, tests for scoped, time-boxed accountant grants.
- Business-logic abuse (mass export, tax-pack scraping, key-verify oracle, fake CSV poisoning ledgers): needs per-account quotas and anomaly detection in the app.
- Stolen sessions or tokens (malware, XSS, passkey phishing of a recovery flow): edge cannot tell. Use short server-side sessions, device binding, re-auth for exports and key changes, session listing and revoke.
- SSRF from your own workers: outbound traffic from the connector goes direct to exchanges; Cloudflare never sees it. Implement an exact-host allowlist (api.binance.com etc.), resolve and pin IPs, block private/link-local/metadata ranges, no redirects, no user-supplied URLs in the connector library, egress firewall allowing only exchange IPs/hosts.
- Compromise of the origin or database via a path that bypasses Cloudflare (leaked IP, SSH, supply chain).
- Malicious uploads (CSV injection/formula injection, XLSX macros, zip bombs): validate and sanitise server-side (neutralise cells starting `=`, `+`, `-`, `@` on export too).
- Insider and Cloudflare-account takeover: secure the Cloudflare account itself.
- Data residency promises (section 12).

---------------------------------------------------------------------
## 17. Gaps and things I could not confirm
---------------------------------------------------------------------
Not read (treat as UNVERIFIED): Full (strict) sub-page; TLS 1.3 setting page; Always Use HTTPS; Opportunistic Encryption; Automatic HTTPS Rewrites; CAA records; registrar lock; SPF/DKIM/DMARC values Cloudflare itself recommends; Cloudflare IP list page; WAF custom rules plan limits and count; OWASP paranoia-level/threshold names; managed rule override how-to; Turnstile siteverify details and token lifetime; API Shield sequence rules, API discovery, JWT validation pages and plans; mTLS page body (only a digest was returned: partial); Zero Trust Free plan seat limit and pricing; service-token rotation details; device-posture check specifics (posture checks need WARP/Cloudflare One Client; plan not confirmed); independent MFA plan; Zaraz; CSP reporting endpoints; Security Center; Notifications catalogue; Logpush `http_requests` plan; Logpush pricing; Workers (non-Store) secrets; any Cloudflare fintech or compliance (PCI, SOC 2, ISO) pages; Nigerian regulatory guidance (NDPA, CBN, SEC Nigeria); Cloudflare Registrar availability for .ng; real-world Lagos peering/latency from Nigerian ISPs; prices of Pro and Business plans.

Conflicts seen: (1) API Shield plans page lists schema-validation limits for Free/Pro/Business, while the schema-validation page says access requires an API Security entitlement or an invited closed beta: Free availability is plan not confirmed. (2) Turnstile overview says WCAG 2.2 AA; plans table says AAA; quote AA only. (3) Page mentions OWASP "paranoia level" nowhere I saw, so do not cite level names.

Caveats about fetching: the SBFM, SSL-modes and DDoS-about pages show fetch-proxy "refused" then served by a fallback, but the content returned looked complete and consistent with other pages. The mTLS page was truncated to a 786-character digest. Treg served pages as markdown from developers.cloudflare.com and www.cloudflare.com/network; no CAPTCHA or bot-block page was bypassed or encountered.

Cheap verification steps for the team before relying on this: (a) in the dashboard, confirm plan features under Security > WAF and API Shield; (b) run `curl -I` and `dig` checks (cf-ray, DNSSEC DS, `--tls-max 1.1`); (c) ask Cloudflare sales in writing whether a Nigeria/West Africa custom region exists and what DLS costs.
