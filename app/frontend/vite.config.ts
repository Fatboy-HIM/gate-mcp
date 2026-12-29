/// <reference types="vitest/config" />
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

/**
 * Content Security Policy for the built app. The bundle is served from the same origin as the API and loads nothing
 * from anywhere else, so everything is 'self'. Exceptions, each needed by the app as it is:
 *   style-src 'unsafe-inline'  kept as specified for the few React style props (progress bars, skeleton widths). React
 *                              sets those through the CSSOM, which CSP does not block, so this can probably be dropped
 *                              after a check in a real browser with the policy on.
 *   img-src data: blob:        the two-factor QR code is an SVG shown from a data: address.
 * Only the build gets it: the dev server injects inline scripts for hot reload. A <meta> policy cannot set
 * frame-ancestors, report-uri or sandbox, so the server must send frame-ancestors (or X-Frame-Options) itself.
 * The installable app needs nothing extra: worker-src falls back to script-src ('self'), so /sw.js may run, and
 * manifest-src falls back to default-src ('self'), so /manifest.webmanifest may load.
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
        .replace(/<title>[^<]*<\/title>/, "<title>Cee Ledger preview</title>\n    <meta name=\"claude:search\" content=\"A clickable preview of the Cee Ledger bookkeeping and tax web app, running on made-up sample books for a freelancer, a P2P trader, a small business, a multi-currency business and an accountant's client. Switch workspaces, work the review queue, and look at balance proofs, gains and the year-end checklist, or find and book a checked accountant in the marketplace.\" />");
    },
  };
}

/**
 * The installable app (web.dev, "What does it take to be installable?"): a manifest with a name, short_name, start_url,
 * display standalone and 192 px and 512 px icons (plus a maskable one), served over HTTPS, with a service worker.
 * The service worker precaches only the app shell. It never caches anything under /api/ (financial and personal data):
 * there is no runtime caching at all, and navigations to /api/ and /admin/ always go to the server.
 * New versions wait for the person to choose Reload (registerType "prompt"; pwa.ts shows the message).
 * The preview build keeps the manifest but builds and registers no service worker (pwa.ts skips registration there).
 */
function manifest(demo: boolean) {
  return {
    id: "/",
    name: "Cee Ledger by Ceetrine",
    short_name: "Cee Ledger",
    description: "Bookkeeping, proof of funds and tax workings for Nigerian individuals, freelancers, traders and businesses, and their accountants.",
    start_url: demo ? "./" : "/",
    scope: demo ? "./" : "/",
    display: "standalone" as const,
    orientation: "any" as const,
    background_color: "#010101",
    theme_color: "#010101",
    lang: "en-NG",
    categories: ["finance", "business", "productivity"],
    icons: [
      { src: "pwa-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "pwa-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "pwa-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}

/** The preview build gets the same manifest, but vite-plugin-pwa is switched off there so no service worker is built. */
function previewManifest(): Plugin {
  return {
    name: "cee-ledger-preview-manifest",
    apply: "build",
    generateBundle() {
      const m = { ...manifest(true) } as Record<string, unknown>;
      delete m.id; // a relative preview page has no fixed identity of its own
      this.emitFile({ type: "asset", fileName: "manifest.webmanifest", source: JSON.stringify(m) });
    },
    transformIndexHtml(html) {
      return html.replace("</head>", '  <link rel="manifest" href="./manifest.webmanifest" />\n  </head>');
    },
  };
}

function installable(demo: boolean) {
  return VitePWA({
    registerType: "prompt",
    injectRegister: false,
    disable: demo,
    manifest: manifest(demo),
    includeManifestIcons: false,
    workbox: {
      globPatterns: ["**/*.{js,css,html,woff2,png,svg,webmanifest}"],
      globIgnores: ["**/ceetrine-wordmark.png"],
      navigateFallback: "index.html",
      navigateFallbackDenylist: [/^\/api\//, /^\/admin\//],
      runtimeCaching: [],
      cleanupOutdatedCaches: true,
    },
  });
}

// In development the API runs on :8000. Proxying keeps the browser on one origin, so the session cookie
// and Django's CSRF check behave exactly as they do in production.
export default defineConfig(({ mode }) => ({
  base: mode === "demo" ? "./" : "/",
  build: {
    ...(mode === "demo" ? { outDir: "dist-preview" } : {}),
    // The chart and animation libraries change less often than the app, so they get their own files: a new version of
    // the app then downloads only the app's own code.
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            { name: "react", test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/ },
            { name: "charts", test: /node_modules[\\/](recharts|d3-[^\\/]+|victory-vendor|es-toolkit|immer|reselect|@reduxjs|react-redux|redux|redux-thunk|use-sync-external-store|decimal\.js-light|eventemitter3|tiny-invariant|clsx)[\\/]/ },
            { name: "motion", test: /node_modules[\\/](motion|framer-motion|motion-dom|motion-utils)[\\/]/ },
          ],
        },
      },
    },
    chunkSizeWarningLimit: 600,
  },
  plugins: [react(), mode === "demo" ? previewPage() : contentSecurityPolicy(), installable(mode === "demo"), ...(mode === "demo" ? [previewManifest()] : [])],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test-setup.ts"], css: false },
}));
