import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

function serve(role: "owner" | "accountant", setup: string[] = []) {
  vi.stubGlobal("fetch", vi.fn((url: string) => {
    const path = url.replace(/^\/api/, "").split("?")[0]!;
    const json = (b: unknown, s = 200) => Promise.resolve(new Response(JSON.stringify(b), { status: s }));
    if (path === "/auth/me/") return json({ username: "ada", setup_needed: setup, workspaces: [{ id: 1, name: "Ada Ventures", role }] });
    if (path === "/workspaces/1/") return json({ id: 1, name: "Ada Ventures", role, method: "FIFO", method_locked: false, deduct_fees: false, carry_back_days: 0, first_dollar_year: 2026, other_income_ngn: "0.00", rules_reviewed: false, rulepack: "rules-1", signoff: { prepared_by: null, prepared_at: null, fingerprint: "", approved_by: null, approved_at: null, locked: false }, tax_id: "", taxpayer_type: "individual" });
    if (path === "/workspaces/1/review/") return json({ items: [], total_stake_ngn: "0.00" });
    if (path === "/workspaces/1/accounts/" || path === "/workspaces/1/balance-proof/") return json([]);
    if (path === "/security/") return json({ email: "", email_verified: false, phone: "", phone_verified: false, mfa: false, recovery_left: 0, required: { email: true, mfa: false, phone: false }, missing: setup, events: [] });
    return json({});
  }));
}

beforeEach(() => { location.hash = ""; });
afterEach(() => vi.unstubAllGlobals());

describe("App shell", () => {
  it("does not show the accountant desk to the owner", async () => {
    serve("owner");
    render(<App />);
    await screen.findByRole("link", { name: /Settings/ });
    expect(screen.queryByRole("link", { name: "Accountant desk" })).toBeNull();
  });

  it("shows the accountant desk to the accountant", async () => {
    serve("accountant");
    render(<App />);
    expect(await screen.findByRole("link", { name: "Accountant desk" })).toBeInTheDocument();
  });

  it("sends an owner who types the desk address back to the overview", async () => {
    location.hash = "#desk";
    serve("owner");
    render(<App />);
    expect(await screen.findByRole("heading", { level: 1, name: "Overview" })).toBeInTheDocument();
  });

  it("opens on the overview, with the steps in the order the work is done", async () => {
    serve("owner");
    render(<App />);
    expect(await screen.findByRole("heading", { level: 1, name: "Overview" })).toBeInTheDocument();
    const links = (await screen.findAllByRole("link")).map((a) => a.textContent);
    const order = ["Overview", "Import a statement", "Add a transaction", "Review queue", "Balance proof", "Sign-off"].map((l) => links.findIndex((t) => t === l));
    expect(order.every((i, n) => i >= 0 && (n === 0 || i > order[n - 1]!))).toBe(true);
    expect(await screen.findByRole("heading", { level: 2, name: "Bring in your bank statements" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add a bank account" })).toHaveAttribute("href", "#settings");
  });

  it("puts Year end between Sign-off and Gains in the navigation", async () => {
    serve("owner");
    render(<App />);
    await screen.findByRole("link", { name: "Year end" });
    const links = screen.getAllByRole("link").map((a) => a.textContent);
    const at = (l: string) => links.findIndex((t) => t === l);
    expect(at("Sign-off")).toBeLessThan(at("Year end"));
    expect(at("Year end")).toBeLessThan(at("Gains and tax"));
    expect(screen.getByRole("link", { name: "Year end" })).toHaveAttribute("href", "#yearend");
  });

  it("offers a skip link and keeps sign-out in reach", async () => {
    serve("owner");
    render(<App />);
    expect(await screen.findByRole("link", { name: "Skip to main content" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign out" })).toBeInTheDocument();
  });

  it("holds back the books until required setup is finished", async () => {
    serve("accountant", ["email", "mfa"]);
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Finish setting up your account" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Review queue" })).toBeNull();
  });

  it("opens the privacy notice without signing in", async () => {
    location.hash = "#privacy";
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response("{}", { status: 401 }))));
    render(<App />);
    expect(screen.getByRole("heading", { name: "Privacy notice" })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("link", { name: "Back to sign in" })).toBeInTheDocument());
  });
});
