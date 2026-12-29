import { describe, expect, it } from "vitest";
import { runningTotal, sparkPoints } from "./charts";
import { breakdownRows, oneRowSentence, sharePct } from "./breakdown";
import { deadlineProgress } from "./Home";

const m = (month: string, money_in: string, money_out: string) => ({ month, money_in, money_out, net: "0.00" });

describe("running total", () => {
  it("adds money in less money out month by month, exactly, and can go below zero", () => {
    expect(runningTotal([
      m("2026-01", "1000.10", "250.05"),
      m("2026-02", "0.00", "900.10"),
      m("2026-03", "0.01", "0.00"),
      m("2026-04", "123456789.99", "0.01"),
    ])).toEqual([
      { month: "2026-01", total: "750.05" },
      { month: "2026-02", total: "-150.05" },
      { month: "2026-03", total: "-150.04" },
      { month: "2026-04", total: "123456639.94" },
    ]);
    // 0.1 + 0.2 style sums stay exact: thirty months of 0.10 in is 3.00, not 3.0000000000000004.
    expect(runningTotal(Array.from({ length: 30 }, (_, i) => m(`x${i}`, "0.10", "0.00"))).at(-1)!.total).toBe("3.00");
    expect(runningTotal([])).toEqual([]);
  });
});

describe("sparkline", () => {
  it("spreads the months across the width and scales between the series' own lowest and highest value", () => {
    expect(sparkPoints([0, 50, 100], 108, 40)).toEqual([[4, 36], [54, 20], [104, 4]]);
    // A flat series sits in the middle; one point or none draws nothing to connect.
    expect(sparkPoints([5, 5, 5], 100, 30).map((p) => p[1])).toEqual([15, 15, 15]);
    expect(sparkPoints([], 100, 30)).toEqual([]);
    // Negative months (a net loss) are inside the box too.
    const pts = sparkPoints([-200, 100, -50], 100, 32);
    expect(Math.max(...pts.map((p) => p[1]))).toBe(28);
    expect(Math.min(...pts.map((p) => p[1]))).toBe(4);
  });
});

describe("where the money came from and went", () => {
  const list = [
    { name: "Client income", amount_ngn: "22042938.00", count: 12 },
    { name: "Crypto sales", amount_ngn: "2967470.00", count: 3 },
    { name: "Not explained yet", amount_ngn: "1096494.00", count: 1 },
  ];
  it("keeps the server's order, gives each row its share, and links the rows that still need doing", () => {
    const rows = breakdownRows(list);
    expect(rows.map((r) => [r.name, r.kind, r.href])).toEqual([
      ["Client income", "plain", undefined],
      ["Crypto sales", "plain", undefined],
      ["Not explained yet", "open", "#review"],
    ]);
    expect(rows.map((r) => sharePct(r.share))).toEqual(["84%", "11%", "4.2%"]);
    const out = breakdownRows([{ name: "Rent", amount_ngn: "600.00", count: 1 }, { name: "No category yet", amount_ngn: "300.00", count: 2 }, { name: "Everything else", amount_ngn: "100.00", count: 4 }]);
    expect(out.map((r) => [r.kind, r.href, r.share])).toEqual([["plain", undefined, 60], ["uncat", "#transactions", 30], ["other", undefined, 10]]);
    expect(breakdownRows([])).toEqual([]);
    expect(breakdownRows([{ name: "Rent", amount_ngn: "0.00", count: 0 }])[0]!.share).toBe(0);
  });
  it("says a list of one row as a sentence", () => {
    const [one] = breakdownRows([{ name: "Crypto sales", amount_ngn: "11751964.00", count: 26 }]);
    expect(oneRowSentence(one!, "in", 2026)).toBe("All of the money that came in during 2026 came from one source: Crypto sales.");
    expect(oneRowSentence(breakdownRows([{ name: "Not explained yet", amount_ngn: "5.00", count: 1 }])[0]!, "in", 2026)).toBe("None of the money that came in during 2026 is explained yet.");
    expect(oneRowSentence(breakdownRows([{ name: "Rent", amount_ngn: "5.00", count: 1 }])[0]!, "out", 2026)).toBe("All of the money paid out in 2026 went to one category: Rent.");
  });
});

describe("return date countdown", () => {
  it("is the share of the stretch from 1 January of the tax year to the return date that has passed", () => {
    // 2026-01-01 to 2027-03-31 is 454 days; 92 left means 362 gone.
    expect(deadlineProgress(2026, "2027-03-31", 92)).toBe(79.7);
    expect(deadlineProgress(2026, "2027-03-31", 0)).toBe(100);
    expect(deadlineProgress(2026, "2027-03-31", -10)).toBe(100);
    expect(deadlineProgress(2026, "2027-03-31", 500)).toBe(0);
  });
});
