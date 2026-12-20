import { useRef, useState } from "react";
import { api, ApiError } from "./api";
import type { Role, WorkspaceInfo } from "./types";
import { Callout, Card, Chip, Dialog, Field, ReauthDialog, formatDateTime, message, plural, rulesLabel } from "./ui";

/** Prepare, approve, reopen. The server enforces who may do what and refuses anything out of order;
 *  these buttons only show the steps and report the server's answer. Approving and reopening ask for the
 *  password again first, so a refusal with code "reauth" opens the confirmation dialog and then retries. */
export function SignOff({ ws, info, role, blockers, toast, onChanged }: { ws: number; info: WorkspaceInfo; role: Role; blockers: number; toast: (m: string) => void; onChanged: () => void }) {
  const [reopen, setReopen] = useState(false);
  const [reason, setReason] = useState("");
  const [fp, setFp] = useState<string | null>(null);
  const [reauth, setReauth] = useState(false);
  const retry = useRef<(() => Promise<boolean>) | null>(null);

  /** Returns true when the server accepted the step. */
  async function step(path: string, ok: string, body?: unknown): Promise<boolean> {
    try {
      const r = await api.post<{ fingerprint?: string }>(`/workspaces/${ws}/${path}`, body);
      if (r.fingerprint) setFp(r.fingerprint);
      toast(ok);
      onChanged();
      return true;
    } catch (e) {
      if (e instanceof ApiError && e.code === "reauth") {
        retry.current = () => step(path, ok, body);
        setReauth(true);
      } else {
        toast(message(e));
      }
      return false;
    }
  }

  const so = info.signoff;
  const prepared = so.prepared_by !== null;
  const locked = so.locked;
  const fingerprint = fp ? fp.slice(0, 12) : so.fingerprint;
  const owner = role === "owner";
  const accountant = role === "accountant";
  const closeReopen = () => { setReopen(false); setReason(""); };
  const submitReopen = async () => {
    const text = reason.trim();
    const done = owner
      ? await step("signoff/request-reopen/", "Request recorded in the audit trail. Tell your accountant, who can then reopen the sign-off.", { reason: text })
      : await step("signoff/reopen/", "Sign-off reopened. The pack needs approving again.", { reason: text });
    if (done) closeReopen();
    else if (retry.current) setReopen(false);
  };

  return (
    <>
      <p className="lede">
        Sign-off takes two different accounts. The account owner prepares the filing pack, then the accountant confirms the tax rules and approves it. Approval here is an internal check, not a filing: only you or a tax agent accredited by the tax authority can file the return.
        Approving locks the books, so the figures cannot change without a recorded reopen.
      </p>
      <Card>
        <h2 className="sr">Steps</h2>
        <ol className="steps">
          <li className={prepared ? "done" : undefined}>
            <div className="stack tight">
              <h3>Prepare the pack</h3>
              <p className="label">
                The account owner does this once every blocking item is cleared. Preparing fixes the accounting method and records a fingerprint,
                a short code that identifies exactly what the books held at that moment.
              </p>
              <div className="label">
                {prepared ? <>Prepared by {so.prepared_by}{so.prepared_at && <>, {formatDateTime(so.prepared_at)}</>}. Fingerprint <b className="num">{fingerprint}</b>.</>
                  : blockers ? <>{plural(blockers, "blocking item")} to clear first. <a href="#review">Open the review queue</a>.</>
                  : "Nothing is blocking the pack."}
              </div>
            </div>
            <div className="act">
                <button className={"btn" + (owner ? " gold" : "")} disabled={!owner || blockers > 0 || locked} onClick={() => step("signoff/prepare/", "Pack prepared. A different person must approve it.")}>Prepare pack</button>
                {!owner ? <span className="label">Only the account owner prepares the pack.</span> : locked ? <span className="label">The books are locked. Reopen the sign-off to prepare again.</span> : null}
            </div>
          </li>
          <li className={info.rules_reviewed ? "done" : undefined}>
            <div className="stack tight">
              <h3>Confirm the tax rules</h3>
              <p className="label">
                The accountant confirms they have reviewed the tax rules Cee Ledger applies ({rulesLabel(info.rulepack)}). Until then, every figure is unverified.
              </p>
              <div>{info.rules_reviewed ? <Chip t="ok">Rules confirmed</Chip> : <Chip t="warn">Not confirmed yet</Chip>}</div>
            </div>
            <div className="act">
                <button className={"btn" + (accountant && !info.rules_reviewed ? " gold" : "")} disabled={!accountant || info.rules_reviewed} onClick={() => step("rules/confirm/", "Rules confirmed. This is recorded in the audit trail.")}>Confirm rules</button>
                {!accountant && !info.rules_reviewed && <span className="label">Only the accountant confirms the rules.</span>}
            </div>
          </li>
          <li className={locked ? "done" : undefined}>
            <div className="stack tight">
              <h3>Approve the pack</h3>
              <p className="label">
                The accountant approves it, and must be a different person from whoever prepared it. The server refuses approval if the books changed after the pack was prepared.
                You will be asked for your password again, and for your authenticator code if you use one.
              </p>
              <div>
                {locked ? <Chip t="ok">Approved</Chip> : prepared ? <Chip t="info">Waiting for approval</Chip> : <Chip t="mute">Not prepared yet</Chip>}
                {locked && so.approved_by && <span className="label"> By {so.approved_by}{so.approved_at && <>, {formatDateTime(so.approved_at)}</>}. The books are locked.</span>}
              </div>
            </div>
            <div className="act">
                <button className={"btn" + (accountant && info.rules_reviewed ? " gold" : "")} disabled={!accountant || !prepared || locked} onClick={() => step("signoff/approve/", "Pack approved. The books are locked.")}>Approve pack</button>
                {!accountant ? <span className="label">Only the accountant approves the pack.</span> : !prepared ? <span className="label">The owner has to prepare the pack first.</span> : null}
            </div>
          </li>
        </ol>
      </Card>
      <Card>
        <h3>Reopen an approved sign-off</h3>
        <p className="label">
          Reopening unlocks the books so figures can change, and the pack then needs approving again. A reason is required and goes into the audit trail.
          {owner && " Only the accountant can reopen, so your request is recorded for them."}
          {!locked && " The books are open now, so there is nothing to reopen."}
        </p>
        <div className="row" style={{ marginTop: 12 }}>
          <button className="btn" disabled={!locked} onClick={() => setReopen(true)}>{owner ? "Ask the accountant to reopen" : "Reopen sign-off"}</button>
        </div>
      </Card>
      <Callout tone="warn" title="Before you rely on these figures">
        <p>Cee Ledger is a bookkeeping aid. It does not file returns or give tax advice, and its rules are a prototype until a tax professional confirms them.</p>
      </Callout>
      <Dialog
        open={reopen}
        onClose={closeReopen}
        title={owner ? "Ask the accountant to reopen" : "Reopen sign-off"}
        foot={<>
          <button className="btn" onClick={closeReopen}>Cancel</button>
          <button className="btn gold" disabled={reason.trim().length < 8} onClick={submitReopen}>{owner ? "Record request" : "Reopen sign-off"}</button>
        </>}
      >
        <Field label="Why is it being reopened?" hint="At least 8 characters. The reason is written to the audit trail.">
          {(f) => <textarea {...f} className="field" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />}
        </Field>
      </Dialog>
      <ReauthDialog
        reason="Approving and reopening change the signed-off books, so Cee Ledger asks for your password again."
        open={reauth}
        onClose={() => { setReauth(false); retry.current = null; }}
        onDone={async () => {
          setReauth(false);
          const again = retry.current;
          retry.current = null;
          if (again) {
            const ok = await again();
            if (ok) closeReopen();
          }
        }}
      />
    </>
  );
}
