import { useState } from "react";
import { api } from "./api";
import type { ProofRow, Role } from "./types";
import { naira } from "./money";
import { Callout, Card, Chip, Empty, Field, Loading, LoadError, formatDate, message, plural, useLoad } from "./ui";
import { WithPane } from "./layout";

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
  const [stmtOn, setStmtOn] = useState("");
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
  function toggle(account: number) {
    setOpen(open === account ? null : account);
    setStmt("");
    setStmtOn("");
    setNote("");
  }

  if (error) return <LoadError what="The balance proof" error={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading account balances" rows={4} />;
  const tested = data.filter((r) => r.proof);
  const ready = tested.filter((r) => r.proof!.state !== "differs" && r.attested !== "attested");
  const pane = (
    <>
      <Callout tone="info" title="What this does not prove">
        <p>It does not show that each line is correct. Crypto wallets are not tested here yet.</p>
      </Callout>
      <section className="card tight stack tight" aria-labelledby="proof-how-h">
        <h2 id="proof-how-h" className="h-small">Who does what</h2>
        <ol className="pane-steps">
          <li>The account owner enters the closing balance from each bank statement.</li>
          <li>Cee Ledger compares it with the opening balance plus every credit, less every debit.</li>
          <li>Where they differ, the account owner finds what is missing or records why.</li>
          <li>The accountant attests each account that agrees or has a reason recorded.</li>
        </ol>
      </section>
    </>
  );
  return (
    <WithPane label="About balance proof" pane={pane}>
      <p className="lede">
        A balance proof checks one account against its bank statement. Cee Ledger takes the opening balance, adds every credit and subtracts every debit it holds,
        and compares the result with the closing balance on the statement. If they agree, nothing is missing or counted twice in that account.
      </p>
      {data.length === 0 && <Empty title="No bank accounts yet">Add a bank account in Settings, then import its statement. Come back here to check it against the bank's closing balance.</Empty>}
      {data.map((r) => {
        const p = r.proof;
        if (!p) {
          return (
            <Card key={r.account}>
              <div className="proof-head"><h3>{r.name}</h3><Chip t="mute">Not tested</Chip></div>
              <p className="label" style={{ marginTop: 8 }}>There is no statement balance for this account yet. {role === "owner" ? "Enter the closing balance from the bank statement so the account can be tested. The account also needs its opening balance and date, which you set in Settings, under Accounts." : "The account owner enters the closing balance from the bank statement so the account can be tested."}</p>
              {role === "owner" && (
                <div className="row top" style={{ ["--gap" as string]: "10px", marginTop: 8 }}>
                  <Field label="Statement date">{(f) => <input {...f} className="field" type="date" value={open === r.account ? stmtOn : ""} onFocus={() => open !== r.account && toggle(r.account)} onChange={(e) => setStmtOn(e.target.value)} />}</Field>
                  <Field label="Closing balance on the statement (₦)">{(f) => <input {...f} className="field num" inputMode="decimal" value={open === r.account ? stmt : ""} onFocus={() => open !== r.account && toggle(r.account)} onChange={(e) => setStmt(e.target.value)} />}</Field>
                  <button className="btn" style={{ marginTop: 22 }} disabled={open !== r.account || !stmt.trim() || !stmtOn}
                    onClick={() => act("Statement balance saved.", () => api.post(`/workspaces/${ws}/balance-proof/statement/`, { account: r.account, as_of: stmtOn, closing: stmt.trim() }).then(() => { setStmt(""); setStmtOn(""); }))}>Save statement balance</button>
                </div>
              )}
            </Card>
          );
        }
        const isOpen = open === r.account;
        const result = p.state === "agrees" ? <Chip t="ok">Agrees with statement</Chip> : p.state === "explained" ? <Chip t="info">Differs, reason recorded</Chip> : <Chip t="warn">Differs from statement</Chip>;
        const att = r.attested === "attested" ? <Chip t="ok">Attested by {r.attested_by}</Chip> : r.attested === "stale" ? <Chip t="warn">Attestation out of date</Chip> : <Chip t="mute">Not attested</Chip>;
        const nil = p.difference === "0.00";
        return (
          <Card key={r.account} className={p.state === "differs" ? "raised" : ""}>
            <div className="proof-head">
              <div>
                <h3>{r.name}</h3>
                {r.as_of && <div className="label">Statement balance as at {formatDate(r.as_of)}</div>}
              </div>
              <div className="row" style={{ ["--gap" as string]: "6px" }}>{result}{att}</div>
            </div>
            <dl className="recon" style={{ marginTop: 16 }}>
              <div><dt>Opening balance</dt><dd>{naira(p.opening)}</dd></div>
              <div><dt>Money in</dt><dd>{naira(p.money_in)}</dd></div>
              <div><dt>Money out</dt><dd>−{naira(p.money_out)}</dd></div>
              <div><dt>Expected closing</dt><dd>{naira(p.expected)}</dd></div>
              <div><dt>Statement balance</dt><dd>{naira(p.statement)}</dd></div>
              <div className={nil ? "" : "differs"}><dt>Difference</dt><dd>{nil ? "None" : naira(p.difference)}</dd></div>
            </dl>
            {r.reason && p.state === "explained" && (
              <p className="label" style={{ marginTop: 12 }}>Reason recorded by {r.reason.by}: {r.reason.reason}{r.reason.note ? `. ${r.reason.note}` : "."}</p>
            )}
            {r.attested === "stale" && (
              <div className="note" role="status" style={{ marginTop: 12 }}>The figures changed after {r.attested_by} attested. Attest again once the difference is understood.</div>
            )}
            {role === "owner" && (
              <div className="row" style={{ marginTop: 12 }}>
                <button className="btn sm" aria-expanded={isOpen} aria-controls={`proof-${r.account}`} onClick={() => toggle(r.account)}>
                  {isOpen ? "Close" : "Update statement or record a reason"}
                </button>
              </div>
            )}
            {role !== "owner" && p.state === "differs" && (
              <p className="label" style={{ marginTop: 12 }}>The account owner records why this balance differs. You can attest the account once a reason is recorded.</p>
            )}
            {isOpen && role === "owner" && (
              <div className="proof-actions" id={`proof-${r.account}`}>
                <div className="row top" style={{ ["--gap" as string]: "10px" }}>
                  <Field label="Statement date">{(f) => <input {...f} className="field" type="date" value={stmtOn || r.as_of || ""} onChange={(e) => setStmtOn(e.target.value)} />}</Field>
                  <div style={{ flex: "1 1 240px", maxWidth: 360 }}>
                    <Field label="Closing balance on the statement (₦)" hint="Digits and a decimal point only, for example 1250000.00.">
                      {(f) => <input {...f} className="field num" inputMode="decimal" placeholder={p.statement} value={stmt} onChange={(e) => setStmt(e.target.value)} />}
                    </Field>
                  </div>
                  <button
                    className="btn"
                    style={{ marginTop: 22 }}
                    disabled={!stmt.trim()}
                    onClick={() => act("Statement balance updated. Earlier attestations no longer count.", () => api.post(`/workspaces/${ws}/balance-proof/statement/`, { account: r.account, as_of: stmtOn || r.as_of, closing: stmt.trim() }).then(() => { setStmt(""); setStmtOn(""); }))}
                  >
                    Update statement balance
                  </button>
                </div>
                {p.state === "differs" && (
                  <div className="stack" style={{ maxWidth: 520 }}>
                    <Field label="Reason for the difference">
                      {(f) => <select {...f} className="field" value={reason} onChange={(e) => setReason(e.target.value)}>{REASONS.map((x) => <option key={x}>{x}</option>)}</select>}
                    </Field>
                    <Field label={reason === OTHER ? "Note (required)" : "Note (optional)"} hint={reason === OTHER ? "At least 5 characters." : undefined}>
                      {(f) => <input {...f} className="field" value={note} onChange={(e) => setNote(e.target.value)} />}
                    </Field>
                    <div>
                      <button
                        className="btn gold"
                        disabled={reason === OTHER && note.trim().length < 5}
                        onClick={() => act("Reason recorded. The difference stays visible until the books agree.", () => api.post(`/workspaces/${ws}/balance-proof/explain/`, { account: r.account, reason, note: note.trim() }))}
                      >
                        Record reason
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}
          </Card>
        );
      })}
      <Card className="raised">
        <div className="row between">
          <div className="grow" style={{ minWidth: 240 }}>
            <h3>Attest the balances</h3>
            <p className="label">
              Attesting means the accountant confirms that an account agrees with its statement, or that the difference is understood.
              If the books or the statement change afterwards, the attestation goes out of date.
            </p>
            <p className="label">
              {role === "accountant"
                ? ready.length ? `${plural(ready.length, "account")} can be attested now. An account with a difference needs a reason first.` : "No accounts are waiting to be attested."
                : "Only your accountant can attest."}
            </p>
          </div>
          {role === "accountant" && (
            <button className="btn gold" disabled={ready.length === 0} onClick={() => act(`Attested ${plural(ready.length, "balance")}.`, () => api.post(`/workspaces/${ws}/balance-proof/attest/`, { accounts: ready.map((r) => r.account) }))}>
              {ready.length ? `Attest ${plural(ready.length, "balance")}` : "Attest balances"}
            </button>
          )}
        </div>
      </Card>
    </WithPane>
  );
}
