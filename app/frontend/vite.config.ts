/// <reference types="vitest/config" />
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

/**
 * Content Security Policy for the built app. The bundle is served from the same origin as the API and loads nothing
 * from anywhere else, so everything is 'self'. Exceptions, each needed by the app as it is:
 *   style-src 'unsafe-inline'  kept as specified for the few React style props (progress bars, skeleton widths). React
 *                              sets those through the CSSOM, which CSP does not block, so this can probably be dropped
 *                              after a check in a real browser with the policy on.
 *   img-src data: blob:        the two-factor QR code is an SVG shown from a data: address.
 * Only the build gets it: the dev server injects inline scripts for hot reload. A <meta> policy cannot set
 * frame-ancestors, report-uri or sandbox, so the server must send frame-ancestors (or X-Frame-Options) itself.
 */
export const CSP = [
  "default-src 'self'",
  "script-src 'self'",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self'",
  "connect-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
].join("; ");

function contentSecurityPolicy(): Plugin {
  return {
    name: "cee-ledger-csp",
    apply: "build",
    transformIndexHtml(html) {
      // Straight after the charset, so the policy is read before anything that could load.
      return html.replace(/(<meta charset="UTF-8" \/>)/, `$1\n    <meta http-equiv="Content-Security-Policy" content="${CSP}" />`);
    },
  };
}

/** The preview build (`npm run build:preview`, mode "demo") is published as a private claude.ai page: no server, made-up data,
 * relative asset paths, and the page's title and search description that host asks for. Its host sets its own policy. */
function previewPage(): Plugin {
  return {
    name: "cee-ledger-preview-page",
    apply: "build",
    transformIndexHtml(html) {
      return html
        .replace(/<title>[^<]*<\/title>/, "<title>Cee Ledger preview</title>\n    <meta name=\"claude:search\" content=\"A clickable preview of the Cee Ledger bookkeeping and tax web app, running on made-up sample books for a freelancer, a P2P trader, a small business, a multi-currency business and an accountant's client. Switch workspaces, work the review queue, and look at balance proofs, gains and the year-end checklist.\" />");
    },
  };
}

// In development the API runs on :8000. Proxying keeps the browser on one origin, so the session cookie
// and Django's CSRF check behave exactly as they do in production.
export default defineConfig(({ mode }) => ({
  base: mode === "demo" ? "./" : "/",
  build: mode === "demo" ? { outDir: "dist-preview" } : {},
  plugins: [react(), mode === "demo" ? previewPage() : contentSecurityPolicy()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test-setup.ts"], css: false },
}));
