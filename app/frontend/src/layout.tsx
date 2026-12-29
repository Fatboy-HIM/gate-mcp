import { useCallback, useEffect, useState, type ReactNode } from "react";

/*
 * Adaptive layout helpers.
 *
 * Window size classes follow Material 3 (m3.material.io/foundations/layout/applying-layout/window-size-classes),
 * measured in CSS pixels, which match density-independent pixels closely enough for layout:
 *   compact  0–599    one pane, navigation bar at the bottom
 *   medium   600–839  one pane, navigation rail
 *   expanded 840–1199 two panes, navigation rail (M3: "to maximize horizontal space for two-pane layouts, use a
 *                     bottom navigation bar or modal navigation rail")
 *   large    1200+    two panes, the labelled navigation rail (extra-large, 1600+, is laid out the same way)
 * Apple's Human Interface Guidelines say the same thing in their own words: decide the layout from the size of the
 * window, not the device, and keep every function available as the size changes.
 */
export type WindowClass = "compact" | "medium" | "expanded" | "large";

export const BREAKPOINTS = { medium: 600, expanded: 840, large: 1200 } as const;

/** The size class for a window width in CSS pixels. Pure, so the breakpoints can be tested without a browser. */
export function windowClassFor(width: number): WindowClass {
  if (width >= BREAKPOINTS.large) return "large";
  if (width >= BREAKPOINTS.expanded) return "expanded";
  if (width >= BREAKPOINTS.medium) return "medium";
  return "compact";
}

const QUERIES: [WindowClass, string][] = [
  ["large", `(min-width: ${BREAKPOINTS.large}px)`],
  ["expanded", `(min-width: ${BREAKPOINTS.expanded}px)`],
  ["medium", `(min-width: ${BREAKPOINTS.medium}px)`],
];

/** Where matchMedia is missing (an old browser or a test), assume a wide screen, where every link is on show. */
function readClass(): WindowClass {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return "large";
  for (const [k, q] of QUERIES) if (window.matchMedia(q).matches) return k;
  return "compact";
}

/**
 * The current window size class, updated when the window is resized or the text is zoomed (browser zoom narrows the
 * window in CSS pixels, so a zoomed page gets the layout for a smaller screen, as WCAG 1.4.4 and 1.4.10 expect).
 */
export function useWindowClass(): WindowClass {
  const [c, setC] = useState<WindowClass>(readClass);
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const lists = QUERIES.map(([, q]) => window.matchMedia(q));
    const on = () => setC(readClass());
    lists.forEach((l) => l.addEventListener?.("change", on));
    on();
    return () => lists.forEach((l) => l.removeEventListener?.("change", on));
  }, []);
  return c;
}

/** M3 list-detail: one pane at compact and medium, two panes from expanded up. */
export const twoPane = (c: WindowClass) => c === "expanded" || c === "large";

/** The part of the address after "#base/", for example "accounts" in "#settings/accounts". */
export function readSub(base: string): string | null {
  const h = location.hash.slice(1);
  if (!h.startsWith(base + "/")) return null;
  try {
    return decodeURIComponent(h.slice(base.length + 1)) || null;
  } catch {
    return null;
  }
}

/**
 * The selected item of a list-detail screen, kept in the address so the browser's Back button (and Android's back
 * gesture) leaves the detail view and returns to the list, as people expect on a phone.
 * `open(id, push)`: push a history entry in the one-pane layout, replace it in the two-pane layout so that clicking
 * through items does not fill the history. `close()` goes back if this screen added the entry, so Back is never
 * needed twice.
 */
export function useSubRoute(base: string) {
  const [sub, setSub] = useState<string | null>(() => readSub(base));
  useEffect(() => {
    const h = () => setSub(readSub(base));
    window.addEventListener("hashchange", h);
    window.addEventListener("popstate", h);
    return () => {
      window.removeEventListener("hashchange", h);
      window.removeEventListener("popstate", h);
    };
  }, [base]);
  const open = useCallback((id: string, push: boolean) => {
    const url = `#${base}/${encodeURIComponent(id)}`;
    if (push) history.pushState({ cee: base }, "", url);
    else history.replaceState(history.state, "", url);
    setSub(id);
  }, [base]);
  const close = useCallback(() => {
    const ours = (history.state as { cee?: string } | null)?.cee === base && readSub(base) !== null;
    if (ours) history.back();
    else history.replaceState(null, "", `#${base}`);
    setSub(null);
  }, [base]);
  return { sub, open, close };
}

/**
 * M3 supporting pane: the main content takes the rest of the width and the supporting content sits in a fixed 360 px
 * pane on the trailing side from the expanded class up; below that it follows the main content. The pane comes after
 * the main content in the page, so the reading and Tab order is the same at every size.
 */
export function WithPane({ children, pane, label }: { children: ReactNode; pane: ReactNode; label: string }) {
  const has = pane !== null && pane !== undefined && pane !== false;
  return (
    <div className={"with-pane" + (has ? "" : " no-pane")}>
      <div className="with-pane-main">{children}</div>
      {has && <aside className="supporting-pane" aria-label={label}>{pane}</aside>}
    </div>
  );
}

type IconName = "home" | "review" | "books" | "reports" | "more" | "back" | "chevron" | "account" | "check" | "next" | "sun" | "moon" | "device" | "install" | "alert" | "calendar" | "rate" | "search" | "close" | "people";

const PATHS: Record<IconName, ReactNode> = {
  home: <path d="M4 10.5 12 4l8 6.5V19a1 1 0 0 1-1 1h-4.5v-5.5h-5V20H5a1 1 0 0 1-1-1z" />,
  review: <><rect x="5" y="4.5" width="14" height="16" rx="2" /><path d="M9 4.5V3.5h6v1M8.75 12.75l2.25 2.25 4.25-4.5" /></>,
  books: <><path d="M5.5 5.5A2 2 0 0 1 7.5 3.5H19v14H7.5a2 2 0 0 0-2 2z" /><path d="M5.5 19.5a2 2 0 0 0 2 1H19M9 8h6M9 11.5h4" /></>,
  reports: <path d="M4 20h16M7 16.5v-5M12 16.5V7M17 16.5v-8" />,
  more: <><circle cx="6" cy="12" r="1.4" fill="currentColor" /><circle cx="12" cy="12" r="1.4" fill="currentColor" /><circle cx="18" cy="12" r="1.4" fill="currentColor" /></>,
  back: <path d="M19 12H5.5M11 6l-6 6 6 6" />,
  chevron: <path d="m7 10 5 5 5-5" />,
  account: <><circle cx="12" cy="8.5" r="3.75" /><path d="M4.75 20a7.25 7.25 0 0 1 14.5 0" /></>,
  check: <path d="m5 12.5 4.5 4.5L19 7.5" />,
  next: <path d="m10 6 6 6-6 6" />,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2.75v2M12 19.25v2M2.75 12h2M19.25 12h2M5.46 5.46l1.41 1.41M17.13 17.13l1.41 1.41M5.46 18.54l1.41-1.41M17.13 6.87l1.41-1.41" /></>,
  moon: <path d="M19.5 14.5A7.5 7.5 0 0 1 9.5 4.5a7.5 7.5 0 1 0 10 10z" />,
  device: <><rect x="3.5" y="4.5" width="17" height="12" rx="1.5" /><path d="M9 20h6M12 16.5V20" /></>,
  install: <><path d="M12 4v10.5M7.5 10 12 14.5 16.5 10" /><path d="M5 17.5V19a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-1.5" /></>,
  alert: <><path d="M12 4 21 19.5H3z" /><path d="M12 10v4.25M12 16.9v.1" /></>,
  calendar: <><rect x="4" y="5.5" width="16" height="14.5" rx="2" /><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4" /></>,
  rate: <><path d="M4 8h13.5M14 4.5 17.5 8 14 11.5" /><path d="M20 16H6.5M10 12.5 6.5 16l3.5 3.5" /></>,
  search: <><circle cx="11" cy="11" r="6.25" /><path d="m15.75 15.75 4 4" /></>,
  close: <path d="M6.5 6.5l11 11M17.5 6.5l-11 11" />,
  people: <><circle cx="9" cy="8.5" r="3.25" /><path d="M3.25 19.5a5.75 5.75 0 0 1 11.5 0" /><path d="M15.5 5.6a3.25 3.25 0 0 1 0 5.8M17.25 14.1a5.75 5.75 0 0 1 3.5 5.4" /></>,
};

/** A small line icon drawn here, so nothing is loaded from an icon font or a third party. Always decorative: the text beside it names the control. */
export function Icon({ name, size = 24 }: { name: IconName; size?: number }) {
  return (
    <svg className="icon" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      {PATHS[name]}
    </svg>
  );
}
