/**
 * The preview's stand-in for the server. Only the preview build uses it (VITE_DEMO=1, `npm run build:preview`); the normal
 * build drops it, because api.ts reaches it through a branch that is constant-false there.
 *
 * Read calls are answered from fixtures.json, which `python manage.py export_demo_fixtures` records from the real API over
 * made-up books, so every screen gets exactly the shape the server sends. Write calls are imitated in memory so the main
 * flows respond (link a sale, categorise a debit, add a transaction or an account, choose a profile, approve a pack). Nothing
 * leaves the browser tab and a reload starts again. Figures are not recalculated after a change: the preview says so.
 */
import fixtures from "./fixtures.json";

type Json = any; // eslint-disable-line @typescript-eslint/no-explicit-any
export interface DemoAnswer { status: number; data: Json; headers?: Record<string, string> }

const store: Record<string, Json> = JSON.parse(JSON.stringify(fixtures));
let signedIn = true;
let nextId = 900000;
const ok = (data: Json = { ok: true }, status = 200): DemoAnswer => ({ status, data });
const no = (status: number, error: string, code = "preview"): DemoAnswer => ({ status, data: { error, code } });

function bodyOf(body: unknown): Record<string, Json> {
  if (typeof FormData !== "undefined" && body instanceof FormData) {
    const o: Record<string, Json> = {};
    body.forEach((v, k) => { o[k] = v; });
    return o;
  }
  return (body ?? {}) as Record<string, Json>;
}

function audit(ws: string, action: string) {
  const a = store[`GET /workspaces/${ws}/audit/`];
  if (!a) return;
  const seq = (a.entries[0]?.seq ?? 0) + 1;
  a.entries.unshift({ seq, ts: new Date().toISOString().slice(0, 19), actor: store["GET /auth/me/"].username, action, hash: "preview00000" });
  a.verify = { ...a.verify, entries: seq };
}

function dropReview(ws: string, keep: (i: Json) => boolean): number {
  const r = store[`GET /workspaces/${ws}/review/`];
  if (!r) return 0;
  const before = r.items.length;
  r.items = r.items.filter(keep);
  return before - r.items.length;
}

function read(path: string): DemoAnswer {
  if (path === "/auth/me/" && !signedIn) return no(403, "Authentication credentials were not provided.", "not_authenticated");
  if (path === "/auth/csrf/") return ok({ csrfToken: "preview" });
  const exact = store["GET " + path];
  if (exact !== undefined) return ok(exact);
  const bare = path.split("?")[0]!;
  const fc = /^\/workspaces\/(\d+)\/filing-checklist\/$/.exec(bare);
  if (fc) { // any year the screen asks for: answer with the nearest year recorded
    const y = store[`GET ${bare}?year=2027`] ?? store[`GET ${bare}?year=2026`];
    if (y) return ok(y);
  }
  if (store["GET " + bare] !== undefined) return ok(store["GET " + bare]);
  if (/\/credits\/$/.test(bare)) return ok([]);
  return no(404, "The preview has no sample data for this view.");
}

function write(method: string, path: string, raw: unknown): DemoAnswer {
  const b = bodyOf(raw);
  const me = store["GET /auth/me/"];
  if (path === "/auth/login/") { signedIn = true; return ok({ step: "done", username: me.username }); }
  if (path === "/auth/login/code/") { signedIn = true; return ok({ step: "done", username: me.username }); }
  if (path === "/auth/logout/") { signedIn = false; return ok(); }
  if (path === "/auth/reauth/") return ok();
  if (path.startsWith("/security/") || path === "/auth/password/")
    return no(409, "Sign-in and security settings cannot be changed in the preview. The real app asks for your password and a code here.");
  if (path === "/rates/" || path === "/rates/file/") return no(403, "Only staff can load official rates. The preview account is not staff.");
  if (path === "/privacy/requests/") {
    const row = { id: ++nextId, kind: b.kind, kind_label: "Request", detail: b.detail ?? "", status: "open", response: "", created_at: new Date().toISOString(), due_on: null, closed_at: null };
    (store["GET /privacy/requests/"] ??= []).unshift(row);
    return ok(row, 201);
  }

  const m = /^\/workspaces\/(\d+)\/(.*)$/.exec(path);
  if (!m) return ok();
  const [, ws, rest] = m as unknown as [string, string, string];
  const wsKey = `GET /workspaces/${ws}/`;

  if (rest === "" && method === "PATCH") {
    Object.assign(store[wsKey], b);
    const ref = me.workspaces.find((w: Json) => String(w.id) === ws);
    if (ref && "profile" in b) ref.profile = b.profile;
    if (ref && "name" in b) ref.name = b.name;
    audit(ws, "Changed workspace settings");
    return ok(store[wsKey]);
  }
  if (rest === "matches/") {
    const n = dropReview(ws, (i) => i.tx !== Number(b.sale));
    audit(ws, "Linked a sale to a bank credit");
    return n ? ok({ ok: true }, 201) : no(409, "One of these is already linked.", "already_linked");
  }
  if (rest === "review/batch/") {
    const ids = new Set<number>(b.ids ?? []);
    if (b.action === "categorise") {
      const n = dropReview(ws, (i) => !(i.type === "debit" && ids.has(i.tx)));
      audit(ws, `${b.note ?? "Categorised"} (${n} payments)`);
      return ok({ categorised: n, unknown_ids: [] });
    }
    const n = dropReview(ws, (i) => !(i.type === "sale" && ids.has(i.tx)));
    audit(ws, `Batch: linked ${n} exact matches`);
    return ok({ linked: n, left_for_review: [], unknown_ids: [] });
  }
  if (rest === "debit-suggestions/") {
    const ids = new Set<number>(b.ids ?? []);
    const n = dropReview(ws, (i) => !(i.type === "debit" && ids.has(i.tx)));
    store[`GET /workspaces/${ws}/debit-suggestions/`] = (store[`GET /workspaces/${ws}/debit-suggestions/`] ?? []).filter((d: Json) => !ids.has(d.id));
    return ok({ applied: n });
  }
  if (rest === "transactions/") {
    const row = { ...b, id: ++nextId };
    (store[`GET /workspaces/${ws}/transactions/`] ??= []).push(row);
    audit(ws, `Added a ${b.kind} transaction`);
    return ok(row, 201);
  }
  if (rest === "accounts/") {
    const row = { id: ++nextId, name: b.name, kind: b.kind, opening_balance: b.opening_balance || "0.00", opening_as_of: b.opening_as_of || null,
      archived: false, rows: 0, platform: b.platform || "", platform_status: null };
    (store[`GET /workspaces/${ws}/accounts/`] ??= []).push(row);
    audit(ws, `Added the account ${b.name}`);
    return ok(row, 201);
  }
  const acc = /^accounts\/(\d+)\/$/.exec(rest);
  if (acc) {
    const row = (store[`GET /workspaces/${ws}/accounts/`] ?? []).find((a: Json) => String(a.id) === acc[1]);
    if (row) Object.assign(row, b);
    return ok(row ?? {});
  }
  if (rest === "statement-import/") {
    const preview = store[`POST /workspaces/${ws}/statement-import/`] ?? Object.values(store).find((v: Json) => v && v.kind === "csv" && "rows_total" in v);
    if (!preview) return no(422, "The preview has no sample statement for this workspace.");
    const commit = b.commit === "1";
    return ok({ ...preview, committed: commit, added: commit ? preview.counts?.new ?? 0 : 0 });
  }
  if (rest === "balance-proof/explain/") { audit(ws, "Recorded a reason for a balance difference"); return ok(); }
  if (rest === "balance-proof/statement/") { audit(ws, "Changed a statement balance"); return ok(); }
  if (rest === "balance-proof/attest/") return ok({ attested: [] });
  const so = /^signoff\/([a-z-]+)\/$/.exec(rest);
  if (so) {
    const info = store[wsKey];
    if (so[1] === "prepare") {
      info.signoff = { ...info.signoff, prepared_by: me.username, prepared_at: new Date().toISOString(), fingerprint: "preview0a1b2c" };
      audit(ws, "Prepared the filing pack");
      return ok({ fingerprint: "preview0a1b2c3d4e5f" });
    }
    if (so[1] === "approve") {
      info.signoff = { ...info.signoff, approved_by: me.username, approved_at: new Date().toISOString(), locked: true };
      audit(ws, "Approved and locked the filing pack");
      return ok({ locked: true });
    }
    if (so[1] === "reopen") { info.signoff = { ...info.signoff, approved_by: null, approved_at: null, locked: false }; return ok({ locked: false }); }
    return ok();
  }
  if (rest === "rules/confirm/") { store[wsKey].rules_reviewed = true; audit(ws, "Confirmed the rule set"); return ok(); }
  if (rest === "accountant/notes/") {
    const n = { id: ++nextId, author: me.username, body: b.body, at: new Date().toISOString() };
    store[`GET /workspaces/${ws}/accountant/`]?.notes.unshift(n);
    return ok(n, 201);
  }
  if (rest === "invitations/") {
    const inv = { id: ++nextId, email: b.email, masked_email: String(b.email).replace(/^(.).*@/, "$1•••@"), access_ends: b.access_ends || null,
      created_at: new Date().toISOString(), expires_at: new Date(Date.now() + 14 * 864e5).toISOString(), status: "pending" };
    (store[`GET /workspaces/${ws}/invitations/`] ??= []).unshift(inv);
    return ok(inv, 201);
  }
  if (/^wht\/\d+\/receipt\/$/.test(rest)) return method === "DELETE" ? ok(null, 204) : ok({ ...b, id: ++nextId, kept_at: b.kept_at ?? "" }, 201);
  if (/^rewards\/\d+\/value\/$/.test(rest)) return ok({ id: Number(rest.split("/")[1]), usd_amount: b.usd_amount ?? null, no_market_value: !!b.no_market_value });
  return ok();
}

/** Answer one API call. Same contract as fetch("/api" + path): a status and a JSON body. */
export async function demoRequest(method: string, path: string, body?: unknown): Promise<DemoAnswer> {
  await new Promise((r) => setTimeout(r, 120)); // a short pause, so loading states show as they would
  return method === "GET" ? read(path) : write(method, path, body);
}
