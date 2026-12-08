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
