import { useState, type FormEvent } from "react";
import { api, ApiError } from "./api";
import type { LoginResult } from "./types";
import { Callout, message } from "./ui";

/** Sign in: password first, then a code if the account has two-factor sign-in. */
export function Login({ onDone, notice }: { onDone: () => void; notice?: string | null }) {
  const [step, setStep] = useState<"password" | "code">("password");
  const [u, setU] = useState("");
  const [p, setP] = useState("");
  const [code, setCode] = useState("");
  const [recovery, setRecovery] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function password(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api.prime();
      const r = await api.post<LoginResult>("/auth/login/", { username: u.trim(), password: p });
      if (r.step === "code") {
        setStep("code");
        setP("");
      } else {
        onDone();
      }
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  async function second(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api.post<LoginResult>("/auth/login/code/", { code: code.trim() });
      onDone();
    } catch (x) {
      if (x instanceof ApiError && (x.code === "timeout" || x.code === "too_many_tries" || x.code === "account_locked")) {
        setStep("password");
        setCode("");
      }
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-page">
      <div className="login card stack">
        <img src={import.meta.env.BASE_URL + "ceetrine-logo-full.png"} alt="Ceetrine" width={132} height={65} />
        <div>
          <h1>Sign in to Cee Ledger</h1>
          <p className="label">Clear books and tax records for individuals, freelancers and businesses, ready for your accountant.</p>
        </div>
        {notice && <Callout tone="info" title="Signed out" role="status">{notice}</Callout>}
        {step === "password" ? (
          <form className="stack" onSubmit={password}>
            <div className="field-group">
              <label htmlFor="u">Username</label>
              <input id="u" className="field" autoComplete="username" autoCapitalize="none" spellCheck={false} value={u} onChange={(e) => setU(e.target.value)} />
            </div>
            <div className="field-group">
              <label htmlFor="p">Password</label>
              <input id="p" className="field" type="password" autoComplete="current-password" value={p} onChange={(e) => setP(e.target.value)} />
            </div>
            {err && <Callout tone="danger" role="alert">{err}</Callout>}
            <button className="btn gold" disabled={busy || !u || !p}>Sign in</button>
          </form>
        ) : (
          <form className="stack" onSubmit={second}>
            <div className="field-group">
              <label htmlFor="c">{recovery ? "Recovery code" : "Six-digit code"}</label>
              <input
                id="c" className="field num" autoComplete="one-time-code" autoFocus
                inputMode={recovery ? "text" : "numeric"} maxLength={recovery ? 14 : 6} spellCheck={false}
                value={code} onChange={(e) => setCode(recovery ? e.target.value : e.target.value.replace(/\D/g, ""))}
              />
              <p className="hint">
                {recovery ? "Type one of the recovery codes you saved. Each one works once." : "Open your authenticator app and type the code it shows for Cee Ledger."}
              </p>
            </div>
            {err && <Callout tone="danger" role="alert">{err}</Callout>}
            <button className="btn gold" disabled={busy || (recovery ? code.replace(/-/g, "").length < 12 : code.length !== 6)}>Continue</button>
            <div className="row between">
              <button type="button" className="btn ghost sm" onClick={() => { setRecovery(!recovery); setCode(""); setErr(null); }}>
                {recovery ? "Use my authenticator app" : "Use a recovery code"}
              </button>
              <button type="button" className="btn ghost sm" onClick={() => { setStep("password"); setCode(""); setErr(null); }}>Back</button>
            </div>
          </form>
        )}
        <p className="footer-note"><a href="#privacy">Privacy notice</a></p>
      </div>
    </div>
  );
}
