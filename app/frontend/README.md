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

- Sign-in (`Login.tsx`) is two steps when the account has two-factor sign-in. People who still owe a security step
  (verified email, and for accountants an authenticator app and phone) see `SecuritySetup` instead of the books.
- The app opens on the **Overview** (`Overview.tsx`), which shows the four steps from statements to an approved filing pack
  (import, review queue, balance proof, sign-off), what is left in each and one button for the next step. The navigation
  follows the same order, grouped into Your books, Reports and Account; your name and Sign out sit at the foot of the rail.
- The app shell (`App.tsx`) is role aware. The **Accountant desk** exists only for accountants; the server also refuses
  owners on those endpoints, so hiding the link is a convenience and not the protection.
- **Settings** (`Settings.tsx`): your account and security, workspace and rules, accounts, who has access (owner only),
  your data (export and privacy requests), display.
- Sensitive actions go through `useReauth()` in `reauth.tsx`, which opens the password prompt when the server asks for it.
- The privacy notice is a plain Markdown file, `src/content/privacy-notice.md`. Anything in `[[double brackets]]` is shown
  highlighted and must be filled in by the company before launch. The page links nowhere outside the app except the
  Nigeria Data Protection Commission, and the build loads no third-party fonts or scripts.
- Styling: `styles.css` documents its tokens and primitives at the top; `extras.css` holds the later screens.
