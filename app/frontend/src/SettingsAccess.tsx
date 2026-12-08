import { useState, type FormEvent } from "react";
import { api } from "./api";
import { isCancelled, useReauth } from "./reauth";
import type { SentInvitation, TeamMember } from "./types";
import { Callout, Card, Chip, Dialog, Field, formatDate, LoadError, Loading, message, useLoad } from "./ui";

interface Props { ws: number; toast: (m: string) => void; onChanged: () => void }

const tomorrow = () => {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  return d.toISOString().slice(0, 10);
};

function status(m: TeamMember): { t: "ok" | "mute" | "warn"; text: string } {
  if (m.revoked) return { t: "mute", text: "Removed" };
  if (m.access_ends && m.access_ends < new Date().toISOString().slice(0, 10)) return { t: "warn", text: "Ended" };
  return { t: "ok", text: "Active" };
}

function InviteDialog({ ws, onClose, onDone }: { ws: number; onClose: () => void; onDone: (name: string) => void }) {
  const confirmed = useReauth();
  const [email, setEmail] = useState("");
  const [ends, setEnds] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await confirmed(() => api.post(`/workspaces/${ws}/invitations/`, { email: email.trim(), access_ends: ends || null }));
      onDone(email.trim());
    } catch (x) {
      if (!isCancelled(x)) setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog
      open
      onClose={onClose}
      title="Invite an accountant"
      foot={<>
        <button type="button" className="btn" onClick={onClose}>Cancel</button>
        <button type="submit" form="invite-form" className="btn gold" disabled={busy || !email.trim()}>Send invitation</button>
      </>}
    >
      <form id="invite-form" className="stack" onSubmit={submit}>
        <p className="label">We email the invitation. The accountant signs in with the Cee Ledger account that uses this address, and chooses whether to accept. Nothing is shared until they do.</p>
        <Field label="Accountant's email address">{(p) => <input {...p} className="field" type="email" autoComplete="off" autoCapitalize="none" spellCheck={false} value={email} onChange={(e) => setEmail(e.target.value)} />}</Field>
        <Field label="Access ends on" hint="Optional. Leave empty to keep access until you remove it.">
          {(p) => <input {...p} className="field" type="date" min={tomorrow()} value={ends} onChange={(e) => setEnds(e.target.value)} />}
        </Field>
        {err && <Callout tone="danger" role="alert">{err}</Callout>}
      </form>
    </Dialog>
  );
}

function EndDialog({ ws, member, onClose, onDone }: { ws: number; member: TeamMember; onClose: () => void; onDone: () => void }) {
  const confirmed = useReauth();
  const [ends, setEnds] = useState(member.access_ends ?? "");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await confirmed(() => api.patch(`/workspaces/${ws}/team/${member.id}/`, { access_ends: ends || null }));
      onDone();
    } catch (x) {
      if (!isCancelled(x)) setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog
      open
      onClose={onClose}
      title={`Access for ${member.username}`}
      foot={<>
        <button type="button" className="btn" onClick={onClose}>Cancel</button>
        <button type="submit" form="end-form" className="btn gold" disabled={busy}>Save</button>
      </>}
    >
      <form id="end-form" className="stack" onSubmit={submit}>
        <Field label="Access ends on" hint="Leave empty to keep access until you remove it.">
          {(p) => <input {...p} className="field" type="date" min={tomorrow()} value={ends} onChange={(e) => setEnds(e.target.value)} />}
        </Field>
        {err && <Callout tone="danger" role="alert">{err}</Callout>}
      </form>
    </Dialog>
  );
}

export function SettingsAccess({ ws, toast, onChanged }: Props) {
  const confirmed = useReauth();
  const { data, error, reload } = useLoad(() => api.get<TeamMember[]>(`/workspaces/${ws}/team/`), [ws]);
  const waiting = useLoad(() => api.get<SentInvitation[]>(`/workspaces/${ws}/invitations/`), [ws]);
  const [invite, setInvite] = useState(false);
  const [edit, setEdit] = useState<TeamMember | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  async function setRevoked(m: TeamMember, revoked: boolean) {
    setProblem(null);
    try {
      await confirmed(() => api.patch(`/workspaces/${ws}/team/${m.id}/`, { revoked }));
      toast(revoked ? `${m.username} no longer has access.` : `${m.username} has access again.`);
      reload();
      onChanged();
    } catch (x) {
      if (!isCancelled(x)) setProblem(message(x));
    }
  }

  async function cancel(i: SentInvitation) {
    setProblem(null);
    try {
      await api.post(`/workspaces/${ws}/invitations/${i.id}/cancel/`);
      toast(`Invitation to ${i.masked_email} cancelled.`);
      waiting.reload();
    } catch (x) {
      setProblem(message(x));
    }
  }

  if (error) return <LoadError what="The access list" error={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading who has access" />;

  return (
    <div className="stack">
      <Callout tone="info" title="What an accountant can and cannot do">
        An accountant can read your books, check balances against bank statements, confirm the tax rules, and approve and lock a filing pack. They cannot see your tax identification number. They keep private working notes that you cannot open. Only an accountant can reopen a locked pack, and you can ask them to.
      </Callout>
      <div className="row between">
        <p className="label grow">Everyone who can open this workspace.</p>
        <button className="btn gold" onClick={() => setInvite(true)}>Invite an accountant</button>
      </div>
      {problem && <Callout tone="danger" role="alert">{problem}</Callout>}
      <Card className="flush">
        <div className="tablewrap">
          <table>
            <thead><tr><th>Person</th><th>Role</th><th>Access</th><th><span className="sr">Actions</span></th></tr></thead>
            <tbody>
              {data.map((m) => {
                const s = status(m);
                return (
                  <tr key={m.id}>
                    <td>{m.username}<br /><span className="label">{m.email || "No email"}</span></td>
                    <td>{m.role === "owner" ? "Owner" : "Accountant"}</td>
                    <td><Chip t={s.t}>{s.text}</Chip>{m.role === "accountant" && !m.revoked && <span className="label"> {m.access_ends ? `until ${formatDate(m.access_ends)}` : "no end date"}</span>}</td>
                    <td className="r">
                      {m.role === "accountant" && (
                        <div className="row end">
                          {!m.revoked && <button className="btn sm" onClick={() => setEdit(m)}>Change end date</button>}
                          {m.revoked ? <button className="btn sm" onClick={() => setRevoked(m, false)}>Restore</button> : <button className="btn sm ghost" onClick={() => setRevoked(m, true)}>Remove</button>}
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
      {waiting.data && waiting.data.length > 0 && (
        <Card>
          <div className="stack tight">
            <h3>Waiting for an answer</h3>
            <ul className="plain">
              {waiting.data.map((i) => (
                <li key={i.id} className="row">
                  <span className="grow">{i.masked_email}<span className="label"> sent {formatDate(i.created_at.slice(0, 10))}, open until {formatDate(i.expires_at.slice(0, 10))}{i.access_ends ? `, access would end ${formatDate(i.access_ends)}` : ""}</span></span>
                  <button className="btn sm ghost" onClick={() => cancel(i)}>Cancel</button>
                </li>
              ))}
            </ul>
          </div>
        </Card>
      )}
      {invite && <InviteDialog ws={ws} onClose={() => setInvite(false)} onDone={(n) => { setInvite(false); toast(`Invitation sent to ${n}.`); waiting.reload(); }} />}
      {edit && <EndDialog ws={ws} member={edit} onClose={() => setEdit(null)} onDone={() => { setEdit(null); toast("Access updated."); reload(); }} />}
    </div>
  );
}

