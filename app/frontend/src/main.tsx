import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { PREVIEW } from "./api";
import "./styles.css";
import "./extras.css";
import "./polish.css";
import "./shell.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {PREVIEW && (
      <div className="preview-banner" role="note">
        <b>Preview with made-up books.</b> Nothing you do here is saved or sent anywhere, and figures do not recalculate after a change. Reload to start again.
      </div>
    )}
    <App />
  </StrictMode>,
);
