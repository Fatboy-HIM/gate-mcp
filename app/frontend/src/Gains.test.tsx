import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Gains, gapShort, gapWords, officialSource } from "./Gains";

const sale = {
  id: "tx5", asset: "USDT", on: "2026-11-10", units: "200.000000000000", rate: "1491.0000", rate_date: "2026-11-10", rate_carried: false,
  proceeds_usd: "210.60", cost_usd: "205.33", gain_usd: "5.27", gain_ngn: "7848.00", gross_ngn: "314000.00", shortfall_units: "0", complete: true, uses: [],
  rate_source: "CBN NFEM", rate_substitute: false, own_rate: "1570.00", own_rate_source: "stablecoin", rate_gap_ngn: "15800.00", description: "P2P sale to buyer",
};
const report = {
  method: "FIFO", taxpayer_type: "individual", blocked: false, missing_rates: [], problems: [], rulepack: "ng-pit-2026.12.08-proto", first_dollar_year: 2026,
  disposals: [sale], lineage: [], warnings: [], shortfall_units: "0", rate_gap_total_ngn: "15800.00",
  years: [{ year: 2026, gains_ngn: "7848.00", losses_ngn: "0.00", net_ngn: "7848.00", disposals: 1, loss_used_ngn: "0.00", loss_added_ngn: "0.00", loss_carried_ngn: "0.00",
            taxable_gain_ngn: "7848.00", tax_with_gain_ngn: "0.00", tax_without_gain_ngn: "0.00", extra_tax_ngn: "0.00", expected_wht_ngn: "0.00", balance_ngn: "0.00", before_start_year: false }],
};
afterEach(() => vi.unstubAllGlobals());

describe("Gains", () => {
  it("shows the official rate that the tax uses beside the rate the person actually got, and the gap", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(report), { status: 200 })));
    render(<Gains ws={1} />);
    const row = (await screen.findByText("P2P sale to buyer")).closest("tr")!;
    expect(within(row).getByText("₦1,491.00")).toBeInTheDocument();
    expect(within(row).getByText("₦1,570.00")).toBeInTheDocument();
    expect(within(row).getByText("Trade price")).toBeInTheDocument();
    expect(within(row).getByText("+₦15,800 vs official")).toBeInTheDocument();
    expect(screen.getByText("₦15,800.00 more")).toBeInTheDocument();
    // IFRIC, June 2019: a coin is not a foreign-currency item, so the gap on a coin sale is part of its gain, not an exchange difference
    const note = screen.getByText("₦15,800.00 more").closest("p")!;
    expect(note.textContent).toContain("already part of that sale's gain or loss");
    expect(note.textContent).not.toMatch(/Accountants call this an exchange difference/);
  });

  it("explains, rather than shows empty tables, when the books have no crypto", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ ...report, disposals: [], years: [], lineage: [] }), { status: 200 })));
    render(<Gains ws={1} />);
    expect(await screen.findByText("No crypto or investment sales in your books")).toBeInTheDocument();
  });

  it("shows reward income by year and each reward at the official rate on the day received", async () => {
    const withRewards = {
      ...report,
      years: [{ ...report.years[0], reward_income_ngn: "450000.00" }],
      rewards: [
        { tx: 9, on: "2026-06-05", asset: "ETH", units: "0.100000000000", usd: "300.00", description: "ETH staking", no_market_value: false,
          rate: "1500.0000", rate_date: "2026-06-05", rate_carried: false, income_ngn: "450000.00" },
        { tx: 10, on: "2026-07-01", asset: "XYZ", units: "500", usd: null, description: "Airdrop", no_market_value: true,
          rate: null, rate_date: null, rate_carried: false, income_ngn: "0.00" },
      ],
    };
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(withRewards), { status: 200 })));
    render(<Gains ws={1} />);
    const staking = (await screen.findByText("ETH staking")).closest("tr")!;
    expect(within(staking).getByText("₦1,500.00")).toBeInTheDocument();
    expect(within(staking).getByText("₦450,000.00")).toBeInTheDocument();
    const airdrop = screen.getByText("Airdrop").closest("tr")!;
    expect(within(airdrop).getByText("No market price")).toBeInTheDocument();
    expect(within(airdrop).getByText("Taxed in full when sold")).toBeInTheDocument();
    const year = screen.getAllByText("2026").map((n) => n.closest("tr")!).find((r) => r.querySelector('[data-label="Reward income"]'))!;
    expect(within(year).getByText("₦450,000.00")).toBeInTheDocument();
  });

  it("marks direct trades as self-reported and totals them by year", async () => {
    const direct = {
      ...report,
      disposals: [{ ...sale, off_platform: true }],
      self_reported: [{ year: 2026, sales: 1, proceeds_ngn: "314000.00", gain_ngn: "7848.00", purchases: 2, paid_ngn: "120000.00" }],
    };
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(direct), { status: 200 })));
    render(<Gains ws={1} />);
    const row = (await screen.findByText("P2P sale to buyer")).closest("tr")!;
    expect(within(row).getByText("Self-reported")).toBeInTheDocument();
    const section = screen.getByRole("heading", { name: "Trades you report yourself" }).closest("section")!;
    expect(within(section).getByText("₦314,000.00")).toBeInTheDocument();
    expect(within(section).getByText("₦120,000.00")).toBeInTheDocument();
  });

  it("words rate sources and gaps plainly", () => {
    expect(officialSource({ ...sale, rate_carried: true, rate_date: "2026-11-07" })).toBe("CBN, from 7 Nov 2026");
    expect(officialSource({ ...sale, rate_substitute: true })).toBe("Substitute rate");
    expect(gapShort("-1200.50")).toBe("−₦1,201");
    expect(gapWords("-1200.50")).toBe("₦1,200.50 less");
  });
});
