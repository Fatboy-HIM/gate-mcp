import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Gains, gapShort, gapWords, officialSource, saleMarks } from "./Gains";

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

  it("shows the 1% expected apart from the credit backed by receipts, and says when receipts are missing", async () => {
    const withWht = {
      ...report,
      years: [{ ...report.years[0], expected_wht_ngn: "12240.00", claimable_wht_ngn: "3140.00", wht_missing_proof: 1, balance_ngn: "-3140.00",
                wht_check: { expected_ngn: "12240.00", reported_ngn: "3140.00", difference_ngn: "-9100.00", state: "platform_withheld_less" } }],
      disposals: [{ ...sale, category: 1, expected_wht_ngn: "3140.00", wht_missing_proof: false,
                    wht_receipt: { id: 1, tx: 5, receipt_number: "R1", receipt_date: "2026-12-01", payer_name: "Quidax", payer_tin: "1", period: "", amount_ngn: "3140.00", remitted_on: null, kept_at: "", by: "ada", at: "" } }],
    };
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(withWht), { status: 200 })));
    render(<Gains ws={1} />);
    const year = (await screen.findAllByText("2026")).map((n) => n.closest("tr")!).find((r) => r.querySelector('[data-label="Credit with receipts"]'))!;
    expect(within(year).getByText("₦12,240.00")).toBeInTheDocument();
    expect(within(year.querySelector('[data-label="Credit with receipts"]') as HTMLElement).getByText("₦3,140.00")).toBeInTheDocument();
    expect(within(year).getByText("1 receipt missing")).toBeInTheDocument();
    expect(within(year).getByText("₦3,140.00 refundable")).toBeInTheDocument();
    expect(screen.getByText(/2026: 1 sale with 1% expected has no withholding receipt/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open Year end" })).toHaveAttribute("href", "#yearend");
    const row = screen.getByText("P2P sale to buyer").closest("tr")!;
    expect(within(row).getByText("Receipt held")).toBeInTheDocument();
  });

  it("reads a gift as not taxed, marks connected-person and NFT sales, and lists gifts and the VAT inside fees", async () => {
    const quidax = { name: "Quidax", status: "registered", status_label: "Registered with SEC Nigeria", since: "2026-12-10", source: "SEC statement", checked_on: "2026-12-28" };
    const rich = {
      ...report,
      disposals: [
        { ...sale, id: "tx7", description: "Gift to my sister", gift: true, gain_usd: "0", gain_ngn: "0.00", proceeds_usd: "0", rate: "0" },
        { ...sale, id: "tx8", description: "Sold to my brother", connected_person: true, valued_at_market: true, platform: quidax },
        { ...sale, id: "tx9", description: "My artwork", nft_role: "creator", business_income: true },
      ],
      gifts: [
        { tx: 7, on: "2026-10-01", kind: "gift_out", asset: "USDT", units: "50", cost_usd: null, description: "Gift to my sister" },
        { tx: 11, on: "2026-09-01", kind: "gift_in", asset: "ETH", units: "0.5", cost_usd: null, description: "From my uncle" },
      ],
      fees: [{ year: 2026, fees_usd: "25.00", vat_usd: "1.40", fees: 3, fees_without_vat_figure: 2 }],
    };
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(rich), { status: 200 })));
    render(<Gains ws={1} />);
    const bySale = (await screen.findByRole("heading", { name: "Each sale" })).closest("section")!;
    const gift = within(bySale).getByText("Gift to my sister").closest("tr")!;
    expect(within(gift).getByText("Gift, not taxed")).toBeInTheDocument();
    const connected = within(bySale).getByText("Sold to my brother").closest("tr")!;
    expect(within(connected).getByText("Connected person, valued at market")).toBeInTheDocument();
    expect(within(connected).getByText("SEC registered")).toBeInTheDocument();
    expect(within(within(bySale).getByText("My artwork").closest("tr")!).getByText("NFT creator: business income")).toBeInTheDocument();
    const gifts = screen.getByRole("heading", { name: "Gifts" }).closest("section")!;
    expect(within(within(gifts).getByText("From my uncle").closest("tr")!).getByText("Cost needed")).toBeInTheDocument();
    const fees = screen.getByRole("heading", { name: "VAT inside platform fees" }).closest("section")!;
    expect(within(fees).getByText("$1.40")).toBeInTheDocument();
    expect(within(fees).getByText(/never works it out/)).toBeInTheDocument();
    expect(saleMarks({ ...sale, connected_person: true, valued_at_market: false } as never)).toEqual(["Connected person"]);
  });
});
