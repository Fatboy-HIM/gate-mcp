import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { MotionConfig } from "motion/react";
import App from "./App";
import { PREVIEW } from "./api";
import { listenForInstall, startServiceWorker } from "./pwa";
import { applyTheme, followSystem, readTheme } from "./theme";
import "./styles.css";
import "./extras.css";
import "./polish.css";
import "./shell.css";
import "./home.css";
import "./marketplace.css";

// The theme goes on <html> before the first render, so the first paint is already light or dark (theme.ts).
applyTheme(readTheme());
followSystem();
listenForInstall();
if (!PREVIEW) void startServiceWorker();

const PREVIEW_MORE = "Nothing you do here is saved or sent anywhere, and figures do not recalculate after a change. Reload to start again.";

/* On a phone each notice is one line with the rest behind a tap (home.css, .notice); from 600 px it reads in full. */
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      {PREVIEW && (
        <details className="preview-banner notice">
          <summary>
            <b>Preview with made-up books.</b>
            <span className="notice-wide"> {PREVIEW_MORE}</span>
            <span className="notice-toggle" aria-hidden="true">Details</span>
          </summary>
          <p className="notice-body">{PREVIEW_MORE}</p>
        </details>
      )}
      <App />
    </MotionConfig>
  </StrictMode>,
);
