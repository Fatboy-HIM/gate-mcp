# Frontend critique: copy, accessibility, behaviour, consistency

Scope: every file in `app/frontend/src`, `index.html`, `content/privacy-notice.md`, checked against `app/backend/ledger/{urls,views,views_more,views_security,services,security,middleware,audit}.py` and `taxengine`.
Baseline when read: `npx tsc --noEmit` clean; `npx vitest run` 11 files / 61 tests passed (re-run later: 12 files / 64 tests, after `CreditPicker` was added by the other engineer).
Line numbers are as read; `Review.tsx`, `App.tsx` and `index.html` are being edited, so re-find by the quoted text. `CreditPicker.tsx` and the import screens were not reviewed.
Verified in Chromium (Playwright, API mocked, scratch under `/tmp`): findings F4 and F14. Contrast ratios are computed from the CSS tokens (table at the end).
Confidence: H = read in code and/or reproduced; M = read in code, behaviour inferred; L = judgement call.

---------------------------------------------------------------------------------------------------

## A. High severity (fix before real users)

### F1. The security-setup gate cannot ask for a password, so two-factor setup fails for accountants (H)
`App.tsx:186` renders `<Gate>` outside `<ReauthProvider>` (only `<Workspace>` is wrapped, `App.tsx:200`). `SecurityPanel.tsx:179` calls `confirmed(() => api.post("/security/mfa/start/"))`, and the backend requires a fresh password check for it (`views_security.py:186`, window 10 min). `useReauth()` falls back to calling `fn()` directly (`reauth.tsx:462`), so after 10 minutes the person sees the raw text "For your protection, confirm your password to continue." with no dialog and no way forward except signing out and in.
Fix: `if (me.setup_needed.length > 0) return <ReauthProvider><Gate .../></ReauthProvider>;` (or hoist `ReauthProvider` above both branches).

### F2. In production an accountant is locked out for good by the phone requirement (H, backend config meets UI)
`settings.py:142-144`: `REQUIRE_PHONE_FOR_ACCOUNTANTS` defaults to on, `SMS_BACKEND` defaults to `"disabled"` when `PROD`. `security.required()` ignores `available`, so every accountant is gated on a step that cannot be completed. The UI (`SecurityPanel.tsx:81-85`, `:397-404`) shows "Text messages are not set up yet" and a dead end.
Fix (backend): `"phone": bool(is_accountant and settings.REQUIRE_PHONE_FOR_ACCOUNTANTS and settings.SMS_BACKEND != "disabled")`.
Fix (frontend, either way): when a required step is unavailable, replace the card text with
"Phone verification is not available right now, so this step cannot be finished. Contact Ceetrine support at [support address] and we will complete your setup." and keep the Sign out button visible.

### F3. Balance proof cannot be started from the UI, and the statement date cannot be changed (H)
`BalanceProof.tsx:57-61` (no statement yet) renders text only: "The account owner adds the closing balance from the bank statement so the account can be tested." There is no control to do that. The only statement form is inside the tested-account branch (`:100-116`) and always posts `as_of: r.as_of` (`:111`), so a newer statement can never be entered; the backend (`views.py:270-281`) needs a valid `as_of` and refuses `null`.
Fix: for owners, show a form on the untested card with two fields, "Statement date" (`type="date"`) and "Closing balance on the statement (₦)", posting `{account, as_of, closing}`; add the same date field to the update form. Until it exists, change the card text to the truth: "No statement balance yet. Statement balances are entered when the statement is imported."
Related text, `BalanceProof.tsx:52`: "Add a bank account and import its statement, then come back to test it." becomes "Add a bank account in Settings, then import its statement. Come back here to check it against the bank's closing balance."

### F4. Focus is lost when a dialog is closed with Cancel or Save (H, reproduced)
`ui.tsx:153-178`. Dialogs that mount already open (`SettingsAccess.tsx:154,194`, `SettingsAccounts.tsx:317`, and `CreditPicker`) are removed from the DOM on close, so the browser never restores focus. Reproduced: Settings, Who has access, press Enter on "Give an accountant access", press Cancel: `document.activeElement` is `BODY`. Escape works (native close runs before unmount). Keyboard and screen-reader users are dumped at the top of the page after every dialog.
Fix in `Dialog`:
```tsx
useEffect(() => {
  const opener = document.activeElement as HTMLElement | null;
  return () => { if (opener?.isConnected) opener.focus(); };
}, []);
```
(placed so it captures the element focused when the dialog first opens, i.e. also for the `open` prop variant at the moment `open` turns true).

### F5. Error messages from actions disappear after five seconds and are not announced reliably (H)
`App.tsx:58-62,126`: every failure from Sign-off, Balance proof, Review and Settings actions goes through `toast()`: a `role="status"` node inserted only when a message exists, removed after 5 s, no pause on hover or focus. Inserted live regions are announced inconsistently; a low-vision or slow reader loses the reason a step was refused (for example "Reopen needs a reason", "Only the accountant can attest"). It also overlays the Sign out button (fixed top right).
Fix: keep one permanent `<div role="status" aria-live="polite">` in the shell and fill it; make failures sticky with a close button and `role="alert"`; keep the 5 s timer for success only. For per-form actions (BalanceProof, SignOff) also show the error inline next to the button.

### F6. Only the first workspace is ever opened (M-H, product gap)
`App.tsx:187` takes `me.workspaces[0]`. The API returns a list and an accountant normally has several clients. There is no switcher, so every other client is unreachable. If one workspace per account is intended, say so in the copy; otherwise add a switcher in the rail brand block.

### F7. "Company" can be chosen, but the engine only knows personal income tax (M-H)
`SettingsWorkspace.tsx:97-103` offers Company; `taxengine/bands.py` is "Progressive income-tax bands for individuals" and `RULEPACK = "ng-pit-…"`. A company would see personal-tax "Extra tax" and "Balance to pay" with no warning (`Gains.tsx:55-56,89`).
Fix: remove the Company option, or show under it: "Company tax is not supported yet. Figures for a company would use personal income tax bands and would be wrong." Also keep `Other taxable income` hint ("used to work out which tax band your gains fall in") individual-only.

### F8. Old reopen requests are shown as if they were live (M-H)
`Accountant.tsx:296-303`; backend `views_more.py:55` returns the last five "Asked the accountant to reopen" audit entries regardless of whether the books were since reopened. After a reopen the desk still says "The owner has asked to reopen the books".
Fix: render the callout only when `signoff.locked`; better, have the backend return only requests newer than the last "Reopened" entry. Title: "The owner has asked you to reopen the books".

### F9. Privacy notice contradicts the product and points to a screen that does not exist (H)
`content/privacy-notice.md:59` "We do not currently send text messages" but phone verification by text is built (`SecurityPanel.tsx:101`) and required for accountants. `:109` "Settings > Privacy" does not exist; the tab is "Your data". Unfilled `[[placeholders]]` and "[date]" are still in the text, which is correct for a draft but means the notice cannot ship.
Fix: `:59` "We send verification codes by text message through [[SMS provider and country]]." (or remove SMS from the product). `:109` "You can make a request in **Settings > Your data**, or write to…".

### F10. Audit page hides truncation and over-claims (M-H)
`views.py:336` returns only the newest 200 entries; `Audit.tsx:165-171` says "Every change to the books is written to this trail" and shows no count or limit. `audit.verify` detects edits and gaps in the middle but cannot detect deletion of the newest entries, so "No entry has been changed or removed." (`Audit.tsx:171`) is stronger than the check. "Chain broken" uses `role="status"` (`:174`).
Replacement text:
- Lede: "Every change to the books is recorded here with who made it and when. Each entry carries a code worked out from the one before it, so a changed entry or a gap breaks the chain and is flagged. The latest 200 entries are shown."
- Intact: title "Chain intact"; body "All {n} entries link correctly. No earlier entry has been changed and none is missing from the middle."
- Broken (use `role="alert"`): "The chain breaks at entry {n}. An entry at or before it was changed or removed. Do not rely on this trail until Ceetrine support has looked into it."

### F11. A session that expires after 8 hours leaves the user on raw error screens (M-H)
`api.ts:327-333` only signs the user out on `{code:"idle"}`. The 8-hour cookie expiry makes DRF answer 403 `{"detail":"Authentication credentials were not provided."}`; every page then shows that sentence inside "… did not load" with a Try again button that can never work.
Fix: in `failure()`, `if (res.status === 401 || (res.status === 403 && /credentials were not provided/i.test(d.detail ?? ""))) emit("idle")`, and in `App.tsx` give the idle notice for that case: "Your session has ended. Sign in again to carry on."

---------------------------------------------------------------------------------------------------

## B. Medium severity

### F12. ReauthDialog keeps the typed password and the old error after Cancel (H)
`ui.tsx:182-186,206`. `ReauthDialog` stays mounted; only its children unmount, so `password`, `code` and `err` survive Cancel/Escape and re-populate the next time it opens (a password sitting in memory and re-rendered into a field). Fix: `useEffect(() => { if (!open) { setPassword(""); setCode(""); setErr(null); } }, [open]);`. Same pattern in `SignOff.tsx` for `reason` after the reauth cancel path (`:48`).

### F13. Review remounts after every action and loses place (H, from code: `App.tsx:113` + `Review.tsx:64-65`)
`<Review key={version}>` plus `reload(); onChanged();` means each "Link exact match" or "Mark as business expense" fetches twice, remounts to a skeleton, resets filter, selection and the open item, and drops keyboard focus to `body` (the clicked button no longer exists). Same for `Gains` and `BalanceProof` (`key={version}`).
Fix: drop `key={version}` on Review/BalanceProof, call only `reload()` and keep `onChanged()` for the sidebar count (or let `onChanged` bump a `version` prop that is a `useLoad` dependency, as `Audit` does). After an action, move focus to the next queue row or the list heading.

### F14. No focus or announcement when the page changes (H, reproduced)
`App.tsx:96-103`. After activating "Gains and tax" focus stayed on the rail link; the new `<h1>` is never announced and `document.title` changes silently. Fix: on `page` change (not first load) `document.querySelector("main h1")?.focus()` with `tabIndex={-1}` on the h1, or an `aria-live` region that says "Gains and tax".

### F15. Double-submit is possible on most actions (H)
No busy state: `SignOff.tsx:17-33` (Prepare, Approve, Confirm rules), `BalanceProof.tsx:23-32` (Update statement, Record reason, Attest), `SettingsAccess.tsx:220` (Remove/Restore), `SettingsAccounts.tsx:361` (Archive/Restore). A double click on Prepare returns "Already approved and locked" or fires two audit entries. Fix: a `busy` flag disabling the button, as `Accountant.tsx` and `Review.tsx` already do.

### F16. Table-row buttons have no name for the row (H)
"Remove", "Restore", "Change end date" (`SettingsAccess.tsx:260-261`), "Edit", "Archive" (`SettingsAccounts.tsx:392-393`) read identically for every row. Add `aria-label={`Remove ${m.username}`}`, `aria-label={`Archive ${a.name}`}`, etc.

### F17. Privacy page ignores reduced motion, does not move focus, has no main landmark (H)
`Privacy.tsx:115` uses `scrollIntoView({behavior:"smooth"})`; explicit JS behaviour overrides the CSS `scroll-behavior:auto` rule, so reduced-motion users get animation (Review handles this with `prefersReducedMotion()`, Privacy does not). Focus stays on the contents link after jumping. Wrap in `<main>`; give headings `tabIndex={-1}` and call `.focus({preventScroll:true})` after scrolling. `Login.tsx:259` also has no `<main>` landmark.

### F18. Heading levels jump from h1 to h3 (H)
Verified per page: Settings (h1, h3 …), Sign-off (h1, h2.sr "Steps", h3 …, then another h3 outside that h2), Balance proof (h1, h3), Accountant desk (h1, h3), Setup gate (h1, h3). Use h2 for card titles (keep h3 for sub-sections only). Gains and Review are fine.

### F19. No error boundary (M)
`main.tsx`. Any throw during render blanks the page; `naira()`/`usd()`/`toMinor()` throw on any non-decimal string (`money.ts:318-321`), so a single `null` amount from the API ends the session visually. Add a top-level boundary with: "Something went wrong showing this page. Reload, and if it happens again contact Ceetrine support." and a Reload button.

### F20. Recovery codes can be lost, and Copy gives no feedback (M)
`SecurityPanel.tsx:155`: `navigator.clipboard?.writeText(...)` is unawaited, silent on success and failure. `MfaCard` holds the new codes in local state while the setup gate polls: if the email or phone card calls `reload()` while the codes are on screen and nothing else is missing, `Gate.load` calls `onDone()` and the gate unmounts, destroying the only copy. Fix: `await`, then `toast("Recovery codes copied.")` or an inline "Copy failed. Select the codes and copy them by hand."; in `Gate`, do not call `onDone()` while the MFA card holds codes (lift `codes` state, or defer `onDone` until Done is pressed). Use a checkbox, not `role="switch"`, for "I have saved my recovery codes" (`:158`).

### F21. Backdrop click closes a dialog after a text drag (M)
`ui.tsx:168`: `e.target === e.currentTarget` is also true when the user selects text in a field and releases the mouse outside the box; typed input is lost. Track `mousedown` target and close only if both down and up were on the backdrop.

### F22. Plain `Loading`/`LoadError`/no-workspace screens trap the user (H)
`App.tsx:86` (workspace failed to load) and `:190` (no workspace) have no Sign out button and no nav; the person can only reload. `:195` wraps a bare link in a callout titled "Note". Add a Sign out button and replace the callout with a plain link.

### F23. Balance-proof notes are silently cut and server errors are not tied to fields (M)
Backend truncates `note[:200]`, `reason[:120]` (`services.py:180`) but `BalanceProof.tsx:123` has no `maxLength`. Add `maxLength={200}`. `Accountant.tsx:265` shows the failed-note error at the top of the page, far from the textarea; pass `error` to a `Field` instead.

### F24. Activity table shows raw user-agent strings and raw event codes (H)
`SecurityPanel.tsx:352-353`: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/…" cut at 48 characters, and `EVENT_TEXT[e.kind] ?? e.kind` prints codes. Replace the UA with a short label ("Chrome on Windows") or drop it, and fall back to "Security event".

### F25. Visiting the privacy notice discards the whole workspace state (M)
`App.tsx:183` returns `<Privacy>` instead of the shell, unmounting `Workspace`; "Back to the app" always goes to `#review`. Come back to a skeleton and a refetch, lose the toast and the open page. Render Privacy inside the shell when signed in, and make "Back" use `history.back()` when there is history.

### F26. Gold "primary" is used more than once per view, against the stated rule (H)
styles.css header says gold is for the one primary action in a view. Counter-examples: Setup gate (two "Send code" buttons plus "Set up two-factor sign-in" at once), Balance proof (each differing account's "Record reason" plus "Attest balances"), Accountant desk ("Confirm the rules" and "Save note"), Sign-off (up to three in a row), Settings (every card's save button). Decide a rule (primary = the next step in the flow only) and demote the rest to plain `.btn`.

### F27. Tokens are bypassed (H)
Raw colours instead of tokens: `#fffaeb`, `#fdf1ef`, `#e7d49f`, `#e3b4ae`, `#c5d2ef`, `#ecc3be`, `#5f4200`, `#7e231d`, `#1b3677`, `#f6f7f8`, `#fafbfb`, `#d2d5da`, `#6b6f76`, `#9a9ea5`, `#862019`, `#d99a0a` (styles.css:127-129,149-157,167,170,174,258,238,279-281). Define `--warn-line`, `--bad-line`, `--info-line`, `--warn-ink`, `--bad-ink`, `--info-ink`, `--rail-text`. Off-scale inline pixels in TSX: `marginTop: 22` (`BalanceProof.tsx:109`, a hand-aligned button), `--gap: "6px"/"10px"` (`BalanceProof.tsx:74,101`, `BatchBar.tsx:229`), `margin: "4px 0 0", paddingLeft: 18` (`Gains.tsx:41`), `marginTop: 16/12/10`. Use `--s-*` classes (`.stack`, `.row`), and align the button with `align-items: end` instead of `marginTop: 22` (it breaks when the hint wraps or on a phone).
`.qitem .row-actions .btn` (styles.css:359) sits after the media queries and re-sets `min-height: 26px`; fine today because the actions are hidden on touch, but it is the only button under the 32/40 px rule.

---------------------------------------------------------------------------------------------------

## C. Low severity / judgement

- F28 (M) Disabled seg buttons have no disabled style (`SettingsWorkspace.tsx:121-122`, locked method looks selectable). Add `.seg button[disabled]{opacity:.55;cursor:not-allowed}`.
- F29 (H) Workspace toast timer is not cleared on unmount (`App.tsx:58-62`); `Gate` does it correctly.
- F30 (H) `tomorrow()` and `status()` in `SettingsAccess.tsx:121-131` use the UTC date; between 00:00 and 01:00 Lagos time the minimum date offered is today, which the server (`date.today()`) may refuse.
- F31 (H) `naira(x, 0)` rounds twice (to kobo, then to naira): `0.495` shows ₦1 (`money.ts:354-363`). Round once from the exact string.
- F32 (M) `BalanceProof.tsx:66` `p.difference === "0.00"` is a string compare; use `toMinor(p.difference) === 0n`.
- F33 (H) "Select all 1 that can be handled together" (`Review.tsx` selrow). Use `Select all {plural(n,"item")} that can be handled together`.
- F34 (M) `Workspace` falls back to `role = "owner"` if the workspace is not in `me.workspaces` (`App.tsx:56`); default to the least privilege, or fail.
- F35 (L) Rail count badge uses `aria-label` on a bare span (`App.tsx:100`), which is not reliably announced. Use `<span class="sr"> , 2 items to review</span>`.
- F36 (L) Current queue row is marked by a gold bar of 2.8:1 on white plus a 1.06:1 tint (styles.css:258-261). `aria-current` covers screen readers; for sighted low-vision users add a 3:1 left border (`--ink`) instead of gold.
- F37 (L) Sticky `.summary` (z 20) and `.batch` (z 30) can cover keyboard-focused rows; add `scroll-padding-top: 120px; scroll-padding-bottom: 120px` on `html`.
- F38 (L) `aria-controls` on inactive tabs points to ids that do not exist (`Settings.tsx:92`); render hidden panels or drop `aria-controls` from inactive tabs.
- F39 (L) Data tables have no accessible name and no `scope` on `th`; add `aria-label` on each `<table>` and `scope="col"`.
- F40 (L) `Gate` renders `<span className="sr">{me.username}</span>` (`App.tsx:151`), which reads as stray text. Remove.
- F41 (L) `Callout` default titles "Note" and "Check this" are generic (`ui.tsx:87`); give each call site a real title, or show none.
- F42 (L) `DataRequestRow` "Delete my data" / "Object to…" read as actions that have happened; they are requests. Section title "Ask about your personal data" covers it, but the select label should be "What would you like to ask for?".

---------------------------------------------------------------------------------------------------

## D. Copy

Terminology to settle (counts are occurrences in `src` excluding tests):
| Use | Not | Why |
|---|---|---|
| "filing pack" | "pack" (32), "the pack" (10), "Blocks pack" (4), "Prepare pack", "Approve pack" | one object, one name. Chip: "Blocks filing pack". Buttons: "Prepare filing pack", "Approve filing pack". |
| "books" | "workspace" (about 67 in src and backend errors) | people own books, not workspaces. "Your books did not load", "No books yet", tab "Books and tax rules", card "How these books are set up". Backend strings ("You are already the owner of this workspace.") need the same change. |
| "owner" (role names in the UI are already "Owner" and "Accountant") | "account owner" (11) | "account" already means bank account in this product. |
| "Ceetrine support" with an address | "your administrator" (`Review`, `Gains`, `Audit`), "the person who runs Cee Ledger" (`SettingsWorkspace`, `SecurityPanel`), "staff", "the server" (12) | customers have no administrator; there is no support contact anywhere in the app. Add one address and use it. |
| "substitute rate" | "stand-in rate" (`SettingsWorkspace.tsx:30`) | `Review` already says substitute. |
| "Central Bank of Nigeria (NAFEM) rate" first time, then "Central Bank rate" | "CBN" (4), "official CBN (NAFEM)" | spell it out once per screen. |
| "tax rules version" shown as words | `ng-pit-2026.12.08-proto` (`App.tsx:92`, `Gains.tsx:143`, `SignOff.tsx:82`, `Accountant.tsx:284`, `SettingsWorkspace.tsx:160`) | code name. Format in one helper: `ruleLabel("ng-pit-2026.12.08-proto")` returns "Nigeria personal income tax, 8 Dec 2026 version". |

Exact replacements (old, then new):

1. `App.tsx:92` banner. Old: "Draft figures only. Cee Ledger does not give tax advice. Tax rules in use: ng-pit-2026.12.08-proto." New: "Draft figures. Cee Ledger is a bookkeeping aid, not tax advice. Tax rules: {ruleLabel}."
2. `App.tsx:109`. Old: "Ada Okafor books (signed in as ada, the account owner)". New: "Ada Okafor books · signed in as ada (owner)".
3. `App.tsx:86-87,192-193`. "Your workspace did not load" becomes "Your books did not load"; "Opening your workspace" becomes "Opening your books"; "No workspace yet" becomes "No books yet"; "Your account is not linked to any books. Ask the account owner to invite you, or contact support." becomes "Your account is not linked to any books yet. Ask the owner to give you access. If you are the owner, contact Ceetrine support at [address]."
4. `Review.tsx` WHY.rate. Old: "There is no official CBN (NAFEM) exchange rate on file for this date, and Cee Ledger does not estimate one." New: "There is no Central Bank of Nigeria (NAFEM) dollar rate on file for this date, so the naira value of this sale cannot be worked out. Cee Ledger does not guess a rate."
5. `Review.tsx` NEXT.rate. Old: "Ask your administrator to load the rate for this date, or to load a substitute rate and disclose it as one." New: "Ceetrine support loads the daily rates. Ask them to add this date. A substitute rate can be used instead, and the filing pack will say so."
6. `Review.tsx` NEXT.sale. Old: "Link it to a bank credit. Link exact match works when one unlinked credit has the same amount and arrives the same day or the next. Otherwise the sale stays here for you to check." New: "Link it to the bank credit that paid for it. Link exact match does this for you when exactly one unlinked credit has the same amount and arrived the same day or the next day. If not, the sale stays here for you to check." (Matches the wording in `BatchBar.tsx:264`.)
7. `Review.tsx` lede. Old: "These are the transactions the books cannot yet explain. Items marked Blocks pack must be cleared before the filing pack can be prepared. The filing pack is the set of figures your accountant approves before the return is filed. Amounts are the value of the transactions, not tax owed." New: "These are the items the books cannot yet explain. Items marked Blocks filing pack must be cleared before the filing pack can be prepared. The filing pack is the set of figures your accountant approves before the return is filed. Amounts are transaction values, not tax owed." (the queue also holds rate and rules items, which are not transactions.)
8. `Review.tsx` summary. Old: "2 items open, 2 blocking the pack. Each transaction counts once." New: "2 items open, 2 of them blocking the filing pack. A transaction with two flags is counted once."
9. `Review.tsx` empty. Old: "Every flagged item is resolved. The next step is to prepare the filing pack." New: "Everything flagged has been dealt with. You can now prepare the filing pack."
10. `Gains.tsx:17`. Old: "There is no official CBN (NAFEM) exchange rate on file for {dates}. Cee Ledger does not estimate rates. Ask your administrator to load them." New: "There is no Central Bank of Nigeria (NAFEM) dollar rate on file for {dates}. Cee Ledger does not guess rates, so no gain can be worked out until they are added. Ask Ceetrine support to add them."
11. `Gains.tsx:19`. Old: "Transaction {p.tx}: {p.problem}". New: "Transaction number {p.tx}: {p.problem}" and link it to the review queue; this is the only place an internal id reaches the user.
12. `Gains.tsx:36-40`. Old title "Draft figures, not tax advice"; body "These figures follow the dollar-referenced method in NRS Information Circular 2026/21, using … The rules are a prototype and a tax professional has not confirmed them. Have your accountant review every figure before you rely on it." New title "Draft figures"; body "These figures follow the dollar-based method in NRS Information Circular 2026/21, with {METHOD} used to match sales to purchases. A tax professional has not yet confirmed the rules built into Cee Ledger. Ask your accountant to check every figure before you rely on it." (The no-tax-advice line is already in the banner; do not say it a third time. The same disclaimer is repeated in `SignOff.tsx:121-123` and `SettingsWorkspace.tsx:163`; keep it in the banner and in Gains, and cut the other two to one clause each.)
13. `Gains.tsx:89-91`. Old: "Extra tax is the increase in personal income tax caused by the gains. 1% withholding is the amount expected to have been deducted at source. Balance to pay is extra tax less that withholding, and is never below nil." New: "Extra tax is how much more income tax is due because of the gains. 1% withholding is the tax a platform is expected to have taken at the time of sale (not charged on stablecoins). Balance to pay is extra tax less that withholding, and never goes below nil." (`taxengine/withholding.py` applies the 1% to categories 1, 3 and 5 only.)
14. `Gains.tsx:143`. Old: "…worked out under rules ng-pit-2026.12.08-proto." New: "Worked out under the {ruleLabel} tax rules."
15. `BalanceProof.tsx:46-47`. Old: "…compares the result with the closing balance on the statement. If they agree, nothing is missing or counted twice in that account." New: "…compares the result with the closing balance on the statement. If they agree, the transactions on file add up to the bank's figure." Callout body: "It does not show that each line is correct, only that the lines add up. Crypto wallets are not tested here yet." (The old wording over-claims: offsetting errors still agree.)
16. `BalanceProof.tsx:99`. Old: "The account owner enters the statement balance. Anyone can record a reason once the difference is understood." New: "The owner enters the statement balance. The owner or the accountant can record a reason for a difference."
17. `SignOff.tsx:53-55` lede. New: "Sign-off takes two people. The owner prepares the filing pack, then the accountant confirms the tax rules and approves it. Approving locks the books until someone reopens them, and every reopen is recorded."
18. `SignOff.tsx:95-96`. Old: "The server refuses approval if the books changed after the pack was prepared. You will be asked for your password again, and for your authenticator code if you use one." New: "Approval is refused if the books changed after the filing pack was prepared. If you have not confirmed your password in the last ten minutes, you will be asked for it again, and for your authenticator code if you use one." (Backend `require_fresh` is a 10-minute window; "will be asked" overstated it.)
19. `SignOff.tsx` toasts and headings: "Pack prepared. A different person must approve it." becomes "Filing pack prepared. The accountant now approves it."; "Sign-off reopened. The pack needs approving again." becomes "Sign-off reopened. The filing pack needs approving again."; "Prepare the pack" becomes "Prepare the filing pack"; "Approve the pack" becomes "Approve the filing pack"; "Only the account owner prepares the pack." becomes "Only the owner prepares the filing pack."
20. `SignOff.tsx:82`. Old: "(rule set {info.rulepack})" New: "({ruleLabel})".
21. `SignOff.tsx:122`. Old: "Cee Ledger is a bookkeeping aid. It does not file returns or give tax advice, and its rules are a prototype until a tax professional confirms them." New: "Cee Ledger is a bookkeeping aid. It does not file returns or give tax advice. Its tax rules have not been confirmed by a tax professional, so have your accountant check the figures."
22. `Accountant.tsx:262-264`. New: "The owner cannot open this page or read your notes. Anything you attest, confirm, approve or reopen is still recorded in the audit trail the owner can see."
23. `Accountant.tsx:282`. Old: "You must confirm that the rules below suit this client before you can approve a pack." (there is nothing "below".) New: "Confirm that the tax rules suit this client before you approve a filing pack." `:284` "Rule set: …" becomes "Version: {ruleLabel}".
24. `Accountant.tsx:332`. "Only accountants on this workspace can read them." becomes "Only accountants with access to these books can read them."
25. `Settings.tsx` tab "Workspace and rules" becomes "Books and tax rules". `SettingsWorkspace.tsx:39` "How this workspace is set up" becomes "How these books are set up". Field "Workspace name" becomes "Name" with hint "Shown at the top of every page, for example Ada Okafor or Okafor Trading Ltd."
26. `SettingsWorkspace.tsx:23`. Old: "Gains are worked out in dollars and converted to naira with the CBN rate for each day, so without rates no gain can be calculated. The person who runs Cee Ledger loads the rate table." New: "Gains are worked out in dollars and converted to naira at the Central Bank of Nigeria rate for each day, so no gain can be calculated until rates are loaded. Ceetrine loads the rate table. Contact support if this stays empty." Chip "Set by the service" becomes "Managed by Ceetrine".
27. `SettingsWorkspace.tsx:30`. Old: "A stand-in rate is used when the CBN rate is missing, and the filing pack must say so." New: "A substitute rate is used when the Central Bank rate is missing, and the filing pack says so." Label "Stand-in rates" becomes "Substitute rates".
28. `SettingsWorkspace.tsx:45` summary label "Weekend rate look-back" does not match the form label "When a day has no rate". Use one: "When a day has no rate". Option "Off, ask me" becomes "Off: stop and show the gap".
29. `SettingsWorkspace.tsx:124`. Old: "Locked. The circular does not allow switching after the method has been used." New: "Locked. NRS Information Circular 2026/21 does not allow the cost method to change once it has been used for a filing pack." `:126` hint: "The circular gives no start date, so this is a setting. Ask your accountant." becomes "The circular does not give a start date, so you choose one. Ask your accountant which year to use." Label "Dollar rules apply from" becomes "Dollar-based rules apply from (year)". (The first mention of "the circular" on this page needs its name; today a reader on this tab has not seen it.)
30. `SettingsData.tsx:209`. Old: "Everything in this workspace is yours. The full export has your settings, accounts, transactions, matches and the record of changes. The spreadsheet has transactions only. Each download is recorded in the audit trail." New: "These are your records, and you can download them at any time. The full export (JSON) holds your settings, accounts, transactions, matches and the audit trail. The spreadsheet (CSV) holds transactions only. Each download is recorded in the audit trail."
31. `SettingsData.tsx:249`. New: "You can ask for a copy of your data, to correct it, delete it, pause its use, object to a use, or move it to another service. Our Data Protection Officer will reply to each request. Where the law requires us to keep some records, such as tax records, we delete the rest and tell you what we kept and why. The privacy notice has the details." `:259` "We have it. You will see the reply below." becomes "We have received your request. Our reply will appear in the list below."
32. `SettingsAccess.tsx:238`. Old: "…approve and lock a filing pack. They cannot see your tax identification number. They keep private working notes that you cannot open. Only an accountant can reopen a locked pack, and you can ask them to." New: "An accountant can read your books, check balances against bank statements, confirm the tax rules, and approve and lock the filing pack. They cannot see your tax identification number. They keep private working notes that you cannot open. Only an accountant can reopen a locked filing pack, and you can ask them to." `:241` "Everyone who can open this workspace." becomes "Everyone who can open these books." Column "Rows" (`SettingsAccounts.tsx:381`) becomes "Transactions".
33. `SecurityPanel.tsx:82-84`. Old: title "Text messages are not set up yet"; "This server cannot send text messages, so a phone number cannot be verified for now. Ask the person who runs Cee Ledger to connect a text-message service." New: title "Phone verification is not available"; "Text messages are not available right now, so a phone number cannot be verified. Contact Ceetrine support."
34. `SecurityPanel.tsx:235`. Old: "…Anyone who steals your password still cannot get in." New: "…A stolen password on its own is not enough to sign in."
35. `SecurityPanel.tsx:381`. Old: "Turn on two-factor sign-in, because accountants approve and lock filings." New: "Turn on two-factor sign-in. Accountants approve and lock filing packs, so their accounts need extra protection." `:393` "This protects the financial records you look after." becomes "They protect the financial records you look after."
36. `SecurityPanel.tsx:326`. Old: "A few random words is easier to remember and harder to guess than a short mix of symbols." (grammar: "words are") New: "Three or four unrelated words make a strong password that is easy to remember."
37. `SecurityPanel.tsx:91`. "Verify now" opens an empty field and asks the person to retype the address (the stored one is masked). Rename to "Enter address to verify" and keep the masked value visible above the field.
38. `Settings.tsx:50`. Delete "Movement in the app follows the reduced-motion setting of your phone or computer." (filler; the behaviour is automatic.)
39. `ui.tsx:87`. Danger default title "That did not work" is casual for a tax tool; use "There was a problem". `Login.tsx` passes no title, so use "Could not sign in" there.
40. `index.html:7`. Old: "Crypto bookkeeping and tax workings for Nigerian account owners and their accountants." New: "Crypto bookkeeping and tax records for people in Nigeria and their accountants." (matches the sign-in page; "workings" is used nowhere else.)
41. `Review.tsx` "Select all {n} that can be handled together": see F33.

AI-tell scan: no em dashes, exclamation marks, emoji, "seamless/robust/leverage" or marketing words found in `src`, `index.html` or the notice. Remaining tells are structural: the same disclaimer in four places (banner, Gains callout, Sign-off callout, Settings), and one explanatory paragraph under every page title (`.lede`) of three to four sentences. Cut each lede to what the reader must do on that page; move definitions ("fingerprint", "attest", "filing pack") to one place, a short "How sign-off works" line, not repeated.

Unsupported or over-stated claims:
- `Gains.tsx` "worked out … at the official rate for the day of sale" (`:34`) while carry-back of up to 7 days and substitute rates exist. Add "or the last published rate, if you have turned the look-back on".
- "Prototype" is used in the product (Gains, Sign-off) and stripped from the label elsewhere; decide once whether the product says "prototype" to clients and use the same word everywhere or nowhere. The rule-set id still ends in `-proto`.
- Method lock text "once it has been used" vs backend: it locks at the first Prepare (`services.py:341`), not on use. Say "Locks the first time a filing pack is prepared" in both states.
- `SecurityPanel` "Other devices have been signed out." is true (`update_session_auth_hash`). "Each code works once" is true. "Anyone who steals your password…" is not (see item 34).
- Privacy notice claims (Argon2, encrypted phone and TIN, 12-month security-record retention, "one-time codes deleted within a day") were not verified against code. Have engineering confirm each line before a lawyer signs off.

---------------------------------------------------------------------------------------------------

## E. Accessibility checklist (what passes, to avoid re-checking)

Colour contrast, computed from the tokens (WCAG relative luminance). All body, muted, link, chip, banner, callout, button and rail text pass AA:
| Pair | Ratio |
|---|---|
| text #17191c on white | 17.6 |
| muted #565b63 on white / paper / sunk | 6.8 / 6.3 / 5.9 |
| gold-text #7a5300 on white / paper / gold-soft | 6.9 / 6.3 / 6.0 |
| ink on gold button (rest / hover) | 7.5 / 8.5 |
| chips: ok 5.7, bad 6.4, warn 6.0, info 7.2 | all >= 4.5 |
| callouts: note #5f4200 on #fffaeb 8.9, bad 8.9, info 9.6 | pass |
| rail link #d2d5da on ink 14.2; white on ink-3 14.2 | pass |
| batch link gold-line on ink 9.7; batch outline button border 4.1 | pass (UI 3:1) |
| white on danger button 7.5 | pass |
| input border #878d96 on white / paper | 3.34 / 3.06 | passes 3:1 (barely on paper) |
| switch track #878d96 on white | 3.34 | passes |
Below threshold, non-text only (1.4.11): default `.btn` border `#c6cad1` on white 1.64 (the text label identifies the control, so this is acceptable; low); current queue marker gold `#cc8f00` on white 2.80 (F36); `.btn.gold` fill on white 2.80 (the dark `--gold-dim` border brings it to about 4.4, fine). Smallest text: 11.5 px brand caption, 12 to 12.5 px chips, counts, footer; all pass contrast but are below the 13 px floor the type scale sets.

Touch targets (WCAG 2.5.8, 24 px minimum; the product sets 40/44): buttons 40 px desktop, 44 phone; `.btn.sm` 32 / 40; segmented 36; tabs 42; switch 32; row-action buttons 26 (hidden on touch); inline text buttons (`.linkish`) are covered by the inline exception. No failures.

Reduced motion: global rule disables CSS animation and transition; `useFlip` and Review's `scrollIntoView` check the media query; only `Privacy.tsx:115` does not (F17).

Dialogs: native `<dialog>` with `showModal`, labelled by its title, Escape works and returns focus when the dialog stays mounted (`ReauthDialog`, SignOff reopen, MFA turn-off); fails when mounted-open (F4).

Forms: `Field` gives label, hint and error association and `aria-invalid`. Login, Accountant note, BalanceProof and the SignOff textarea use their own markup; Login relies on a `role="alert"` callout (acceptable), the others should use `Field`.

Not found: `dangerouslySetInnerHTML`, `innerHTML`, `eval`; markdown links are limited to `https:` and `mailto:` (`Privacy.tsx:69`, covered by a test); `target="_blank"` has `rel="noopener noreferrer"`; the QR code is an `<img>` data URL, so server SVG cannot run script. Event listeners (`hashchange`, signals) are removed on unmount; only the Workspace toast timer is not (F29).

Hash routes: `#settings/x`, `#Review`, `#review/` and unknown hashes silently show the review queue and keep the odd hash in the address bar; `#desk` for an owner correctly falls back (tested). Acceptable, but normalise with `history.replaceState` so the address matches the page.

---------------------------------------------------------------------------------------------------

## F. Test gaps that matter

No tests exist for: `Gains`, `BalanceProof` (statement, reason, attest flows; F3 would have been caught), `Accountant`, `Audit`, `Settings*` (all five tabs), `SecurityPanel` (MFA start, recovery codes, ContactCard, gate), `Dialog` (focus return, backdrop drag, F4/F21), `ReauthDialog` clearing on cancel (F12), `useLoad` (reload keeps data, error then success), the setup `Gate` with a "reauth" refusal (F1), the idle signal and the 8-hour expiry (F11), `Review` keeping filter and selection after an action (F13), hash normalisation, and any automated accessibility check. Suggested minimum: add `vitest-axe` (or Playwright plus `@axe-core/playwright`) over each page with the API mocked; assert no violations and that `h1` is unique; add one test per finding above that has a clear fix.
