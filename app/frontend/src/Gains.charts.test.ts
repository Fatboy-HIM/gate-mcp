import { describe, expect, it } from "vitest";
import { gainSeries, oneCoinLine } from "./Gains";
import type { DisposalRow } from "./types";

const sale = (id: string, on: string, asset: string, gain: string, extra: Partial<DisposalRow> = {}): DisposalRow => ({
  id, asset, on, units: "1", rate: "1500.00", rate_date: on, rate_carried: false, proceeds_usd: "0", cost_usd: "0", gain_usd: "0",
  gain_ngn: gain, gross_ngn: "0", shortfall_units: "0", complete: true, uses: [], ...extra,
});

describe("gain charts", () => {
  it("adds each sale's naira gain by month and by coin, exactly, leaving out gifts and NFT creator sales", () => {
    const g = gainSeries([
      sale("a", "2026-03-04", "USDT", "6000.10"),
      sale("b", "2026-03-20", "BTC", "-2500.05"),
      sale("c", "2026-05-01", "USDT", "9400.00"),
      sale("d", "2026-05-02", "BTC", "100.00", { gift: true }),
      sale("e", "2026-06-02", "ART", "5000.00", { business_income: true, nft_role: "creator" }),
      sale("f", "2025-12-30", "USDT", "777.00"),
    ], 2026);
    expect(g.sales).toBe(3);
    expect(g.months).toHaveLength(12);
    expect(g.months[2]).toEqual({ label: "Mar", long: "March 2026", value: "3500.05" });
    expect(g.months[4]!.value).toBe("9400.00");
    expect(g.months[5]!.value).toBe("0.00");
    // Ranked from the largest gain to the largest loss, each with its number of sales.
    expect(g.assets).toEqual([{ label: "USDT", long: "USDT", value: "15400.10", sales: 2 }, { label: "BTC", long: "BTC", value: "-2500.05", sales: 1 }]);
    expect(g.total).toBe("12900.05");
  });

  it("says one coin's result in a sentence instead of drawing a one-bar chart", () => {
    const g = gainSeries([sale("a", "2026-02-01", "USDT", "10000.00"), sale("b", "2026-07-01", "USDT", "21800.00"), sale("c", "2026-08-01", "USDT", "0.00"), sale("d", "2026-09-01", "USDT", "0.00")], 2026);
    expect(g.assets).toHaveLength(1);
    expect(oneCoinLine(g.assets[0]!, 2026)).toBe("All of 2026's gain came from USDT: +₦31,800 over 4 sales.");
    expect(oneCoinLine({ label: "BTC", value: "-2500.05", sales: 1 }, 2026)).toBe("All of 2026's loss came from BTC: −₦2,500 over 1 sale.");
    expect(oneCoinLine({ label: "ETH", value: "0.00", sales: 2 }, 2026)).toBe("Every sale in 2026 was ETH, with no gain or loss over 2 sales.");
  });
});
