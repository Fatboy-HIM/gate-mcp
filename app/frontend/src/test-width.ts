/**
 * Test helper: pretend the window is `width` CSS pixels wide by answering min-width media queries the way a browser
 * would. jsdom has no matchMedia of its own, and the app falls back to the large layout without one.
 */
export function setWidth(width: number) {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    writable: true,
    value: (query: string) => {
      const m = /min-width:\s*(\d+)px/.exec(query);
      return {
        matches: m ? width >= Number(m[1]) : false, media: query, onchange: null,
        addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, dispatchEvent: () => false,
      };
    },
  });
}

/** Back to jsdom's default: no matchMedia, so the app uses the large layout. */
export function resetWidth() {
  delete (window as unknown as { matchMedia?: unknown }).matchMedia;
}
