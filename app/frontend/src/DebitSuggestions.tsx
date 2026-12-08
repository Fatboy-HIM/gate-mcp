import { useState } from "react";
import { api } from "./api";
import { naira } from "./money";
import type { DebitSuggestion } from "./types";
import { Card, formatDate, message, plural, useLoad } from "./ui";

/** Debits Cee Ledger can categorise with confidence: a bank charge, a move between your own accounts, payment for a crypto purchase. */
export function DebitSuggestions({ ws, toast, onChanged }: { ws: number; toast: (m: string) => void; onChanged: () => void }) {
  const { data, reload } = useLoad(() => api.get<DebitSuggestion[]>(`/workspaces/${ws}/debit-suggestions/`), [ws]);
  const [busy, setBusy] = useState(false);
  if (!data || data.length === 0) return null;

  async function apply(ids: number[]) {
    setBusy(true);
    try {
      const r = await api.post<{ applied: number }>(`/workspaces/${ws}/debit-suggestions/`, { ids });
      toast(`Categorised ${plural(r.applied, "debit")}.`);
      reload();
      onChanged();
    } catch (e) {
      toast(message(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <div className="stack">
        <div className="row wrap">
          <h2 className="grow">Suggested categories</h2>
          <button className="btn gold sm" disabled={busy} onClick={() => apply(data.map((d) => d.id))}>Accept all {data.length}</button>
        </div>
        <p className="label">Only debits where the evidence is clear are listed. Anything else stays in the Review queue for you to decide.</p>
        <ul className="plain">
          {data.map((d) => (
            <li key={d.id} className="row wrap">
              <span className="grow"><b>{d.label}</b>: {d.description || "No narration"}, {naira(d.amount)} on {formatDate(d.on)}.<br /><span className="label">{d.reason}</span></span>
              <button className="btn sm" disabled={busy} onClick={() => apply([d.id])}>Accept</button>
            </li>
          ))}
        </ul>
      </div>
    </Card>
  );
}
