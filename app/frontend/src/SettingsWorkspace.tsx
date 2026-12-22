import { useState, type FormEvent } from "react";
import { api } from "./api";
import { naira } from "./money";
import type { RatesSummary, WorkspaceInfo } from "./types";
import { Callout, Card, Chip, Field, formatDate, message, rulesLabel, Switch, useLoad } from "./ui";

interface Props {
  ws: number;
  info: WorkspaceInfo;
  toast: (m: string) => void;
  onChanged: () => void;
}

const MONEY = /^\d{1,18}(\.\d{1,2})?$/;

function Rates() {
  const { data, error } = useLoad(() => api.get<RatesSummary>("/rates/summary/"), []);
  if (error) return <Callout tone="danger" title="Exchange rates did not load" role="alert">{error}</Callout>;
  if (!data) return <p className="label">Loading exchange rates…</p>;
  if (data.count === 0)
    return (
      <Callout tone="warn" title="No exchange rates are loaded">
        Gains are worked out in dollars and converted to naira with the CBN rate for each day, so without rates no gain can be calculated. The person who runs Cee Ledger loads the rate table.
      </Callout>
    );
  return (
    <dl className="dl">
      <div><dt>Daily rates loaded</dt><dd className="num">{data.count}</dd></div>
      <div><dt>Covering</dt><dd>{formatDate(data.first)} to {formatDate(data.last)}</dd></div>
      <div><dt>Stand-in rates</dt><dd>{data.substitutes === 0 ? "None" : `${data.substitutes}. A stand-in rate is used when the CBN rate is missing, and the filing pack must say so.`}</dd></div>
    </dl>
  );
}

/** Read-only view, for accountants. */
function Summary({ info }: { info: WorkspaceInfo }) {
  return (
    <Card>
      <h3>How this workspace is set up</h3>
      <dl className="dl">
        <div><dt>Name</dt><dd>{info.name}</dd></div>
        <div><dt>Taxpayer</dt><dd>{info.taxpayer_type === "company" ? "Company" : "Individual"}</dd></div>
        <div><dt>Cost method</dt><dd>{info.method === "FIFO" ? "First in, first out" : "Weighted average cost"}{info.method_locked ? " (locked)" : ""}</dd></div>
        <div><dt>Fees reduce the gain</dt><dd>{info.deduct_fees ? "Yes" : "No"}</dd></div>
        <div><dt>Weekend rate look-back</dt><dd>{info.carry_back_days === 0 ? "Off" : `${info.carry_back_days} days`}</dd></div>
        <div><dt>Dollar rules apply from</dt><dd className="num">{info.first_dollar_year}</dd></div>
        <div><dt>Other income</dt><dd className="num">{naira(info.other_income_ngn)}</dd></div>
      </dl>
      <p className="label">Only the account owner can change these.</p>
    </Card>
  );
}

export function SettingsWorkspace({ ws, info, toast, onChanged }: Props) {
  const owner = info.role === "owner";
  const [name, setName] = useState(info.name);
  const [taxId, setTaxId] = useState(info.tax_id);
  const [type, setType] = useState(info.taxpayer_type);
  const [year, setYear] = useState(String(info.first_dollar_year));
  const [income, setIncome] = useState(info.other_income_ngn);
  const [method, setMethod] = useState(info.method);
  const [fees, setFees] = useState(info.deduct_fees);
  const [back, setBack] = useState(String(info.carry_back_days));
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const yearOk = /^\d{4}$/.test(year) && Number(year) >= 2020 && Number(year) <= 2100;
  const incomeOk = MONEY.test(income);
  const valid = name.trim() !== "" && yearOk && incomeOk;

  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api.patch(`/workspaces/${ws}/`, {
        name: name.trim(), tax_id: taxId.trim(), taxpayer_type: type, first_dollar_year: Number(year), other_income_ngn: income,
        method, deduct_fees: fees, carry_back_days: Number(back),
      });
      toast("Settings saved.");
      onChanged();
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      {owner ? (
        <form className="stack" onSubmit={save}>
          <Card>
            <h3>About you</h3>
            <div className="grid2">
              <Field label="Workspace name">{(p) => <input {...p} className="field" value={name} onChange={(e) => setName(e.target.value)} maxLength={120} />}</Field>
              <Field label="Taxpayer type">
                {(p) => (
                  <select {...p} className="field" value={type} onChange={(e) => setType(e.target.value as typeof type)}>
                    <option value="individual">Individual</option>
                    <option value="company">Company</option>
                  </select>
                )}
              </Field>
              <Field label="Tax identification number" hint="Optional. Kept encrypted, and hidden from your accountant.">
                {(p) => <input {...p} className="field num" value={taxId} onChange={(e) => setTaxId(e.target.value)} maxLength={40} autoComplete="off" />}
              </Field>
              <Field label="Other taxable income for the year" hint="In naira. Used to work out which tax band your gains fall in. Leave out staking, mining, DeFi and airdrop rewards you record in Cee Ledger: it now adds them for you, at their value on the day received." error={incomeOk ? null : "Enter an amount such as 4500000 or 4500000.50."}>
                {(p) => <input {...p} className="field num" inputMode="decimal" value={income} onChange={(e) => setIncome(e.target.value)} />}
              </Field>
            </div>
          </Card>

          <Card>
            <h3>Tax rules</h3>
            <p className="label">These choices decide how gains are worked out. Ask your accountant before changing them once you have started.</p>
            <div className="grid2">
              <div className="field-group">
                <span id="method-l" className="lbl">Cost method</span>
                <div className="seg" role="group" aria-labelledby="method-l">
                  <button type="button" aria-pressed={method === "FIFO"} onClick={() => setMethod("FIFO")} disabled={info.method_locked}>First in, first out</button>
                  <button type="button" aria-pressed={method === "WAC"} onClick={() => setMethod("WAC")} disabled={info.method_locked}>Weighted average</button>
                </div>
                <p className="hint">{info.method_locked ? "Locked. The circular does not allow switching after the method has been used." : "Locks the first time a filing pack is prepared, and cannot be switched after that."}</p>
              </div>
              <Field label="Dollar rules apply from" hint="The circular gives no start date, so this is a setting. Ask your accountant." error={yearOk ? null : "Enter a four-digit year."}>
                {(p) => <input {...p} className="field num" inputMode="numeric" maxLength={4} value={year} onChange={(e) => setYear(e.target.value)} />}
              </Field>
              <Field label="When a day has no rate" hint="Look back this many days for the last published rate. Off means a missing rate blocks the gain, so nothing is guessed.">
                {(p) => (
                  <select {...p} className="field" value={back} onChange={(e) => setBack(e.target.value)}>
                    <option value="0">Off, ask me</option>
                    {[1, 2, 3, 4, 5, 6, 7].map((n) => <option key={n} value={n}>Look back up to {n} {n === 1 ? "day" : "days"}</option>)}
                  </select>
                )}
              </Field>
              <div className="field-group">
                <span className="lbl">Trading fees</span>
                <Switch checked={fees} onChange={setFees}>Reduce each gain by the fee</Switch>
                <p className="hint">The circular does not say whether fees reduce a gain, so this is off until your accountant decides.</p>
              </div>
            </div>
          </Card>

          {err && <Callout tone="danger" role="alert">{err}</Callout>}
          <div><button className="btn gold" disabled={busy || !valid}>Save settings</button></div>
        </form>
      ) : (
        <Summary info={info} />
      )}

      <Card>
        <div className="row between"><h3>Exchange rates</h3><Chip t="mute">Set by the service</Chip></div>
        <Rates />
      </Card>

      <Card>
        <h3>Tax rules in use</h3>
        <dl className="dl">
          <div><dt>Rule set</dt><dd>{rulesLabel(info.rulepack)} <span className="label">({info.rulepack})</span></dd></div>
          <div><dt>Reviewed by an accountant</dt><dd>{info.rules_reviewed ? <Chip t="ok">Yes</Chip> : <Chip t="warn">Not yet</Chip>}</dd></div>
        </dl>
        <p className="label">The rule set follows NRS Information Circular 2026/21. It is not tax advice, and an accountant confirms it before a filing pack can be approved.</p>
      </Card>
    </div>
  );
}
