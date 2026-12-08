import { useState } from "react";
import { api } from "./api";
import type { ProofRow, Role } from "./types";
import { naira } from "./money";
import { Card, Chip, message, useLoad } from "./ui";

const REASONS = [
  "A bank charge is missing from the imported file",
  "A transaction is missing from the imported file",
  "An item is pending and not on the statement yet",
  "The statement is for a different date",
  "Something else (explain in the note)",
];
const OTHER = REASONS[REASONS.length - 1];

export function BalanceProof({ ws, role, toast, onChanged }: { ws: number; role: Role; toast: (m: string) => void; onChanged: () => void }) {
  const { data, error, reload } = useLoad(() => api.get<ProofRow[]>(`/workspaces/${ws}/balance-proof/`), [ws]);
  const [open, setOpen] = useState<number | null>(null);
  const [stmt, setStmt] = useState("");
  const [reason, setReason] = useState(REASONS[0] as string);
  const [note, setNote] = useState("");

  async function act(label: string, fn: () => Promise<unknown>) {
    try {
      await fn();
      toast(label);
      reload();
      onChanged();
    } catch (e) {
      toast(message(e));
    }
  }

  if (error) return <Card><div role="alert">{error}</div></Card>;
  if (!data) return <Card>Loading balances…</Card>;
  const tested = data.filter((r) => r.proof);
  const ready = tested.filter((r) => r.proof!.state !== "differs" && r.attested !== "attested");
  return (
    <>
      <div className="note">
        <b>What this proves.</b> If the opening balance plus every movement we hold equals the bank statement, nothing is missing or doubled for that account.
        It does not prove each line is correct. Crypto wallets are not tested here yet.
      </div>
      <div className="tablewrap">
        <table>
          <thead><tr><th>Account</th><th className="r">Opening</th><th className="r">In</th><th className="r">Out</th><th className="r">We expect</th><th className="r">Statement</th><th className="r">Difference</th><th>Result</th><th>Accountant</th></tr></thead>
          <tbody>
            {data.map((r) => (
              <FragmentRow key={r.account} r={r} open={open === r.account} onToggle={() => setOpen(open === r.account ? null : r.account)}>
                {r.proof && (
                  <div style={{ display: "grid", gap: 12 }}>
                    {r.proof.state === "differs" && role !== "owner" && <p style={{ margin: 0 }}>The owner enters the statement balance. Record a reason below if the difference is understood.</p>}
                    {role === "owner" && (
                      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "end" }}>
                        <div>
                          <label className="label" htmlFor={`st-${r.account}`} style={{ display: "block" }}>Closing balance on the statement (₦)</label>
                          <input id={`st-${r.account}`} className="field num" inputMode="decimal" placeholder={r.proof.statement} value={stmt} onChange={(e) => setStmt(e.target.value)} />
                        </div>
                        <button className="btn" onClick={() => act("Statement balance updated. Earlier attestations no longer count.", () => api.post(`/workspaces/${ws}/balance-proof/statement/`, { account: r.account, as_of: r.as_of, closing: stmt.trim() }).then(() => setStmt("")))}>Update statement balance</button>
                      </div>
                    )}
                    {r.proof.state === "differs" && (
                      <div style={{ display: "grid", gap: 8, maxWidth: 520 }}>
                        <label className="label" htmlFor="why-sel">Reason</label>
                        <select id="why-sel" className="field" value={reason} onChange={(e) => setReason(e.target.value)}>{REASONS.map((x) => <option key={x}>{x}</option>)}</select>
                        <label className="label" htmlFor="why-note">Note{reason === OTHER ? " (required)" : " (optional)"}</label>
                        <input id="why-note" className="field" value={note} onChange={(e) => setNote(e.target.value)} />
                        <div><button className="btn gold" disabled={reason === OTHER && note.trim().length < 5} onClick={() => act("Reason recorded. The difference stays visible until the books agree.", () => api.post(`/workspaces/${ws}/balance-proof/explain/`, { account: r.account, reason, note: note.trim() }))}>Record the reason</button></div>
                      </div>
                    )}
                    {r.reason && r.proof.state === "explained" && <p className="label" style={{ margin: 0 }}>Reason recorded by {r.reason.by}: {r.reason.reason}{r.reason.note ? `. ${r.reason.note}` : ""}.</p>}
                    {r.attested === "stale" && <div className="note" role="status">The numbers changed after {r.attested_by} attested. Attest again once the difference is understood.</div>}
                  </div>
                )}
              </FragmentRow>
            ))}
          </tbody>
        </table>
      </div>
      <Card>
        <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap", justifyContent: "space-between" }}>
          <div>
            <h3>Attest the balances</h3>
            <span className="label">{role === "accountant" ? (ready.length ? `${ready.length} can be attested now. Differences need a reason first.` : "Nothing is waiting to be attested.") : "Only your accountant can attest."}</span>
          </div>
          {role === "accountant" && (
            <button className="btn gold" disabled={ready.length === 0} onClick={() => act(`Attested ${ready.length}.`, () => api.post(`/workspaces/${ws}/balance-proof/attest/`, { accounts: ready.map((r) => r.account) }))}>
              Attest {ready.length || ""} balance{ready.length === 1 ? "" : "s"}
            </button>
          )}
        </div>
      </Card>
    </>
  );
}

function FragmentRow({ r, open, onToggle, children }: { r: ProofRow; open: boolean; onToggle: () => void; children: React.ReactNode }) {
  const p = r.proof;
  if (!p) {
    return <tr><td>{r.name}</td><td colSpan={8} className="label">No statement balance yet. The owner adds one to test this account.</td></tr>;
  }
  const diff = p.difference;
  const chip = p.state === "agrees" ? <Chip t="ok">Agrees</Chip> : p.state === "explained" ? <Chip t="info">Differs, reason recorded</Chip> : <Chip t="warn">Differs</Chip>;
  const att = r.attested === "attested" ? <Chip t="ok">Attested by {r.attested_by}</Chip> : r.attested === "stale" ? <Chip t="warn">Out of date</Chip> : <Chip t="mute">Not attested</Chip>;
  return (
    <>
      <tr>
        <td><button className="btn ghost sm" aria-expanded={open} onClick={onToggle}>{r.name}</button></td>
        <td className="r num">{naira(p.opening)}</td><td className="r num">{naira(p.money_in)}</td><td className="r num">−{naira(p.money_out)}</td>
        <td className="r num">{naira(p.expected)}</td><td className="r num">{naira(p.statement)}</td>
        <td className="r num"><b>{diff === "0.00" ? "None" : naira(diff)}</b></td><td>{chip}</td><td>{att}</td>
      </tr>
      {open && <tr><td colSpan={9} style={{ background: "var(--paper)" }}>{children}</td></tr>}
    </>
  );
}
