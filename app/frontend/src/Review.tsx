import { useMemo, useState } from "react";
import { api } from "./api";
import type { BatchResult, ReviewItem, ReviewResponse } from "./types";
import { naira } from "./money";
import { BATCHABLE, TYPE_LABEL } from "./review";
import { BatchBar } from "./BatchBar";
import { Card, Chip, Empty, message, useLoad } from "./ui";

const WHY: Record<ReviewItem["type"], string> = {
  sale: "A sale has no bank credit linked to it. A tax professional will ask where the naira went, and a link is the evidence.",
  debit: "This debit has no category, so we cannot tell if it is a business cost, personal spending or a transfer.",
  rate: "There is no CBN/NAFEM rate for this date, and the app will not guess one. Ask your administrator to load the rate, or load a disclosed substitute.",
  basis: "A sale used units that no purchase on record covers. The app does not assume a cost of zero. Add the missing purchase or import the exchange history.",
  balance: "The opening balance plus every movement we hold does not equal the bank statement. Open Balance proof to find the gap and record a reason.",
  rules: "The tax rules used here have not been confirmed by a tax professional.",
};

export function Review({ ws, role, toast, onChanged }: { ws: number; role: "owner" | "accountant"; toast: (m: string) => void; onChanged: () => void }) {
  const { data, error, reload } = useLoad(() => api.get<ReviewResponse>(`/workspaces/${ws}/review/`), [ws]);
  const [filter, setFilter] = useState<"all" | "block" | "warn">("all");
  const [chk, setChk] = useState<Record<string, boolean>>({});
  const [sel, setSel] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const items = data?.items ?? [];
  const list = useMemo(() => items.filter((i) => filter === "all" || (filter === "block" ? i.severity === "BLOCK" : i.severity === "WARN")), [items, filter]);
  const batchable = list.filter((i) => BATCHABLE.has(i.type));
  const allSel = batchable.length > 0 && batchable.every((i) => chk[i.id]);
  const picked = list.filter((i) => chk[i.id] && BATCHABLE.has(i.type));
  const cur = list.find((i) => i.id === sel) ?? list[0];
  const canAct = role === "owner";

  async function run(action: "link_exact" | "categorise", ids: number[]) {
    setBusy(true);
    try {
      const body = action === "categorise" ? { action, ids, note: "Categorised as business expense" } : { action, ids };
      if (action === "link_exact") {
        const r = await api.post<BatchResult>(`/workspaces/${ws}/review/batch/`, body);
        toast(`Linked ${r.linked} exact match${r.linked === 1 ? "" : "es"}.${r.left_for_review.length ? ` ${r.left_for_review.length} left in the queue for you to check.` : ""}`);
      } else {
        const r = await api.post<{ categorised: number }>(`/workspaces/${ws}/review/batch/`, body);
        toast(`Categorised ${r.categorised} debit${r.categorised === 1 ? "" : "s"} as business expense.`);
      }
      setChk({});
      reload();
      onChanged();
    } catch (e) {
      toast(message(e));
    } finally {
      setBusy(false);
    }
  }

  if (error) return <Card><div role="alert">{error}</div></Card>;
  if (!data) return <Card>Loading the review queue…</Card>;
  return (
    <>
      <Card>
        <div style={{ display: "flex", gap: 20, flexWrap: "wrap", alignItems: "center", justifyContent: "space-between" }}>
          <div>
            <div className="label">Naira still unexplained</div>
            <div className="big num">{naira(data.total_stake_ngn, 0)}</div>
            <div className="label">{items.length} item{items.length === 1 ? "" : "s"} left. Each transaction is counted once.</div>
          </div>
          <div className="seg" role="group" aria-label="Filter">
            {([["all", "All"], ["block", "Blocks pack"], ["warn", "Warnings"]] as const).map(([k, l]) => (
              <button key={k} aria-pressed={filter === k} onClick={() => setFilter(k)}>{l}</button>
            ))}
          </div>
        </div>
      </Card>
      {!cur ? (
        <Empty title="Nothing to review">Every flagged item is resolved. Open Sign-off to prepare the return.</Empty>
      ) : (
        <div className="rec">
          <ul className="queue" aria-label="Items to review">
            {canAct && batchable.length > 0 && (
              <li className="selrow">
                <label>
                  <input type="checkbox" checked={allSel} onChange={() => setChk(allSel ? {} : Object.fromEntries(batchable.map((i) => [i.id, true])))} />
                  Select all {batchable.length} that can be handled together
                </label>
              </li>
            )}
            {list.map((i) => (
              <li key={i.id} className="row">
                {canAct && BATCHABLE.has(i.type) ? (
                  <label className="pick">
                    <input type="checkbox" checked={!!chk[i.id]} onChange={() => setChk((c) => ({ ...c, [i.id]: !c[i.id] }))} aria-label={`Select ${TYPE_LABEL[i.type].toLowerCase()}: ${i.description || i.title}`} />
                  </label>
                ) : <span className="pick" />}
                <button className="item" aria-pressed={cur.id === i.id} onClick={() => setSel(i.id)}>
                  <span style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                    <b className="num">{i.stake ? naira(i.stake, 0) : "No amount"}</b>
                    <Chip t={i.severity === "BLOCK" ? "bad" : "warn"}>{i.severity === "BLOCK" ? "Blocks pack" : "Warning"}</Chip>
                  </span>
                  <span className="label">{TYPE_LABEL[i.type]} · {i.description || i.title}{i.when ? ` · ${i.when}` : ""}</span>
                </button>
              </li>
            ))}
          </ul>
          <Card>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 6 }}>
              <Chip t="gold">{TYPE_LABEL[cur.type]}</Chip>
              <Chip t={cur.severity === "BLOCK" ? "bad" : "warn"}>{cur.severity === "BLOCK" ? "Blocks the filing pack" : "Warning"}</Chip>
            </div>
            <h2>{cur.title}</h2>
            {cur.stake && <div className="label num">{cur.description} · {naira(cur.stake)}</div>}
            <h3 style={{ margin: "14px 0 4px" }}>Why this is flagged</h3>
            <p style={{ margin: 0 }}>{WHY[cur.type]}</p>
            {canAct && cur.type === "sale" && cur.tx != null && (
              <div style={{ marginTop: 12 }}>
                <button className="btn gold" disabled={busy} onClick={() => run("link_exact", [cur.tx as number])}>Link if there is one exact match</button>
              </div>
            )}
          </Card>
        </div>
      )}
      {canAct && picked.length > 0 && (
        <BatchBar picked={picked} busy={busy} onLinkExact={(ids) => run("link_exact", ids)} onCategorise={(ids) => run("categorise", ids)} onClear={() => setChk({})} />
      )}
    </>
  );
}
