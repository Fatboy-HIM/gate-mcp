import type { Summary } from "./types";

/** A Home summary in the shape GET /workspaces/<id>/summary/ sends, for tests. Override any part. */
export function summary(over: Partial<Summary> = {}): Summary {
  const months = Array.from({ length: 12 }, (_, i) => ({
    month: `2026-${String(i + 1).padStart(2, "0")}`,
    money_in: i === 2 ? "2096236.00" : "1000000.00", money_out: "148500.00", net: i === 2 ? "1947736.00" : "851500.00",
  }));
  return {
    year: 2026, years: [2026],
    totals: { money_in: "26106902.00", money_out: "1782000.00", net: "24324902.00", rows: 52 },
    months,
    money_in_by: [
      { name: "Client income", amount_ngn: "22042938.00", count: 12 },
      { name: "Crypto sales", amount_ngn: "2967470.00", count: 3 },
      { name: "Not explained yet", amount_ngn: "1096494.00", count: 1 },
    ],
    money_out_by: [
      { name: "Rent", amount_ngn: "1020000.00", count: 12 },
      { name: "Software", amount_ngn: "385000.00", count: 10 },
      { name: "No category yet", amount_ngn: "100000.00", count: 2 },
      { name: "Everything else", amount_ngn: "277000.00", count: 9 },
    ],
    proof: {
      credits_ngn: "26106902.00", explained_ngn: "25010408.00", unexplained_ngn: "1096494.00", credits: 16, explained: 15, unexplained: 1, percent: "95.8",
      by: { linked_to_sale: "2967470.00", categorised: "22042938.00", noted_in_review: "0.00" },
      rule: "A credit counts as explained once it is linked to the sale that produced it, given a category, or noted in the review queue.",
    },
    accounts: [
      { id: 1, name: "Kuda (naira)", kind: "bank", platform: "", balance_ngn: "24744902.00", as_of: "2026-12-21", state: "agrees" },
      { id: 2, name: "Busha wallet", kind: "exchange", platform: "busha", balance_ngn: null, as_of: null, state: null },
    ],
    holdings: [], holdings_note: "At cost in US dollars, from your records. Cee Ledger has no live prices, so this is not today's market value.",
    tax: { status: "draft", estimate_ngn: "2964678.00", extra_from_gains_ngn: "6678.00", other_income_ngn: "16800000.00" },
    ...over,
  };
}
