import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type FormEvent, type ReactNode, type RefObject } from "react";
import { api, ApiError } from "./api";

export const Chip = ({ t, children }: { t: "ok" | "bad" | "warn" | "info" | "gold" | "mute"; children: ReactNode }) => (
  <span className={"chip " + t}>{children}</span>
);

/** `className` can add `raised` (selected or primary panel), `tight` or `flush` (no padding, for tables). */
export const Card = ({ children, className = "" }: { children: ReactNode; className?: string }) => (
  <div className={("card " + className).trim()}>{children}</div>
);

/** Empty state: a short heading, one sentence, and at most one action. */
export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="card empty">
      <h2>{title}</h2>
      {children && <p>{children}</p>}
      {action}
    </div>
  );
}

const CALLOUT_TITLE = { info: "Note", warn: "Check this", danger: "That did not work" } as const;

/** A notice that says what kind it is in words, so it never depends on colour. Pass role="alert" for errors that appear after an action. */
export function Callout({ tone = "info", title, role, children }: { tone?: "info" | "warn" | "danger"; title?: string; role?: "alert" | "status"; children?: ReactNode }) {
  return (
    <div className={"callout " + tone} role={role}>
      <b className="callout-title">{title ?? CALLOUT_TITLE[tone]}</b>
      {children}
    </div>
  );
}

/** Placeholder while data loads. The label is read by screen readers; the grey blocks are for everyone else. */
export function Loading({ label, rows = 3 }: { label: string; rows?: number }) {
  return (
    <div className="card stack" role="status" aria-busy="true">
      <span className="sr">{label}</span>
      <span className="skeleton title" aria-hidden="true" />
      {Array.from({ length: rows }, (_, i) => (
        <span key={i} className="skeleton line" aria-hidden="true" style={{ width: `${92 - i * 14}%` }} />
      ))}
    </div>
  );
}

/** A load that failed: say what did not load, show the reason from the server and offer a retry. */
export function LoadError({ what, error, onRetry }: { what: string; error: string; onRetry?: () => void }) {
  return (
    <Callout tone="danger" title={`${what} did not load`} role="alert">
      <p>{error}</p>
      {onRetry && <div className="row"><button className="btn sm" onClick={onRetry}>Try again</button></div>}
    </Callout>
  );
}

/** A labelled form control. The render prop receives the id and aria attributes to spread onto the input. */
export function Field({ label, hint, error, children }: {
  label: string; hint?: string; error?: string | null;
  children: (p: { id: string; "aria-describedby"?: string; "aria-invalid"?: boolean }) => ReactNode;
}) {
  const id = useId();
  const described = [hint ? id + "-hint" : "", error ? id + "-err" : ""].filter(Boolean).join(" ") || undefined;
  return (
    <div className="field-group">
      <label htmlFor={id}>{label}</label>
      {children({ id, "aria-describedby": described, "aria-invalid": error ? true : undefined })}
      {hint && <p className="hint" id={id + "-hint"}>{hint}</p>}
      {error && <p className="error" id={id + "-err"} role="alert">{error}</p>}
    </div>
  );
}

/** A labelled on/off setting. */
export function Switch({ checked, onChange, children }: { checked: boolean; onChange: (v: boolean) => void; children: ReactNode }) {
  return (
    <label className="switch">
      <input type="checkbox" role="switch" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span>{children}</span>
    </label>
  );
}

/**
 * Modal built on the native <dialog>: focus is trapped, Escape closes it, and the page behind is inert.
 * Children render only while open, so fields start empty each time.
 */
export function Dialog({ open, onClose, title, children, foot }: { open: boolean; onClose: () => void; title: string; children: ReactNode; foot?: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const opener = open ? (document.activeElement as HTMLElement | null) : null;
    return () => { if (opener && opener !== document.body && opener.isConnected) opener.focus(); };  // a closed dialog hands focus back
  }, [open]);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) {
      if (typeof d.showModal === "function") d.showModal();
      else d.setAttribute("open", "");
    } else if (!open && d.open) {
      if (typeof d.close === "function") d.close();
      else d.removeAttribute("open");
    }
  }, [open]);
  return (
    <dialog ref={ref} className="dialog" aria-labelledby={titleId} onClose={onClose} onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      {open && (
        <>
          <div className="dialog-head"><h2 id={titleId}>{title}</h2></div>
          <div className="dialog-body">{children}</div>
          {foot && <div className="dialog-foot">{foot}</div>}
        </>
      )}
    </dialog>
  );
}

/** Asks for the password again before a sensitive action. Calls onDone once the server has accepted it. */
export function ReauthDialog({ open, onClose, onDone, reason = "This step is protected, so Cee Ledger asks for your password again." }: { open: boolean; onClose: () => void; onDone: () => void; reason?: string }) {
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api.post("/auth/reauth/", code.trim() ? { password, code: code.trim() } : { password });
      setPassword("");
      setCode("");
      onDone();
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Confirm your password"
      foot={<>
        <button type="button" className="btn" onClick={onClose}>Cancel</button>
        <button type="submit" form="reauth-form" className="btn gold" disabled={busy || !password}>Confirm</button>
      </>}
    >
      <form id="reauth-form" className="stack" onSubmit={submit}>
        <p className="label">{reason} The confirmation lasts ten minutes.</p>
        <Field label="Password" error={err}>{(p) => <input {...p} className="field" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />}</Field>
        <Field label="Authentication code" hint="Only if two-factor sign-in is on for your account.">{(p) => <input {...p} className="field num" inputMode="numeric" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} />}</Field>
      </form>
    </Dialog>
  );
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2026-12-07" becomes "7 Dec 2026". Anything that is not an ISO date is returned unchanged. No time zone maths, so a date never moves a day. */
export function formatDate(s: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s ?? "");
  if (!m) return s ?? "";
  return `${Number(m[3])} ${MONTHS[Number(m[2]) - 1] ?? m[2]} ${m[1]}`;
}

/** "2026-12-07T09:15:00+00:00" becomes "7 Dec 2026, 10:15" in Lagos time (WAT). */
export function formatDateTime(s: string): string {
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return s;
  const p = Object.fromEntries(
    new Intl.DateTimeFormat("en-GB", { timeZone: "Africa/Lagos", year: "numeric", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" })
      .formatToParts(d).map((x) => [x.type, x.value]),
  );
  return `${Number(p.day)} ${MONTHS[Number(p.month) - 1]} ${p.year}, ${p.hour}:${p.minute}`;
}

export const plural = (n: number, one: string, many = one + "s") => `${n} ${n === 1 ? one : many}`;

export function message(e: unknown): string {
  return e instanceof ApiError ? e.message : e instanceof Error ? e.message : "The request did not complete. Try again.";
}

/** Load something from the API and be able to reload it after an action. */
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [n, setN] = useState(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(fn, deps);
  useEffect(() => {
    let live = true;
    run().then(
      (d) => live && (setData(d), setError(null)),
      (e) => live && setError(message(e)),
    );
    return () => {
      live = false;
    };
  }, [run, n]);
  return { data, error, reload: () => setN((x) => x + 1) };
}

export const prefersReducedMotion = () => typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * Slide list items to their new place when the order or the set changes (FLIP: first, last, invert, play).
 * Mark each item with data-flip="<stable id>" and give the container position: relative. `order` should change
 * whenever the sequence does, for example the ids joined into a string. Does nothing when motion is reduced.
 */
export function useFlip(container: RefObject<HTMLElement | null>, order: string) {
  const prev = useRef(new Map<string, number>());
  useLayoutEffect(() => {
    const root = container.current;
    if (!root) return;
    const next = new Map<string, number>();
    const reduce = prefersReducedMotion();
    root.querySelectorAll<HTMLElement>("[data-flip]").forEach((el) => {
      const key = el.dataset.flip as string;
      const top = el.offsetTop;
      next.set(key, top);
      const was = prev.current.get(key);
      if (was !== undefined && !reduce && typeof el.animate === "function" && Math.abs(was - top) > 1) {
        el.animate([{ transform: `translateY(${was - top}px)` }, { transform: "none" }], { duration: 240, easing: "cubic-bezier(.22, 1, .36, 1)" });
      }
    });
    prev.current = next;
  }, [container, order]);
}

/** A short message after an action. It closes by itself after a few seconds, and the close button dismisses it sooner. */
export function Toast({ text, onClose }: { text: string; onClose: () => void }) {
  return (
    <div className="toast" role="status">
      <span className="toast-text">{text}</span>
      <button type="button" className="toast-close" aria-label="Dismiss message" onClick={onClose}>×</button>
    </div>
  );
}

/** "ng-pit-2026.12.08-proto" -> "Nigerian personal income tax rules, 8 Dec 2026 version (prototype)". Unknown codes are shown as they are. */
export function rulesLabel(code: string): string {
  const m = /^ng-pit-(\d{4})\.(\d{2})\.(\d{2})(-proto)?$/.exec(code);
  if (!m) return code;
  return `Nigerian personal income tax rules, ${formatDate(`${m[1]}-${m[2]}-${m[3]}`)} version${m[4] ? " (prototype)" : ""}`;
}
