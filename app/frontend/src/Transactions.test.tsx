import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { filterTransactions, NO_FILTERS, shownTotals, Transactions } from "./Transactions";
import type { TransactionRow } from "./types";

const tx = (over: Partial<TransactionRow>): TransactionRow => ({
  id: 1, account: 1, occurred_on: "2026-01-05", kind: "bank_out", description: "", reference: "", asset: "", units: null, fiat_amount: null, usd_amount: null,
  fee_usd: "0.00", counter_asset: "", counter_units: null, category: null, label: "", source: "sample", source_ref: "", own_rate: null, off_platform: false,
  no_market_value: false, nft_role: "", connected_person: false, market_usd: null, fee_vat_usd: "0.00", ...over,
});
const ROWS = [
  tx({ id: 1, kind: "bank_out", occurred_on: "2026-01-05", description: "Rent share, studio space", fiat_amount: "-85000.00", label: "Rent" }),
  tx({ id: 2, kind: "bank_in", occurred_on: "2026-01-06", description: "Client payment, Bluebird Apps", reference: "GREY-0001", fiat_amount: "2212080.00", label: "Client income" }),
  tx({ id: 3, kind: "p2p_sale", account: 2, occurred_on: "2026-02-10", description: "Sold USDT to a buyer", asset: "USDT", units: "500.000000000000", fiat_amount: "754030.00" }),
  tx({ id: 4, kind: "bank_in", occurred_on: "2026-03-01", description: "Unknown transfer", fiat_amount: "1096494.00" }),
];

describe("filterTransactions", () => {
  it("searches the description, reference, category and amount", () => {
    const ids = (q: string) => filterTransactions(ROWS, { ...NO_FILTERS, q }).map((t) => t.id);
    expect(ids("bluebird")).toEqual([2]);
    expect(ids("GREY-0001")).toEqual([2]);
    expect(ids("rent")).toEqual([1]);
    expect(ids("85,000")).toEqual([1]);
    expect(ids("₦754030")).toEqual([3]);
  });

  it("filters by direction, account, kind and dates, and sorts by date or amount", () => {
    const ids = (f: Partial<typeof NO_FILTERS>) => filterTransactions(ROWS, { ...NO_FILTERS, ...f }).map((t) => t.id);
    expect(ids({})).toEqual([4, 3, 2, 1]);
    expect(ids({ direction: "in" })).toEqual([4, 2]);
    expect(ids({ direction: "out" })).toEqual([1]);
    expect(ids({ direction: "trades" })).toEqual([3]);
    expect(ids({ account: "2" })).toEqual([3]);
    expect(ids({ kind: "bank_in", sort: "oldest" })).toEqual([2, 4]);
    expect(ids({ from: "2026-01-06", to: "2026-02-28" })).toEqual([3, 2]);
    expect(ids({ sort: "largest" })).toEqual([2, 4, 3, 1]);
    expect(ids({ sort: "smallest" })).toEqual([1, 3, 4, 2]);
  });

  it("adds up what is shown exactly", () => {
    const t = shownTotals(ROWS);
    expect(t.in).toBe(330857400n);
    expect(t.out).toBe(8500000n);
    expect(t.trades).toBe(1);
  });
});

describe("Transactions screen", () => {
  beforeEach(() => {
    location.hash = "#transactions";
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      const body = url.includes("/transactions/") ? ROWS
        : url.includes("/accounts/") ? [{ id: 1, name: "Kuda (naira)", kind: "bank", opening_balance: "0.00", opening_as_of: null, archived: false, rows: 3 }, { id: 2, name: "Busha wallet", kind: "exchange", opening_balance: "0.00", opening_as_of: null, archived: false, rows: 1 }]
        : [];
      return new Response(JSON.stringify(body), { status: 200 });
    }));
  });
  afterEach(() => { vi.unstubAllGlobals(); location.hash = ""; });

  it("searches, filters by money in, and opens a record with every field and a link to the review queue", async () => {
    render(<Transactions ws={1} />);
    const list = await screen.findByRole("list", { name: "Transactions" });
    expect(within(list).getAllByRole("button")).toHaveLength(4);
    expect(screen.getByRole("status")).toHaveTextContent("4 records · in ₦3,308,574 · out ₦85,000 · 1 crypto record");

    await userEvent.type(screen.getByRole("searchbox", { name: "Search transactions" }), "transfer");
    expect(within(list).getAllByRole("button")).toHaveLength(1);
    expect(screen.getByRole("status")).toHaveTextContent("1 of 4 records");
    await userEvent.clear(screen.getByRole("searchbox", { name: "Search transactions" }));

    await userEvent.click(screen.getByRole("button", { name: "Money in" }));
    expect(within(screen.getByRole("list", { name: "Transactions" })).getAllByRole("button")).toHaveLength(2);

    await userEvent.click(screen.getByRole("button", { name: /Unknown transfer/ }));
    const detail = await screen.findByRole("region", { name: "Unknown transfer" });
    expect(detail).toHaveTextContent("Money came in");
    expect(detail).toHaveTextContent("Kuda (naira)");
    expect(detail).toHaveTextContent("₦1,096,494.00");
    expect(within(detail).getByRole("link", { name: "Open the review queue" })).toHaveAttribute("href", "#review");
  });
});
