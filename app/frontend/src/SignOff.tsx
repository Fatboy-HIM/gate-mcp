import { useState } from "react";
import { api } from "./api";
import type { Role, WorkspaceInfo } from "./types";
import { Card, Chip, message } from "./ui";

/** Prepare, approve, reopen. The server enforces who may do what and refuses anything out of order;
 *  these buttons only show the steps and report the server's answer. */
export function SignOff({ ws, info, role, blockers, toast, onChanged }: { ws: number; info: WorkspaceInfo; role: Role; blockers: number; toast: (m: string) => void; onChanged: () => void }) {
  const [reopen, setReopen] = useState(false);
  const [reason, setReason] = useState("");
  const [fp, setFp] = useState<string | null>(null);

  async function step(path: string, ok: string, body?: unknown) {
    try {
      const r = await api.post<{ fingerprint?: string }>(`/workspaces/${ws}/${path}`, body);
      if (r.fingerprint) setFp(r.fingerprint);
      toast(ok);
      onChanged();
    } catch (e) {
      toast(message(e));
    }
  }

  return (
    <>
      <Card>
        <h2>Two-person sign-off</h2>
        <ol style={{ margin: 0, paddingLeft: 20, display: "grid", gap: 14 }}>
          <li>
            <b>Prepared by the account owner</b>
            <div className="label">{fp ? `Fingerprint ${fp.slice(0, 12)}…` : blockers ? `${blockers} blocking item${blockers > 1 ? "s" : ""} to clear first` : "Ready to prepare"}</div>
            <button className="btn gold sm" disabled={role !== "owner" || blockers > 0} onClick={() => step("signoff/prepare/", "Pack prepared. A different person must approve it.")}>Prepare the pack</button>
          </li>
          <li>
            <b>Tax rules confirmed by the accountant</b>
            <div className="label">{info.rules_reviewed ? <Chip t="ok">Confirmed</Chip> : "Not confirmed yet"}</div>
            <button className="btn sm" disabled={role !== "accountant" || info.rules_reviewed} onClick={() => step("rules/confirm/", "Rules confirmed. This is recorded in the audit trail.")}>Confirm I have reviewed the rules</button>
          </li>
          <li>
            <b>Approved by the accountant, who did not prepare it</b>
            <div className="label">The server refuses approval if the books changed after the pack was prepared.</div>
            <button className="btn gold sm" disabled={role !== "accountant"} onClick={() => step("signoff/approve/", "Approved. The books are locked.")}>Approve the pack</button>
          </li>
        </ol>
      </Card>
      <Card>
        <h3>Reopen an approved return</h3>
        <p className="label" style={{ marginTop: 0 }}>Reopening unlocks the books and needs a reason. The reason goes into the audit trail.</p>
        {!reopen ? <button className="btn sm" onClick={() => setReopen(true)}>Reopen sign-off</button> : (
          <div style={{ display: "grid", gap: 8, maxWidth: 480 }}>
            <label className="label" htmlFor="reopen-reason">Why is it being reopened?</label>
            <textarea id="reopen-reason" className="field" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />
            <div style={{ display: "flex", gap: 8 }}>
              <button className="btn" onClick={() => { setReopen(false); setReason(""); }}>Cancel</button>
              <button className="btn gold" disabled={reason.trim().length < 8} onClick={async () => { await step("signoff/reopen/", "Reopened. The pack needs approving again.", { reason: reason.trim() }); setReopen(false); setReason(""); }}>Reopen the sign-off</button>
            </div>
          </div>
        )}
      </Card>
    </>
  );
}
