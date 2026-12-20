import { deviceLabel } from "./SecurityPanel";
import { rulesLabel } from "./ui";

describe("plain labels", () => {
  it("names the browser and system from a user agent", () => {
    expect(deviceLabel("Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36")).toBe("Chrome on Android");
    expect(deviceLabel("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1")).toBe("Safari on iPhone or iPad");
    expect(deviceLabel("")).toBe("Unknown device");
  });
  it("turns the rules code into words and leaves unknown codes alone", () => {
    expect(rulesLabel("ng-pit-2026.12.08-proto")).toMatch(/^Nigerian personal income tax rules, 8 Dec 2026 version \(prototype\)$/);
    expect(rulesLabel("custom")).toBe("custom");
  });
});
