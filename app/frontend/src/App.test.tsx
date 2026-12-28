import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { resetWidth, setWidth } from "./test-width";
import { summary } from "./test-fixtures";

function serve(role: "owner" | "accountant", setup: string[] = []) {
  vi.stubGlobal("fetch", vi.fn((url: string) => {
    const path = url.replace(/^\/api/, "").split("?")[0]!;
    const json = (b: unknown, s = 200) => Promise.resolve(new Response(JSON.stringify(b), { status: s }));
    if (path === "/auth/me/") return json({ username: "ada", setup_needed: setup, workspaces: [{ id: 1, name: "Ada Ventures", role }] });
    if (path === "/workspaces/1/") return json({ id: 1, name: "Ada Ventures", role, method: "FIFO", method_locked: false, deduct_fees: false, carry_back_days: 0, first_dollar_year: 2026, other_income_ngn: "0.00", rules_reviewed: false, rulepack: "rules-1", signoff: { prepared_by: null, prepared_at: null, fingerprint: "", approved_by: null, approved_at: null, locked: false }, tax_id: "", taxpayer_type: "individual" });
    if (path === "/workspaces/1/review/") return json({ items: [], total_stake_ngn: "0.00" });
    if (path === "/workspaces/1/accounts/" || path === "/workspaces/1/balance-proof/") return json([]);
    if (path === "/workspaces/1/summary/") return json(summary());
    if (path === "/security/") return json({ email: "", email_verified: false, phone: "", phone_verified: false, mfa: false, recovery_left: 0, required: { email: true, mfa: false, phone: false }, missing: setup, events: [] });
    return json({});
  }));
}

beforeEach(() => { location.hash = ""; });
afterEach(() => { vi.unstubAllGlobals(); resetWidth(); sessionStorage.clear(); });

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

  it("sends an owner who types the desk address back to Home", async () => {
    location.hash = "#desk";
    serve("owner");
    render(<App />);
    expect(await screen.findByRole("heading", { level: 1, name: "Home" })).toBeInTheDocument();
  });

  it("opens on Home, with the steps in the order the work is done", async () => {
    serve("owner");
    render(<App />);
    expect(await screen.findByRole("heading", { level: 1, name: "Home" })).toBeInTheDocument();
    const links = (await screen.findAllByRole("link")).map((a) => a.textContent);
    const order = ["Home", "Transactions", "Import a statement", "Add a transaction", "Review queue", "Balance proof", "Sign-off"].map((l) => links.findIndex((t) => t === l));
    expect(order.every((i, n) => i >= 0 && (n === 0 || i > order[n - 1]!))).toBe(true);
    expect(await screen.findByRole("heading", { level: 2, name: "From statements to a signed-off pack" })).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Steps to a filing pack" })).toHaveTextContent("No bank account yet");
    expect(screen.getByRole("link", { name: "Add a bank account" })).toHaveAttribute("href", "#settings/accounts");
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

  it("on a phone, shows five destinations in a bottom bar and the pages of a destination one tap further", async () => {
    setWidth(390);
    serve("owner");
    render(<App />);
    await screen.findByRole("heading", { level: 1, name: "Home" });
    const bar = screen.getByRole("navigation", { name: "Main" });
    expect(bar).toHaveClass("navbar");
    expect(within(bar).getAllByRole("link").map((a) => a.textContent)).toEqual(["Home", "Review", "Books", "Reports", "More"]);
    expect(within(bar).getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");
    expect(within(bar).getByRole("link", { name: "Books" })).toHaveAttribute("href", "#import");
    location.hash = "#import";
    expect(await screen.findByRole("heading", { level: 1, name: "Import a statement" })).toBeInTheDocument();
    const pages = screen.getByRole("navigation", { name: "Books pages" });
    expect(within(pages).getAllByRole("link").map((a) => a.textContent)).toEqual(["Transactions", "Import", "Add", "Balance proof", "Sign-off", "Year end"]);
    expect(within(bar).getByRole("link", { name: "Books" })).toHaveAttribute("aria-current", "page");
    // Sign-out and the privacy notice stay in reach, in the account menu of the top app bar.
    await userEvent.click(screen.getByRole("button", { name: "Your account, ada" }));
    expect(screen.getByRole("button", { name: "Sign out" })).toBeInTheDocument();
    // The theme can be switched from the account menu, and the choice goes on <html>.
    const theme = screen.getByRole("group", { name: "Theme" });
    await userEvent.click(within(theme).getByRole("button", { name: /Dark/ }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(within(theme).getByRole("button", { name: /Dark/ })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(within(theme).getByRole("button", { name: /Light/ }));
    expect(document.documentElement.dataset.theme).toBe("light");
  });

  it("uses an 80 px navigation rail with the same destinations on a medium window", async () => {
    setWidth(700);
    serve("accountant");
    render(<App />);
    await screen.findByRole("heading", { level: 1, name: "Home" });
    const rail = screen.getByRole("navigation", { name: "Main" });
    expect(rail).toHaveClass("navrail");
    expect(within(rail).getByRole("link", { name: "More" })).toHaveAttribute("href", "#desk");
  });

  it("switches between workspaces, remembers the choice for the session and loads the other books", async () => {
    const urls: string[] = [];
    vi.stubGlobal("fetch", vi.fn((url: string) => {
      urls.push(url);
      const path = url.replace(/^\/api/, "").split("?")[0]!;
      const json = (b: unknown) => Promise.resolve(new Response(JSON.stringify(b), { status: 200 }));
      const ws = (id: number, name: string, role: string) => ({ id, name, role, method: "FIFO", method_locked: false, deduct_fees: false, carry_back_days: 0, first_dollar_year: 2026, other_income_ngn: "0.00", rules_reviewed: false, rulepack: "rules-1", signoff: { prepared_by: null, prepared_at: null, fingerprint: "", approved_by: null, approved_at: null, locked: false }, tax_id: "", taxpayer_type: "individual", profile: "" });
      if (path === "/auth/me/") return json({ username: "tunde", setup_needed: [], workspaces: [
        { id: 1, name: "Ada Ventures", role: "accountant", profile: "business" },
        { id: 2, name: "Bisi Okafor", role: "accountant", profile: "freelancer" },
      ] });
      if (path === "/workspaces/1/") return json(ws(1, "Ada Ventures", "accountant"));
      if (path === "/workspaces/2/") return json(ws(2, "Bisi Okafor", "accountant"));
      if (path.endsWith("/review/")) return json({ items: [], total_stake_ngn: "0.00" });
      if (path.endsWith("/accounts/") || path.endsWith("/balance-proof/")) return json([]);
      if (path.endsWith("/summary/")) return json(summary());
      return json({});
    }));
    render(<App />);
    const button = await screen.findByRole("button", { name: /Books open: Ada Ventures, Accountant · Small business/ });
    await userEvent.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("button", { name: /Ada Ventures/, current: true })).toBeInTheDocument();
    const other = screen.getByRole("button", { name: /Bisi Okafor/ });
    expect(other).toHaveTextContent("Accountant · Freelancer or remote worker");
    await userEvent.click(other);
    expect(await screen.findByRole("button", { name: /Books open: Bisi Okafor/ })).toBeInTheDocument();
    expect(urls).toContain("/api/workspaces/2/");
    expect(sessionStorage.getItem("cee-ledger-workspace")).toBe("2");
    expect(screen.getByText("Opened Bisi Okafor.")).toBeInTheDocument();
  });
});
