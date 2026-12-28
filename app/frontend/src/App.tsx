import { useCallback, useEffect, useRef, useState } from "react";
import { api, onSignal } from "./api";
import type { Me, ReviewResponse, SecurityStatus, WorkspaceInfo } from "./types";
import { Accountant } from "./Accountant";
import { Audit } from "./Audit";
import { BalanceProof } from "./BalanceProof";
import { Gains } from "./Gains";
import { Login } from "./Login";
import { Privacy } from "./Privacy";
import { ReauthProvider } from "./reauth";
import { Review } from "./Review";
import { SecuritySetup } from "./SecurityPanel";
import { applyDensity, readDensity, Settings } from "./Settings";
import { Import } from "./Import";
import { Overview } from "./Overview";
import { AddTransaction } from "./AddTransaction";
import { Rates } from "./Rates";
import { Invitations } from "./Invitations";
import { SignOff } from "./SignOff";
import { YearEnd } from "./YearEnd";
import { Callout, Card, LoadError, Loading, message, rulesLabel, Toast } from "./ui";

interface PageDef { k: string; l: string; group: "books" | "reports" | "more"; only?: "accountant" }

/** In the order the work is done: records in, queue cleared, balances proved, pack signed off. */
const PAGES: PageDef[] = [
  { k: "overview", l: "Overview", group: "books" },
  { k: "import", l: "Import a statement", group: "books" },
  { k: "add", l: "Add a transaction", group: "books" },
  { k: "review", l: "Review queue", group: "books" },
  { k: "proof", l: "Balance proof", group: "books" },
  { k: "signoff", l: "Sign-off", group: "books" },
  { k: "yearend", l: "Year end", group: "books" },
  { k: "gains", l: "Gains and tax", group: "reports" },
  { k: "rates", l: "Exchange rates", group: "reports" },
  { k: "audit", l: "Audit trail", group: "reports" },
  { k: "desk", l: "Accountant desk", group: "more", only: "accountant" },
  { k: "settings", l: "Settings", group: "more" },
];
const GROUPS: { k: PageDef["group"]; l: string }[] = [
  { k: "books", l: "Your books" },
  { k: "reports", l: "Reports" },
  { k: "more", l: "Account" },
];

const isPrivacy = () => location.hash.slice(1).split("/")[0] === "privacy";

function pageFromHash(role: string): string {
  const h = location.hash.slice(1);
  const hit = PAGES.find((p) => p.k === h && (!p.only || p.only === role));
  return hit?.k ?? "overview";
}

function useHashFlag(): boolean {
  const [on, setOn] = useState(isPrivacy());
  useEffect(() => {
    const h = () => setOn(isPrivacy());
    window.addEventListener("hashchange", h);
    return () => window.removeEventListener("hashchange", h);
  }, []);
  return on;
}

function Workspace({ id, me, onSignOut, onSecurityChanged }: { id: number; me: Me; onSignOut: () => void; onSecurityChanged: () => void }) {
  const [info, setInfo] = useState<WorkspaceInfo | null>(null);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [page, setPage] = useState("overview");
  const [version, setVersion] = useState(0);
  const [count, setCount] = useState<number | null>(null);
  const [blockers, setBlockers] = useState(0);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const [menu, setMenu] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const timer = useRef<number | undefined>(undefined);
  const heading = useRef<HTMLHeadingElement>(null);
  const firstPage = useRef(true);
  const role = me.workspaces.find((w) => w.id === id)?.role ?? "owner";

  const toast = useCallback((m: string) => {
    setToastMsg(m);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setToastMsg(null), Math.max(5000, m.length * 90)); // long reasons stay up longer
  }, []);
  const changed = useCallback(() => setVersion((v) => v + 1), []);
  const visible = PAGES.filter((p) => !p.only || p.only === role);

  useEffect(() => {
    const h = () => { if (!isPrivacy()) setPage(pageFromHash(role)); };
    h();
    window.addEventListener("hashchange", h);
    return () => window.removeEventListener("hashchange", h);
  }, [role]);

  useEffect(() => {
    const title = visible.find((p) => p.k === page)?.l ?? "Cee Ledger";
    document.title = `${title} · Cee Ledger`;
  }, [page, visible]);

  // After moving to another page, put focus on its heading so a screen reader announces where you are
  // and the next Tab starts inside the page, not back at the top of the navigation.
  useEffect(() => {
    setMenu(false);
    if (firstPage.current) { firstPage.current = false; return; }
    heading.current?.focus({ preventScroll: false });
  }, [page]);

  // Phone menu: Escape closes it and gives focus back to the button that opened it.
  useEffect(() => {
    if (!menu) return;
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") { setMenu(false); menuButton.current?.focus(); } };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [menu]);

  useEffect(() => {
    api.get<WorkspaceInfo>(`/workspaces/${id}/`).then((w) => { setInfo(w); setLoadErr(null); }, (e) => setLoadErr(message(e)));
    api.get<ReviewResponse>(`/workspaces/${id}/review/`).then(
      (r) => { setCount(r.items.length); setBlockers(r.items.filter((i) => i.severity === "BLOCK").length); },
      () => undefined,
    );
  }, [id, version]);

  if (loadErr && !info) return <main className="main"><LoadError what="Your workspace" error={loadErr} onRetry={changed} /></main>;
  if (!info) return <main className="main"><Loading label="Opening your workspace" rows={4} /></main>;
  const current = visible.find((p) => p.k === page) ?? visible[0]!;

  return (
    <>
      <a className="skip" href="#main-content" onClick={(e) => { e.preventDefault(); heading.current?.focus(); }}>Skip to main content</a>
      <div className="banner">Draft figures only. Cee Ledger does not give tax advice. {rulesLabel(info.rulepack)}.</div>
      <div className="shell">
        <aside className={"rail" + (menu ? " open" : "")}>
          <div className="rail-top">
            <div className="brand"><img src="/ceetrine-mark.png" alt="" width={46} height={16} /><div><b>Cee Ledger</b><small>by Ceetrine</small></div></div>
            <span className="rail-page" aria-hidden="true">{current.l}</span>
            <button ref={menuButton} type="button" className="menu-btn" aria-expanded={menu} aria-controls="main-nav" onClick={() => setMenu((m) => !m)}>
              <span className="menu-icon" aria-hidden="true" />{menu ? "Close" : "Menu"}
              {!menu && count ? <span className="count" aria-hidden="true">{count}</span> : null}
            </button>
          </div>
          <nav aria-label="Main" id="main-nav">
            {GROUPS.map((g) => {
              const items = visible.filter((p) => p.group === g.k);
              if (items.length === 0) return null;
              return (
                <div className="nav-group" key={g.k} role="group" aria-labelledby={"nav-" + g.k}>
                  <span className="nav-label" id={"nav-" + g.k}>{g.l}</span>
                  {items.map((p) => (
                    <a key={p.k} href={"#" + p.k} aria-current={current.k === p.k ? "page" : undefined}>
                      {p.l}
                      {p.k === "review" && count ? <span className="count" aria-label={`${count} items to review`}>{count}</span> : null}
                    </a>
                  ))}
                </div>
              );
            })}
          </nav>
          <div className="rail-foot">
            <span className="who"><b>{me.username}</b><small>{role === "owner" ? "Account owner" : "Accountant"}</small></span>
            <button className="btn sm" onClick={onSignOut}>Sign out</button>
          </div>
        </aside>
        <main className="main" id="main-content">
          <div className="top">
            <div>
              <h1 ref={heading} tabIndex={-1}>{current.l}</h1>
              <span className="label">{info.name}</span>
            </div>
          </div>
          <Invitations invites={me.invitations ?? []} onAnswered={onSecurityChanged} toast={toast} />
          {current.k === "overview" && <Overview key={version} ws={id} role={role} info={info} count={count} blockers={blockers} />}
          {current.k === "review" && <Review key={version} ws={id} role={role} toast={toast} onChanged={changed} />}
          {current.k === "import" && <Import ws={id} role={role} toast={toast} onChanged={changed} />}
          {current.k === "add" && <AddTransaction ws={id} role={role} toast={toast} onChanged={changed} />}
          {current.k === "rates" && <Rates key={version} ws={id} />}
          {current.k === "gains" && <Gains key={version} ws={id} />}
          {current.k === "proof" && <BalanceProof key={version} ws={id} role={role} toast={toast} onChanged={changed} />}
          {current.k === "signoff" && <SignOff ws={id} info={info} role={role} blockers={blockers} toast={toast} onChanged={changed} />}
          {current.k === "yearend" && <YearEnd ws={id} role={role} toast={toast} onChanged={changed} />}
          {current.k === "audit" && <Audit ws={id} version={version} />}
          {current.k === "desk" && role === "accountant" && <Accountant ws={id} toast={toast} onChanged={changed} />}
          {current.k === "settings" && <Settings ws={id} info={info} role={role} toast={toast} onChanged={changed} onSecurityChanged={onSecurityChanged} />}
          <footer className="footer">
            <span>Cee Ledger by Ceetrine</span>
            <a href="#privacy">Privacy notice</a>
          </footer>
        </main>
      </div>
      {toastMsg && <Toast text={toastMsg} onClose={() => setToastMsg(null)} />}
    </>
  );
}

/** Everything the person must finish before opening the books. */
function Gate({ me, onDone, onSignOut }: { me: Me; onDone: () => void; onSignOut: () => void }) {
  const [status, setStatus] = useState<SecurityStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const load = useCallback(() => {
    api.get<SecurityStatus>("/security/").then((s) => { setStatus(s); setErr(null); if (s.missing.length === 0) onDone(); }, (e) => setErr(message(e)));
  }, [onDone]);
  useEffect(load, [load]);
  useEffect(() => {
    if (!toastMsg) return;
    const t = window.setTimeout(() => setToastMsg(null), 5000);
    return () => window.clearTimeout(t);
  }, [toastMsg]);
  if (err && !status) return <main className="main"><LoadError what="Your security settings" error={err} onRetry={load} /></main>;
  if (!status) return <main className="main"><Loading label="Checking your account" rows={3} /></main>;
  return (
    <>
      <SecuritySetup status={status} reload={load} toast={setToastMsg} onSignOut={onSignOut} />
      {toastMsg && <Toast text={toastMsg} onClose={() => setToastMsg(null)} />}
      <span className="sr">{me.username}</span>
    </>
  );
}

export default function App() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [notice, setNotice] = useState<string | null>(null);
  const privacy = useHashFlag();

  const load = useCallback(() => {
    api.get<Me>("/auth/me/").then(setMe, () => setMe(null));
  }, []);
  useEffect(load, [load]);
  useEffect(() => { applyDensity(readDensity()); }, []);

  useEffect(() => onSignal((s) => {
    if (s === "idle") {
      setNotice("You were signed out after a period of no activity. Sign in again to carry on.");
      setMe(null);
    } else load();
  }), [load]);

  const signOut = useCallback(() => {
    setNotice(null);
    api.post("/auth/logout/").then(() => setMe(null), () => setMe(null));
  }, []);

  useEffect(() => {
    if (privacy) document.title = "Privacy notice · Cee Ledger";
  }, [privacy]);

  if (privacy) return <Privacy back="#review" signedIn={!!me} />;
  if (me === undefined) return <main className="main"><Loading label="Loading Cee Ledger" rows={3} /></main>;
  if (me === null) return <Login onDone={() => { setNotice(null); load(); }} notice={notice} />;
  if (me.setup_needed.length > 0) return <ReauthProvider><Gate me={me} onDone={load} onSignOut={signOut} /></ReauthProvider>;
  const first = me.workspaces[0];
  if (!first) {
    return (
      <main className="main">
        <Invitations invites={me.invitations ?? []} onAnswered={load} toast={() => {}} />
        <Card>
          <h2>No workspace yet</h2>
          <p>Your account is not linked to any books. Ask the account owner to invite you using the email address on this account, then reopen this page.</p>
        </Card>
        <Callout tone="info"><a href="#privacy">Read the privacy notice</a></Callout>
      </main>
    );
  }
  return (
    <ReauthProvider>
      <Workspace id={first.id} me={me} onSignOut={signOut} onSecurityChanged={load} />
    </ReauthProvider>
  );
}
