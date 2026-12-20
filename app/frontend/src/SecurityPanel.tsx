import { useState, type FormEvent, useEffect } from "react";
import { api } from "./api";
import { isCancelled, useReauth } from "./reauth";
import type { MfaStart, SecurityStatus } from "./types";
import { Callout, Card, Chip, Dialog, Field, formatDateTime, message } from "./ui";

interface Props {
  status: SecurityStatus;
  reload: () => void;
  toast: (m: string) => void;
}

const EVENT_TEXT: Record<string, string> = {
  login_ok: "Signed in",
  login_failed: "Wrong password at sign-in",
  login_code_failed: "Wrong code at sign-in",
  recovery_code_used: "Signed in with a recovery code",
  reauth_failed: "Password check failed",
  password_changed: "Password changed",
  other_sessions_ended: "Signed out other devices",
  email_code_sent: "Email code sent",
  email_verified: "Email address verified",
  phone_code_sent: "Text code sent",
  phone_verified: "Phone number verified",
  mfa_enabled: "Two-factor sign-in turned on",
  mfa_disabled: "Two-factor sign-in turned off",
  recovery_codes_renewed: "New recovery codes created",
};

/** Verify an email address or a phone number with a six-digit code. */
function ContactCard({ kind, status, reload, toast }: Props & { kind: "email" | "phone" }) {
  const isEmail = kind === "email";
  const info = isEmail ? status.email : status.phone;
  const shown = isEmail ? status.email.address : status.phone.number;
  const unavailable = !isEmail && !status.phone.available;
  const [editing, setEditing] = useState(!info.verified && !shown);
  const [value, setValue] = useState("");
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function send(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      const r = await api.post<{ sent_to: string }>(isEmail ? "/security/email/" : "/security/phone/", isEmail ? { email: value } : { phone: value });
      setSentTo(r.sent_to);
      setCode("");
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  async function verify(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api.post(isEmail ? "/security/email/verify/" : "/security/phone/verify/", { code: code.trim() });
      toast(isEmail ? "Email address verified." : "Phone number verified.");
      setSentTo(null);
      setEditing(false);
      setValue("");
      reload();
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  const title = isEmail ? "Email address" : "Phone number";
  return (
    <Card>
      <div className="row between">
        <h3>{title}</h3>
        {info.verified ? <Chip t="ok">Verified</Chip> : shown ? <Chip t="warn">Not verified</Chip> : <Chip t="mute">Not added</Chip>}
      </div>
      {unavailable && (
        <Callout tone="warn" title="Text messages are not set up yet">
          This server cannot send text messages, so a phone number cannot be verified for now. Ask the person who runs Cee Ledger to connect a text-message service.
        </Callout>
      )}
      {shown && !editing && sentTo === null && (
        <div className="row between">
          <span className="num">{shown}</span>
          <div className="row">
            {!info.verified && !unavailable && (
              <button className="btn sm" onClick={() => setEditing(true)}>Verify now</button>
            )}
            <button className="btn sm ghost" onClick={() => { setEditing(true); setValue(""); }}>Change</button>
          </div>
        </div>
      )}
      {editing && sentTo === null && !unavailable && (
        <form className="stack" onSubmit={send}>
          <Field
            label={isEmail ? "Your email address" : "Your phone number"}
            hint={isEmail ? "We send a six-digit code to this address." : "Include the country code, or start with 0 for a Nigerian number. We send a six-digit code by text."}
            error={err}
          >
            {(p) => (
              <input {...p} className="field" type={isEmail ? "email" : "tel"} inputMode={isEmail ? "email" : "tel"} autoComplete={isEmail ? "email" : "tel"} value={value} onChange={(e) => setValue(e.target.value)} />
            )}
          </Field>
          <div className="row">
            <button className="btn gold" disabled={busy || !value.trim()}>Send code</button>
            {shown && <button type="button" className="btn ghost" onClick={() => { setEditing(false); setErr(null); }}>Cancel</button>}
          </div>
        </form>
      )}
      {sentTo !== null && (
        <form className="stack" onSubmit={verify}>
          <Field label={`Code sent to ${sentTo}`} hint="The code works for 10 minutes." error={err}>
            {(p) => <input {...p} className="field num" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />}
          </Field>
          <div className="row">
            <button className="btn gold" disabled={busy || code.length !== 6}>Verify</button>
            <button type="button" className="btn ghost" onClick={() => { setSentTo(null); setErr(null); }}>Use a different {isEmail ? "address" : "number"}</button>
          </div>
        </form>
      )}
    </Card>
  );
}

function groups(secret: string) {
  return secret.replace(/(.{4})/g, "$1 ").trim();
}

function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const [saved, setSaved] = useState(false);
  const text = "Cee Ledger recovery codes\nEach code works once.\n\n" + codes.join("\n") + "\n";
  function download() {
    const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "cee-ledger-recovery-codes.txt";
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return (
    <div className="stack">
      <Callout tone="warn" title="Save these codes now">
        If you lose your phone, each code lets you sign in once. They are shown only this time. Store them somewhere private, such as a password manager.
      </Callout>
      <ul className="recovery" aria-label="Recovery codes">
        {codes.map((c) => <li key={c} className="num">{c}</li>)}
      </ul>
      <div className="row">
        <button className="btn sm" onClick={() => navigator.clipboard?.writeText(codes.join("\n"))}>Copy</button>
        <button className="btn sm" onClick={download}>Download as a text file</button>
      </div>
      <label className="switch"><input type="checkbox" role="switch" checked={saved} onChange={(e) => setSaved(e.target.checked)} /><span>I have saved my recovery codes</span></label>
      <div><button className="btn gold" disabled={!saved} onClick={onDone}>Done</button></div>
    </div>
  );
}

/** Authenticator-app sign-in: set up, get new recovery codes, turn off. */
function MfaCard({ status, reload, toast }: Props) {
  const confirmed = useReauth();
  const [start, setStart] = useState<MfaStart | null>(null);
  const [code, setCode] = useState("");
  const [codes, setCodes] = useState<string[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [offOpen, setOffOpen] = useState(false);
  const mustKeep = status.required.mfa;

  async function begin() {
    setBusy(true);
    setErr(null);
    try {
      setStart(await confirmed(() => api.post<MfaStart>("/security/mfa/start/")));
      setCode("");
    } catch (x) {
      if (!isCancelled(x)) setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  async function confirm(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      const r = await api.post<{ recovery_codes: string[] }>("/security/mfa/confirm/", { code: code.trim() });
      setCodes(r.recovery_codes);
      setStart(null);
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  async function renew() {
    setBusy(true);
    setErr(null);
    try {
      const r = await confirmed(() => api.post<{ recovery_codes: string[] }>("/security/mfa/recovery/"));
      setCodes(r.recovery_codes);
    } catch (x) {
      if (!isCancelled(x)) setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  async function turnOff() {
    setBusy(true);
    try {
      await confirmed(() => api.post("/security/mfa/disable/"));
      setOffOpen(false);
      toast("Two-factor sign-in is off.");
      reload();
    } catch (x) {
      if (!isCancelled(x)) setErr(message(x));
      setOffOpen(false);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <div className="row between">
        <h3>Two-factor sign-in</h3>
        {status.mfa.enabled ? <Chip t="ok">On</Chip> : <Chip t={mustKeep ? "warn" : "mute"}>Off</Chip>}
      </div>
      <p className="label">
        Signing in then needs a six-digit code from an authenticator app on your phone, as well as your password. Anyone who steals your password still cannot get in.
        {mustKeep ? " Accountants must keep this on, because they approve filings." : ""}
      </p>
      {err && <Callout tone="danger" role="alert">{err}</Callout>}

      {codes && <RecoveryCodes codes={codes} onDone={() => { setCodes(null); toast("Recovery codes saved."); reload(); }} />}

      {!codes && !status.mfa.enabled && !start && (
        <div><button className="btn gold" onClick={begin} disabled={busy}>Set up two-factor sign-in</button></div>
      )}

      {!codes && start && (
        <form className="stack" onSubmit={confirm}>
          <ol className="how">
            <li>Install an authenticator app on your phone, such as Google Authenticator, Microsoft Authenticator or Aegis.</li>
            <li>Scan this square with the app, or type the key under it.</li>
            <li>Type the six-digit code the app shows.</li>
          </ol>
          <div className="qr">
            <img src={"data:image/svg+xml;utf8," + encodeURIComponent(start.qr_svg)} alt="QR code for your authenticator app" width={176} height={176} />
            <div>
              <span className="label">Key to type in by hand</span>
              <div className="num keybox">{groups(start.secret)}</div>
            </div>
          </div>
          <Field label="Six-digit code" error={null}>
            {(p) => <input {...p} className="field num" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />}
          </Field>
          <div className="row">
            <button className="btn gold" disabled={busy || code.length !== 6}>Turn on</button>
            <button type="button" className="btn ghost" onClick={() => { setStart(null); setErr(null); }}>Cancel</button>
          </div>
        </form>
      )}

      {!codes && status.mfa.enabled && (
        <div className="stack">
          <p>
            {status.mfa.recovery_left === 0
              ? "You have no recovery codes left. Create a new set so you cannot be locked out."
              : `${status.mfa.recovery_left} recovery ${status.mfa.recovery_left === 1 ? "code is" : "codes are"} left.`}
          </p>
          <div className="row">
            <button className="btn sm" onClick={renew} disabled={busy}>Create new recovery codes</button>
            {!mustKeep && <button className="btn sm danger" onClick={() => setOffOpen(true)} disabled={busy}>Turn off</button>}
          </div>
        </div>
      )}

      <Dialog
        open={offOpen}
        onClose={() => setOffOpen(false)}
        title="Turn off two-factor sign-in?"
        foot={<>
          <button className="btn" onClick={() => setOffOpen(false)}>Keep it on</button>
          <button className="btn danger" onClick={turnOff} disabled={busy}>Turn off</button>
        </>}
      >
        <p>Your account will be protected by your password alone, and your recovery codes will stop working.</p>
      </Dialog>
    </Card>
  );
}

function PasswordCard({ toast }: Pick<Props, "toast">) {
  const [old, setOld] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const mismatch = again !== "" && next !== again;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api.post("/auth/password/", { old_password: old, new_password: next });
      setOld(""); setNext(""); setAgain("");
      toast("Password changed. Other devices have been signed out.");
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card>
      <h3>Password</h3>
      <form className="stack" onSubmit={submit}>
        <Field label="Current password">{(p) => <input {...p} className="field" type="password" autoComplete="current-password" value={old} onChange={(e) => setOld(e.target.value)} />}</Field>
        <Field label="New password" hint="At least 15 characters. A few random words is easier to remember and harder to guess than a short mix of symbols.">
          {(p) => <input {...p} className="field" type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />}
        </Field>
        <Field label="New password again" error={mismatch ? "The two passwords are different." : err}>
          {(p) => <input {...p} className="field" type="password" autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} />}
        </Field>
        <div><button className="btn gold" disabled={busy || !old || next.length < 15 || mismatch || !again}>Change password</button></div>
      </form>
    </Card>
  );
}

interface SessionRow { id: string; current: boolean; device: string; ip: string; signed_in_at: number | null; last_seen: number | null }

function SessionsCard({ toast }: Pick<Props, "toast">) {
  const confirmed = useReauth();
  const [rows, setRows] = useState<SessionRow[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const load = () => api.get<SessionRow[]>("/auth/sessions/").then(setRows).catch((x) => setErr(message(x)));
  useEffect(() => { void load(); }, []);
  async function end(path: string, done: (n: number) => string) {
    setBusy(true);
    setErr(null);
    try {
      const r = await confirmed(() => api.post<{ ended: number }>(path));
      toast(done(r.ended));
      await load();
    } catch (x) {
      if (!isCancelled(x)) setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  const when = (t: number | null) => (t ? new Date(t * 1000).toLocaleString("en-NG") : "");
  return (
    <Card>
      <h3>Signed-in devices</h3>
      <p className="label">Lost a phone, or used a shared computer? End the sign-ins you do not recognise.</p>
      {err && <p role="alert">{err}</p>}
      <ul className="stack">
        {(rows ?? []).map((r) => (
          <li key={r.id} className="row">
            <span>{deviceLabel(r.device) || "Unknown device"}{r.current ? " (this device)" : ""}<span className="label"> · {r.ip || "address unknown"} · last active {when(r.last_seen)}</span></span>
            {!r.current && <button className="btn" type="button" disabled={busy} onClick={() => end(`/auth/sessions/${r.id}/end/`, () => "Signed that device out.")}>Sign out</button>}
          </li>
        ))}
      </ul>
      {(rows ?? []).length > 1 && (
        <div><button className="btn" type="button" disabled={busy} onClick={() => end("/auth/sessions/end-others/", (n) => `Signed out ${n} other ${n === 1 ? "device" : "devices"}.`)}>Sign out all other devices</button></div>
      )}
    </Card>
  );
}

function ActivityCard({ status }: Pick<Props, "status">) {
  return (
    <Card className="flush">
      <div className="card-pad"><h3>Recent activity</h3><p className="label">Sign-ins and security changes on your account. If something here is not you, change your password.</p></div>
      {status.events.length === 0 ? (
        <p className="card-pad label">Nothing yet.</p>
      ) : (
        <div className="tablewrap">
          <table>
            <thead><tr><th>When</th><th>What happened</th><th>Where from</th></tr></thead>
            <tbody>
              {status.events.map((e, i) => (
                <tr key={i}>
                  <td className="num">{formatDateTime(e.at)}</td>
                  <td>{EVENT_TEXT[e.kind] ?? e.kind}</td>
                  <td className="label">{deviceLabel(e.agent)}{e.ip ? ` · ${e.ip}` : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

/** Everything about how a person signs in and proves who they are. Used in Settings. */
export function SecurityPanel(props: Props) {
  return (
    <div className="stack">
      <div className="grid2">
        <ContactCard kind="email" {...props} />
        <ContactCard kind="phone" {...props} />
      </div>
      <MfaCard {...props} />
      <PasswordCard toast={props.toast} />
      <SessionsCard toast={props.toast} />
      <ActivityCard status={props.status} />
    </div>
  );
}

const WHY: Record<string, string> = {
  email: "Verify your email address, so we can reach you about your account.",
  mfa: "Turn on two-factor sign-in, because accountants approve and lock filings.",
  phone: "Verify your phone number, as a second way to reach you.",
};

/** Shown instead of the app until everything the person's role requires is done. */
export function SecuritySetup({ status, reload, toast, onSignOut }: Props & { onSignOut: () => void }) {
  const need = status.missing;
  return (
    <main className="setup stack loose">
      <div className="page-head">
        <div>
          <h1>Finish setting up your account</h1>
          <p className="desc">Before you open the books, {need.length === 1 ? "one thing" : `${need.length} things`} still {need.length === 1 ? "needs" : "need"} doing. This protects the financial records you look after.</p>
        </div>
        <div className="actions"><button className="btn sm" onClick={onSignOut}>Sign out</button></div>
      </div>
      <ul className="todo">
        {(["email", "mfa", "phone"] as const).filter((k) => status.required[k]).map((k) => (
          <li key={k}>{need.includes(k) ? <Chip t="warn">To do</Chip> : <Chip t="ok">Done</Chip>}<span>{WHY[k]}</span></li>
        ))}
      </ul>
      {need.includes("email") && <ContactCard kind="email" status={status} reload={reload} toast={toast} />}
      {need.includes("mfa") && <MfaCard status={status} reload={reload} toast={toast} />}
      {need.includes("phone") && <ContactCard kind="phone" status={status} reload={reload} toast={toast} />}
    </main>
  );
}

/** "Chrome on Android" from a browser's user-agent text, so a person can recognise their own device. Falls back to "Unknown device". */
export function deviceLabel(agent: string | null | undefined): string {
  const a = agent ?? "";
  const browser = /Edg\//.test(a) ? "Edge" : /OPR\/|Opera/.test(a) ? "Opera" : /Firefox\//.test(a) ? "Firefox"
    : /Chrome\/|CriOS\//.test(a) ? "Chrome" : /Safari\//.test(a) ? "Safari" : "";
  const os = /Android/.test(a) ? "Android" : /iPhone|iPad|iOS/.test(a) ? "iPhone or iPad" : /Windows/.test(a) ? "Windows"
    : /Mac OS X|Macintosh/.test(a) ? "Mac" : /Linux/.test(a) ? "Linux" : "";
  if (!browser && !os) return a ? "Unknown device" : "Unknown device";
  return [browser || "A browser", os && `on ${os}`].filter(Boolean).join(" ");
}
