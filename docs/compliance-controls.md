# Compliance controls in the app

What the code does to support the company's legal duties, and how staff use it. This is an engineering note, not
legal advice; a Nigerian lawyer should confirm each reading before launch.

| Duty | Law | What the app does |
|---|---|---|
| Keep books for at least six years after the year of assessment | Nigeria Tax Administration Act 2025, s.31(5) | `ledger/retention.py` gives each workspace a keep-until date: the end of the seventh year after its latest transaction (income of year Y assessed in Y+1, then six full years). `manage.py retention_report` lists books past that date that nobody uses; it never deletes. |
| Keep personal data no longer than needed | Nigeria Data Protection Act 2023, s.24(1)(d) | The same report is the prompt to destroy books once the tax duty ends. A legal hold (`/api/staff/workspaces/<id>/legal-hold/`, with a reason) stops that during an audit or dispute, and is written to the workspace audit trail. |
| Erase a person's data on request, except what the law requires us to keep | NDPA s.34(1)(d) and s.34(2)(b), read with s.25(1)(b)(ii); GAID 2025 Art. 38(2)(b)(i) (the express legal-obligation exception) | `erase_person` (command, or `/api/staff/data-requests/<id>/erase/`) blanks name, email, phone, two-factor secrets and recovery codes, deletes sign-in history and one-time codes, cancels pending invitations, revokes memberships, closes the account and closes the request with a reply that says what was kept and until when. Books and the audit trail stay until the tax period ends. Shows a plan first; needs a fresh password and staff two-factor. |
| Answer requests about personal data without undue delay | NDPA s.34 to s.38 | Each request gets a reply-by date (`CEELEDGER_DATA_REQUEST_REPLY_DAYS`, 30 by default. This is our own target: the Act says "without undue delay" and GAID 2025 Art. 49(2) says duties with no set time limit are met "timeously", so neither sets a number of days). The person sees it; staff see what is overdue at `/api/staff/data-requests/`. An erasure request can only be closed as done by actually erasing. |
| Tell the NDPC within 72 hours of a breach likely to put people at risk, tell the people affected immediately if the risk is high, keep a record of every breach | NDPA s.40(2), (3), (8); GAID 2025 Art. 33 (Art. 33(3) refers to s.40(2) for telling the people affected; in the Act that duty is s.40(3)) | `BreachRecord` and `/api/staff/breaches/`. The record shows the 72-hour deadline and what is still owed, refuses a late report without a reason, refuses an unreported breach without the reason it was not reported, and cannot be closed while a report is owed (also enforced by database constraints). `manage.py breach_status` exits with status 1 when something is overdue, for cron or monitoring. |
| Keep the books consistent with what was approved | NTAA 2025 s.31; integrity of tax records | Every NAFEM rate added or changed is logged in `RateChange` (append-only, old and new value, who, when). A rate on a day that a locked, approved filing pack uses cannot be changed. Loading rates needs a fresh password. |
| Protect staff tools that reach everyone's data | NDPA s.39 | Staff endpoints and rate loads need a staff account with two-factor sign-in (`CEELEDGER_REQUIRE_MFA_FOR_STAFF`, on by default). |
| Security history retention | NDPA s.24(1)(d); Cybercrimes (Amendment) Act 2024 (two years for service providers, secondary source) | `CEELEDGER_SECURITY_LOG_DAYS`, 366 by default to match the privacy notice. Raise it only on counsel's advice, and change the notice first. |

## Running it in production

Schedule daily: `prune_security_events`, `breach_status`. Monthly: `retention_report`. The Django admin is not
served in production, so the staff API above is how staff work these records.

## Not done in code

Registration with the NDPC, the DPO, the DPIA, processor agreements, the breach response plan and the decision
on where data is stored are company duties. See `docs/research/phase5/ndpc-privacy-requirements.md`.
