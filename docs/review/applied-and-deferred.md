# Review findings: applied, and deferred

Four independent reviews were run on 2026-12-08 (security and privacy, front end, tax and process claims, bank statement research). Each finding was checked against the code before any change. This page says what was changed and what was left, with the reason.

## Applied (each has a test, or was checked in a browser against the real backend)

| Source | Finding | Change |
|---|---|---|
| Security 2 | Sessions slid forever; the 8-hour cap did not exist | `login_at` is kept in the session and enforced in the middleware |
| Security 3 | Changing the password counted as a fresh sign-in, bypassing the second step | `change_password` no longer marks the session fresh |
| Security 7 | A tax ID starting `enc1:` was stored in clear and broke every member's reads | The prefix check is gone; every value is encrypted |
| Security 8 | Failed logins stored whatever was typed in the username box | Stored only if it names a real account |
| Security 1 | Django admin had no throttle, second step or idle timeout | Served only when `DEBUG` is on |
| Security 15, 13, 14, 16, 17 | Attest on a locked pack; CSV formulas after whitespace; expired access still listed; `"false"` read as true; 500s on bad numbers | Fixed |
| Security, front end F2 | In production the phone step could never be finished (no SMS provider) | Phone is only required when a text can be sent |
| Tax A1, A5 | Company workspaces and years before 2026 got personal-income-tax figures | No tax figure is given for either; the gain is still shown |
| Tax A2, A3, A4 | Withholding assumed on every sale; balance floored at nil; reward income not added | Copy corrected; a negative balance is shown as refundable; the other-income hint says to include staking, mining and airdrops |
| Tax A6 | "Seven-year retention" for business users | Corrected in `docs/recommendations.md` (six years; seven for VASPs only) |
| Tax A7, A8; Security 9 | Audit trail and sign-off over-claimed | Wording softened; sign-off says it is an internal check, not a filing |
| Privacy notice | "Settings > Privacy" did not exist; chain claim; cookie and local storage | Wording corrected; a counsel-check placeholder added for the cookie question |
| Front end F1, F3, F4, F5 | Setup gate could not ask for a password; balance proof could not be started; focus lost after dialogs; error toasts vanished too fast | Fixed |
| Security 6 | Any user could add any other user as an accountant, forcing the accountant security rules on them and revealing which usernames exist | Invitation flow: the owner invites an email address; nothing happens until the person signs in with that verified address and accepts. The owner can cancel; offers expire after 14 days; replies never reveal whether an address has an account |
| Research | One unsigned Amount column; a web page saved as `.xls`; pdfminer floor | Direction is worked out from the balance; a clear message; `pdfplumber>=0.11.11,<0.12` |

## Deferred, with reasons

- **Login throttling per IP, `DatabaseCache` TTL, proxy IP (security 4, 5, 12).** The right fix is Redis and trusted `X-Forwarded-For`. That is a deployment decision.
- **Audit chain anchor (security 9).** Detecting removal of the newest entries needs the head hash stored outside the database. The wording was softened instead.
- **Default environment is dev (security 10).** Changing the default affects every setup instruction. Set `CEELEDGER_ENV=production` in any real deployment.
- **Rate loads, erasure and anonymisation, export completeness (security 11, 19).** Product work. The privacy notice should not be published until erasure is decided.
- **Company tax engine and reward income (tax A1, A4).** Not built. The app now says so instead of showing a wrong figure.
- **Stablecoin gains, penalty rows, the NTA section numbers.** Unverified or open; they stay labelled as such.
- **Remaining front end items (F6 onward).** Not reviewed one by one in this pass; the report lists them with exact replacements.

## Not verified

- The Nigeria Tax Act text could not be opened by the tax reviewer; figures from it rest on secondary sources.
- The research found no current layout for most Nigerian banks. PDF reading is best effort, and real statements from the owner's banks are needed to tune it.
- No real SMS or email provider is connected.
- This is not legal or tax advice. The privacy notice and tax rules need a Nigerian lawyer and a tax professional.
