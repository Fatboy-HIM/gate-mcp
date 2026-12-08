import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, readCookie } from "./api";

const ok = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

describe("readCookie", () => {
  it("finds a cookie among several and decodes it", () => {
    expect(readCookie("csrftoken", "a=1; csrftoken=abc%20def; b=2")).toBe("abc def");
    expect(readCookie("missing", "a=1")).toBeNull();
  });
  it("keeps values that contain =", () => {
    expect(readCookie("t", "t=a=b=c")).toBe("a=b=c");
  });
});

describe("api", () => {
  const fetchMock = vi.fn();
  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    document.cookie = "csrftoken=tok123";
  });
  afterEach(() => {
    fetchMock.mockReset();
    vi.unstubAllGlobals();
    document.cookie = "csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT";
  });

  it("sends the CSRF header on unsafe requests only", async () => {
    fetchMock.mockImplementation(() => Promise.resolve(ok({ ok: true })));
    await api.get("/x/");
    await api.post("/y/", { a: 1 });
    const [get, post] = fetchMock.mock.calls.map((c) => c[1]);
    expect(get.headers["X-CSRFToken"]).toBeUndefined();
    expect(post.headers["X-CSRFToken"]).toBe("tok123");
    expect(post.headers["Content-Type"]).toBe("application/json");
    expect(post.credentials).toBe("same-origin");
    expect(fetchMock.mock.calls[1]![0]).toBe("/api/y/");
  });

  it("turns a server refusal into an ApiError with the server's words and code", async () => {
    fetchMock.mockImplementation(() => Promise.resolve(ok({ error: "The books changed after the pack was prepared.", code: "stale" }, 409)));
    await expect(api.post("/signoff/approve/")).rejects.toMatchObject({ status: 409, code: "stale", message: "The books changed after the pack was prepared." });
  });

  it("uses a plain message when the body is not JSON", async () => {
    fetchMock.mockImplementation(() => Promise.resolve(new Response("<html>oops</html>", { status: 500 })));
    const e = (await api.get("/z/").catch((x: unknown) => x)) as Error;
    expect(e).toBeInstanceOf(ApiError);
    expect(e.message).toBe("Something went wrong. Try again.");
  });

  it("explains a 403 and a 429 without leaking detail", async () => {
    fetchMock.mockImplementationOnce(() => Promise.resolve(ok({}, 403))).mockImplementationOnce(() => Promise.resolve(ok({}, 429)));
    expect(((await api.get("/a/").catch((x: unknown) => x)) as Error).message).toBe("You do not have access to do that.");
    expect(((await api.post("/b/").catch((x: unknown) => x)) as Error).message).toBe("Too many attempts. Wait a minute.");
  });

  it("primes the CSRF cookie with a GET", async () => {
    fetchMock.mockImplementation(() => Promise.resolve(ok({ csrfToken: "t" })));
    await api.prime();
    expect(fetchMock.mock.calls[0]![0]).toBe("/api/auth/csrf/");
    expect(fetchMock.mock.calls[0]![1].method).toBe("GET");
  });
});
