import { useState, type FormEvent } from "react";
import { api } from "./api";
import type { AccountantOverview } from "./types";
import { Callout, Card, Chip, Empty, formatDateTime, LoadError, Loading, message, plural, rulesLabel, useLoad } from "./ui";

interface Props {
  ws: number;
  toast: (m: string) => void;
  onChanged: () => void;
}

const PROOF: Record<string, { t: "ok" | "warn" | "mute" | "bad"; text: string }> = {
  agrees: { t: "ok", text: "Agrees with the statement" },
  difference: { t: "warn", text: "Does not agree" },
  no_statement: { t: "mute", text: "No statement yet" },
};

export function Accountant({ ws, toast, onChanged }: Props) {
  const { data, error, reload } = useLoad(() => api.get<AccountantOverview>(`/workspaces/${ws}/accountant/`), [ws]);
  const [note, setNote] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function addNote(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api.post(`/workspaces/${ws}/accountant/notes/`, { body: note.trim() });
      setNote("");
      toast("Note saved. Only accountants can see it.");
      reload();
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  async function confirmRules() {
    setBusy(true);
    setErr(null);
    try {
      await api.post(`/workspaces/${ws}/rules/confirm/`);
      toast("Tax rules confirmed.");
      reload();
      onChanged();
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  if (error) return <LoadError what="The accountant desk" error={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading the accountant desk" rows={4} />;
  const { signoff, rules, open_items: open } = data;
  const withStatement = data.accounts.filter((a) => a.state !== "no_statement");
  const toAttest = withStatement.filter((a) => a.attested !== "attested").length;

  return (
    <div className="stack loose">
      <Callout tone="info" title="Private to accountants">
        The account owner cannot open this page or read your notes. What you attest, confirm, approve or reopen still appears in the audit trail, because it is part of the record.
      </Callout>
      {err && <Callout tone="danger" role="alert">{err}</Callout>}

      <div className="grid3">
        <Card>
          <h3>Filing pack</h3>
          {signoff.locked ? <Chip t="ok">Approved and locked</Chip> : signoff.prepared_by ? <Chip t="info">Waiting for approval</Chip> : <Chip t="mute">Not prepared</Chip>}
          <dl className="dl">
            <div><dt>Prepared by</dt><dd>{signoff.prepared_by ? `${signoff.prepared_by}, ${formatDateTime(signoff.prepared_at!)}` : "Nobody yet"}</dd></div>
            <div><dt>Approved by</dt><dd>{signoff.approved_by ? `${signoff.approved_by}, ${formatDateTime(signoff.approved_at!)}` : "Nobody yet"}</dd></div>
          </dl>
          <a className="btn sm" href="#signoff">Open sign-off</a>
        </Card>

        <Card>
          <h3>Tax rules</h3>
          {rules.reviewed ? <Chip t="ok">Confirmed</Chip> : <Chip t="warn">Not confirmed</Chip>}
          <p className="label">
            {rules.reviewed ? `Confirmed by ${rules.by}, ${formatDateTime(rules.at!)}.` : "You must confirm that the rules below suit this client before you can approve a pack."}
          </p>
          <p className="label">Rule set: {rulesLabel(rules.rulepack)} ({rules.rulepack})</p>
          {!rules.reviewed && <button className="btn sm gold" onClick={confirmRules} disabled={busy}>Confirm the rules</button>}
        </Card>

        <Card>
          <h3>Items for review</h3>
          {open.block === 0 ? <Chip t="ok">Nothing blocking</Chip> : <Chip t="bad">{plural(open.block, "item")} blocking</Chip>}
          <p className="label">{plural(open.total, "item")} in the review queue in total. A pack cannot be prepared while any item is blocking.</p>
          <a className="btn sm" href="#review">Open the review queue</a>
        </Card>
      </div>

      {data.reopen_requests.length > 0 && (
        <Callout tone="warn" title="The owner has asked to reopen the books">
          <ul className="plain">
            {data.reopen_requests.map((r, i) => <li key={i}><b>{r.by}</b>, {formatDateTime(r.at)}: {r.text}</li>)}
          </ul>
          <p>Reopening needs a reason from you. Do it from <a href="#signoff">Sign-off</a>.</p>
        </Callout>
      )}

      <Card className="flush">
        <div className="card-pad row between">
          <div><h3>Bank balances</h3><p className="label">{withStatement.length === 0 ? "No statement balances have been entered yet, so nothing can be attested." : toAttest === 0 ? "Every balance with a statement has been attested." : `${plural(toAttest, "balance")} still to attest.`}</p></div>
          <a className="btn sm" href="#proof">Open the balance proof</a>
        </div>
        {data.accounts.length === 0 ? (
          <div className="card-pad"><Empty title="No bank accounts">The owner has not added a bank account yet.</Empty></div>
        ) : (
          <div className="tablewrap">
            <table>
              <thead><tr><th>Account</th><th>Statement check</th><th>Attested</th></tr></thead>
              <tbody>
                {data.accounts.map((a) => (
                  <tr key={a.account}>
                    <td>{a.name}</td>
                    <td><Chip t={PROOF[a.state]!.t}>{PROOF[a.state]!.text}</Chip>{a.reason && <span className="label"> Reason given: {a.reason}</span>}</td>
                    <td>{a.state === "no_statement" ? <span className="label">Not yet</span> : a.attested === "attested" ? <Chip t="ok">By {a.attested_by}</Chip> : a.attested === "stale" ? <Chip t="warn">Out of date</Chip> : <Chip t="mute">Not yet</Chip>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card>
        <h3>Working notes</h3>
        <p className="label">Keep reminders and questions about this client here. Only accountants on this workspace can read them. Notes cannot be edited or deleted.</p>
        <form className="stack" onSubmit={addNote}>
          <label className="sr" htmlFor="note">New note</label>
          <textarea id="note" className="field" rows={3} maxLength={2000} placeholder="For example: ask whether there is a second Opay account." value={note} onChange={(e) => setNote(e.target.value)} />
          <div><button className="btn gold" disabled={busy || !note.trim()}>Save note</button></div>
        </form>
        {data.notes.length === 0 ? (
          <p className="label">No notes yet.</p>
        ) : (
          <ul className="notes">
            {data.notes.map((n) => (
              <li key={n.id}>
                <p>{n.body}</p>
                <span className="label">{n.author}, {formatDateTime(n.at)}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
