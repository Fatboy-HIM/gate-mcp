import { describe, expect, it } from "vitest";
import type { ReviewItem } from "./types";
import { BATCHABLE, totalStake, whyRows } from "./review";

const item = (id: string, type: ReviewItem["type"], tx: number | null, stake: string | null): ReviewItem => ({
  id, type, severity: "WARN", tx, stake, when: null, title: id, description: id,
});

describe("totalStake", () => {
  it("counts a transaction once even when it has two flags", () => {
    const items = [item("sale:1", "sale", 1, "329220.00"), item("rate:1", "rate", 1, "329220.00"), item("sale:2", "sale", 2, "546000.00")];
    expect(totalStake(items)).toBe("875220.00");
  });
  it("takes the larger stake when flags disagree", () => {
    expect(totalStake([item("a", "sale", 1, "10.00"), item("b", "basis", 1, "25.50")])).toBe("25.50");
  });
  it("ignores items with no amount and sums items that have no transaction", () => {
    expect(totalStake([item("rules", "rules", null, null), item("balance:3", "balance", null, "1358.00"), item("balance:4", "balance", null, "2.00")])).toBe("1360.00");
  });
  it("is exact where floats are not", () => {
    expect(totalStake([item("a", "sale", 1, "0.10"), item("b", "sale", 2, "0.20")])).toBe("0.30");
  });
});

describe("whyRows", () => {
  it("marks later flags on the same transaction as already counted", () => {
    const rows = whyRows([item("sale:1", "sale", 1, "5.00"), item("rate:1", "rate", 1, "5.00"), item("sale:2", "sale", 2, "6.00")]);
    expect(rows.map((r) => r.duplicate)).toEqual([false, true, false]);
  });
});

describe("batchable kinds", () => {
  it("only offers sales and debits, never anything that needs judgement", () => {
    expect([...BATCHABLE].sort()).toEqual(["debit", "sale"]);
  });
});
