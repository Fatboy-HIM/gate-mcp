import { useState } from "react";
import type { ReviewItem } from "./types";
import { naira } from "./money";
import { TYPE_LABEL, totalStake, whyRows } from "./review";

interface Props {
  picked: ReviewItem[];
  busy?: boolean;
  onLinkExact: (txIds: number[]) => void;
  onCategorise: (txIds: number[]) => void;
  onClear: () => void;
}

/** Sticky bar for the items selected in the review queue. The matching rule itself lives on the server
 *  (taxengine.plan_exact_matches), so this component only says what it will ask for. */
export function BatchBar({ picked, busy, onLinkExact, onCategorise, onClear }: Props) {
  const [why, setWhy] = useState(false);
  const sales = picked.filter((i) => i.type === "sale" && i.tx != null);
  const debits = picked.filter((i) => i.type === "debit" && i.tx != null);
  const counts = [
    sales.length ? `${sales.length} unlinked sale${sales.length > 1 ? "s" : ""}` : "",
    debits.length ? `${debits.length} uncategorised debit${debits.length > 1 ? "s" : ""}` : "",
  ].filter(Boolean).join(", ");
  const rows = whyRows(picked);
  return (
    <div className="batch" role="region" aria-label="Actions for the selected items">
      <div style={{ flex: "1 1 220px", minWidth: 0 }}>
        <b className="num" style={{ fontSize: 18 }}>{naira(totalStake(picked), 0)}</b>
        <span style={{ color: "#cfcfcf" }}> across {picked.length} selected</span>
        <div style={{ fontSize: 12.5, color: "#cfcfcf" }}>
          {counts}.{" "}
          <button className="linkish" aria-expanded={why} onClick={() => setWhy((w) => !w)}>Why this total</button>
        </div>
      </div>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
        {sales.length > 0 && (
          <button className="btn gold" disabled={busy} onClick={() => onLinkExact(sales.map((i) => i.tx as number))}>
            Link exact matches
          </button>
        )}
        {debits.length > 0 && (
          <button className="btn" disabled={busy} onClick={() => onCategorise(debits.map((i) => i.tx as number))}>
            Mark {debits.length} as business expense
          </button>
        )}
        <button className="btn" onClick={onClear}>Clear selection</button>
      </div>
      {why && (
        <div className="why" role="region" aria-label="How the total is worked out">
          <b>How this total is worked out</b>
          <p className="label" style={{ margin: "4px 0 8px" }}>
            It adds the naira value of each selected transaction once. These are transaction amounts, not tax owed.
          </p>
          <table>
            <thead><tr><th>Item</th><th>Flag</th><th className="r">Counted</th></tr></thead>
            <tbody>
              {rows.map(({ item, duplicate }) => (
                <tr key={item.id}>
                  <td>{item.description || item.title}</td>
                  <td>{TYPE_LABEL[item.type]}</td>
                  <td className="r num">{duplicate ? "Already counted" : item.stake ? naira(item.stake, 0) : "No amount"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {sales.length > 0 && (
            <p className="label" style={{ margin: "8px 0 0" }}>
              “Link exact matches” links a sale only when exactly one unlinked bank credit has the same amount and arrives the same day or the next.
              Sales with an amount difference, or two close candidates, stay in the queue for you.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
