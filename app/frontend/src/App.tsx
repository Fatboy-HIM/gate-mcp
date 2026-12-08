import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "./api";
import type { Me, ReviewResponse, WorkspaceInfo } from "./types";
import { Review } from "./Review";
import { Gains } from "./Gains";
import { BalanceProof } from "./BalanceProof";
import { SignOff } from "./SignOff";
import { Audit } from "./Audit";
import { Card, message } from "./ui";

const PAGES = [
  { k: "review", l: "Review queue" },
  { k: "gains", l: "Gains and tax" },
  { k: "proof", l: "Balance proof" },
  { k: "signoff", l: "Sign-off" },
  { k: "audit", l: "Audit trail" },
] as const;
type Page = (typeof PAGES)[number]["k"];

function Login({ onDone }: { onDone: () => void }) {
  const [u, setU] = useState("");
  const [p, setP] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api.prime();
      await api.post("/auth/login/", { username: u, password: p });
      onDone();
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="login card" onSubmit={submit}>
      <img src="/ceetrine-wordmark.png" alt="Ceetrine" width={120} />
      <h1>Cee Ledger</h1>
      <label className="label" htmlFor="u">Username</label>
      <input id="u" className="field" autoComplete="username" value={u} onChange={(e) => setU(e.target.value)} />
      <label className="label" htmlFor="p">Password</label>
      <input id="p" className="field" type="password" autoComplete="current-password" value={p} onChange={(e) => setP(e.target.value)} />
      {err && <div className="note bad" role="alert">{err}</div>}
      <button className="btn gold" disabled={busy || !u || !p}>Sign in</button>
    </form>
  );
}

function pageFromHash(): Page {
  const h = location.hash.slice(1);
  return (PAGES.find((p) => p.k === h)?.k ?? "review") as Page;
}

function Workspace({ id, onSignOut }: { id: number; onSignOut: () => void }) {
  const [info, setInfo] = useState<WorkspaceInfo | null>(null);
  const [page, setPage] = useState<Page>(pageFromHash());
  const [version, setVersion] = useState(0);
  const [count, setCount] = useState<number | null>(null);
  const [blockers, setBlockers] = useState(0);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const timer = useRef<number | undefined>(undefined);

  const toast = useCallback((m: string) => {
    setToastMsg(m);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setToastMsg(null), 5000);
  }, []);
  const changed = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    const h = () => setPage(pageFromHash());
    window.addEventListener("hashchange", h);
    return () => window.removeEventListener("hashchange", h);
  }, []);
  useEffect(() => {
    api.get<WorkspaceInfo>(`/workspaces/${id}/`).then(setInfo, (e) => toast(message(e)));
    api.get<ReviewResponse>(`/workspaces/${id}/review/`).then(
      (r) => { setCount(r.items.length); setBlockers(r.items.filter((i) => i.severity === "BLOCK").length); },
      () => undefined,
    );
  }, [id, version, toast]);

  if (!info) return <Card>Loading…</Card>;
  return (
    <>
      <div className="banner">Sample build. Nothing here is tax advice. Rules in use: {info.rulepack}.</div>
      <div className="shell">
        <aside className="rail">
          <div className="brand"><img src="/ceetrine-wordmark.png" alt="Ceetrine" /><div><b>CeeLedger</b><small>by Ceetrine</small></div></div>
          <nav aria-label="Main">
            {PAGES.map((p) => (
              <a key={p.k} href={"#" + p.k} aria-current={page === p.k ? "page" : undefined}>
                {p.l}
                {p.k === "review" && count ? <span className="count" aria-label={`${count} items to review`}>{count}</span> : null}
              </a>
            ))}
          </nav>
        </aside>
        <main className="main">
          <div className="top">
            <div><h1>{PAGES.find((p) => p.k === page)?.l}</h1><span className="label">{info.name} · signed in as {info.role}</span></div>
            <button className="btn sm" onClick={onSignOut}>Sign out</button>
          </div>
          {page === "review" && <Review key={version} ws={id} role={info.role} toast={toast} onChanged={changed} />}
          {page === "gains" && <Gains key={version} ws={id} />}
          {page === "proof" && <BalanceProof key={version} ws={id} role={info.role} toast={toast} onChanged={changed} />}
          {page === "signoff" && <SignOff ws={id} info={info} role={info.role} blockers={blockers} toast={toast} onChanged={changed} />}
          {page === "audit" && <Audit ws={id} version={version} />}
        </main>
      </div>
      {toastMsg && <div className="toast" role="status">{toastMsg}</div>}
    </>
  );
}

export default function App() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const load = useCallback(() => {
    api.get<Me>("/auth/me/").then(setMe, () => setMe(null));
  }, []);
  useEffect(load, [load]);
  if (me === undefined) return <div className="main">Loading…</div>;
  if (me === null) return <Login onDone={load} />;
  const first = me.workspaces[0];
  if (!first) return <div className="main"><Card><h2>No workspace yet</h2><p>Ask the account owner to invite you, or create one through the API.</p></Card></div>;
  return <Workspace id={first.id} onSignOut={() => api.post("/auth/logout/").then(() => setMe(null), () => setMe(null))} />;
}
