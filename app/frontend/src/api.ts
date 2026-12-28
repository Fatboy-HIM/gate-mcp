export class ApiError extends Error {
  status: number;
  code?: string;
  constructor(status: number, message: string, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

/** Things the server can tell any screen, whichever call it came back on. */
export type Signal = "idle" | "setup";
const listeners = new Set<(s: Signal) => void>();
export function onSignal(cb: (s: Signal) => void): () => void {
  listeners.add(cb);
  return () => void listeners.delete(cb);
}
const emit = (s: Signal) => listeners.forEach((cb) => cb(s));

function failure(res: Response, data: unknown): ApiError {
  const d = (data ?? {}) as { error?: string; detail?: string; code?: string };
  const fallback = res.status === 403 ? "You do not have access to do that." : res.status === 429 ? "Too many attempts. Wait a minute." : "Something went wrong. Try again.";
  if (res.status === 401 && d.code === "idle") emit("idle");
  if (res.status === 403 && d.code === "security_setup") emit("setup");
  return new ApiError(res.status, d.error ?? d.detail ?? fallback, d.code);
}

export function readCookie(name: string, source: string = document.cookie): string | null {
  for (const part of source.split(";")) {
    const [k, ...v] = part.trim().split("=");
    if (k === name) return decodeURIComponent(v.join("="));
  }
  return null;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const form = typeof FormData !== "undefined" && body instanceof FormData;
  if (body !== undefined && !form) headers["Content-Type"] = "application/json"; // a form sets its own, with the boundary
  if (method !== "GET") {
    // Django's CSRF check wants the cookie value echoed back in a header on every unsafe request.
    const token = readCookie("csrftoken");
    if (token) headers["X-CSRFToken"] = token;
  }
  const res = await fetch("/api" + path, {
    method,
    headers,
    credentials: "same-origin",
    body: body === undefined ? undefined : form ? (body as FormData) : JSON.stringify(body),
  });
  const text = await res.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (!res.ok) throw failure(res, data);
  return data as T;
}

export const api = {
  get: <T,>(p: string) => request<T>("GET", p),
  post: <T,>(p: string, b?: unknown) => request<T>("POST", p, b ?? {}),
  patch: <T,>(p: string, b: unknown) => request<T>("PATCH", p, b),
  del: <T,>(p: string) => request<T>("DELETE", p),
  upload: <T,>(p: string, form: FormData) => request<T>("POST", p, form),
  /** Save a file the server sends (an export). Errors come back as ApiError, the same as any other call. */
  async download(path: string, fallbackName: string) {
    const res = await fetch("/api" + path, { credentials: "same-origin", headers: { Accept: "*/*" } });
    if (!res.ok) {
      let data: unknown = null;
      try {
        data = JSON.parse(await res.text());
      } catch {
        data = null;
      }
      throw failure(res, data);
    }
    const name = /filename="?([^";]+)"?/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? fallbackName;
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
  /** Fetch the CSRF cookie before the first unsafe request (login). */
  async prime() {
    await request("GET", "/auth/csrf/");
  },
};
