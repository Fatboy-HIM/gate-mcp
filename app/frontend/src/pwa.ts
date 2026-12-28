import { useEffect, useState } from "react";
import { PREVIEW } from "./api";

/*
 * Installing Cee Ledger on a phone or computer (a progressive web app).
 *
 * The manifest and the service worker are built by vite-plugin-pwa (vite.config.ts). The service worker keeps only the
 * app shell (scripts, styles, fonts, icons and index.html) so the app opens fast and installs; it never stores anything
 * from /api/, which is financial and personal data. A new version waits until the person chooses Reload, so a form
 * half-filled is never thrown away (registerType "prompt").
 *
 * The preview build (made-up books on a private claude.ai page) registers no service worker: its host's sandbox refuses
 * them, and a preview should leave nothing behind. It keeps the manifest and hides the install button.
 */

type Listener = () => void;
const listeners = new Set<Listener>();
const notify = () => listeners.forEach((l) => l());
function useStore<T>(read: () => T): T {
  const [v, setV] = useState(read);
  useEffect(() => {
    const l = () => setV(read());
    listeners.add(l);
    l();
    return () => void listeners.delete(l);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return v;
}

// ── updates ──
let updateReady = false;
let applyUpdate: ((reload?: boolean) => Promise<void>) | null = null;

export interface SwEnv {
  preview: boolean;
  /** True in a production build (the dev server and the tests have no service worker). */
  prod: boolean;
  hasServiceWorker: boolean;
  load: () => Promise<{ registerSW: (o: { onNeedRefresh?: () => void; onOfflineReady?: () => void; onRegisterError?: (e: unknown) => void }) => (reload?: boolean) => Promise<void> }>;
}

const defaultEnv = (): SwEnv => ({
  preview: PREVIEW,
  prod: import.meta.env.PROD,
  hasServiceWorker: typeof navigator !== "undefined" && "serviceWorker" in navigator,
  load: () => import("virtual:pwa-register"),
});

/** Whether this build, on this browser, registers the service worker. Never in the preview. */
export const shouldRegister = (env: Pick<SwEnv, "preview" | "prod" | "hasServiceWorker">) => !env.preview && env.prod && env.hasServiceWorker;

/** Register the service worker (production builds only). Resolves to whether it was registered. */
export async function startServiceWorker(env: SwEnv = defaultEnv()): Promise<boolean> {
  if (!shouldRegister(env)) return false;
  try {
    const { registerSW } = await env.load();
    applyUpdate = registerSW({
      onNeedRefresh() { updateReady = true; notify(); },
      onRegisterError() { /* the app works the same without it */ },
    });
    return true;
  } catch {
    return false;
  }
}

/** "A new version is ready": whether one is waiting, and a function that switches to it and reloads. */
export function useAppUpdate() {
  const ready = useStore(() => updateReady);
  return {
    ready,
    reload: () => { void applyUpdate?.(true); },
    dismiss: () => { updateReady = false; notify(); },
  };
}

// ── install ──
interface InstallPromptEvent extends Event { prompt: () => Promise<void>; userChoice: Promise<{ outcome: "accepted" | "dismissed" }> }
let deferred: InstallPromptEvent | null = null;
let installed = false;

/**
 * Keep Chrome's install prompt (Android and desktop) so the account menu can offer "Install Cee Ledger" when the person
 * wants it, rather than the browser's own banner. Call once at start-up; nothing happens in the preview.
 */
export function listenForInstall(preview: boolean = PREVIEW) {
  if (preview || typeof window === "undefined") return;
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferred = e as InstallPromptEvent;
    notify();
  });
  window.addEventListener("appinstalled", () => { deferred = null; installed = true; notify(); });
}

/** Safari on an iPhone or iPad, not already opened from the home screen: it has no install prompt, so we show how. */
export function needsIosHint(nav: Navigator | undefined = typeof navigator === "undefined" ? undefined : navigator): boolean {
  if (!nav) return false;
  const ua = nav.userAgent || "";
  const ios = /iphone|ipad|ipod/i.test(ua) || (nav.platform === "MacIntel" && (nav.maxTouchPoints ?? 0) > 1);
  const standalone = (nav as Navigator & { standalone?: boolean }).standalone === true
    || (typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(display-mode: standalone)").matches);
  return ios && !standalone;
}

export function useInstall(preview: boolean = PREVIEW) {
  const can = useStore(() => !!deferred && !installed);
  return {
    canInstall: !preview && can,
    iosHint: !preview && !can && needsIosHint(),
    install: async () => {
      const e = deferred;
      if (!e) return;
      deferred = null;
      notify();
      await e.prompt();
      await e.userChoice.catch(() => undefined);
    },
  };
}
