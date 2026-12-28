import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { bookSteps, Home } from "./Home";
import { summary } from "./test-fixtures";
import { quickLinks, TWO_RATES_NOTE } from "./profile";
import type { WorkspaceInfo } from "./types";

const info = (profile: WorkspaceInfo["profile"] = ""): WorkspaceInfo => ({
  id: 1, name: "Ada Ventures", role: "owner", tax_id: "", taxpayer_type: "individual", method: "FIFO", method_locked: false, deduct_fees: false,
  carry_back_days: 0, first_dollar_year: 2026, other_income_ngn: "0.00", rules_reviewed: false, rulepack: "rules-1", profile,
  signoff: { prepared_by: null, prepared_at: null, fingerprint: "", approved_by: null, approved_at: null, locked: false },
});

function mock() {
  const patches: { url: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === "PATCH") { patches.push({ url, body: JSON.parse(String(init.body)) }); return new Response("{}", { status: 200 }); }
    if (url.includes("/filing-checklist/")) return new Response(JSON.stringify({ year: 2026, deadline: "2027-03-31", days_left: 93, late: false, deadline_note: "", items: [] }), { status: 200 });
    if (url.includes("/summary/")) return new Response(JSON.stringify(summary()), { status: 200 });
    return new Response("[]", { status: 200 });
  }));
  return patches;
}

beforeEach(() => localStorage.clear());
afterEach(() => vi.unstubAllGlobals());

describe("Who are these books for", () => {
  it("asks a new owner once, saves only the profile, and can be skipped", async () => {
    const patches = mock();
    const changed = vi.fn();
    const { unmount } = render(<Home ws={1} role="owner" info={info()} count={0} blockers={0} onProfileChanged={changed} />);
    expect(await screen.findByRole("group", { name: "Who are these books for?" })).toBeInTheDocument();
    const save = screen.getByRole("button", { name: "Save" });
    expect(save).toBeDisabled();
    await userEvent.click(screen.getByRole("radio", { name: /Freelancer or remote worker/ }));
    await userEvent.click(save);
    await waitFor(() => expect(changed).toHaveBeenCalled());
    expect(patches).toEqual([{ url: "/api/workspaces/1/", body: { profile: "freelancer" } }]);
    unmount();

    render(<Home ws={1} role="owner" info={info()} count={0} blockers={0} />);
    await userEvent.click(await screen.findByRole("button", { name: "Skip for now" }));
    expect(screen.queryByRole("group", { name: "Who are these books for?" })).toBeNull();
    expect(localStorage.getItem("cee-ledger-profile-skip-1")).toBe("1");
  });

  it("is not asked of an accountant, or once a profile is chosen", async () => {
    mock();
    const { unmount } = render(<Home ws={1} role="accountant" info={info()} count={0} blockers={0} />);
    await screen.findByRole("heading", { name: "From statements to a signed-off pack" });
    expect(screen.queryByRole("group", { name: "Who are these books for?" })).toBeNull();
    unmount();
    render(<Home ws={1} role="owner" info={info("trader")} count={0} blockers={0} />);
    await screen.findByRole("heading", { name: "From statements to a signed-off pack" });
    expect(screen.queryByRole("group", { name: "Who are these books for?" })).toBeNull();
  });

  it("lists the return date from the server and the open items under What needs you", async () => {
    mock();
    render(<Home ws={1} role="owner" info={info("business")} count={2} blockers={1} />);
    const needs = await screen.findByRole("region", { name: "What needs you" });
    expect(await screen.findByRole("link", { name: /Return for 2026 due 31 Mar 2027/ })).toHaveAttribute("href", "#yearend");
    expect(needs).toHaveTextContent("2 items to review");
    expect(needs).toHaveTextContent("1 blocking the filing pack");
  });

  it("words the first step and the review step for who the books are for, and changes nothing else", () => {
    const base = { role: "owner" as const, count: 3, blockers: 1, accounts: [], proof: [] };
    const plain = bookSteps({ ...base, info: info() });
    const trader = bookSteps({ ...base, info: info("trader") });
    const business = bookSteps({ ...base, info: info("business") });
    const freelancer = bookSteps({ ...base, info: info("freelancer") });
    expect(freelancer[0]!.detail).toMatch(/^Import the account your clients pay into/);
    expect(business[0]!.action?.label).toBe("Add each business bank account");
    expect(trader[1]!.detail).toMatch(/^Match each sale to the bank credit it produced/);
    // Same steps, same states and same statuses whatever the profile.
    for (const s of [trader, business, freelancer]) {
      expect(s.map((x) => [x.key, x.state, x.status])).toEqual(plain.map((x) => [x.key, x.state, x.status]));
    }
  });

  it("orders the other places by profile, keeps owner-only links from accountants, and uses the existing two-rates words", () => {
    expect(quickLinks("", "owner").map((l) => l.title)).toEqual(["Add a transaction", "Gains and tax", "Exchange rates", "Audit trail"]);
    expect(quickLinks("business", "owner")[0]!.title).toBe("Year end");
    expect(quickLinks("trader", "accountant").map((l) => l.href)).not.toContain("#add");
    expect(quickLinks("multicurrency", "owner").find((l) => l.href === "#rates")!.text).toBe(TWO_RATES_NOTE);
    expect(TWO_RATES_NOTE).toContain("It is shown beside the official CBN rate. Tax always uses the official rate.");
  });
});
