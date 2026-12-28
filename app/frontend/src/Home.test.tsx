import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Home, taxCard } from "./Home";
import { summary } from "./test-fixtures";
import type { Summary, WorkspaceInfo } from "./types";

const info: WorkspaceInfo = {
  id: 1, name: "Amaka Eze Design Studio", role: "owner", tax_id: "", taxpayer_type: "individual", method: "FIFO", method_locked: false, deduct_fees: false,
  carry_back_days: 0, first_dollar_year: 2026, other_income_ngn: "16800000.00", rules_reviewed: false, rulepack: "rules-1", profile: "freelancer",
  signoff: { prepared_by: null, prepared_at: null, fingerprint: "", approved_by: null, approved_at: null, locked: false },
};

function serve(s: Summary) {
  const urls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    urls.push(url);
    const body = url.includes("/summary/") ? s
      : url.includes("/filing-checklist/") ? { year: 2026, deadline: "2027-03-31", days_left: 93, late: false, deadline_note: "", items: [] }
      : [];
    return new Response(JSON.stringify(body), { status: 200 });
  }));
  return urls;
}
afterEach(() => vi.unstubAllGlobals());

describe("Home", () => {
  it("shows the year's four figures and proof of funds from the summary", async () => {
    const urls = serve(summary());
    render(<Home ws={1} role="owner" info={info} count={3} blockers={1} rateGaps={2} />);
    const kpis = await screen.findByRole("region", { name: "The year 2026 in figures" });
    expect(within(kpis).getByText("₦26,106,902")).toBeInTheDocument();
    expect(within(kpis).getByText("₦1,782,000")).toBeInTheDocument();
    expect(within(kpis).getByText("₦24,324,902")).toBeInTheDocument();
    expect(within(kpis).getByText("₦2,964,678")).toBeInTheDocument();
    expect(within(kpis).getByText("Draft. On ₦16,800,000 other income from Settings plus crypto gains")).toBeInTheDocument();
    expect(within(kpis).getByText("Draft")).toBeInTheDocument();

    const proof = screen.getByRole("region", { name: "Proof of funds" });
    expect(proof).toHaveTextContent("95.8%");
    expect(proof).toHaveTextContent("₦25,010,408 of ₦26,106,902");
    expect(within(proof).getByText("Linked to a sale").closest("li")).toHaveTextContent("₦2,967,470");
    expect(within(proof).getByText("Given a category").closest("li")).toHaveTextContent("₦22,042,938");
    expect(within(proof).getByText("Not explained yet").closest("li")).toHaveTextContent("₦1,096,494");
    expect(proof).toHaveTextContent("A credit counts as explained once it is linked to the sale that produced it, given a category, or noted in the review queue.");
    expect(within(proof).getByRole("link", { name: "Explain the rest in the review queue" })).toHaveAttribute("href", "#review");

    const needs = screen.getByRole("region", { name: "What needs you" });
    expect(needs).toHaveTextContent("3 items to review");
    expect(needs).toHaveTextContent("2 dates without an official rate");
    expect(await within(needs).findByText("Return for 2026 due 31 Mar 2027")).toBeInTheDocument();

    const accounts = screen.getByRole("region", { name: "Accounts" });
    expect(accounts).toHaveTextContent("₦24,744,902");
    expect(accounts).toHaveTextContent("Agrees with statement");
    expect(screen.queryByRole("region", { name: "Holdings at cost" })).toBeNull();
    expect(urls.some((u) => u.endsWith("/summary/"))).toBe(true);
  });

  it("words the tax card for a company and for someone with no other income", async () => {
    serve(summary({ tax: { status: "company", estimate_ngn: null, other_income_ngn: "0.00" } }));
    const { unmount } = render(<Home ws={1} role="owner" info={info} count={0} blockers={0} />);
    const kpis = await screen.findByRole("region", { name: "The year 2026 in figures" });
    expect(within(kpis).getByText("Company tax is not estimated yet")).toBeInTheDocument();
    expect(within(kpis).getByText("Not estimated")).toBeInTheDocument();
    unmount();

    serve(summary({ tax: { status: "draft", estimate_ngn: "0.00", extra_from_gains_ngn: "0.00", other_income_ngn: "0.00" } }));
    render(<Home ws={1} role="owner" info={info} count={0} blockers={0} />);
    const k2 = await screen.findByRole("region", { name: "The year 2026 in figures" });
    expect(within(k2).getByText("Add your yearly income in Settings for a full estimate")).toBeInTheDocument();
    expect(within(k2).getByRole("link", { name: "Open Settings" })).toHaveAttribute("href", "#settings/workspace");
  });

  it("says why there is no estimate while the queue blocks it", () => {
    expect(taxCard({ status: "blocked" })).toEqual({ value: null, note: "Clear the review queue to see an estimate", link: { href: "#review", label: "Open the review queue" } });
  });

  it("shows holdings at cost, with the server's note, only when there are some", async () => {
    serve(summary({ holdings: [{ asset: "BTC", units: "0.007", cost_usd: "464.54" }] }));
    render(<Home ws={1} role="owner" info={info} count={0} blockers={0} />);
    const h = await screen.findByRole("region", { name: "Holdings at cost" });
    expect(h).toHaveTextContent("BTC");
    expect(h).toHaveTextContent("$464.54");
    expect(h).toHaveTextContent("At cost in US dollars, from your records. Cee Ledger has no live prices, so this is not today's market value.");
  });

  it("shows the chart's figures as a table and picks a month from the keyboard", async () => {
    serve(summary());
    render(<Home ws={1} role="owner" info={info} count={0} blockers={0} />);
    const chart = await screen.findByRole("region", { name: "Money in and out" });
    const select = within(chart).getByLabelText("Month") as HTMLSelectElement;
    expect(select.value).toBe("11");
    const { default: userEvent } = await import("@testing-library/user-event");
    await userEvent.selectOptions(select, "2");
    expect(within(chart).getByText("₦1,947,736")).toBeInTheDocument();
    await userEvent.click(within(chart).getByRole("button", { name: "Show as table" }));
    const table = within(chart).getByRole("table");
    expect(within(table).getByText("March 2026")).toBeInTheDocument();
    expect(within(table).getAllByText("₦26,106,902").length).toBeGreaterThan(0);
  });
});
