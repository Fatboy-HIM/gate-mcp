import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { api } from "./api";
import { SecurityPanel } from "./SecurityPanel";
import { SettingsAccess } from "./SettingsAccess";
import { SettingsAccounts } from "./SettingsAccounts";
import { SettingsData } from "./SettingsData";
import { SettingsWorkspace } from "./SettingsWorkspace";
import type { Role, SecurityStatus, WorkspaceInfo } from "./types";
import { Card, LoadError, Loading, Switch, useLoad } from "./ui";

type Tab = "account" | "workspace" | "accounts" | "access" | "data" | "display";

const TABS: { k: Tab; l: string; owner?: boolean }[] = [
  { k: "account", l: "Your account" },
  { k: "workspace", l: "Workspace and rules" },
  { k: "accounts", l: "Accounts" },
  { k: "access", l: "Who has access", owner: true },
  { k: "data", l: "Your data" },
  { k: "display", l: "Display" },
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
  return (
    <Card>
      <h3>Display</h3>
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
}

export function Settings({ ws, info, role, toast, onChanged, onSecurityChanged }: Props) {
  const tabs = TABS.filter((t) => !t.owner || role === "owner");
  const [tab, setTab] = useState<Tab>("account");
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});
  const sec = useLoad(() => api.get<SecurityStatus>("/security/"), []);

  useEffect(() => {
    document.title = "Settings · Cee Ledger";
  }, []);

  function onKey(e: KeyboardEvent) {
    const i = tabs.findIndex((t) => t.k === tab);
    const next = e.key === "ArrowRight" ? (i + 1) % tabs.length : e.key === "ArrowLeft" ? (i - 1 + tabs.length) % tabs.length : e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : -1;
    if (next < 0) return;
    e.preventDefault();
    const k = tabs[next]!.k;
    setTab(k);
    refs.current[k]?.focus();
  }

  return (
    <div className="stack">
      <div className="tabs" role="tablist" aria-label="Settings sections" onKeyDown={onKey}>
        {tabs.map((t) => (
          <button
            key={t.k} ref={(el) => { refs.current[t.k] = el; }} role="tab" className="tab" id={"tab-" + t.k}
            aria-selected={tab === t.k} aria-controls={"panel-" + t.k} tabIndex={tab === t.k ? 0 : -1} onClick={() => setTab(t.k)}
          >
            {t.l}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={"panel-" + tab} aria-labelledby={"tab-" + tab} tabIndex={0} className="panel">
        {tab === "account" && (
          sec.error ? <LoadError what="Your security settings" error={sec.error} onRetry={sec.reload} />
          : !sec.data ? <Loading label="Loading your security settings" rows={4} />
          : <SecurityPanel status={sec.data} toast={toast} reload={() => { sec.reload(); onSecurityChanged(); }} />
        )}
        {tab === "workspace" && <SettingsWorkspace ws={ws} info={info} toast={toast} onChanged={onChanged} />}
        {tab === "accounts" && <SettingsAccounts ws={ws} role={role} toast={toast} onChanged={onChanged} />}
        {tab === "access" && role === "owner" && <SettingsAccess ws={ws} toast={toast} onChanged={onChanged} />}
        {tab === "data" && <SettingsData ws={ws} role={role} toast={toast} />}
        {tab === "display" && <Display />}
      </div>
    </div>
  );
}
