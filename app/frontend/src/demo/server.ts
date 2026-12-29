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

/** The preview's search: the recorded list, narrowed by the same filters the server applies (no new ranking). */
function searchAdvisors(all: Json, path: string): Json {
  const q = new URLSearchParams(path.split("?")[1] ?? "");
  const options = store["GET /marketplace/options/"];
  const langName = options?.languages?.find((l: Json) => l.code === q.get("language"))?.label;
  const text = (q.get("q") ?? "").toLowerCase();
  const fee = q.get("max_fee") ? Number(q.get("max_fee")) : null;
  const results = (all.results ?? []).filter((a: Json) => {
    if (q.get("service") && !a.services.some((s: Json) => s.code === q.get("service"))) return false;
    const state = q.get("state");
    if (state && !(a.state === state || (q.get("remote") !== "0" && a.remote))) return false;
    if (q.get("remote") === "1" && !a.remote && a.state !== state) return false;
    if (langName && !a.languages.includes(langName)) return false;
    if (fee !== null && a.fee_from_ngn !== null && a.fee_from_ngn > fee) return false;
    if (text && ![a.display_name, a.headline, a.firm?.name ?? ""].join(" ").toLowerCase().includes(text)) return false;
    return true;
  });
  return { ...all, count: results.length, results };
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
  if (bare === "/marketplace/advisors/" && store["GET " + bare]) return ok(searchAdvisors(store["GET " + bare], path));
  if (store["GET " + bare] !== undefined) return ok(store["GET " + bare]);
  if (/\/credits\/$/.test(bare)) return ok([]);
  // Marketplace lists that the recorded books may not hold yet: nothing asked, nothing received, no profile of your own.
  if (/^\/workspaces\/\d+\/marketplace\/requests\/$/.test(bare) || bare === "/marketplace/me/requests/") return ok([]);
  if (bare === "/marketplace/me/") return ok({ profile: null });
  return no(404, "The preview has no sample data for this view.");
}

// ── accountant marketplace ──
const ENGAGEMENT_LABEL: Record<string, string> = {
  requested: "Waiting for the accountant", accepted: "In progress", declined: "Declined", withdrawn: "Withdrawn", expired: "No reply in time", completed: "Finished",
};
const CREDENTIAL_LABEL: Record<string, string> = { pending: "Waiting for a check", verified: "Checked", rejected: "Could not be confirmed" };

/** The accountant as search or their profile page shows them, from whichever answer the fixtures recorded. */
function advisorById(id: number): Json | undefined {
  const detail = store[`GET /marketplace/advisors/${id}/`];
  if (detail) return detail;
  for (const [k, v] of Object.entries(store)) {
    if (k.startsWith("GET /marketplace/advisors/") && v && Array.isArray(v.results)) {
      const hit = v.results.find((a: Json) => a.id === id);
      if (hit) return hit;
    }
  }
  return undefined;
}

function setStatus(row: Json, status: string) {
  row.status = status;
  row.status_label = ENGAGEMENT_LABEL[status] ?? status;
}

/** The profile as GET /marketplace/me/ answers it, so the next read shows the change. */
function myProfile(): Json | null {
  return store["GET /marketplace/me/"]?.profile ?? null;
}
function saveProfile(p: Json): DemoAnswer {
  store["GET /marketplace/me/"] = { profile: p };
  return ok({ profile: p });
}

function marketplaceWrite(method: string, rest: string, b: Record<string, Json>): DemoAnswer {
  const now = new Date().toISOString();
  if (rest === "me/") {
    const cur = myProfile();
    if (method === "POST" && cur) return no(400, "You already have a profile.", "invalid");
    if (method === "PATCH" && !cur) return no(400, "Set up your accountant profile first.", "not_started");
    if (!cur && !String(b.display_name ?? "").trim()) return no(400, "Enter the name clients will see.", "invalid");
    const p: Json = cur ?? {
      id: ++nextId, display_name: "", headline: "", bio: "", firm: null, firm_id: null, state: "", state_name: "", remote: true, years_experience: 0,
      languages: [], services: [], client_types: [], fee_from_ngn: null, fee_to_ngn: null, status: "available", status_label: "Available for booking",
      activity: "Active today", response: { requests: 0, median_hours: null, within_48h_pct: null, label: "Not enough requests yet" },
      rating: { count: 0, average: null, communication: null, expertise: null, value: null }, credentials: [], why: [],
      published: false, publish_consent_at: null, listed: false, capacity: 5, open_clients: 0, away: false, away_until: null, show_activity: true,
      services_chosen: [], client_types_chosen: [], languages_chosen: ["en"], all_credentials: [], held_back: [],
    };
    const options = store["GET /marketplace/options/"];
    const label = (list: Json[] | undefined, code: string) => list?.find((x: Json) => x.code === code)?.label ?? code;
    for (const k of ["display_name", "headline", "bio", "remote", "away", "away_until", "show_activity", "capacity", "years_experience", "fee_from_ngn", "fee_to_ngn"]) {
      if (k in b) p[k] = b[k];
    }
    if ("state" in b) {
      p.state = b.state;
      p.state_name = options?.states?.find((s: Json) => s.code === b.state)?.name ?? "";
    }
    if (Array.isArray(b.services)) {
      p.services_chosen = b.services;
      p.services = b.services.map((c: string) => ({ code: c, label: label(options?.services, c) }));
    }
    if (Array.isArray(b.client_types)) {
      p.client_types_chosen = b.client_types;
      p.client_types = b.client_types.map((c: string) => ({ code: c, label: label(options?.client_types, c) }));
    }
    if (Array.isArray(b.languages)) {
      p.languages_chosen = b.languages;
      p.languages = b.languages.map((c: string) => label(options?.languages, c));
    }
    if ("firm" in b) {
      if (b.firm && typeof b.firm === "object") {
        p.firm = { id: ++nextId, name: b.firm.name, state: b.firm.state ?? "", state_name: "", city: b.firm.city ?? "", website: "", about: "", frc_listed: false, frc_checked_at: null };
        p.firm_id = p.firm.id;
      } else if (!b.firm) { p.firm = null; p.firm_id = null; }
    }
    p.status = p.away ? "away" : p.open_clients >= p.capacity ? "booked" : "available";
    p.status_label = p.away ? "Away" : p.status === "booked" ? "Booked to capacity" : "Available for booking";
    const answer = saveProfile(p);
    return cur ? answer : { ...answer, status: 201 };
  }
  if (rest === "me/publish/" || rest === "me/unpublish/") {
    const p = myProfile();
    if (!p) return no(400, "Set up your accountant profile first.", "not_started");
    if (rest === "me/publish/") {
      if (b.consent !== true) return no(400, "Tick the box to agree that your profile, firm and checked qualifications are shown to people looking for an accountant.", "invalid");
      if (!p.services_chosen?.length) return no(400, "Choose at least one service before you publish.", "invalid");
      p.published = true;
      p.publish_consent_at = now;
    } else p.published = false;
    p.listed = p.published && p.all_credentials.some((c: Json) => c.status === "verified");
    return saveProfile(p);
  }
  if (rest === "me/credentials/") {
    const p = myProfile();
    if (!p) return no(400, "Set up your accountant profile first.", "not_started");
    const body = store["GET /marketplace/options/"]?.bodies?.find((x: Json) => x.code === b.body);
    if (!body) return no(400, "Choose a professional body from the list.", "invalid");
    p.all_credentials.unshift({ id: ++nextId, body: b.body, body_name: b.other_body_name || body.label, title: b.title ?? "", year_admitted: b.year_admitted ?? null,
      checked_at: null, member_number: b.member_number, status: "pending", status_label: CREDENTIAL_LABEL.pending, check_note: "" });
    return { ...saveProfile(p), status: 201 };
  }
  const cred = /^me\/credentials\/(\d+)\/$/.exec(rest);
  if (cred && method === "DELETE") {
    const p = myProfile();
    if (!p) return no(404, "Not found.");
    p.all_credentials = p.all_credentials.filter((c: Json) => String(c.id) !== cred[1]);
    p.credentials = p.credentials.filter((c: Json) => String(c.id) !== cred[1]);
    return saveProfile(p);
  }
  const act = /^me\/requests\/(\d+)\/(accept|decline|finish)\/$/.exec(rest);
  if (act) {
    const row = (store["GET /marketplace/me/requests/"] ?? []).find((r: Json) => String(r.id) === act[1]);
    if (!row) return no(400, "That request is not yours.", "gone");
    const p = myProfile();
    if (act[2] === "accept") {
      if (row.status !== "requested") return no(400, "That request is no longer open.", "gone");
      setStatus(row, "accepted");
      row.responded_at = now;
      if (p) p.open_clients += 1;
    } else if (act[2] === "decline") {
      if (row.status !== "requested") return no(400, "That request is no longer open.", "gone");
      setStatus(row, "declined");
      row.responded_at = now;
      row.decline_reason = String(b.reason ?? "").slice(0, 200);
    } else {
      if (row.status !== "accepted") return no(400, "Only work in progress can be marked finished.", "gone");
      setStatus(row, "completed");
      row.completed_at = now;
      if (p) p.open_clients = Math.max(0, p.open_clients - 1);
    }
    return ok(row);
  }
  const reply = /^me\/reviews\/(\d+)\/reply\/$/.exec(rest);
  if (reply) {
    const text = String(b.reply ?? "").trim();
    if (!text) return no(400, "Write a reply.", "invalid");
    for (const [k, v] of Object.entries(store)) {
      if (!k.startsWith("GET /marketplace/advisors/") || !Array.isArray(v?.reviews)) continue;
      const r = v.reviews.find((x: Json) => String(x.id) === reply[1]);
      if (r) { r.reply = text.slice(0, 1000); r.reply_at = now; return ok(r); }
    }
    return no(400, "That review is not about you.", "gone");
  }
  if (/^reviews\/\d+\/report\/$/.test(rest)) {
    if (!String(b.reason ?? "").trim()) return no(400, "Say what is wrong with the review.", "invalid");
    return ok({ ok: true }, 201);
  }
  return ok();
}

/** A client's side of the marketplace: send, withdraw, finish and review a request. */
function workspaceMarketplace(ws: string, rest: string, b: Record<string, Json>): DemoAnswer | null {
  const key = `GET /workspaces/${ws}/marketplace/requests/`;
  const now = new Date().toISOString();
  if (rest === "marketplace/requests/") {
    const adv = advisorById(Number(b.advisor));
    if (!adv) return no(400, "That accountant is not taking requests through Cee Ledger.", "gone");
    if (["booked", "away", "inactive"].includes(adv.status)) return no(409, `${adv.display_name} is not taking new clients right now (${String(adv.status_label).toLowerCase()}).`, "blocked");
    const svc = (adv.services ?? []).find((s: Json) => s.code === b.service);
    if (!svc) return no(400, "This accountant does not offer that service here.", "invalid");
    if (b.share_consent !== true) return no(400, "Tick the box to agree to share these books with the accountant if they accept.", "invalid");
    const list: Json[] = (store[key] ??= []);
    if (list.some((e) => e.advisor.id === adv.id && (e.status === "requested" || e.status === "accepted"))) {
      return no(400, `You already have an open request with ${adv.display_name}.`, "invalid");
    }
    const row = {
      id: ++nextId, service: svc.code, service_label: svc.label, status: "requested", status_label: ENGAGEMENT_LABEL.requested,
      message: String(b.message ?? "").slice(0, 1000), access_ends: b.access_ends ?? null, created_at: now,
      expires_at: new Date(Date.now() + 7 * 864e5).toISOString(), responded_at: null, completed_at: null, decline_reason: "",
      advisor: { id: adv.id, display_name: adv.display_name, firm: adv.firm?.name ?? "" }, review: null, can_review: false,
    };
    list.unshift(row);
    audit(ws, `Asked ${adv.display_name} for help (${String(svc.label).toLowerCase()})`);
    return ok(row, 201);
  }
  const m = /^marketplace\/requests\/(\d+)\/(withdraw|finish|review)\/$/.exec(rest);
  if (!m) return null;
  const row = (store[key] ?? []).find((e: Json) => String(e.id) === m[1]);
  if (!row) return no(400, "That request is no longer open.", "gone");
  if (m[2] === "withdraw") {
    if (row.status !== "requested") return no(400, "That request is no longer open.", "gone");
    setStatus(row, "withdrawn");
    audit(ws, `Withdrew a request to ${row.advisor.display_name}`);
  } else if (m[2] === "finish") {
    if (row.status !== "accepted") return no(400, "Only work in progress can be marked finished.", "gone");
    setStatus(row, "completed");
    row.completed_at = now;
    row.can_review = true;
    audit(ws, `Marked the work with ${row.advisor.display_name} finished${b.end_access === false ? "" : " and ended their access"}`);
  } else {
    if (!row.can_review) return no(400, "You can review an accountant once the work is marked finished.", "not_started");
    const rating = Number(b.rating);
    if (!Number.isInteger(rating) || rating < 1 || rating > 5) return no(400, "Rating must be a whole number from 1 to 5.", "invalid");
    row.review = { id: ++nextId, rating, communication: b.communication ?? null, expertise: b.expertise ?? null, value: b.value ?? null,
      comment: String(b.comment ?? "").trim().slice(0, 1000), author_name: "A Cee Ledger client", service_label: row.service_label,
      verified_booking: true, created_at: now, reply: "", reply_at: null };
    row.can_review = false;
  }
  return ok(row);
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

  if (path.startsWith("/marketplace/")) return marketplaceWrite(method, path.slice("/marketplace/".length), b);

  const m = /^\/workspaces\/(\d+)\/(.*)$/.exec(path);
  if (!m) return ok();
  const [, ws, rest] = m as unknown as [string, string, string];
  const wsKey = `GET /workspaces/${ws}/`;
  if (rest.startsWith("marketplace/")) {
    const answer = workspaceMarketplace(ws, rest, b);
    if (answer) return answer;
  }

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
