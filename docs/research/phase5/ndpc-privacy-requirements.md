# Nigerian data protection: what the privacy notice and the app must do

Prepared for the Cee Ledger privacy notice (`app/frontend/src/content/privacy-notice.md`). This is a research note, not legal advice. A Nigerian data protection lawyer should review the notice and the open points below before launch.

## What was read, and what was not

**Read in full from the primary source:** the NDPC's *General Application and Implementation Directive 2025* (GAID), dated 20 March 2025, from `ndpc.gov.ng` (Articles 8 to 12, 19, 27, 28(1) to (5), 33, 34(1) and the start of (2), 38, 39(1) to (4), 40 and 45; Schedule 1's retention principle; and Schedule 7). Other articles were located but not read closely, and Schedule 5 (cross-border) was not read.

**Not read:** the text of the *Nigeria Data Protection Act 2023* itself. The fetch of the Act failed (the sandbox's network policy blocked the host and the scraping credits ran out). Section numbers below are therefore taken from how the GAID cites the Act, and they are limited to those it cites: ss. 24, 27, 28, 29, 32, 40(2), 44, 46, 63 and 65. The notice describes data subject rights in plain words and does not cite Act section numbers for them. **Unverified:** the exact section numbers for each right, the penalty provisions, and the Act's own wording on cross-border transfer (Part VIII).

**Secondary source only (unverified):** the GAID is reported to have taken effect on 19 September 2025 (a cookie-compliance vendor's page, not the NDPC). Confirm the date with the NDPC or counsel.

## What the notice must contain (GAID Article 27(3), with s. 27 of the Act)

The directive says the information "shall be clear and shall take into consideration vulnerable data subjects", and lists at least:

| Item required | Where it is in the notice |
|---|---|
| (a) Name of the controller | Who we are |
| (b) Lawful basis | Why we use it, and our legal grounds |
| (c) Types of personal data collected | What we collect |
| (d) Purpose | Why we use it, and our legal grounds |
| (e) Means of processing | What this notice covers; How we protect it; the automated-decision paragraph |
| (f) Access by authorised third parties | Who can see your data |
| (g) Purpose of that access | Who can see your data |
| (h) Data subjects' rights | Your rights |
| (i) Prompt internal remediation, with a contact | Who we are (DPO); Your rights (SNAG) |
| (j) Right to complain to the NDPC | Your rights |

Article 27(4): giving this information is not a request for consent. The notice says so, and says consent is asked for separately where the law requires it.

Other points taken from the directive:

- **Retention (Schedule 1, principle 4).** The controller must have a retention policy and communicate it to data subjects, including what it means for access requests. The notice has a retention table. Data that is no longer needed must be destroyed or irreversibly de-identified.
- **Cookies (Article 19).** Consent is required for cookies, except "necessary cookies" that enable core functionality such as security. Necessary cookies need no tick box. The app uses only a session cookie and a CSRF cookie, so no banner is needed. If analytics or any third-party script is added later, a conspicuous accept or reject choice is required from then on, and the notice must change.
- **Breach (Article 33, s. 40(2)).** Notify the NDPC within 72 hours of becoming aware of a breach likely to risk people's rights, and notify affected data subjects immediately. The content of the NDPC notification is listed in Article 33(5). The notice says this.
- **Right to be forgotten (Article 38).** Does not apply where processing is necessary to comply with a legal obligation. This is why the notice explains partial deletion while tax record-keeping applies.
- **Complaints (Articles 39 and 40).** Article 39(2) requires every policy that concerns personal data to contain a clause on the right to complain to the NDPC (s. 46 of the Act, as the GAID cites it). Under Article 40 a data subject may send a Standard Notice to Address Grievance (SNAG) to the controller. It is not a precondition to complaining to the NDPC.
- **Data processing agreement (Article 34).** A processor is expected to work under a written agreement with the controller (s. 29(2)). Article 34(2) lists what it must contain, including the parties and their addresses, the purpose and scope of processing and the location of processing, taking cross-border transfer into account. The rest of the list was not read.

## Duties that fall on the company, not the app

These are not things the software can do. The notice makes statements that depend on some of them.

1. **Register as a data controller of major importance, if it is one.** Section 65 and Article 8. Schedule 7 as reproduced in the GAID sets levels by data subject numbers in six months (over 200, over 1,000, over 5,000) and by sector. Fintechs are listed at the top level (UHL); the fees printed in the GAID are N250,000 (UHL), N100,000 (EHL) and N10,000 (OHL). Whether a bookkeeping and tax tool is a "fintech" for this purpose is a question for counsel. **Unverified:** the fees and thresholds may have been amended since the GAID was issued.
2. **Appoint a Data Protection Officer (s. 32, Article 11)** and publish and communicate the contact details to the NDPC. The notice has a placeholder.
3. **Conduct a Data Privacy Impact Assessment (s. 28, Article 28).** Article 28(3) says a DPIA is mandatory, and must be filed with the NDPC, among other cases for "financial services involving the processing of personal data through digital devices" and for "cross-border data transfer". It must be vetted by an accredited DPO (Article 28(4)).
4. **File an annual Compliance Audit Return** if registered as a controller of major importance (Article 10). The directive sets 31 March each year for controllers established before 12 June 2023, and 15 months after establishment for later ones, with a 50% penalty on the fee for late filing.
5. **Sign data processing agreements** with every processor: the hosting provider, the email provider and any SMS provider (Article 34).
6. **Decide where data is stored and whether any leaves Nigeria.** If it does, Part VIII of the Act and Schedule 5 of the GAID (adequacy and other grounds) apply, and a DPIA is needed. The notice has a placeholder.
7. **Prepare a breach response** that can meet the 72-hour deadline, including who calls the NDPC.
8. **Have a process for requests and SNAGs**, with a named owner and a reply period.

## What the app now does to support the notice

| Notice statement | How the app does it | Tested by |
|---|---|---|
| Passwords stored in scrambled form | Argon2 | `test_passwords_are_stored_with_argon2` |
| Phone, tax ID and authenticator secrets encrypted | Fernet field encryption with key rotation | `test_phone_flow_and_encryption_at_rest`, `test_tax_id_is_encrypted_in_the_database`, rotation tests |
| Accountants must use two-factor sign-in | TOTP, replay protection, recovery codes; setup gate | enrolment, replay, gate tests |
| Email and phone verified | One-time codes (10 minutes, five tries, hashed at rest) | email and phone tests |
| Sessions end after 30 minutes; sensitive actions re-confirm the password | Idle timeout; fresh-password check on approve, reopen, export, invite, 2FA changes | idle and fresh-check tests |
| Wrong passwords limited; accounts lock briefly | Per-address throttle and a per-username lockout | lockout tests |
| Accountant's notes are private; tax ID hidden from the accountant | Separate endpoints, owner refused; tax ID blanked for accountants | accountant-area tests |
| Chained change record | Hash-chained audit log | existing audit tests |
| Security history kept 12 months | `prune_security_events` command (run daily) | prune test |
| Request mechanism | `DataRequest` model and `/api/privacy/requests/`, with an admin inbox | data request tests |
| Download your data | Owner export as JSON or CSV | export tests |
| No third-party fonts or scripts | Self-hosted assets only | to be re-checked in the final build (see the frontend README) |

## Not yet done, and why

- **No SMS provider is connected.** Phone verification works end to end with a development sender that logs the code. In production the sender is `disabled`, so accountants cannot finish setup until a provider is chosen and added, or the company waives the phone requirement on purpose. `manage.py check --deploy` warns about this.
- **No email server is configured by default.** Production needs `CEELEDGER_EMAIL_HOST` and friends. `check --deploy` errors without it.
- **Backups, disk encryption and network controls** are infrastructure and are not in this repository. The notice says data is encrypted in transit and that sensitive fields are encrypted in the database. It does not claim disk-level encryption or any certification.
- **Erasure is a request, not a button.** Deleting an account has to respect record-keeping duties, so a person at the company reviews each request. There is no automated deletion yet.
- **The legal text has not been reviewed by a lawyer.**
