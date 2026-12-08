import { useState } from "react";
import { api } from "./api";
import { naira } from "./money";
import type { CreditCandidate } from "./types";
import { Callout, Dialog, Empty, formatDate, LoadError, Loading, message, plural, useLoad } from "./ui";

interface Props {
  open: boolean;
  onClose: () => void;
  ws: number;
  sale: { tx: number; amount: string | null; when: string | null; label: string };
  onLinked: (text: string) => void;
}

/** How a credit compares with the sale, in words a person can check against the bank statement. */
function compare(c: CreditCandidate): string {
  const d = Number(c.difference);
  const amount = d === 0 ? "Same amount" : d > 0 ? `${naira(c.difference.replace("-", ""))} more than the sale` : `${naira(c.difference.replace("-", ""))} less than the sale`;
  const when = c.days === 0 ? "same day" : c.days > 0 ? `${plural(c.days, "day")} after` : `${plural(-c.days, "day")} before`;
  return `${amount}, ${when}`;
}

function Candidates({ ws, sale, onClose, onLinked }: Omit<Props, "open">) {
  const [all, setAll] = useState(false);
  const [pick, setPick] = useState<number | null>(null);
  const [accept, setAccept] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const { data, error, reload } = useLoad(() => api.get<CreditCandidate[]>(`/workspaces/${ws}/sales/${sale.tx}/credits/${all ? "?all=1" : ""}`), [ws, sale.tx, all]);
  const chosen = data?.find((c) => c.id === pick) ?? null;
  const differs = chosen !== null && Number(chosen.difference) !== 0;

  async function link() {
    if (!chosen) return;
    setBusy(true);
    setErr(null);
    try {
      await api.post(`/workspaces/${ws}/matches/`, { sale: sale.tx, credit: chosen.id, accept_difference: differs && accept });
      onLinked(differs ? `Linked. The ${naira(chosen.difference.replace("-", ""))} difference is recorded in the audit trail.` : "Linked to the bank credit.");
      onClose();
    } catch (e) {
      setErr(message(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <p className="label">
        Sale: <b>{sale.label}</b>{sale.amount && <>, {naira(sale.amount)}</>}{sale.when && <>, {formatDate(sale.when)}</>}. Pick the credit on your bank statement that paid for it.
      </p>
      {error ? <LoadError what="The bank credits" error={error} onRetry={reload} />
        : !data ? <Loading label="Looking for bank credits" rows={3} />
        : data.length === 0 ? (
          <Empty title={all ? "No unlinked bank credits" : "No close bank credits"} action={!all ? <button className="btn" onClick={() => setAll(true)}>Show every unlinked credit</button> : undefined}>
            {all ? "Every credit on file is already linked. If the payment is missing, import the bank statement that holds it." : "Nothing close to this sale in amount and date. Show every unlinked credit, or import the bank statement that holds the payment."}
          </Empty>
        ) : (
          <fieldset className="choices">
            <legend className="sr">Bank credits</legend>
            {data.map((c) => (
              <label key={c.id} className={"choice" + (pick === c.id ? " on" : "")}>
                <input type="radio" name="credit" checked={pick === c.id} onChange={() => { setPick(c.id); setAccept(false); }} />
                <span className="choice-main">
                  <span className="choice-top"><b className="num">{naira(c.amount)}</b><span className="num">{formatDate(c.on)}</span></span>
                  <span className="choice-note">{c.description || "No narration"}{c.reference && <> (ref {c.reference})</>}</span>
                  <span className="choice-meta">{c.account}. {compare(c)}.</span>
                </span>
              </label>
            ))}
          </fieldset>
        )}
      {data && data.length > 0 && !all && <div><button className="btn ghost sm" onClick={() => { setAll(true); setPick(null); }}>The credit is not here: show every unlinked credit</button></div>}
      {differs && chosen && (
        <Callout tone="warn" title="The amounts are different">
          <p>The credit is {naira(chosen.difference.replace("-", ""))} {Number(chosen.difference) > 0 ? "more" : "less"} than the sale. Fees, rounding or a part payment can cause this. Link it only if you are sure it is the same trade.</p>
          <label className="switch"><input type="checkbox" role="switch" checked={accept} onChange={(e) => setAccept(e.target.checked)} /><span>I accept this difference</span></label>
        </Callout>
      )}
      {err && <Callout tone="danger" role="alert">{err}</Callout>}
      <div className="row end">
        <button className="btn" onClick={onClose}>Cancel</button>
        <button className="btn gold" disabled={busy || !chosen || (differs && !accept)} onClick={link}>Link this credit</button>
      </div>
    </div>
  );
}

export function CreditPicker({ open, onClose, ws, sale, onLinked }: Props) {
  return (
    <Dialog open={open} onClose={onClose} title="Choose the bank credit">
      <Candidates ws={ws} sale={sale} onClose={onClose} onLinked={onLinked} />
    </Dialog>
  );
}
