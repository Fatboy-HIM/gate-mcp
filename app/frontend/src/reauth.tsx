import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";
import { ApiError } from "./api";
import { ReauthDialog } from "./ui";

type Run = <T>(fn: () => Promise<T>) => Promise<T>;

const Ctx = createContext<Run | null>(null);

/** True when the person closed the password prompt. Callers should stay quiet: nothing went wrong. */
export const isCancelled = (e: unknown) => e instanceof ApiError && e.code === "cancelled";

/**
 * Wrap an action that the server may ask to be confirmed. If the call comes back with code "reauth",
 * the password prompt opens; once the password is accepted the action runs once more.
 */
export function ReauthProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const waiting = useRef<{ yes: () => void; no: (e: unknown) => void } | null>(null);

  const ask = useCallback(
    () =>
      new Promise<void>((yes, no) => {
        waiting.current?.no(new ApiError(0, "Cancelled", "cancelled"));
        waiting.current = { yes, no };
        setOpen(true);
      }),
    [],
  );

  const run = useCallback<Run>(
    async (fn) => {
      try {
        return await fn();
      } catch (e) {
        if (e instanceof ApiError && e.code === "reauth") {
          await ask();
          return fn();
        }
        throw e;
      }
    },
    [ask],
  );

  const close = (ok: boolean) => {
    const w = waiting.current;
    waiting.current = null;
    setOpen(false);
    if (w) ok ? w.yes() : w.no(new ApiError(0, "Cancelled", "cancelled"));
  };

  return (
    <Ctx.Provider value={run}>
      {children}
      <ReauthDialog open={open} onClose={() => close(false)} onDone={() => close(true)} />
    </Ctx.Provider>
  );
}

/** `const confirmed = useReauth(); await confirmed(() => api.post(...))` */
export function useReauth(): Run {
  return useContext(Ctx) ?? ((fn) => fn());
}
