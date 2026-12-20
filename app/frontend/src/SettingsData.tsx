import { useState, type FormEvent } from "react";
import { api } from "./api";
import { isCancelled, useReauth } from "./reauth";
import type { DataRequestRow, Role } from "./types";
import { Callout, Card, Chip, Empty, Field, formatDate, formatDateTime, LoadError, Loading, message, useLoad } from "./ui";

const KINDS: [string, string][] = [
  ["access", "Get a copy of my data"],
  ["correction", "Correct my data"],
  ["erasure", "Delete my data"],
  ["objection", "Object to how my data is used"],
  ["restriction", "Pause the use of my data"],
  ["portability", "Move my data to another service"],
];

const STATUS: Record<DataRequestRow["status"], { t: "warn" | "ok" | "mute"; text: string }> = {
  open: { t: "warn", text: "Open" },
  done: { t: "ok", text: "Done" },
  declined: { t: "mute", text: "Declined" },
};

function Export({ ws, toast }: { ws: number; toast: (m: string) => void }) {
  const confirmed = useReauth();
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function get(type: "json" | "csv") {
    setBusy(type);
    setErr(null);
    try {
      await confirmed(() => api.download(`/workspaces/${ws}/export/${type === "csv" ? "?type=csv" : ""}`, type === "csv" ? "cee-ledger-transactions.csv" : "cee-ledger-export.json"));
      toast("Download started.");
    } catch (x) {
      if (!isCancelled(x)) setErr(message(x));
    } finally {
      setBusy(null);
    }
  }
  return (
    <Card>
      <h3>Download your books</h3>
      <p className="label">Everything in this workspace is yours. The full export has your settings, accounts, transactions, matches and the record of changes. The spreadsheet has transactions only. Each download is recorded in the audit trail.</p>
      {err && <Callout tone="danger" role="alert">{err}</Callout>}
      <div className="row">
        <button className="btn" onClick={() => get("json")} disabled={busy !== null}>{busy === "json" ? "Preparing…" : "Full export (JSON)"}</button>
        <button className="btn" onClick={() => get("csv")} disabled={busy !== null}>{busy === "csv" ? "Preparing…" : "Transactions (CSV)"}</button>
      </div>
    </Card>
  );
}

function Requests() {
  const { data, error, reload } = useLoad(() => api.get<DataRequestRow[]>("/privacy/requests/"), []);
  const [kind, setKind] = useState("access");
  const [detail, setDetail] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    setSent(false);
    try {
      await api.post("/privacy/requests/", { kind, detail: detail.trim() });
      setDetail("");
      setSent(true);
      reload();
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <Card>
        <h3>Ask about your personal data</h3>
        <p className="label">
          You can ask us for a copy of your data, to correct it, delete it, pause its use, stop a use you object to, or move it elsewhere. Our Data Protection Officer replies to every request. If the law still requires us to keep some records, such as tax records, we delete the rest and tell you what we kept and why. Read the <a href="#privacy">privacy notice</a> for the full picture.
        </p>
        <form className="stack" onSubmit={submit}>
          <Field label="What would you like us to do?">
            {(p) => <select {...p} className="field" value={kind} onChange={(e) => setKind(e.target.value)}>{KINDS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>}
          </Field>
          <Field label="Anything we should know" hint="Optional. Do not include passwords or codes.">
            {(p) => <textarea {...p} className="field" rows={3} maxLength={1000} value={detail} onChange={(e) => setDetail(e.target.value)} />}
          </Field>
          {err && <Callout tone="danger" role="alert">{err}</Callout>}
          {sent && <Callout tone="info" title="Request sent" role="status">We have it. You will see the reply below.</Callout>}
          <div><button className="btn gold" disabled={busy}>Send request</button></div>
        </form>
      </Card>
      <Card className="flush">
        <div className="card-pad"><h3>Your requests</h3></div>
        {error ? <div className="card-pad"><LoadError what="Your requests" error={error} onRetry={reload} /></div>
          : !data ? <div className="card-pad"><Loading label="Loading your requests" rows={2} /></div>
          : data.length === 0 ? <div className="card-pad"><Empty title="No requests yet">When you send one, it appears here with our reply.</Empty></div>
          : (
            <div className="tablewrap">
              <table>
                <thead><tr><th>Sent</th><th>Request</th><th>Status</th><th>Our reply</th></tr></thead>
                <tbody>
                  {data.map((r) => (
                    <tr key={r.id}>
                      <td className="num">{formatDateTime(r.created_at)}</td>
                      <td>{r.kind_label}{r.detail && <><br /><span className="label">{r.detail}</span></>}</td>
                      <td><Chip t={STATUS[r.status].t}>{STATUS[r.status].text}</Chip></td>
                      <td>{r.response || <span className="label">{r.status === "open" && r.due_on ? `No reply yet. We aim to reply by ${formatDate(r.due_on)}.` : "No reply yet"}</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
      </Card>
    </div>
  );
}

export function SettingsData({ ws, role, toast }: { ws: number; role: Role; toast: (m: string) => void }) {
  return (
    <div className="stack">
      {role === "owner" && <Export ws={ws} toast={toast} />}
      <Requests />
    </div>
  );
}
