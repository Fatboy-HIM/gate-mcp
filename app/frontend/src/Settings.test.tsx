import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Settings } from "./Settings";
import { resetWidth, setWidth } from "./test-width";
import type { WorkspaceInfo } from "./types";

const info: WorkspaceInfo = {
  id: 1, name: "Ada Ventures", role: "owner", tax_id: "", taxpayer_type: "individual", method: "FIFO", method_locked: false, deduct_fees: false,
  carry_back_days: 0, first_dollar_year: 2026, other_income_ngn: "0.00", rules_reviewed: false, rulepack: "rules-1",
  signoff: { prepared_by: null, prepared_at: null, fingerprint: "", approved_by: null, approved_at: null, locked: false },
};
const props = { ws: 1, info, toast: () => {}, onChanged: () => {}, onSecurityChanged: () => {} };

beforeEach(() => {
  history.replaceState(null, "", "#settings");
  const security = {
    email: { address: "ada@example.com", verified: true }, phone: { number: "", verified: false, available: false },
    mfa: { enabled: false, recovery_left: 0 }, required: { email: true, phone: false, mfa: false }, missing: [], password_changed_at: null, events: [],
  };
  vi.stubGlobal("fetch", vi.fn(async (url: string) => new Response(JSON.stringify(url.endsWith("/security/") ? security : {}), { status: 200 })));
});
afterEach(() => { vi.unstubAllGlobals(); resetWidth(); });

describe("Settings as list-detail", () => {
  it("shows the sections and the open one side by side when both panes fit, marking it in the list", async () => {
    render(<Settings {...props} role="owner" />);
    expect(screen.getByRole("heading", { level: 2, name: "Your account" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("link", { name: /Display/ }));
    expect(screen.getByRole("heading", { level: 2, name: "Display" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Display/ })).toHaveAttribute("aria-current", "true");
    expect(screen.queryByRole("button", { name: "All settings" })).toBeNull();
    expect(location.hash).toBe("#settings/display");
  });

  it("on a phone shows the list, then one section with a Back button", async () => {
    setWidth(390);
    render(<Settings {...props} role="owner" />);
    expect(screen.queryByRole("heading", { level: 2 })).toBeNull();
    await userEvent.click(screen.getByRole("link", { name: /Display/ }));
    expect(screen.getByRole("heading", { level: 2, name: "Display" })).toHaveFocus();
    expect(screen.queryByRole("navigation", { name: "Settings sections" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "All settings" }));
    await waitFor(() => expect(screen.getByRole("link", { name: /Display/ })).toHaveFocus());
  });

  it("opens a section from the address, and hides Who has access from an accountant", () => {
    history.replaceState(null, "", "#settings/display");
    const { unmount } = render(<Settings {...props} role="owner" />);
    expect(screen.getByRole("heading", { level: 2, name: "Display" })).toBeInTheDocument();
    unmount();
    render(<Settings {...props} role="accountant" />);
    expect(screen.queryByRole("link", { name: /Who has access/ })).toBeNull();
  });
});
