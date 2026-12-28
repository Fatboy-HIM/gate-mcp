import { describe, expect, it, vi } from "vitest";
import { needsIosHint, shouldRegister, startServiceWorker } from "./pwa";

describe("installable app", () => {
  it("never registers a service worker in the preview build", async () => {
    const load = vi.fn();
    expect(await startServiceWorker({ preview: true, prod: true, hasServiceWorker: true, load })).toBe(false);
    expect(load).not.toHaveBeenCalled();
    expect(shouldRegister({ preview: true, prod: true, hasServiceWorker: true })).toBe(false);
  });

  it("registers in a production build on a browser that has service workers, and nowhere else", async () => {
    const registerSW = vi.fn(() => async () => {});
    const load = vi.fn(async () => ({ registerSW }));
    expect(await startServiceWorker({ preview: false, prod: true, hasServiceWorker: true, load })).toBe(true);
    expect(registerSW).toHaveBeenCalledTimes(1);
    expect(shouldRegister({ preview: false, prod: false, hasServiceWorker: true })).toBe(false);
    expect(shouldRegister({ preview: false, prod: true, hasServiceWorker: false })).toBe(false);
  });

  it("shows the Add to Home Screen hint on an iPhone, not on Android or once installed", () => {
    const nav = (ua: string, extra: object = {}) => ({ userAgent: ua, platform: "", maxTouchPoints: 5, ...extra }) as unknown as Navigator;
    expect(needsIosHint(nav("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1"))).toBe(true);
    expect(needsIosHint(nav("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)", { standalone: true }))).toBe(false);
    expect(needsIosHint(nav("Mozilla/5.0 (Linux; Android 15; Pixel 8) Chrome/131.0 Mobile Safari/537.36"))).toBe(false);
  });
});
