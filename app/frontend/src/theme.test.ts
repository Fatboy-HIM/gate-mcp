import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { applyTheme, followSystem, readTheme, resolveTheme, setTheme, THEME_COLOR, THEME_KEY } from "./theme";

/** A matchMedia that answers prefers-color-scheme: dark, and lets the test flip it and fire "change". */
function fakeSystem(dark: boolean) {
  const listeners = new Set<() => void>();
  const state = { dark };
  Object.defineProperty(window, "matchMedia", {
    configurable: true, writable: true,
    value: (q: string) => ({
      get matches() { return q.includes("prefers-color-scheme: dark") ? state.dark : false; },
      media: q, onchange: null,
      addEventListener: (_: string, l: () => void) => listeners.add(l), removeEventListener: (_: string, l: () => void) => listeners.delete(l),
      addListener() {}, removeListener() {}, dispatchEvent: () => false,
    }),
  });
  return { set(d: boolean) { state.dark = d; listeners.forEach((l) => l()); } };
}

beforeEach(() => {
  localStorage.clear();
  delete document.documentElement.dataset.theme;
  delete document.documentElement.dataset.themeChoice;
  document.head.querySelectorAll('meta[name="theme-color"]').forEach((m) => m.remove());
});
afterEach(() => { delete (window as unknown as { matchMedia?: unknown }).matchMedia; });

describe("theme", () => {
  it("defaults to the system setting and follows it", () => {
    const sys = fakeSystem(true);
    expect(readTheme()).toBe("system");
    expect(applyTheme(readTheme())).toBe("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(document.documentElement.dataset.themeChoice).toBe("system");
    const stop = followSystem();
    sys.set(false);
    expect(document.documentElement.dataset.theme).toBe("light");
    stop();
  });

  it("applies light or dark, saves the choice on this device and sets the browser's theme colour", () => {
    fakeSystem(false);
    setTheme("dark");
    expect(localStorage.getItem(THEME_KEY)).toBe("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(document.querySelector<HTMLMetaElement>('meta[name="theme-color"]')!.content).toBe(THEME_COLOR.dark);
    setTheme("light");
    expect(readTheme()).toBe("light");
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(document.querySelector<HTMLMetaElement>('meta[name="theme-color"]')!.content).toBe(THEME_COLOR.light);
  });

  it("an explicit choice does not follow the system", () => {
    const sys = fakeSystem(false);
    setTheme("light");
    const stop = followSystem();
    sys.set(true);
    expect(document.documentElement.dataset.theme).toBe("light");
    stop();
  });

  it("ignores a value it does not know and still works when storage is blocked", () => {
    fakeSystem(false);
    localStorage.setItem(THEME_KEY, "purple");
    expect(readTheme()).toBe("system");
    expect(resolveTheme("system")).toBe("light");
    const real = Storage.prototype.setItem;
    Storage.prototype.setItem = () => { throw new Error("blocked"); };
    try {
      expect(setTheme("dark")).toBe("dark");
      expect(document.documentElement.dataset.theme).toBe("dark");
    } finally {
      Storage.prototype.setItem = real;
    }
  });
});
