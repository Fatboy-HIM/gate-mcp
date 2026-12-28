import { describe, expect, it } from "vitest";
import { gainSeries } from "./Gains";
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
    expect(g.assets).toEqual([{ label: "BTC", long: "BTC", value: "-2500.05" }, { label: "USDT", long: "USDT", value: "15400.10" }]);
  });
});
