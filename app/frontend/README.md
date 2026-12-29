# Cee Ledger web

React 19 + TypeScript + Vite. It talks to the Django API under `/api/`.

```bash
cd app/frontend
npm install
npm run dev          # http://localhost:5173, proxies /api to 127.0.0.1:8000
npm run typecheck
npm test             # vitest + jsdom + testing-library
npm run build        # typecheck, then production bundle in dist/
```

Start the backend first (`app/backend/README.md`). Sign-in is session based. The API client
reads the `csrftoken` cookie and sends `X-CSRFToken` on every non-GET request.

Money is shown from integer minor units using `BigInt`, so large balances never pass through
floating point. See `src/money.ts` and its tests.

In production, serve `dist/` and `/api/` from the same origin so session cookies and CSRF work
without extra configuration.

## Screens and structure

The layout follows two published guides: Material 3's canonical layouts and window size classes
(m3.material.io/foundations/layout/canonical-examples/overview) and Apple's Human Interface Guidelines on layout
(developer.apple.com/design/human-interface-guidelines/layout). The app is used by six kinds of customer: people on a
salary with investments, freelancers and remote workers, traders and P2P merchants, small businesses, businesses paid in
several currencies, and their accountants. Every page is available to every kind; nothing is hidden by profile.

### Window size classes and navigation (`App.tsx`, `layout.tsx`, `shell.css`)

| Class | Width (CSS px) | Navigation | Panes |
| --- | --- | --- | --- |
| Compact | 0–599 | Top app bar (brand, workspace switcher, account menu) and a navigation bar at the bottom | One |
| Medium | 600–839 | Navigation rail, 80 px, icons with labels; top app bar | One |
| Expanded | 840–1199 | The same 80 px rail, which leaves room for two panes; top app bar | Two |
| Large | 1200+ | The labelled rail listing every page, in the order the work is done | Two |

The bar and the narrow rail have five destinations: Home, Review (with the open-item count), Books (Transactions, Import,
Add, Balance proof, Sign-off, Year end), Reports (Gains and tax, Exchange rates, Audit trail) and More (Accountant desk,
Settings). The pages inside a destination are a row of links under the app bar, so any page is two taps away at most, and
a destination reopens the page you last used in it. Pages keep their hash addresses (`#review`, `#proof`, ...); a list-detail
screen adds the open item after a slash (`#review/sale%3A12`, `#settings/accounts`) so Back leaves the item first. After
each page change focus moves to the page heading. The bar clears the iPhone home indicator and the Android gesture bar
(`viewport-fit=cover` with `env(safe-area-inset-*)`).

- **Workspace switcher** (`WorkspaceSwitcher.tsx`): top app bar on compact to expanded, top of the labelled rail on large.
  Lists every workspace on the account with its role and profile; the choice is kept for the browser session.
- **Who these books are for** (`profile.tsx`): Salary and personal investments, Freelancer or remote worker, Trader or P2P
  merchant, Small business, Business paid in several currencies. The owner is asked once on Home (skippable) and can
  change it in Settings, under Workspace and rules. It only orders and words Home's suggestions (the next step's advice
  and the Also here list) and labels the workspace in the switcher. It never changes a figure and never hides a page.

### Canonical layout per screen

- **Home** (`Home.tsx`, the first screen; its address stays `#overview` so old links keep working): a dashboard in the
  manner of Xero's and Koinly's, laid out by container query on the page's own width (`home.css`). Xero opens on the
  money and the tasks waiting; Koinly on the year's figures and a tax summary; Cee Ledger's own difference is proof of
  funds, so it leads. All figures come from `GET /workspaces/<id>/summary/?year=YYYY`.
  - Year picker on the heading's line (defaults to the latest year the server returns).
  - Four figures: Money in, Money out, Net and Estimated tax (marked Draft). The tax card says which income it used
    ("Draft. On ₦… other income from Settings plus crypto gains"), asks for the yearly income when Settings has none, and
    says "Company tax is not estimated yet" or "Clear the review queue to see an estimate" when there is no figure. It
    never reads bank credits as income and is never presented as tax owed.
  - Proof of funds: the percent of money in that is explained, the naira amounts, a segmented bar and the breakdown
    (linked to a sale, given a category, noted in review, not explained yet), the server's rule sentence, and a button to
    the review queue for the rest.
  - What needs you: review items and how many block the pack, unexplained credits and dates without an official rate,
    with the return date at the foot of the card as a countdown (days left and a bar from 1 January of the tax year to the
    date, from the filing checklist).
  - The four figures carry a sparkline of the months (Stripe's pattern: shape only, no axes, hidden from screen readers;
    the figure stays the answer). Estimated tax has none.
  - Cash flow (featured): the period's figures first (money in, money out and net for the whole year, or for a month
    picked on the chart, in the month list or with the arrows), then the chart, then "Show as table" with a running-total
    column. A two-option control switches the chart between "In and out" (money in and money out side by side per month,
    Xero's Cash in and out, with no net line laid over them) and "Running total" (money in less money out added up month
    by month: the "is cash building or eroding" view Xero users ask for, and the value-over-time view Koinly leads with).
    A picked month is emphasised and the others muted. The chart is at least 300 px tall (220 on a phone) and grows to at
    most 360 px when the cards beside it make the row taller.
  - Accounts: the naira total, each account's balance with a bar of its share and its statement state, exchanges and
    wallets as one line ("held in coins"). Also here sits under it on wide pages.
  - Where the money came from / Where the money went (from the summary's `money_in_by` and `money_out_by`): meter lists,
    largest first, name left and amount and share right on aligned bars, "Everything else" in grey, "Not explained yet"
    striped and linked to the review queue, "No category yet" linked to Transactions. A list of one row is a sentence and
    a figure, never a one-bar chart.
  - The four-step workflow as a stepper; Holdings at cost only when the server lists some, with its note verbatim (no
    live prices); the profile picker for an owner with no profile. While loading, skeleton cards in the same grid.
  - Layout by the page's own width: phone, one column in that order, figures 2 × 2; from 720 px, two columns; from
    1020 px, six tracks: figures × 4 | proof of funds 2/3 + what needs you 1/3 | cash flow 2/3 + accounts and also here
    1/3 | came from 1/2 + went 1/2 | the workflow across. Cards in a row share a height (Stripe's chart layout).
- **Transactions** (`Transactions.tsx`, `#transactions`, in Books): list-detail with the review queue's rules. Search
  (description, reference, category, amount), money in / money out / trades, filters (account, what happened, date range)
  behind a Filters button, sort by date or amount, a running count and the naira in and out of what is shown, 100 rows
  then Show more. The detail lists every field in plain words; a bank credit with no category links to the review queue.
- **Review queue** (`Review.tsx`): list-detail. One pane below 840 px: the queue, or one item with a Back button and its
  place in the queue. Two panes from 840 px: the queue with the open item marked, and its detail, or a placeholder with a
  button to open the first blocking item.
- **Settings** (`Settings.tsx`): list-detail with the same rules (your account and security, workspace and rules, accounts,
  who has access (owner only), your data, display). With two panes the first section opens, as iPad and Mac settings do.
- **Gains and tax, Year end, Balance proof**: supporting pane. Gains also has gain or loss by month (for a chosen year:
  diverging columns, gains above the zero line and losses below, the net for the year as the headline above) and by coin
  (ranked rows from the largest gain to the largest loss when two or more coins were sold; with one coin, a sentence such
  as "All of 2026's gain came from USDT: +₦31,800 over 4 sales."), summed exactly from each sale's naira gain; gifts and
  NFT creator sales are left out. The two sit side by side only when the page column is 820 px or wider. Gains keeps the two-rates explanation and the platforms list
  there; Year end the tax office; Balance proof what the proof does not show and who does what. Only the account owner
  records why a balance differs; the accountant sees a note instead of that form and attests.
- Tables stay in `.tablewrap` and scroll sideways with the first column pinned where the table is wide; tables marked
  `stackable` become one card per row under 640 px.

### Other screens

- Sign-in (`Login.tsx`) is two steps when the account has two-factor sign-in. People who still owe a security step
  (verified email, and for accountants an authenticator app and phone) see `SecuritySetup` instead of the books.
- The app shell is role aware. The **Accountant desk** exists only for accountants; the server also refuses owners on those
  endpoints, so hiding the link is a convenience and not the protection.
- Sensitive actions go through `useReauth()` in `reauth.tsx`, which opens the password prompt when the server asks for it.
- The privacy notice is a plain Markdown file, `src/content/privacy-notice.md`. Anything in `[[double brackets]]` is shown
  highlighted and must be filled in by the company before launch. The page links nowhere outside the app except the
  Nigeria Data Protection Commission, and the build loads no third-party fonts or scripts.
- Links built from server data (a state tax office's website) become links only when they start with `https://`.

### Security headers in the build

`vite.config.ts` adds a Content-Security-Policy `<meta>` to the built `index.html` only (the dev server needs inline
scripts for hot reload): everything `'self'`, `data:` and `blob:` images for the two-factor QR code, no objects, `base-uri`
and `form-action` locked to the origin. A meta policy cannot set `frame-ancestors`, so the server sends that itself.

### Light, dark and system themes (`theme.ts`)

Default is System, which follows `prefers-color-scheme` and keeps following it. The choice is in the account menu (three
buttons; on large screens at the foot of the rail) and in Settings, Display, and is kept in `localStorage` (inside
try/catch: if storage is blocked the theme still changes for the visit). `main.tsx` puts `data-theme` and
`data-theme-choice` on `<html>` before the first render (the build's CSP allows no inline script); a
`prefers-color-scheme` rule paints the background until then, so there is no white flash. `<meta name="theme-color">`
follows the theme. Ceetrine black stays the navigation chrome in both themes; dark mode uses near-black surfaces in
three elevation steps (#0b0b0c page, #151517 card, #1e1e21 raised) with gold as the accent. Every token pair is measured
against WCAG 2.1 AA in both themes; the table is at the top of `styles.css`.

### Charts (`charts.tsx`, `breakdown.tsx`, Recharts 3)

Built with the dataviz skill's method (form first, colour last, validate, mark specs, hover layer, accessibility) and
Stripe's chart layout pattern (docs.stripe.com/stripe-apps/patterns/chart-layout): the headline figure above every chart,
fixed-height chart boxes so nothing shifts, charts in a row at one height, loading and empty states at the chart's height.
Colours are read from the CSS tokens at run time and re-read when the theme changes. Gold marks money in and a steel blue
money out (the earlier slate failed the validator's chroma floor); the pair passes the skill's validator on each theme's
card (results in `styles.css`). Green and red mark gain and loss, with the sign in every label. `accessibilityLayer` is
left on (Tab into a chart, arrow keys move between months). Every chart has a legend (or keyed headline figures), a
tooltip with labelled figures and a "Show as table" switch with the exact numbers. One naira axis with short labels
(`nairaCompact`, ₦1.2m); columns at most 24 px with 4 px rounded data ends, square at the zero line, 2 px apart, never
shorter than 2 px when not zero; 2 px lines; markers 8 px or more, ringed in the card colour; monotone curves, which never
overshoot. Recharts' own animation is off (a re-render mid-animation, such as the table opening, could leave columns at
zero height); columns grow in once with a CSS animation instead (`useDrawIn`).

### Motion (`motion`)

`<MotionConfig reducedMotion="user">` wraps the app. Used sparingly, never past 400 ms: Home's figures count up once
(screen readers get the final figure), Home's cards come in with a short stagger, pages fade in, the chart table and the
transaction filters open with a height change, columns grow in once and the meter bars fill. All of it is off when the device asks for reduced motion.

### Installing the app (PWA, `pwa.ts`, `vite-plugin-pwa`)

Meets Chrome's installability criteria (web.dev, "What does it take to be installable?"): HTTPS in production, a manifest
with name, short_name, start_url, `display: standalone` and 192 px, 512 px and maskable 512 px icons, and a service
worker. Icons are made from `public/ceetrine-mark.png` with Pillow. The service worker precaches only the app shell
(scripts, styles, fonts, icons, `index.html`). It caches nothing from `/api/` (no runtime caching at all) and never
answers a navigation to `/api/` or `/admin/` from the cache. `registerType: "prompt"`: a new version waits until the
person chooses Reload in the "A new version of Cee Ledger is ready" message. The account menu offers "Install Cee
Ledger" when Chrome fires `beforeinstallprompt`, and on an iPhone or iPad shows "tap Share, then Add to Home Screen".
The build CSP needs nothing extra (`worker-src` falls back to `script-src 'self'`, `manifest-src` to `default-src
'self'`). The preview build keeps the manifest but builds and registers no service worker and hides the install offer.

### Styling

`styles.css` documents its tokens (light and dark), the contrast table and the primitives at the top; `extras.css` and
`polish.css` hold later screens; `shell.css` holds the adaptive shell and the canonical layouts; `home.css` holds Home,
the charts, Transactions, the theme switch and the install and update messages. One typeface, Public Sans, for
everything, with tabular figures; the serif display face is gone.
Accessibility target is WCAG 2.1 AA: 4.5:1 text, 3:1 for component boundaries and focus rings, 44 px touch targets (48 px in
the navigation bar and rail), 16 px text in fields on compact windows, reflow at 320 px, motion off under
`prefers-reduced-motion`.

## Preview build (no server, made-up data)

`npm run build:preview` builds the app into `dist-preview/` with `src/demo/server.ts` standing in for the API. Read calls are
answered from `src/demo/fixtures.json`, which the backend records from its made-up demo books (`seed_demo`, then
`export_demo_fixtures`); write calls are imitated in memory so the main flows respond, and nothing leaves the browser. A strip
at the top says the books are made up (on a phone it is one line, with the rest behind Details; the "Draft figures only"
line works the same way, with the rules version behind Rules). The normal build leaves the stand-in and its data out entirely (the branch in `api.ts`
is constant-false there). Downloads and security settings are switched off in the preview.
