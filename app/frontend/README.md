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

The bar and the narrow rail have five destinations: Overview, Review (with the open-item count), Books (Import,
Add, Balance proof, Sign-off, Year end), Reports (Gains and tax, Exchange rates, Audit trail) and More (Accountant desk,
Settings). The pages inside a destination are a row of links under the app bar, so any page is two taps away at most, and
a destination reopens the page you last used in it. Pages keep their hash addresses (`#review`, `#proof`, ...); a list-detail
screen adds the open item after a slash (`#review/sale%3A12`, `#settings/accounts`) so Back leaves the item first. After
each page change focus moves to the page heading. The bar clears the iPhone home indicator and the Android gesture bar
(`viewport-fit=cover` with `env(safe-area-inset-*)`).

- **Workspace switcher** (`WorkspaceSwitcher.tsx`): top app bar on compact to expanded, top of the labelled rail on large.
  Lists every workspace on the account with its role and profile; the choice is kept for the browser session.
- **Who these books are for** (`profile.tsx`): Salary and personal investments, Freelancer or remote worker, Trader or P2P
  merchant, Small business, Business paid in several currencies. The owner is asked once on the Overview (skippable) and can
  change it in Settings, under Workspace and rules. It only orders and words the Overview's suggestions and labels the
  workspace in the switcher. It never changes a figure and never hides a page.

### Canonical layout per screen

- **Overview** (`Overview.tsx`): feed plus supporting pane. The four steps from statements to an approved filing pack and
  the other places are cards in a grid that adds columns as the room allows. The supporting pane holds open items and the
  return date for the year being filed (from the server's filing checklist). Pane: 360 px trailing from 840 px, below the
  feed on smaller windows.
- **Review queue** (`Review.tsx`): list-detail. One pane below 840 px: the queue, or one item with a Back button and its
  place in the queue. Two panes from 840 px: the queue with the open item marked, and its detail, or a placeholder with a
  button to open the first blocking item.
- **Settings** (`Settings.tsx`): list-detail with the same rules (your account and security, workspace and rules, accounts,
  who has access (owner only), your data, display). With two panes the first section opens, as iPad and Mac settings do.
- **Gains and tax, Year end, Balance proof**: supporting pane. Gains keeps the two-rates explanation and the platforms list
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

### Styling

`styles.css` documents its tokens and primitives at the top; `extras.css` and `polish.css` hold later screens;
`shell.css` holds the adaptive shell and the canonical layouts, with the contrast ratio of each new colour pair beside it.
Accessibility target is WCAG 2.1 AA: 4.5:1 text, 3:1 for component boundaries and focus rings, 44 px touch targets (48 px in
the navigation bar and rail), 16 px text in fields on compact windows, reflow at 320 px, motion off under
`prefers-reduced-motion`.

## Preview build (no server, made-up data)

`npm run build:preview` builds the app into `dist-preview/` with `src/demo/server.ts` standing in for the API. Read calls are
answered from `src/demo/fixtures.json`, which the backend records from its made-up demo books (`seed_demo`, then
`export_demo_fixtures`); write calls are imitated in memory so the main flows respond, and nothing leaves the browser. A strip
at the top says the books are made up. The normal build leaves the stand-in and its data out entirely (the branch in `api.ts`
is constant-false there). Downloads and security settings are switched off in the preview.
