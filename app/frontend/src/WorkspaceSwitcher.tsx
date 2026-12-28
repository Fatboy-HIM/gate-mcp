import { useEffect, useId, useRef, useState } from "react";
import { Icon } from "./layout";
import { profileLabel, roleLabel } from "./profile";
import type { WorkspaceRef } from "./types";

const KEY = "cee-ledger-workspace";

/** The workspace chosen earlier in this browser tab, if any. Kept for the session only, never across devices. */
export function readChosenWorkspace(): number | null {
  try {
    const v = Number(sessionStorage.getItem(KEY));
    return Number.isInteger(v) && v > 0 ? v : null;
  } catch {
    return null;
  }
}
export function rememberWorkspace(id: number) {
  try { sessionStorage.setItem(KEY, String(id)); } catch { /* storage can be blocked; the choice then lasts until reload */ }
}

/** "Account owner · Small business", or just the role when no profile is chosen. */
export const workspaceMeta = (w: WorkspaceRef) => [roleLabel(w.role), profileLabel(w.profile)].filter(Boolean).join(" · ");

/**
 * Shows which books are open. With more than one workspace (an accountant with several clients, or an owner with a
 * business and personal books) it is a button that opens a list to switch between them: a disclosure, not an ARIA
 * menu, so it works the same with a screen reader, a keyboard and touch. Escape or a click outside closes it.
 */
export function WorkspaceSwitcher({ workspaces, current, onSwitch, tone = "light" }: {
  workspaces: WorkspaceRef[]; current: number; onSwitch: (id: number) => void; tone?: "light" | "dark";
}) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const listId = useId();
  const cur = workspaces.find((w) => w.id === current) ?? workspaces[0];

  useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); button.current?.focus(); } };
    const down = (e: PointerEvent) => { if (wrap.current && !wrap.current.contains(e.target as Node)) setOpen(false); };
    window.addEventListener("keydown", key);
    document.addEventListener("pointerdown", down);
    wrap.current?.querySelector<HTMLButtonElement>("[aria-current='true']")?.focus();
    return () => { window.removeEventListener("keydown", key); document.removeEventListener("pointerdown", down); };
  }, [open]);

  if (!cur) return null;
  const face = (
    <span className="ws-face">
      <b className="ws-name">{cur.name}</b>{" "}
      <small className="ws-meta">{workspaceMeta(cur)}</small>
    </span>
  );
  if (workspaces.length < 2) return <div className={"ws-switch static " + tone}>{face}</div>;
  return (
    <div className={"ws-switch " + tone} ref={wrap}>
      <button ref={button} type="button" className="ws-button" aria-expanded={open} aria-controls={listId}
        aria-label={`Books open: ${cur.name}, ${workspaceMeta(cur)}. Switch books`} onClick={() => setOpen((o) => !o)}>
        {face}
        <Icon name="chevron" size={20} />
      </button>
      {open && (
        <div className="popover ws-list" id={listId}>
          <p className="label popover-title">Switch to other books</p>
          <ul className="plain">
            {workspaces.map((w) => (
              <li key={w.id}>
                <button type="button" className="ws-option" aria-current={w.id === cur.id ? "true" : undefined}
                  onClick={() => { setOpen(false); if (w.id !== cur.id) onSwitch(w.id); else button.current?.focus(); }}>
                  <span className="ws-face"><b className="ws-name">{w.name}</b>{" "}<small className="ws-meta">{workspaceMeta(w)}</small></span>
                  {w.id === cur.id && <><Icon name="check" size={20} /><span className="sr">(open now)</span></>}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
