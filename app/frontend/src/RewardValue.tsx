import { useState } from "react";
import type { FormEvent } from "react";
import { api } from "./api";
import { Callout, Field, message } from "./ui";

const AMOUNT = /^\d{1,15}(\.\d{1,2})?$/;
const clean = (s: string) => s.replace(/[,\s$]/g, "");

/**
 * Gives a reward the dollar value it had on the day it became the person's, or records that it had no market price that day.
 * NRS Circular 2026/21: the value that day is income (paras 9.5(4), 9.6(1)); with no market price, nothing is taxed until it is sold (9.6(4)).
 */
export function RewardValue({ ws, tx, onSaved }: { ws: number; tx: number; onSaved: (text: string) => void }) {
  const [value, setValue] = useState("");
  const [none, setNone] = useState(false);
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const bad = !none && !(AMOUNT.test(clean(value)) && Number(clean(value)) > 0);

  async function save(e: FormEvent) {
    e.preventDefault();
    setTried(true);
    setErr(null);
    if (bad) return;
    setBusy(true);
    try {
      await api.post(`/workspaces/${ws}/rewards/${tx}/value/`, none ? { no_market_value: true } : { usd_amount: clean(value) });
      onSaved(none ? "Saved: the reward had no market price that day." : "Saved the reward's value.");
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="stack" style={{ marginTop: 16 }} onSubmit={save} noValidate>
      {!none && (
        <Field label="Dollar value on the day it became yours ($)" error={tried && bad ? "Enter the dollar value, for example 250.00." : null}>
          {(p) => <input {...p} className="field num" inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} />}
        </Field>
      )}
      <label className="check-row">
        <input type="checkbox" checked={none} onChange={(e) => setNone(e.target.checked)} />
        <span><b>It had no market price that day</b><span className="label">Nothing is taxed now, and the whole amount is taxed when you sell. Keep a note of how you checked, for six years.</span></span>
      </label>
      {err && <Callout tone="danger" title="Not saved" role="alert"><p>{err}</p></Callout>}
      <div className="row"><button className="btn gold" type="submit" disabled={busy}>{busy ? "Saving…" : "Save"}</button></div>
    </form>
  );
}
