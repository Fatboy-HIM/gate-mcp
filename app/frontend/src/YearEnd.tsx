import { useState, type FormEvent } from "react";
import { api } from "./api";
import { naira, trimUnits } from "./money";
import { OfficeLine } from "./SettingsWorkspace";
import type { ChecklistItem, DisposalRow, FilingChecklist, Role, WhtResponse } from "./types";
import { Callout, Card, Chip, Dialog, Empty, Field, formatDate, LoadError, Loading, message, plural, useLoad } from "./ui";
import { WithPane } from "./layout";

/** Returns for a year are due by 31 March of the next year, so until 1 April the year still being filed is last year. */
export function defaultYear(today: Date = new Date()): number {
  const y = today.getFullYear();
  return today.getMonth() < 3 ? y - 1 : y;
}

const STATE: Record<ChecklistItem["severity"], { t: "ok" | "bad" | "warn"; l: string }> = {
  done: { t: "ok", l: "Done" },
  block: { t: "bad", l: "To do" },
  warn: { t: "warn", l: "Warning" },
};

/** "93 days left", "Due today" or "14 days late". */
export function daysWords(left: number): string {
  if (left === 0) return "Due today";
  return left > 0 ? `${plural(left, "day")} left` : `${plural(-left, "day")} late`;
}

const MONEY = /^\d{1,15}(\.\d{1,2})?$/;
const clean = (s: string) => s.replace(/[,\s₦]/g, "");
const todayIso = () => new Date().toISOString().slice(0, 10);

function ReceiptForm({ ws, row, onClose, onSaved }: { ws: number; row: DisposalRow; onClose: () => void; onSaved: () => void }) {
  const [number, setNumber] = useState("");
  const [date, setDate] = useState("");
  const [payer, setPayer] = useState(row.platform?.name ?? "");
  const [tin, setTin] = useState("");
  const [amount, setAmount] = useState("");
  const [period, setPeriod] = useState("");
  const [remitted, setRemitted] = useState("");
  const [keptAt, setKeptAt] = useState("");
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const errors: Record<string, string | null> = {
    number: number.trim() ? null : "Enter the receipt number.",
    date: date && date <= todayIso() ? null : "Enter the date on the receipt.",
    payer: payer.trim() ? null : "Enter the platform's name as the receipt shows it.",
    tin: tin.trim() ? null : "Enter the platform's tax ID as the receipt shows it.",
    amount: MONEY.test(clean(amount)) && Number(clean(amount)) > 0 ? null : "Enter the amount in naira, for example 3,140.00.",
    remitted: !remitted || remitted <= todayIso() ? null : "Enter a date that is not in the future.",
  };
  const show = (k: string) => (tried ? errors[k] : null);
  const valid = Object.values(errors).every((e) => !e);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setTried(true);
    setErr(null);
    if (!valid || row.tx == null) return;
    setBusy(true);
    try {
      await api.post(`/workspaces/${ws}/wht/${row.tx}/receipt/`, {
        receipt_number: number.trim(), receipt_date: date, payer_name: payer.trim(), payer_tin: tin.trim(), amount_ngn: clean(amount),
        period: period.trim(), remitted_on: remitted || null, kept_at: keptAt.trim(),
      });
      onSaved();
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open
      onClose={onClose}
      title="Add a withholding receipt"
      foot={<>
        <button type="button" className="btn" onClick={onClose}>Cancel</button>
        <button type="submit" form="wht-receipt-form" className="btn gold" disabled={busy}>{busy ? "Saving…" : "Save receipt"}</button>
      </>}
    >
      <form id="wht-receipt-form" className="stack" onSubmit={submit} noValidate>
        <p className="label">
          For the sale of {trimUnits(row.units)} {row.asset} on {formatDate(row.on)}. The 1% expected is {naira(row.expected_wht_ngn ?? "0")}. Enter what the receipt itself shows.
        </p>
        <Field label="Receipt number" error={show("number")}>{(p) => <input {...p} className="field" maxLength={60} value={number} onChange={(e) => setNumber(e.target.value)} />}</Field>
        <Field label="Receipt date" error={show("date")}>{(p) => <input {...p} className="field num" type="date" max={todayIso()} value={date} onChange={(e) => setDate(e.target.value)} />}</Field>
        <Field label="Platform name" hint="The platform that withheld the tax." error={show("payer")}>{(p) => <input {...p} className="field" maxLength={200} value={payer} onChange={(e) => setPayer(e.target.value)} />}</Field>
        <Field label="Platform tax ID" hint="Kept encrypted." error={show("tin")}>{(p) => <input {...p} className="field num" maxLength={40} autoComplete="off" value={tin} onChange={(e) => setTin(e.target.value)} />}</Field>
        <Field label="Amount withheld (₦)" error={show("amount")}>{(p) => <input {...p} className="field num" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />}</Field>
        <Field label="Month covered (optional)" hint="As written on the receipt, for example November 2026.">{(p) => <input {...p} className="field" maxLength={20} value={period} onChange={(e) => setPeriod(e.target.value)} />}</Field>
        <Field label="Remittance date (optional)" hint="Only if the receipt shows when the platform paid the tax over. The credit does not depend on it." error={show("remitted")}>
          {(p) => <input {...p} className="field num" type="date" max={todayIso()} value={remitted} onChange={(e) => setRemitted(e.target.value)} />}
        </Field>
        <Field label="Where you keep it (optional)" hint="For example a folder name or the email it came in.">{(p) => <input {...p} className="field" maxLength={200} value={keptAt} onChange={(e) => setKeptAt(e.target.value)} />}</Field>
        {tried && !valid && <p className="label" role="status">Check the fields marked above.</p>}
        {err && <Callout tone="danger" title="Not saved" role="alert"><p>{err}</p></Callout>}
      </form>
    </Dialog>
  );
}

function RemoveReceipt({ ws, row, onClose, onRemoved }: { ws: number; row: DisposalRow; onClose: () => void; onRemoved: () => void }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  async function remove() {
    if (row.tx == null) return;
    setBusy(true);
    setErr(null);
    try {
      await api.del(`/workspaces/${ws}/wht/${row.tx}/receipt/`);
      onRemoved();
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog
      open
      onClose={onClose}
      title="Remove this receipt?"
      foot={<>
        <button type="button" className="btn" onClick={onClose}>Keep it</button>
        <button type="button" className="btn danger" disabled={busy} onClick={remove}>Remove receipt</button>
      </>}
    >
      <div className="stack">
        <p>
          Receipt {row.wht_receipt?.receipt_number} for the sale of {trimUnits(row.units)} {row.asset} on {formatDate(row.on)} will be removed.
          The tax it shows will no longer be credited for the year. The removal is written to the audit trail.
        </p>
        {err && <Callout tone="danger" title="Not removed" role="alert"><p>{err}</p></Callout>}
      </div>
    </Dialog>
  );
}

function Receipts({ ws, year, owner, toast, onChanged }: { ws: number; year: number; owner: boolean; toast: (m: string) => void; onChanged: () => void }) {
  const { data, error, reload } = useLoad(() => api.get<WhtResponse>(`/workspaces/${ws}/wht/`), [ws]);
  const [adding, setAdding] = useState<DisposalRow | null>(null);
  const [removing, setRemoving] = useState<DisposalRow | null>(null);
  if (error) return <LoadError what="Withholding receipts" error={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading withholding receipts" rows={3} />;
  const rows = data.rows.filter((r) => r.on.startsWith(String(year)));
  const totals = data.years.find((y) => y.year === year);
  const done = (text: string) => { setAdding(null); setRemoving(null); toast(text); reload(); onChanged(); };
  return (
    <>
      <p className="label">{data.rule}</p>
      {data.blocked && (
        <Callout tone="warn" title="Sales can't be listed yet">
          <p>Some figures the gains need are missing, so the sales that carry withholding can't be worked out. Clear the items that block the pack in the review queue first.</p>
          <div className="row"><a className="btn sm" href="#review">Open the review queue</a></div>
        </Callout>
      )}
      {totals && (
        <dl className="dl">
          <div><dt>1% expected in {year}</dt><dd className="num">{totals.expected_wht_ngn === null ? "Not worked out" : naira(totals.expected_wht_ngn)}</dd></div>
          <div><dt>Credit with receipts</dt><dd className="num">{totals.claimable_wht_ngn === null ? "Not worked out" : naira(totals.claimable_wht_ngn)}</dd></div>
          <div><dt>Sales with no receipt</dt><dd className="num">{totals.wht_missing_proof === 0 ? "None" : totals.wht_missing_proof}</dd></div>
        </dl>
      )}
      {!data.blocked && rows.length === 0 ? (
        <Empty title={`No sales with withholding in ${year}`}>
          A registered platform takes 1% from sales of most coins. Stablecoins and trades made directly with a person carry none.
        </Empty>
      ) : rows.length > 0 && (
        <div className="tablewrap sticky-first">
          <table className="stackable">
            <thead>
              <tr><th>Sold on</th><th>Sale</th><th className="r">Gross proceeds</th><th className="r">1% expected</th><th>Receipt</th>{owner && <th><span className="sr">Actions</span></th>}</tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td className="num" data-label="Sold on">{formatDate(r.on)}</td>
                  <td data-label="Sale">{trimUnits(r.units)} {r.asset}{r.description && <div className="label">{r.description}</div>}{r.platform && <div className="label">{r.platform.name}</div>}</td>
                  <td className="r num" data-label="Gross proceeds">{naira(r.gross_ngn)}</td>
                  <td className="r num" data-label="1% expected">{naira(r.expected_wht_ngn ?? "0")}</td>
                  <td data-label="Receipt">
                    {r.wht_receipt ? (
                      <>
                        <Chip t="ok">Receipt held</Chip>
                        <div className="label num">{r.wht_receipt.receipt_number}, {formatDate(r.wht_receipt.receipt_date)}, {naira(r.wht_receipt.amount_ngn)}</div>
                        <div className="label">{r.wht_receipt.payer_name}{r.wht_receipt.kept_at && `. Kept at ${r.wht_receipt.kept_at}`}</div>
                      </>
                    ) : <Chip t="warn">No receipt</Chip>}
                  </td>
                  {owner && (
                    <td className="r" data-label="Actions">
                      {r.wht_receipt
                        ? <button className="btn sm ghost" onClick={() => setRemoving(r)} aria-label={`Remove receipt for the sale on ${formatDate(r.on)}`}>Remove receipt</button>
                        : <button className="btn sm" onClick={() => setAdding(r)} aria-label={`Add receipt for the sale on ${formatDate(r.on)}`}>Add receipt</button>}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {!owner && rows.length > 0 && <p className="label">Only the account owner adds or removes receipts. You can review them here.</p>}
      {adding && <ReceiptForm ws={ws} row={adding} onClose={() => setAdding(null)} onSaved={() => done("Receipt saved. Its tax is now credited for the year.")} />}
      {removing && <RemoveReceipt ws={ws} row={removing} onClose={() => setRemoving(null)} onRemoved={() => done("Receipt removed.")} />}
    </>
  );
}

/** What stands between the books and a return for one year: the deadline, the tax office, a checklist, and the withholding receipts. */
export function YearEnd({ ws, role, toast, onChanged }: { ws: number; role: Role; toast: (m: string) => void; onChanged: () => void }) {
  const [year, setYear] = useState(defaultYear());
  const [version, setVersion] = useState(0);
  const { data, error, reload } = useLoad(() => api.get<FilingChecklist>(`/workspaces/${ws}/filing-checklist/?year=${year}`), [ws, year, version]);
  const thisYear = new Date().getFullYear();
  const years = Array.from({ length: 6 }, (_, i) => thisYear - i);
  const owner = role === "owner";
  const pane = data ? (
    <section className="card stack tight" aria-labelledby="office-h">
      <h2 id="office-h" className="h-small">Tax office</h2>
      {data.tax_office ? <OfficeLine office={data.tax_office} /> : (
        <p>No state is set yet. <a href="#settings/workspace">Choose the state where you lived on 1 January in Settings</a>, under Workspace and rules.</p>
      )}
      <p className="label">{data.residence_rule}</p>
    </section>
  ) : null;
  return (
    <WithPane label="Where you file" pane={pane}>
      <p className="lede">
        Everything to finish before the return for a year is filed. Cee Ledger does not file the return: you or a tax agent accredited by the tax authority files it.
      </p>
      <div className="row">
        <Field label="Tax year">
          {(p) => (
            <select {...p} className="field" value={year} onChange={(e) => setYear(Number(e.target.value))}>
              {years.map((y) => <option key={y} value={y}>{y}</option>)}
            </select>
          )}
        </Field>
      </div>
      {error ? <LoadError what="The filing checklist" error={error} onRetry={reload} /> : !data ? <Loading label="Loading the filing checklist" rows={5} /> : (
        <>
          <section aria-label={`Filing ${data.year}`}>
            <Card className={"stack tight" + (data.late ? " raised" : "")}>
              <span className="label">Return for {data.year} due by</span>
              <div className="deadline">
                <span className="big num">{formatDate(data.deadline)}</span>
                <Chip t={data.late ? "bad" : data.days_left <= 30 ? "warn" : "info"}>{daysWords(data.days_left)}</Chip>
              </div>
              <p className="label">{data.deadline_note}</p>
              <p className="label">Filing late costs {data.late_penalty.charAt(0).toLowerCase() + data.late_penalty.slice(1)}</p>
            </Card>
          </section>
          <section className="stack tight" aria-labelledby="checklist-h">
            <div className="row between">
              <h2 id="checklist-h">Before you file</h2>
              <Chip t={data.ready ? "ok" : "bad"}>{data.ready ? "Ready to file" : "Not ready yet"}</Chip>
            </div>
            <ul className="todo checklist">
              {data.items.map((i) => (
                <li key={i.key}>
                  <span className="state"><Chip t={STATE[i.severity].t}>{STATE[i.severity].l}</Chip></span>
                  <span className="what">
                    <b>{i.title}</b>
                    {i.detail && <span>{i.detail}</span>}
                    <span className="label">{i.why}</span>
                  </span>
                </li>
              ))}
            </ul>
            <p className="label">Items marked Warning do not stop the pack, but each one can cost you money or questions from the tax office.</p>
          </section>
        </>
      )}
      <section className="stack tight" aria-labelledby="wht-h">
        <h2 id="wht-h">Withholding receipts</h2>
        <Receipts ws={ws} year={year} owner={owner} toast={toast} onChanged={() => { setVersion((v) => v + 1); onChanged(); }} />
      </section>
    </WithPane>
  );
}
