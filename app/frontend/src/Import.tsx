import { useRef, useState } from "react";
import type { FormEvent } from "react";
import { api, ApiError } from "./api";
import { naira } from "./money";
import type { AccountRow, ImportResult, ImportRow } from "./types";
import { Callout, Card, Chip, Empty, Field, formatDate, LoadError, Loading, message, plural, Switch, useLoad } from "./ui";
import { DebitSuggestions } from "./DebitSuggestions";

const STATUS: Record<ImportRow["status"], { t: "ok" | "warn" | "mute"; l: string }> = {
  new: { t: "ok", l: "New" },
  duplicate: { t: "mute", l: "Already imported" },
  possible: { t: "warn", l: "Looks entered by hand" },
  empty: { t: "mute", l: "No amount" },
};

export function Import({ ws, role, toast, onChanged }: { ws: number; role: "owner" | "accountant"; toast: (m: string) => void; onChanged: () => void }) {
  const accounts = useLoad(() => api.get<AccountRow[]>(`/workspaces/${ws}/accounts/`), [ws]);
  const [account, setAccount] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [password, setPassword] = useState("");
  const [needPassword, setNeedPassword] = useState(false);
  const [order, setOrder] = useState("");
  const [include, setInclude] = useState(false);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(0);
  const input = useRef<HTMLInputElement>(null);

  if (role !== "owner") return <Callout title="Only the account owner imports statements">Ask the account owner to import the bank statement. You can review the rows once they are in.</Callout>;
  if (accounts.error) return <LoadError what="Your accounts" error={accounts.error} onRetry={accounts.reload} />;
  if (!accounts.data) return <Loading label="Loading accounts" />;
  const banks = accounts.data.filter((a) => a.kind === "bank" && !a.archived);
  if (banks.length === 0) {
    return <Empty title="Add a bank account first" action={<a className="btn gold" href="#settings">Open settings</a>}>Statements are imported into a naira bank or wallet account. Add one in Settings, under Accounts.</Empty>;
  }

  async function send(commit: boolean, e?: FormEvent) {
    e?.preventDefault();
    if (!file || !account) return;
    setBusy(true);
    setErr(null);
    const form = new FormData();
    form.append("file", file);
    form.append("account", account);
    if (password) form.append("password", password);
    if (order) form.append("date_order", order);
    if (commit) form.append("commit", "1");
    if (include) form.append("include_possible", "1");
    try {
      const r = await api.upload<ImportResult>(`/workspaces/${ws}/statement-import/`, form);
      setResult(r);
      setNeedPassword(false);
      if (commit) {
        setDone((n) => n + 1);
        onChanged();
        toast(r.added === 0 ? "Nothing new to add." : `Added ${plural(r.added, "row")} from the statement.`);
      }
    } catch (x) {
      setResult(null);
      if (x instanceof ApiError && x.code === "password") setNeedPassword(true);
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  const addable = result ? result.counts.new + (include ? result.counts.possible : 0) : 0;
  const saved = result?.committed ?? false;

  return (
    <div className="stack">
      <Card>
        <form className="stack" onSubmit={(e) => send(false, e)}>
          <p className="label">Import a statement from your bank or a mobile wallet such as Opay or Moniepoint, as the PDF, CSV or Excel file it gives you. Cee Ledger shows what it read before anything is saved, and skips lines you have already imported. For a cash sale or anything not on a statement, use Add a transaction.</p>
          <div className="form-grid">
            <Field label="Account">
              {(p) => (
                <select {...p} className="field" value={account} onChange={(e) => { setAccount(e.target.value); setResult(null); }}>
                  <option value="">Choose an account</option>
                  {banks.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
                </select>
              )}
            </Field>
            <Field label="Statement file" hint="PDF, CSV or Excel (.xlsx), up to 10 MB.">
              {(p) => <input {...p} ref={input} className="field" type="file" accept=".pdf,.csv,.xlsx,application/pdf,text/csv" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setResult(null); setNeedPassword(false); setErr(null); }} />}
            </Field>
            {needPassword && <Field label="PDF password" hint="Banks often use your account number or date of birth. The password is used once to open the file and is not stored.">{(p) => <input {...p} className="field" type="password" autoComplete="off" value={password} onChange={(e) => setPassword(e.target.value)} />}</Field>}
            <Field label="Date order" hint="Leave on automatic unless the preview shows dates swapped.">
              {(p) => (
                <select {...p} className="field" value={order} onChange={(e) => setOrder(e.target.value)}>
                  <option value="">Automatic (day first)</option>
                  <option value="dmy">Day, month, year</option>
                  <option value="mdy">Month, day, year</option>
                </select>
              )}
            </Field>
          </div>
          {err && <Callout tone="danger" role="alert">{err}</Callout>}
          <div className="row form-actions">
            <button className="btn gold" type="submit" disabled={busy || !file || !account}>{busy && !saved ? "Reading…" : "Read the statement"}</button>
            {!busy && (!file || !account) && <span className="label">Choose {!account && !file ? "an account and a file" : !account ? "an account" : "a file"} first.</span>}
          </div>
        </form>
      </Card>

      {result && (
        <Card>
          <div className="stack">
            <h2>{saved ? (result.added ? `Added ${plural(result.added, "row")}` : "Nothing new to add") : "What Cee Ledger read"}</h2>
            <p className="label">
              {plural(result.rows_total, "line")} from {result.first ? formatDate(result.first) : "?"} to {result.last ? formatDate(result.last) : "?"}.
              Money in {naira(result.money_in)}, money out {naira(result.money_out)}.
              {result.opening !== null && result.closing !== null && <> Opening balance {naira(result.opening)}, closing balance {naira(result.closing)}.</>}
            </p>
            <div className="row wrap">
              <Chip t="ok">{result.counts.new} new</Chip>
              {result.counts.duplicate > 0 && <Chip t="mute">{result.counts.duplicate} already imported</Chip>}
              {result.counts.possible > 0 && <Chip t="warn">{result.counts.possible} look entered by hand</Chip>}
              {result.counts.empty > 0 && <Chip t="mute">{result.counts.empty} with no amount</Chip>}
            </div>
            {result.warnings.length > 0 && (
              <Callout tone="warn" title="Check these before you import">
                <ul>{result.warnings.slice(0, 8).map((w) => <li key={w}>{w}</li>)}</ul>
                {result.warnings.length > 8 && <p>And {result.warnings.length - 8} more.</p>}
              </Callout>
            )}
            {result.counts.possible > 0 && !saved && (
              <Switch checked={include} onChange={setInclude}>Also add the {plural(result.counts.possible, "row")} that match something you typed in (same date and amount)</Switch>
            )}
            <div className="tablewrap">
              <table>
                <thead><tr><th>Date</th><th>Narration</th><th className="r">Amount</th><th>Status</th></tr></thead>
                <tbody>
                  {result.rows.map((r) => (
                    <tr key={r.line}>
                      <td className="num">{formatDate(r.on)}</td>
                      <td>{r.description || "No narration"}{r.reference && <span className="label"> (ref {r.reference})</span>}{r.balance_break && <> <Chip t="warn">Balance does not follow</Chip></>}</td>
                      <td className="r num">{naira(r.amount)}</td>
                      <td><Chip t={STATUS[r.status].t}>{STATUS[r.status].l}</Chip></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {result.rows_total > result.rows.length && <p className="label">Showing the first {result.rows.length} of {result.rows_total} lines. All of them are imported.</p>}
            {!saved && (
              <div className="row">
                <button className="btn gold" disabled={busy || addable === 0} onClick={() => send(true)}>{busy ? "Adding…" : addable === 0 ? "Nothing new to add" : `Add ${plural(addable, "row")}`}</button>
                <button className="btn" onClick={() => { setResult(null); setFile(null); if (input.current) input.current.value = ""; }}>Start again</button>
              </div>
            )}
            {saved && <p className="label">The rows are in your books. Debits need a category and sales need a bank credit: open the <a href="#review">Review queue</a> to finish them.</p>}
          </div>
        </Card>
      )}
      <DebitSuggestions key={done} ws={ws} toast={toast} onChanged={onChanged} />
    </div>
  );
}
