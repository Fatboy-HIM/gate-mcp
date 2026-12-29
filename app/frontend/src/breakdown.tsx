import { motion, useReducedMotion, type Variants } from "motion/react";
import { fromMinor, naira, sumMinor, toMinor } from "./money";
import { Icon } from "./layout";
import type { SummaryCategory } from "./types";
import { plural } from "./ui";

/*
 * "Where the money came from" and "Where the money went": a meter list (dataviz skill, choosing-a-form: several parts of
 * one whole, to be compared and ranked) rather than a pie or donut. One row per source or category, largest first as the
 * server sends them, "Everything else" last; the name on the left, the amount and its share on the right, and the bars on
 * one baseline so their lengths compare exactly. One hue per list; "Everything else" takes the de-emphasis grey and "Not
 * explained yet" the striped texture used in proof of funds, so neither reads as one more category. A list with one row
 * is a sentence and a figure, never a one-bar chart (the skill's anti-patterns).
 */

export type BreakdownKind = "plain" | "open" | "uncat" | "other";
export interface BreakdownRow { name: string; amount: string; count: number; share: number; kind: BreakdownKind; href?: string }

const KINDS: Record<string, { kind: BreakdownKind; href?: string }> = {
  "Not explained yet": { kind: "open", href: "#review" },
  "No category yet": { kind: "uncat", href: "#transactions" },
  "Everything else": { kind: "other" },
};

/** The rows of a breakdown with each one's share of the whole list (display only) and where its link goes, if anywhere. */
export function breakdownRows(list: SummaryCategory[]): BreakdownRow[] {
  const total = sumMinor(list.map((r) => r.amount_ngn));
  return list.map((r) => {
    const k = KINDS[r.name] ?? { kind: "plain" as const };
    const share = total > 0n ? Number((toMinor(r.amount_ngn) * 10000n) / total) / 100 : 0;
    return { name: r.name, amount: r.amount_ngn, count: r.count, share, kind: k.kind, href: k.href };
  });
}

/** "84%", "4.2%", "0.4%": whole percent from 10 up, one decimal below. */
export const sharePct = (n: number) => `${n >= 10 || n === 0 ? Math.round(n) : n.toFixed(1)}%`;

/** What a list of one row says instead of drawing one bar. */
export function oneRowSentence(r: BreakdownRow, direction: "in" | "out", year: number): string {
  if (direction === "in") {
    if (r.kind === "open") return `None of the money that came in during ${year} is explained yet.`;
    return `All of the money that came in during ${year} came from one source: ${r.name}.`;
  }
  if (r.kind === "uncat") return `None of the money paid out in ${year} has a category yet.`;
  return `All of the money paid out in ${year} went to one category: ${r.name}.`;
}

const card: Variants = {
  hidden: { opacity: 0, y: 10 },
  show: { opacity: 1, y: 0, transition: { duration: 0.28, ease: [0.22, 1, 0.36, 1] } },
};

const ACTION: Partial<Record<BreakdownKind, string>> = { open: "Explain them in the review queue", uncat: "Give them a category" };

export function Breakdown({ id, title, sub, direction, list, year }: { id: string; title: string; sub: string; direction: "in" | "out"; list: SummaryCategory[]; year: number }) {
  const rows = breakdownRows(list);
  const reduce = useReducedMotion();
  const unit = direction === "in" ? "credit" : "payment";
  const total = sumMinor(list.map((r) => r.amount_ngn));
  return (
    <motion.section className={"card breakdown-card " + direction} variants={card} aria-labelledby={id}>
      <div className="card-head">
        <div><h2 id={id}>{title}</h2><p className="label">{sub}</p></div>
      </div>
      {rows.length === 0 ? (
        <div className="breakdown-empty"><p className="label">{direction === "in" ? `Nothing came in during ${year}.` : `Nothing was paid out during ${year}.`}</p></div>
      ) : rows.length === 1 ? (
        <div className={"breakdown-one " + rows[0]!.kind}>
          <p>{oneRowSentence(rows[0]!, direction, year)}</p>
          <p className="breakdown-one-fig"><span className="fig">{naira(rows[0]!.amount, 0)}</span> <span className="label">across {plural(rows[0]!.count, unit)}</span></p>
          {rows[0]!.href && <a className="btn sm" href={rows[0]!.href}>{ACTION[rows[0]!.kind]}</a>}
        </div>
      ) : (
        <>
          <p className="breakdown-total"><span className="fig">{naira(fromMinor(total), 0)}</span> <span className="label">{direction === "in" ? "came in" : "went out"}, largest first</span></p>
          <ul className="meter-list">
            {rows.map((r, i) => {
              const inner = (
                <>
                  <span className="mr-name">
                    <b>{r.name}</b>
                    <small>{plural(r.count, unit)}{r.href ? <>{" · "}<span className="mr-go">{r.kind === "open" ? "explain" : "categorise"}<Icon name="next" size={14} /></span></> : null}</small>
                  </span>
                  <span className="mr-bar" aria-hidden="true">
                    <motion.span initial={reduce ? false : { scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: 0.3, delay: reduce ? 0 : Math.min(0.1, 0.02 * i), ease: [0.22, 1, 0.36, 1] }} style={{ width: `${Math.max(r.share, 0.6)}%` }} />
                  </span>
                  <span className="mr-amt num">{naira(r.amount, 0)}</span>
                  <span className="mr-share num">{sharePct(r.share)}</span>
                </>
              );
              return (
                <li key={r.name} className={"meter-row " + r.kind}>
                  {r.href ? <a href={r.href} className="mr-inner" aria-label={`${r.name}: ${naira(r.amount, 0)}, ${sharePct(r.share)}, ${plural(r.count, unit)}. ${ACTION[r.kind]}`}>{inner}</a> : <div className="mr-inner">{inner}</div>}
                </li>
              );
            })}
          </ul>
        </>
      )}
      {rows.length > 0 && (
        <p className="label breakdown-foot">
          <span>{plural(rows.reduce((n, r) => n + r.count, 0), unit)} in {year}</span>
          <a className="btn ghost sm" href="#transactions">See them in Transactions</a>
        </p>
      )}
    </motion.section>
  );
}
