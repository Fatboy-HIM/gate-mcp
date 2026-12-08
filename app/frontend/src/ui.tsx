import { useCallback, useEffect, useState, type ReactNode } from "react";
import { ApiError } from "./api";

export const Chip = ({ t, children }: { t: "ok" | "bad" | "warn" | "info" | "gold" | "mute"; children: ReactNode }) => (
  <span className={"chip " + t}>{children}</span>
);

export const Card = ({ children, className = "" }: { children: ReactNode; className?: string }) => (
  <div className={"card " + className}>{children}</div>
);

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="card" style={{ textAlign: "center" }}>
      <b>{title}</b>
      {children && <div className="label">{children}</div>}
    </div>
  );
}

export function message(e: unknown): string {
  return e instanceof ApiError ? e.message : e instanceof Error ? e.message : "Something went wrong.";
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
