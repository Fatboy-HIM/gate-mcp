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

// The theme goes on <html> before the first render, so the first paint is already light or dark (theme.ts).
applyTheme(readTheme());
followSystem();
listenForInstall();
if (!PREVIEW) void startServiceWorker();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      {PREVIEW && (
        <div className="preview-banner" role="note">
          <b>Preview with made-up books.</b> Nothing you do here is saved or sent anywhere, and figures do not recalculate after a change. Reload to start again.
        </div>
      )}
      <App />
    </MotionConfig>
  </StrictMode>,
);
