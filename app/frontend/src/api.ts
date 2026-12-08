export class ApiError extends Error {
  status: number;
  code?: string;
  constructor(status: number, message: string, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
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
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET") {
    // Django's CSRF check wants the cookie value echoed back in a header on every unsafe request.
    const token = readCookie("csrftoken");
    if (token) headers["X-CSRFToken"] = token;
  }
  const res = await fetch("/api" + path, {
    method,
    headers,
    credentials: "same-origin",
    body: body === undefined ? undefined : JSON.stringify(body),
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
  if (!res.ok) {
    const d = (data ?? {}) as { error?: string; detail?: string; code?: string };
    const fallback = res.status === 403 ? "You do not have access to do that." : res.status === 429 ? "Too many attempts. Wait a minute." : "Something went wrong. Try again.";
    throw new ApiError(res.status, d.error ?? d.detail ?? fallback, d.code);
  }
  return data as T;
}

export const api = {
  get: <T,>(p: string) => request<T>("GET", p),
  post: <T,>(p: string, b?: unknown) => request<T>("POST", p, b ?? {}),
  patch: <T,>(p: string, b: unknown) => request<T>("PATCH", p, b),
  /** Fetch the CSRF cookie before the first unsafe request (login). */
  async prime() {
    await request("GET", "/auth/csrf/");
  },
};
