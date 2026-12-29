import { useCallback, useEffect, useRef, useState } from "react";
import { motion } from "motion/react";
import { api, onSignal } from "./api";
import type { Me, Profile, ReviewResponse, Role, SecurityStatus, WorkspaceInfo } from "./types";
import { Accountant } from "./Accountant";
import { Audit } from "./Audit";
import { BalanceProof } from "./BalanceProof";
import { Gains } from "./Gains";
import { Login } from "./Login";
import { Marketplace } from "./Marketplace";
import { MarketplaceProfile } from "./MarketplaceProfile";
import { Privacy } from "./Privacy";
import { ReauthProvider } from "./reauth";
import { Review } from "./Review";
import { SecuritySetup } from "./SecurityPanel";
import { applyDensity, readDensity, Settings } from "./Settings";
import { Import } from "./Import";
import { Home } from "./Home";
import { Transactions } from "./Transactions";
import { useAppUpdate, useInstall } from "./pwa";
import { THEME_CHOICES, useTheme, type ThemeChoice } from "./theme";
import { PageActionsSlot } from "./pageActions";
import { AddTransaction } from "./AddTransaction";
import { Rates } from "./Rates";
import { Invitations } from "./Invitations";
import { SignOff } from "./SignOff";
import { YearEnd } from "./YearEnd";
import { Callout, Card, LoadError, Loading, message, plural, rulesLabel, Toast } from "./ui";
import { Icon, useWindowClass } from "./layout";
import { roleLabel } from "./profile";
import { readChosenWorkspace, rememberWorkspace, WorkspaceSwitcher } from "./WorkspaceSwitcher";

type Dest = "home" | "review" | "books" | "reports" | "accountants" | "more";
interface PageDef { k: string; l: string; short?: string; group: "books" | "reports" | "accountants" | "more"; dest: Dest; only?: "accountant" }

/** In the order the work is done: records in, queue cleared, balances proved, pack signed off. */
const PAGES: PageDef[] = [
  { k: "overview", l: "Home", group: "books", dest: "home" },
  { k: "transactions", l: "Transactions", group: "books", dest: "books" },
  { k: "import", l: "Import a statement", short: "Import", group: "books", dest: "books" },
  { k: "add", l: "Add a transaction", short: "Add", group: "books", dest: "books" },
  { k: "review", l: "Review queue", group: "books", dest: "review" },
  { k: "proof", l: "Balance proof", group: "books", dest: "books" },
  { k: "signoff", l: "Sign-off", group: "books", dest: "books" },
  { k: "yearend", l: "Year end", group: "books", dest: "books" },
  { k: "gains", l: "Gains and tax", group: "reports", dest: "reports" },
  { k: "rates", l: "Exchange rates", group: "reports", dest: "reports" },
  { k: "audit", l: "Audit trail", group: "reports", dest: "reports" },
  { k: "accountants", l: "Find an accountant", group: "accountants", dest: "accountants" },
  { k: "for-accountants", l: "For accountants", group: "accountants", dest: "accountants" },
  { k: "desk", l: "Accountant desk", group: "more", dest: "more", only: "accountant" },
  { k: "settings", l: "Settings", group: "more", dest: "more" },
];
const GROUPS: { k: PageDef["group"]; l: string }[] = [
  { k: "books", l: "Your books" },
  { k: "reports", l: "Reports" },
  { k: "accountants", l: "Accountants" },
  { k: "more", l: "Account" },
];

/**
 * The five destinations of the navigation bar (compact) and the navigation rail (medium and expanded). Material 3 asks
 * for three to five; the pages inside Books, Reports and More are one tap further, in a row of links under the bar, so
 * every page is at most two taps away. On large screens the labelled rail lists every page instead.
 */
const DESTS: { k: Dest; l: string; icon: "home" | "review" | "books" | "reports" | "people" | "more" }[] = [
  { k: "home", l: "Home", icon: "home" },
  { k: "review", l: "Review", icon: "review" },
  { k: "books", l: "Books", icon: "books" },
  { k: "reports", l: "Reports", icon: "reports" },
  { k: "accountants", l: "Accountants", icon: "people" },
  { k: "more", l: "More", icon: "more" },
];
/** Where a destination opens the first time: the page that person is most likely to need there. */
const FIRST: Record<Dest, (role: string) => string> = {
  home: () => "overview",
  review: () => "review",
  books: (role) => (role === "owner" ? "import" : "proof"),
  reports: () => "gains",
  accountants: () => "accountants",
  more: (role) => (role === "accountant" ? "desk" : "settings"),
};

const isPrivacy = () => location.hash.slice(1).split("/")[0] === "privacy";

/** "#settings/accounts" opens Settings; the part after the slash belongs to the page. */
function pageFromHash(role: string): string {
  const h = location.hash.slice(1).split("/")[0];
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

const THEME_ICON: Record<ThemeChoice, "sun" | "moon" | "device"> = { light: "sun", dark: "moon", system: "device" };
const THEME_SHORT: Record<ThemeChoice, string> = { light: "Light", dark: "Dark", system: "System" };

/** Light, dark or the device's setting, as three pressable buttons. The same choice as Settings, Display. */
function ThemeSwitch({ tone = "light" }: { tone?: "light" | "dark" }) {
  const { choice, set } = useTheme();
  return (
    <div className={"theme-switch " + tone} role="group" aria-label="Theme">
      {(["light", "dark", "system"] as ThemeChoice[]).map((k) => (
        <button key={k} type="button" aria-pressed={choice === k} title={THEME_CHOICES.find((c) => c.k === k)!.l} onClick={() => set(k)}>
          <Icon name={THEME_ICON[k]} size={18} /><span>{THEME_SHORT[k]}</span>
        </button>
      ))}
    </div>
  );
}

/** "Install Cee Ledger" where the browser offers it (Chrome on Android and computers), and how to do it on an iPhone. */
function InstallOffer({ tone = "light" }: { tone?: "light" | "dark" }) {
  const { canInstall, iosHint, install } = useInstall();
  if (canInstall) return <button type="button" className={"btn install-btn " + tone} onClick={() => void install()}><Icon name="install" size={18} />Install Cee Ledger</button>;
  if (iosHint) return <p className={"install-hint " + tone}>To install on this iPhone or iPad, tap <b>Share</b>, then <b>Add to Home Screen</b>.</p>;
  return null;
}

/** Your name, the theme, installing the app, the privacy notice and Sign out, behind one button in the top app bar. */
function AccountMenu({ username, role, onSignOut }: { username: string; role: Role; onSignOut: () => void }) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); button.current?.focus(); } };
    const down = (e: PointerEvent) => { if (wrap.current && !wrap.current.contains(e.target as Node)) setOpen(false); };
    window.addEventListener("keydown", key);
    document.addEventListener("pointerdown", down);
    return () => { window.removeEventListener("keydown", key); document.removeEventListener("pointerdown", down); };
  }, [open]);
  return (
    <div className="account-menu" ref={wrap}>
      <button ref={button} type="button" className="icon-btn" aria-expanded={open} aria-controls="account-menu" aria-label={`Your account, ${username}`} onClick={() => setOpen((o) => !o)}>
        <Icon name="account" />
      </button>
      {open && (
        <div className="popover end" id="account-menu">
          <div className="who"><b>{username}</b><small className="label">{roleLabel(role)}</small></div>
          <div className="popover-section"><span className="label">Theme</span><ThemeSwitch /></div>
          <InstallOffer />
          <a className="popover-link" href="#settings/display" onClick={() => setOpen(false)}>Display settings</a>
          <a className="popover-link" href="#privacy" onClick={() => setOpen(false)}>Privacy notice</a>
          <button type="button" className="btn" onClick={onSignOut}>Sign out</button>
        </div>
      )}
    </div>
  );
}

function Workspace({ id, me, onSignOut, onSecurityChanged, onSwitch }: { id: number; me: Me; onSignOut: () => void; onSecurityChanged: () => void; onSwitch: (id: number) => void }) {
  const [info, setInfo] = useState<WorkspaceInfo | null>(null);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [page, setPage] = useState("overview");
  const [version, setVersion] = useState(0);
  const [count, setCount] = useState<number | null>(null);
  const [blockers, setBlockers] = useState(0);
  const [rateGaps, setRateGaps] = useState(0);
  const [actionsEl, setActionsEl] = useState<HTMLDivElement | null>(null);
  const update = useAppUpdate();
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const heading = useRef<HTMLHeadingElement>(null);
  const firstPage = useRef(true);
  const lastIn = useRef<Partial<Record<Dest, string>>>({});
  const wc = useWindowClass();
  const role = me.workspaces.find((w) => w.id === id)?.role ?? "owner";

  const toast = useCallback((m: string) => {
    setToastMsg(m);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setToastMsg(null), Math.max(5000, m.length * 90)); // long reasons stay up longer
  }, []);
  const changed = useCallback(() => setVersion((v) => v + 1), []);
  // Show the new profile at once (the card closes without a flicker), then reload the workspace and the switcher's list.
  const profileChanged = useCallback((p: Profile) => {
    setInfo((i) => (i ? { ...i, profile: p } : i));
    setVersion((v) => v + 1);
    onSecurityChanged();
  }, [onSecurityChanged]);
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
    if (firstPage.current) { firstPage.current = false; return; }
    heading.current?.focus({ preventScroll: false });
  }, [page]);

  useEffect(() => {
    api.get<WorkspaceInfo>(`/workspaces/${id}/`).then((w) => { setInfo(w); setLoadErr(null); }, (e) => setLoadErr(message(e)));
    api.get<ReviewResponse>(`/workspaces/${id}/review/`).then(
      (r) => { setCount(r.items.length); setBlockers(r.items.filter((i) => i.severity === "BLOCK").length); setRateGaps(r.items.filter((i) => i.type === "rate").length); },
      () => undefined,
    );
  }, [id, version]);

  if (loadErr && !info) return <main className="main"><LoadError what="Your workspace" error={loadErr} onRetry={changed} /></main>;
  if (!info) return <main className="main"><Loading label="Opening your workspace" rows={4} /></main>;
  const current = visible.find((p) => p.k === page) ?? visible[0]!;
  lastIn.current[current.dest] = current.k;
  const target = (d: Dest) => lastIn.current[d] ?? FIRST[d](role);
  // A phone's bottom bar keeps Material 3's five destinations, so there the accountant pages sit under More.
  const destOf = (p: PageDef): Dest => (wc === "compact" && p.dest === "accountants" ? "more" : p.dest);
  const siblings = visible.filter((p) => destOf(p) === destOf(current));
  const badge = (cls: string) => (count ? <span className={cls} aria-hidden="true">{count}</span> : null);
  const destLinks = DESTS.filter((d) => wc !== "compact" || d.k !== "accountants").map((d) => (
    <a key={d.k} href={"#" + target(d.k)} aria-current={destOf(current) === d.k ? "page" : undefined}
      aria-label={d.k === "review" && count ? `Review, ${plural(count, "item")} to review` : undefined}>
      <span className="ind"><Icon name={d.icon} />{d.k === "review" && badge("dot-count")}</span>
      <span className="dest-label">{d.l}</span>
    </a>
  ));
  const switcher = (tone: "light" | "dark") => <WorkspaceSwitcher workspaces={me.workspaces} current={id} onSwitch={onSwitch} tone={tone} />;

  return (
    <>
      <a className="skip" href="#main-content" onClick={(e) => { e.preventDefault(); heading.current?.focus(); }}>Skip to main content</a>
      <details className="banner notice">
        <summary>
          <span>Draft figures only. Cee Ledger does not give tax advice.</span>
          <span className="notice-wide"> {rulesLabel(info.rulepack)}.</span>
          <span className="notice-toggle" aria-hidden="true">Rules</span>
        </summary>
        <p className="notice-body">{rulesLabel(info.rulepack)}.</p>
      </details>
      <div className="shell" data-wc={wc}>
        {wc === "large" && (
          <aside className="rail">
            <div className="brand"><span className="rail-mark"><img src={import.meta.env.BASE_URL + "ceetrine-mark.png"} alt="" width={46} height={16} /></span><div><b>Cee Ledger</b><small>by Ceetrine</small></div></div>
            {switcher("dark")}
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
            <div className="rail-tools">
              <ThemeSwitch tone="dark" />
              <InstallOffer tone="dark" />
            </div>
            <div className="rail-foot">
              <span className="who"><b>{me.username}</b><small>{roleLabel(role)}</small></span>
              <button className="btn sm" onClick={onSignOut}>Sign out</button>
            </div>
          </aside>
        )}
        {(wc === "medium" || wc === "expanded") && (
          <nav className="navrail" aria-label="Main">
            <span className="rail-mark"><img src={import.meta.env.BASE_URL + "ceetrine-mark.png"} alt="Cee Ledger" width={46} height={16} /></span>
            {destLinks}
          </nav>
        )}
        <div className="content">
          {wc !== "large" && (
            <header className="appbar">
              {wc === "compact" && <span className="rail-mark"><img src={import.meta.env.BASE_URL + "ceetrine-mark.png"} alt="Cee Ledger" width={46} height={16} /></span>}
              {switcher("light")}
              <AccountMenu username={me.username} role={role} onSignOut={onSignOut} />
            </header>
          )}
          <main className="main" id="main-content">
            {wc !== "large" && siblings.length > 1 && (
              <nav className="subnav" aria-label={`${DESTS.find((d) => d.k === destOf(current))!.l} pages`}>
                {siblings.map((p) => (
                  <a key={p.k} href={"#" + p.k} aria-current={current.k === p.k ? "page" : undefined}>{p.short ?? p.l}</a>
                ))}
              </nav>
            )}
            <PageActionsSlot.Provider value={actionsEl}>
            <motion.div key={current.k} className="page" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}>
            <div className="top">
              <div>
                <h1 ref={heading} tabIndex={-1}>{current.l}</h1>
                <span className="label">{info.name}</span>
              </div>
              <div className="actions page-actions" ref={setActionsEl} />
            </div>
            <Invitations invites={me.invitations ?? []} onAnswered={onSecurityChanged} toast={toast} />
            {current.k === "overview" && <Home key={version} ws={id} role={role} info={info} count={count} blockers={blockers} rateGaps={rateGaps} onProfileChanged={profileChanged} />}
            {current.k === "transactions" && <Transactions key={version} ws={id} />}
            {current.k === "review" && <Review key={version} ws={id} role={role} toast={toast} onChanged={changed} />}
            {current.k === "import" && <Import ws={id} role={role} toast={toast} onChanged={changed} />}
            {current.k === "add" && <AddTransaction ws={id} role={role} toast={toast} onChanged={changed} />}
            {current.k === "rates" && <Rates key={version} ws={id} />}
            {current.k === "gains" && <Gains key={version} ws={id} />}
            {current.k === "proof" && <BalanceProof key={version} ws={id} role={role} toast={toast} onChanged={changed} />}
            {current.k === "signoff" && <SignOff ws={id} info={info} role={role} blockers={blockers} toast={toast} onChanged={changed} />}
            {current.k === "yearend" && <YearEnd ws={id} role={role} toast={toast} onChanged={changed} />}
            {current.k === "audit" && <Audit ws={id} version={version} />}
            {current.k === "accountants" && <Marketplace ws={id} role={role} profile={info.profile} toast={toast} />}
            {current.k === "for-accountants" && <MarketplaceProfile toast={toast} onWorkspacesChanged={onSecurityChanged} />}
            {current.k === "desk" && role === "accountant" && <Accountant ws={id} toast={toast} onChanged={changed} />}
            {current.k === "settings" && <Settings ws={id} info={info} role={role} toast={toast} onChanged={changed} onSecurityChanged={onSecurityChanged} onProfileChanged={profileChanged} />}
            </motion.div>
            </PageActionsSlot.Provider>
            <footer className="footer">
              <span>Cee Ledger by Ceetrine</span>
              <a href="#privacy">Privacy notice</a>
            </footer>
          </main>
        </div>
      </div>
      {wc === "compact" && <nav className="navbar" aria-label="Main">{destLinks}</nav>}
      {toastMsg && <Toast text={toastMsg} onClose={() => setToastMsg(null)} />}
      {update.ready && (
        <div className={"toast update-toast" + (wc === "compact" ? " above-bar" : "")} role="status">
          <span className="toast-text">A new version of Cee Ledger is ready.</span>
          <button type="button" className="btn sm gold" onClick={update.reload}>Reload</button>
          <button type="button" className="toast-close" aria-label="Later" onClick={update.dismiss}>×</button>
        </div>
      )}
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
  const [chosen, setChosen] = useState<number | null>(readChosenWorkspace);
  const [said, setSaid] = useState("");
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
  const first = me.workspaces.find((w) => w.id === chosen) ?? me.workspaces[0];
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
      <Workspace
        key={first.id} id={first.id} me={me} onSignOut={signOut} onSecurityChanged={load}
        onSwitch={(id) => {
          rememberWorkspace(id);
          setChosen(id);
          const w = me.workspaces.find((x) => x.id === id);
          if (w) setSaid(`Opened ${w.name}.`);
        }}
      />
      <div className="sr" role="status" aria-live="polite">{said}</div>
    </ReauthProvider>
  );
}
