import { useEffect, useState } from "react";

/*
 * Light, dark and system themes.
 *
 * The choice is kept on this device (localStorage, inside try/catch because storage can be blocked) and defaults to
 * "system", which follows the operating system's prefers-color-scheme setting and keeps following it while the app is
 * open. The resolved theme goes on <html data-theme="light|dark">, which switches every colour token in styles.css, and
 * the browser's theme colour (<meta name="theme-color">, the Android status bar and an installed app's title bar) is set
 * to the colour of the top app bar in that theme.
 *
 * main.tsx calls applyTheme(readTheme()) before React renders, so the first paint is already in the right theme. The
 * build's Content-Security-Policy allows no inline script, so this cannot run earlier; until it does, a
 * prefers-color-scheme rule in styles.css paints the page background.
 */
export type ThemeChoice = "light" | "dark" | "system";
export type Theme = "light" | "dark";

export const THEME_KEY = "cee-ledger-theme";
export const THEME_CHOICES: { k: ThemeChoice; l: string; d: string }[] = [
  { k: "system", l: "Match this device", d: "Follows the light or dark setting of your phone or computer." },
  { k: "light", l: "Light", d: "Dark text on a light background." },
  { k: "dark", l: "Dark", d: "Light text on a near-black background. Easier on the eyes at night." },
];
/** The top app bar's colour in each theme (--card), used for <meta name="theme-color">. */
export const THEME_COLOR: Record<Theme, string> = { light: "#ffffff", dark: "#151517" };

const DARK_QUERY = "(prefers-color-scheme: dark)";

export function readTheme(): ThemeChoice {
  try {
    const v = localStorage.getItem(THEME_KEY);
    return v === "light" || v === "dark" || v === "system" ? v : "system";
  } catch {
    return "system";
  }
}

export function systemTheme(): Theme {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return "light";
  return window.matchMedia(DARK_QUERY).matches ? "dark" : "light";
}

export const resolveTheme = (c: ThemeChoice): Theme => (c === "system" ? systemTheme() : c);

const listeners = new Set<() => void>();

/** The choice in force on the page (which is also right when storage is blocked and nothing could be saved). */
export function currentChoice(): ThemeChoice {
  const c = typeof document === "undefined" ? undefined : document.documentElement.dataset.themeChoice;
  return c === "light" || c === "dark" || c === "system" ? c : readTheme();
}

/** Put the theme on the page. Does not save it: see setTheme. */
export function applyTheme(choice: ThemeChoice): Theme {
  const theme = resolveTheme(choice);
  const root = document.documentElement;
  root.dataset.theme = theme;
  root.dataset.themeChoice = choice;
  let meta = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]');
  if (!meta) {
    meta = document.createElement("meta");
    meta.name = "theme-color";
    document.head.appendChild(meta);
  }
  meta.content = THEME_COLOR[theme];
  listeners.forEach((l) => l());
  return theme;
}

/** Save the choice on this device and apply it. The setting then lasts for this visit only if storage is blocked. */
export function setTheme(choice: ThemeChoice): Theme {
  try {
    localStorage.setItem(THEME_KEY, choice);
  } catch {
    /* storage can be blocked; the theme still changes for this visit */
  }
  return applyTheme(choice);
}

/**
 * While the choice is "system", follow changes to the operating system's setting (a phone switching to dark at sunset).
 * Returns a function that stops listening.
 */
export function followSystem(): () => void {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return () => {};
  const mq = window.matchMedia(DARK_QUERY);
  const on = () => { if (currentChoice() === "system") applyTheme("system"); };
  if (typeof mq.addEventListener === "function") mq.addEventListener("change", on);
  else mq.addListener?.(on);
  return () => {
    if (typeof mq.removeEventListener === "function") mq.removeEventListener("change", on);
    else mq.removeListener?.(on);
  };
}

/** The current choice and resolved theme, kept in step across every component that shows or changes it. */
export function useTheme(): { choice: ThemeChoice; theme: Theme; set: (c: ThemeChoice) => void } {
  const read = () => {
    const choice = currentChoice();
    return { choice, theme: (document.documentElement.dataset.theme as Theme | undefined) ?? resolveTheme(choice) };
  };
  const [state, setState] = useState(read);
  useEffect(() => {
    const l = () => setState(read());
    listeners.add(l);
    return () => void listeners.delete(l);
  }, []);
  return { ...state, set: (c) => { setTheme(c); } };
}
