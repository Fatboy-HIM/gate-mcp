import { useEffect, useRef, useState } from "react";
import { Icon, twoPane, useSubRoute, useWindowClass } from "./layout";
import { api } from "./api";
import { SecurityPanel } from "./SecurityPanel";
import { SettingsAccess } from "./SettingsAccess";
import { SettingsAccounts } from "./SettingsAccounts";
import { SettingsData } from "./SettingsData";
import { SettingsWorkspace } from "./SettingsWorkspace";
import type { Profile, Role, SecurityStatus, WorkspaceInfo } from "./types";
import { Card, LoadError, Loading, Switch, useLoad } from "./ui";
import { THEME_CHOICES, useTheme } from "./theme";

type Tab = "account" | "workspace" | "accounts" | "access" | "data" | "display";

const TABS: { k: Tab; l: string; d: string; owner?: boolean }[] = [
  { k: "account", l: "Your account", d: "Password, two-factor sign-in, email and phone" },
  { k: "workspace", l: "Workspace and rules", d: "Who the books are for, where you file, tax rules" },
  { k: "accounts", l: "Accounts", d: "Bank accounts, exchanges and wallets" },
  { k: "access", l: "Who has access", d: "Your accountant and anyone else you invite", owner: true },
  { k: "data", l: "Your data", d: "Export your records and make privacy requests" },
  { k: "display", l: "Display", d: "Light or dark, and how tables are laid out on this device" },
];

export type Density = "comfortable" | "compact";
const KEY = "cee-ledger-density";

export function readDensity(): Density {
  try {
    return localStorage.getItem(KEY) === "compact" ? "compact" : "comfortable";
  } catch {
    return "comfortable";
  }
}

export function applyDensity(d: Density) {
  document.documentElement.dataset.density = d;
  try {
    localStorage.setItem(KEY, d);
  } catch {
    /* storage can be blocked; the setting then lasts for this visit only */
  }
}

function Display() {
  const [density, setDensity] = useState<Density>(readDensity());
  const { choice, set } = useTheme();
  return (
    <Card>
      <fieldset className="profile-set">
        <legend className="h-small">Theme</legend>
        <div className="theme-grid">
          {THEME_CHOICES.map((t) => (
            <label key={t.k} className={"choice" + (choice === t.k ? " on" : "")}>
              <input type="radio" name="theme" value={t.k} checked={choice === t.k} onChange={() => set(t.k)} />
              <span className="choice-main"><b>{t.l}</b><span className="choice-meta">{t.d}</span></span>
              <span className={"theme-swatch " + t.k} aria-hidden="true" />
            </label>
          ))}
        </div>
      </fieldset>
      <p className="label" style={{ margin: "8px 0 20px" }}>Saved on this device only. You can also switch it from the account menu.</p>
      <h3>Tables</h3>
      <div className="stack">
        <Switch checked={density === "compact"} onChange={(v) => { const d = v ? "compact" : "comfortable"; setDensity(d); applyDensity(d); }}>Compact tables</Switch>
        <p className="label">Fits more rows on the screen. This is saved on this device only.</p>
        <p className="label">Movement in the app follows the reduced-motion setting of your phone or computer.</p>
      </div>
    </Card>
  );
}

interface Props {
  ws: number;
  info: WorkspaceInfo;
  role: Role;
  toast: (m: string) => void;
  onChanged: () => void;
  /** Called when something changes that the app shell shows, such as whether setup is complete. */
  onSecurityChanged: () => void;
  /** Called after the owner changes who the books are for, which the workspace switcher shows. */
  onProfileChanged?: (p: Profile) => void;
}

/**
 * Settings as a Material 3 list-detail layout ("Settings + category detail"). One pane at compact and medium: the list
 * of sections, then the chosen section with a Back button. Two panes from expanded up: the list stays on the leading
 * side with the open section marked, and the detail fills the rest. The section is kept in the address
 * (#settings/accounts), so a link can open a section directly and Back returns to the list.
 */
export function Settings({ ws, info, role, toast, onChanged, onSecurityChanged, onProfileChanged }: Props) {
  const tabs = TABS.filter((t) => !t.owner || role === "owner");
  const two = twoPane(useWindowClass());
  const { sub, open, close } = useSubRoute("settings");
  const picked = tabs.find((t) => t.k === sub)?.k ?? null;
  // Two panes always show a section, starting with the first, as iPad and Mac settings do; one pane starts on the list.
  const tab: Tab | null = picked ?? (two ? tabs[0]!.k : null);
  const sec = useLoad(() => api.get<SecurityStatus>("/security/"), []);
  const detailHeading = useRef<HTMLHeadingElement>(null);
  const links = useRef<Record<string, HTMLAnchorElement | null>>({});
  const lastOpened = useRef<Tab | null>(null);
  const [moved, setMoved] = useState(0);

  useEffect(() => {
    document.title = "Settings · Cee Ledger";
  }, []);

  // One pane: opening a section moves focus to its heading; going back returns focus to the section's row in the list.
  useEffect(() => {
    if (moved === 0 || two) return;
    if (tab) detailHeading.current?.focus();
    else if (lastOpened.current) links.current[lastOpened.current]?.focus();
  }, [tab, two, moved]);

  const current = tabs.find((t) => t.k === tab);
  const list = (
    <nav className="list-pane" aria-label="Settings sections">
      <ul className="plain cat-list">
        {tabs.map((t) => (
          <li key={t.k}>
            <a
              ref={(el) => { links.current[t.k] = el; }}
              href={`#settings/${t.k}`}
              className="cat"
              aria-current={two && tab === t.k ? "true" : undefined}
              onClick={(e) => { e.preventDefault(); lastOpened.current = t.k; open(t.k, !two); setMoved((n) => n + 1); }}
            >
              <span className="cat-text"><b>{t.l}</b><small>{t.d}</small></span>
              {!two && <span className="cat-go" aria-hidden="true">›</span>}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
  const detail = current && (
    <section className="detail-pane stack" aria-labelledby="settings-section-h">
      {!two && (
        <div className="detail-bar">
          <button type="button" className="btn ghost back" onClick={() => { close(); setMoved((n) => n + 1); }}>
            <Icon name="back" size={20} />All settings
          </button>
        </div>
      )}
      <h2 id="settings-section-h" ref={detailHeading} tabIndex={-1}>{current.l}</h2>
      <div className="panel">
        {tab === "account" && (
          sec.error ? <LoadError what="Your security settings" error={sec.error} onRetry={sec.reload} />
          : !sec.data ? <Loading label="Loading your security settings" rows={4} />
          : <SecurityPanel status={sec.data} toast={toast} reload={() => { sec.reload(); onSecurityChanged(); }} />
        )}
        {tab === "workspace" && <SettingsWorkspace ws={ws} info={info} toast={toast} onChanged={onChanged} onProfileChanged={onProfileChanged} />}
        {tab === "accounts" && <SettingsAccounts ws={ws} role={role} toast={toast} onChanged={onChanged} />}
        {tab === "access" && role === "owner" && <SettingsAccess ws={ws} toast={toast} onChanged={onChanged} />}
        {tab === "data" && <SettingsData ws={ws} role={role} toast={toast} />}
        {tab === "display" && <Display />}
      </div>
    </section>
  );

  if (two) return <div className="list-detail">{list}{detail}</div>;
  return tab ? <>{detail}</> : list;
}
