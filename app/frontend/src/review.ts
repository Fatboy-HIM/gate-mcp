import type { ReviewItem, ReviewType } from "./types";
import { fromMinor, toMinor } from "./money";

/** Item kinds that can be handled together. Documents, rules, balance breaks and missing purchases need a person. */
export const BATCHABLE: ReadonlySet<ReviewType> = new Set<ReviewType>(["sale", "debit"]);

export const TYPE_LABEL: Record<ReviewType, string> = {
  sale: "Unlinked sale",
  debit: "Uncategorised",
  rate: "Missing rate",
  basis: "Missing purchase",
  balance: "Balance break",
  rules: "Rules not confirmed",
  detail: "Needs detail",
  wht: "Withholding receipt",
};

const keyOf = (i: ReviewItem) => (i.tx != null ? `tx:${i.tx}` : `id:${i.id}`);

/** Adds each transaction once, however many flags it carries. This is the number the batch bar shows. */
export function totalStake(items: ReviewItem[]): string {
  const best = new Map<string, bigint>();
  for (const i of items) {
    if (!i.stake) continue;
    const v = toMinor(i.stake);
    const prev = best.get(keyOf(i));
    if (prev === undefined || v > prev) best.set(keyOf(i), v);
  }
  let t = 0n;
  best.forEach((v) => (t += v));
  return fromMinor(t);
}

/** Rows for the "why this total" panel: the first item for a transaction counts, later ones are marked. */
export function whyRows(items: ReviewItem[]): { item: ReviewItem; duplicate: boolean }[] {
  const seen = new Set<string>();
  return items.map((item) => {
    const duplicate = seen.has(keyOf(item));
    seen.add(keyOf(item));
    return { item, duplicate };
  });
}
