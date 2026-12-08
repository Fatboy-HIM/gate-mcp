/* ───────── v3: trust, review queue, accountant workspace ───────── */
const RULEPACK = "ng-pit-2026.12.07-proto";
const canon = (o) => Object.keys(o).sort().map((k) => [k, o[k]]);
async function sha256Hex(s) {
  try {
    const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
    return Array.from(new Uint8Array(b), (x) => x.toString(16).padStart(2, "0")).join("");
  } catch (e) {
    let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
    return ("f" + (h >>> 0).toString(16).padStart(8, "0")).repeat(8).slice(0, 64); // fallback only when SubtleCrypto is unavailable
  }
}
const snapshot = (S, D) => JSON.stringify({
  rules: RULEPACK, asOf: AS_OF, other: S.otherIncome,
  matches: canon(S.matches), resolved: canon(S.resolved), rateFix: canon(S.rateFix), excluded: canon(S.excluded), adjust: canon(S.adjust || {}),
  rows: D.rows.map((r) => [r.id, r.status, r.fiat === undefined ? null : r.fiat, r.qty === undefined ? null : r.qty]),
  gain: D.gainNgn, extra: D.extraTax, wht: D.withheld,
});
function useFingerprint(S, D) {
  const [fp, setFp] = useState("");
  useEffect(() => { let live = true; sha256Hex(snapshot(S, D)).then((h) => live && setFp(h)); return () => { live = false; }; }, [S.matches, S.resolved, S.rateFix, S.excluded, S.adjust, S.otherIncome, D]);
  return fp;
}
function useChain(log) {
  const store = useRef([]); const queue = useRef(Promise.resolve()); const [codes, setCodes] = useState([]);
  useEffect(() => {
    const seq = [...log].reverse();
    queue.current = queue.current.then(async () => {
      let prev = store.current.length ? store.current[store.current.length - 1] : "genesis";
      for (let i = store.current.length; i < seq.length; i++) { prev = await sha256Hex(prev + "|" + seq[i].t + "|" + seq[i].who + "|" + seq[i].what); store.current.push(prev); }
      setCodes([...store.current].reverse());
    });
  }, [log]);
  return { codes, store };
}

/* CSV: text cells are escaped against spreadsheet formula injection; numbers stay numbers. */
const TEXT_RISK = /^[=+\-@\t\r]/;
const csvText = (v) => { let s = v == null ? "" : String(v); if (TEXT_RISK.test(s)) s = "'" + s; return '"' + s.replace(/"/g, '""') + '"'; };
const csvNum = (kobo) => (kobo == null ? "" : (Math.round(kobo) / 100).toFixed(2));
function buildCsv(D, S, fp) {
  const head = ["pack_id", "date", "account", "type", "description", "asset", "quantity", "naira_value_ngn", "cbn_rate_ngn_per_usd", "status", "linked_to_or_reason"];
  const lines = [head.map(csvText).join(",")];
  D.rows.forEach((t) => {
    const link = S.matches[t.id] ? "Linked to " + TX.find((x) => x.id === S.matches[t.id]).desc + (S.adjust && S.adjust[t.id] !== undefined ? " (difference of " + csvNum(Math.abs(S.adjust[t.id])) + " NGN recorded as " + (S.adjust[t.id] < 0 ? "a fee or short payment" : "an over-payment") + ")" : "") : S.resolved[t.id] || (t.rateGap ? "No CBN rate on file" : "");
    const q = t.qty === undefined ? "" : t.asset === "BTC" ? (t.qty / 1e8).toFixed(8) : (t.qty / 100).toFixed(2);
    const rate = S.rateFix[t.id] ? csvNum(QUIDAX_RATE * 100) : t.cbn ? csvNum(t.cbn * 100) : "";
    lines.push([csvText(fp.slice(0, 12)), csvText(t.d), csvText(t.acct), csvText(t.kind), csvText(t.desc), csvText(t.asset), q, t.fiat === undefined ? "" : csvNum(t.fiat), rate, csvText(t.status), csvText(link)].join(","));
  });
  return lines.join("\r\n");
}
async function deliverCsv(name, text, say) {
  try {
    const d = window.claude && window.claude.use ? await window.claude.use("downloads") : null;
    if (d) { await d.save({ filename: name, data: text }); say("Saved " + name); return; }
  } catch (e) { if (e && e.code === "declined") { say("Download cancelled."); return; } }
  try { await navigator.clipboard.writeText(text); say("Downloads are not available here, so the CSV was copied to your clipboard."); }
  catch (e) { say("Downloads and copying are blocked in this view. Open the page in your browser to export."); }
}

const EVIDENCE = [
  { k: "gtb", l: "GTBank statement, January to December 2026" },
  { k: "opay", l: "Opay statement, January to December 2026" },
  { k: "kuda", l: "Kuda statement, January to December 2026" },
  { k: "binance", l: "Binance trade and P2P history export (the API may cover only recent P2P orders)" },
  { k: "bybit", l: "Bybit P2P history, 9 November to 31 December" },
  { k: "rent", l: "Rent receipt or tenancy agreement (rent relief needs the actual rent declared)" },
];
const INIT_EVIDENCE = { gtb: true, opay: true, kuda: false, binance: true, bybit: false, rent: false };
const CLIENTS = [
  { id: "jessie", name: "Jessie I.", kind: "P2P merchant", src: 5, live: true },
  { id: "c2", name: "Tobi Adekunle", kind: "USDT freelancer", src: 3, open: 6, stake: 84200000, ready: 0.55, status: "In review" },
  { id: "c3", name: "Ngozi Eze", kind: "Salaried holder", src: 2, open: 0, stake: 0, ready: 1, status: "Ready to sign" },
  { id: "c4", name: "Northbridge Traders", kind: "Small crypto business", src: 7, open: 19, stake: 512000000, ready: 0.3, status: "Needs client" },
  { id: "c5", name: "Dayo Balogun", kind: "Salaried holder", src: 1, open: 2, stake: 12000000, ready: 0.8, status: "In review" },
  { id: "c6", name: "Fatima Bello", kind: "P2P merchant", src: 4, open: 11, stake: 230000000, ready: 0.4, status: "Not started" },
];

/* review items: one list for every kind of problem, ranked by naira at stake */
function reviewItems(D, S) {
  const it = [];
  D.unmatchedSales.forEach((t) => it.push({ id: "r-sale-" + t.id, type: "sale", sev: "BLOCK", tx: t, stake: t.fiat, when: t.d, title: "Crypto sale with no bank credit" }));
  D.unknownDebits.forEach((t) => it.push({ id: "r-debit-" + t.id, type: "debit", sev: "WARN", tx: t, stake: Math.abs(t.fiat), when: t.d, title: "Bank debit with no category" }));
  D.rateGaps.forEach((t) => it.push({ id: "r-rate-" + t.id, type: "rate", sev: "WARN", tx: t, stake: t.fiat, when: t.d, title: "No CBN rate for this sale date" }));
  const missing = EVIDENCE.filter((e) => !S.evidence[e.k]);
  if (missing.length) it.push({ id: "r-evidence", type: "evidence", sev: "WARN", stake: null, missing, title: missing.length + " supporting document" + (missing.length > 1 ? "s" : "") + " not received" });
  if (!S.rulesReviewed) it.push({ id: "r-rules", type: "rules", sev: "WARN", stake: null, title: "Tax rules not confirmed by a tax professional" });
  return it.sort((a, b) => (b.stake == null ? -1 : b.stake) - (a.stake == null ? -1 : a.stake));
}
const totalStake = (items) => { const m = new Map(); items.forEach((i) => { if (i.stake) m.set(i.tx ? i.tx.id : i.id, Math.max(m.get(i.tx ? i.tx.id : i.id) || 0, i.stake)); }); let t = 0; m.forEach((v) => (t += v)); return t; };
function signal(x, lead) {
  const amt = x.diff === 0 ? "exact amount" : "off by " + fN(Math.abs(x.diff), true);
  const day = x.dd === 0 ? "same day" : x.dd + " day" + (x.dd > 1 ? "s" : "") + " later";
  if (x.score >= 0.95 && lead) return { t: "ok", label: "Strong", why: amt + ", " + day };
  if (x.score >= 0.6) return { t: "info", label: "Likely", why: amt + ", " + day };
  return { t: "warn", label: "Weak", why: amt + ", " + day + ". Check before linking" };
}
const TYPE_LABEL = { sale: "Unlinked sale", debit: "Uncategorised", rate: "Missing rate", evidence: "Documents", rules: "Rules" };

function StepUp({ title, body, ok, cancel }) {
  const r = useRef(null);
  useEffect(() => { r.current && r.current.focus(); }, []);
  return (
    <>
      <div className="scrim" onClick={cancel} />
      <div className="pal" role="dialog" aria-modal="true" aria-label={title} onKeyDown={(e) => e.key === "Escape" && cancel()} style={{ top: "22vh", padding: 22 }}>
        <h2 style={{ marginBottom: 6 }}>{title}</h2>
        <p style={{ margin: "0 0 14px", color: "var(--muted)" }}>{body}</p>
        <p className="label" style={{ margin: "0 0 14px" }}>Sensitive actions ask you to confirm again. In the live product this is a passkey or authenticator code. Here it is simulated.</p>
        <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
          <button className="btn" onClick={cancel}>Cancel</button>
          <button className="btn gold" ref={r} onClick={ok}>Confirm it is me</button>
        </div>
      </div>
    </>
  );
}

/* ───────── Review queue ───────── */
function Review({ D, S, act, base }) {
  const items = useMemo(() => reviewItems(D, S), [D, S]);
  const [f, setF] = useState("all"); const [sort, setSort] = useState("impact"); const [sel, setSel] = useState(null); const [ask, setAsk] = useState("");
  let list = items.filter((i) => f === "all" || (f === "block" && i.sev === "BLOCK") || (f === "warn" && i.sev === "WARN"));
  if (sort === "date") list = [...list].sort((a, b) => (b.when || "").localeCompare(a.when || ""));
  const cur = list.find((i) => i.id === sel) || list[0];
  const stake = totalStake(items);
  const cleared = base.stake > 0 ? Math.max(0, Math.min(1, 1 - stake / base.stake)) : 1;
  const other = S.role === "accountant" ? "Jessie" : "Adaeze";
  useEffect(() => {
    const h = (e) => {
      if (e.target.closest("input,textarea,select,button")) return;
      const i = list.findIndex((x) => cur && x.id === cur.id);
      if (e.key === "j") setSel((list[Math.min(list.length - 1, i + 1)] || {}).id);
      if (e.key === "k") setSel((list[Math.max(0, i - 1)] || {}).id);
    };
    window.addEventListener("keydown", h); return () => window.removeEventListener("keydown", h);
  });
  const t = cur && cur.tx;
  const cands = cur && cur.type === "sale" ? D.credits.filter((c) => c.status === "review").map((c) => ({ c, ...scoreCand(t, c) })).filter((x) => x.score >= 0.3).sort((a, b) => b.score - a.score).slice(0, 3) : [];
  return (
    <div className="stack">
      <div className="card" style={{ display: "flex", gap: 20, alignItems: "center", flexWrap: "wrap" }}>
        <div style={{ flex: "1 1 260px" }}>
          <div className="label">Naira still unexplained</div>
          <div className="big num" style={{ margin: "4px 0 8px" }}>{fN(stake)}</div>
          <div className="progress" role="progressbar" aria-valuenow={Math.round(cleared * 100)} aria-valuemin={0} aria-valuemax={100} aria-label="Share of flagged naira explained"><i style={{ width: cleared * 100 + "%" }} /></div>
          <div className="label" style={{ marginTop: 6 }}>{Math.round(cleared * 100)}% of the {fN(base.stake)} flagged at the start is now explained. {items.length} item{items.length === 1 ? "" : "s"} left.</div>
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <div className="seg" role="group" aria-label="Filter">
            {[["all", "All"], ["block", "Blocks pack"], ["warn", "Warnings"]].map(([k, l]) => <button key={k} aria-pressed={f === k} onClick={() => setF(k)}>{l}</button>)}
          </div>
          <div className="seg" role="group" aria-label="Sort">
            {[["impact", "Biggest first"], ["date", "Newest first"]].map(([k, l]) => <button key={k} aria-pressed={sort === k} onClick={() => setSort(k)}>{l}</button>)}
          </div>
        </div>
      </div>
      {!cur ? <div className="card"><Empty title="Nothing to review">Every flagged item is resolved. Open the Filing pack to prepare the return for sign-off.</Empty></div> : (
        <div className="rec">
          <ul className="queue" aria-label="Items to review">
            {list.map((i) => (
              <li key={i.id}><button aria-pressed={cur.id === i.id} onClick={() => setSel(i.id)}>
                <span style={{ display: "flex", gap: 8, alignItems: "center", justifyContent: "space-between" }}>
                  <b className="num">{i.stake == null ? "No amount" : fN(i.stake)}</b>
                  <Chip t={i.sev === "BLOCK" ? "bad" : "warn"}>{i.sev === "BLOCK" ? "Blocks pack" : "Warning"}</Chip>
                </span>
                <span className="label">{TYPE_LABEL[i.type]} · {i.tx ? i.tx.desc : i.title}{i.when ? " · " + fD(i.when) : ""}</span>
              </button></li>
            ))}
            {list.length === 0 && <li><div className="card"><Empty title="No items in this filter">Try All.</Empty></div></li>}
          </ul>
          <div className="stack">
            <div className="card">
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 6 }}><Chip t="gold">{TYPE_LABEL[cur.type]}</Chip><Chip t={cur.sev === "BLOCK" ? "bad" : "warn"}>{cur.sev === "BLOCK" ? "Blocks the filing pack" : "Warning"}</Chip></div>
              <h2 style={{ marginBottom: 2 }}>{cur.title}</h2>
              {t && <div className="label num">{t.desc} · {t.acct} · {fD(t.d)}{t.fiat ? " · " + fN(Math.abs(t.fiat), true) : ""}</div>}

              {cur.type === "sale" && <>
                <h3 style={{ margin: "16px 0 4px" }}>Why this is flagged</h3>
                <p style={{ margin: 0 }}>A sale of {fUSDT(t.qty)} on {t.acct} has no bank credit linked to it. A tax professional will ask where the naira went, and a link is the evidence.</p>
                <h3 style={{ margin: "14px 0 4px" }}>How we looked</h3>
                <p style={{ margin: 0 }}>We compared the amount (70% of the score) and the timing (30%) against bank credits that are not linked yet.</p>
                <h3 style={{ margin: "14px 0 8px" }}>Likely bank credits</h3>
                {cands.length === 0 && <p className="label" style={{ margin: 0 }}>No unlinked credit is close in amount and date. If the money stayed on the exchange or went elsewhere, record that.</p>}
                <div style={{ display: "grid", gap: 8 }}>
                  {cands.map((x, i) => { const sg = signal(x, i === 0 && (cands.length === 1 || x.score - cands[1].score >= 0.15)); return (
                    <div key={x.c.id} className="cand" style={{ cursor: "default" }}>
                      <span className="meter" style={{ "--v": Math.round(x.score * 100) }}><span>{Math.round(x.score * 100)}</span></span>
                      <span><b>{x.c.acct}, {fN(x.c.fiat)}</b> <Chip t={sg.t}>{sg.label}</Chip><br /><span className="label">{x.c.desc} · {fD(x.c.d)}</span><br /><span className="label">Why: {sg.why}. Suggested from amount and date.</span></span>
                      <span style={{ display: "grid", gap: 6, justifyItems: "end" }}>
                        <button className={"btn sm" + (i === 0 ? " gold" : "")} onClick={() => act.match(t.id, x.c.id)}>Link this</button>
                        {x.diff !== 0 && <button className="btn sm" onClick={() => act.matchAdj(t.id, x.c.id, x.diff)}>Link and record the {fN(Math.abs(x.diff), true)} difference</button>}
                      </span>
                    </div>
                  ); })}
                </div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 12 }}>
                  <button className="btn" onClick={() => act.resolve(t.id, "No bank credit: proceeds stayed on exchange")}>Proceeds stayed on the exchange</button>
                  <button className="btn ghost" onClick={() => act.go("reconcile")}>Open full matcher</button>
                </div>
              </>}

              {cur.type === "debit" && <>
                <h3 style={{ margin: "16px 0 4px" }}>Why this is flagged</h3>
                <p style={{ margin: 0 }}>This debit of {fN(Math.abs(t.fiat), true)} has no narration, so we cannot tell if it is a business cost, personal spending or a transfer.</p>
                <h3 style={{ margin: "14px 0 4px" }}>If you leave it</h3>
                <p style={{ margin: 0 }}>The pack lists it as uncategorised. It is not treated as a business expense.</p>
                <h3 style={{ margin: "14px 0 8px" }}>Choose what it was</h3>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  {["Business expense", "Personal spending", "Transfer to own account"].map((c, i) => <button key={c} className={"btn" + (i === 0 ? " gold" : "")} onClick={() => act.resolve(t.id, "Categorised as " + c.toLowerCase())}>{c}</button>)}
                </div>
              </>}

              {cur.type === "rate" && <>
                <h3 style={{ margin: "16px 0 4px" }}>Why this is flagged</h3>
                <p style={{ margin: 0 }}>We value each sale in naira using the official rate for that day. The NRS circular calls it the “CBN/NAFEM rate”, and which published series that means is not confirmed yet. There is none on file for {fD(t.d)}.</p>
                <h3 style={{ margin: "14px 0 4px" }}>What a substitute does</h3>
                <p style={{ margin: 0 }}>Using the Quidax rate of {fN(QUIDAX_RATE)} per $ lets the sale be counted. The pack states that a substitute was used, and your accountant should confirm it.</p>
                <div style={{ marginTop: 12 }}><button className="btn gold" onClick={() => act.rate(t.id)}>Use the Quidax rate and disclose it</button></div>
              </>}

              {cur.type === "evidence" && <>
                <h3 style={{ margin: "16px 0 4px" }}>Why this is flagged</h3>
                <p style={{ margin: 0 }}>Your accountant needs these to back up the numbers. The law asks you to keep records for at least six years after the year of assessment.</p>
                <div style={{ display: "grid", gap: 8, marginTop: 12 }}>
                  {cur.missing.map((e) => <label key={e.k} style={{ display: "flex", gap: 10, alignItems: "flex-start" }}><input type="checkbox" checked={false} onChange={() => act.evidence(e.k)} /><span>{e.l}</span></label>)}
                </div>
                <p className="label" style={{ marginBottom: 0 }}>Tick a document when you have received or uploaded it.</p>
              </>}

              {cur.type === "rules" && <>
                <h3 style={{ margin: "16px 0 4px" }}>Why this is flagged</h3>
                <p style={{ margin: 0 }}>The tax rules used here were compiled from public sources and have not been confirmed by a tax professional. Some are marked “not verified” on the Rules page.</p>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 12 }}>
                  {S.role === "accountant"
                    ? <button className="btn gold" onClick={() => act.rules()}>Confirm I have reviewed the rules</button>
                    : <button className="btn gold" onClick={() => act.comment("Please review the tax rules on the Rules page and confirm them.")}>Ask Adaeze to review them</button>}
                  <button className="btn ghost" onClick={() => act.go("rules")}>Open the Rules page</button>
                </div>
              </>}
            </div>
            <form className="card" style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }} onSubmit={(e) => { e.preventDefault(); if (ask.trim()) { act.comment("Re: " + cur.title + (t ? " (" + t.desc + ")" : "") + ". " + ask.trim()); setAsk(""); } }}>
              <label htmlFor="ask" className="sr">Ask {other}</label>
              <input id="ask" className="field" style={{ flex: 1, minWidth: 180 }} placeholder={"Ask " + other + " about this item"} value={ask} onChange={(e) => setAsk(e.target.value)} />
              <button className="btn" type="submit">Send</button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

/* ───────── Clients (accountant's home) ───────── */
function Clients({ D, S, go, items, fp, say }) {
  const [q, setQ] = useState(""); const [st, setSt] = useState("all");
  const stakeNow = totalStake(items);
  const pass = D.checks.filter((c) => c.ok).length;
  const jStatus = S.pack.approvedBy && S.pack.approvedFp === fp ? "Signed off" : S.pack.preparedBy ? "Awaiting sign-off" : D.blockers.length ? "Needs client" : "Ready to sign";
  const rows = CLIENTS.map((c) => c.live ? { ...c, open: items.length, stake: stakeNow, ready: pass / D.checks.length, status: jStatus } : c)
    .filter((c) => (st === "all" || c.status === st) && c.name.toLowerCase().includes(q.toLowerCase()))
    .sort((a, b) => b.stake - a.stake);
  const all = CLIENTS.map((c) => c.live ? { status: jStatus, stake: stakeNow, open: items.length } : c);
  const chip = (s) => s === "Signed off" ? "ok" : s === "Ready to sign" ? "gold" : s === "Needs client" ? "bad" : s === "Awaiting sign-off" ? "info" : "mute";
  return (
    <div className="stack">
      <div className="grid g3">
        <div className="card"><div className="label">Ready for your sign-off</div><div className="big num" style={{ margin: "6px 0" }}>{all.filter((c) => c.status === "Ready to sign" || c.status === "Awaiting sign-off").length}</div><div className="label">of {CLIENTS.length} clients</div></div>
        <div className="card"><div className="label">Open items across clients</div><div className="big num" style={{ margin: "6px 0" }}>{all.reduce((s, c) => s + c.open, 0)}</div><div className="label">Waiting on clients or on you</div></div>
        <div className="card"><div className="label">Naira unexplained across clients</div><div className="big num" style={{ margin: "6px 0" }}>{fN(all.reduce((s, c) => s + c.stake, 0))}</div><div className="label">Return due 31 Mar 2027 (90 days after year end)</div></div>
      </div>
      <div className="card" style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
        <label className="sr" htmlFor="cq">Search clients</label>
        <input id="cq" className="field" style={{ flex: "1 1 200px" }} placeholder="Search clients" value={q} onChange={(e) => setQ(e.target.value)} />
        <div className="seg" role="group" aria-label="Status">
          {["all", "Needs client", "In review", "Ready to sign", "Awaiting sign-off", "Signed off"].map((s) => <button key={s} aria-pressed={st === s} onClick={() => setSt(s)}>{s === "all" ? "All" : s}</button>)}
        </div>
      </div>
      <div className="tablewrap" style={{ maxHeight: "none" }}>
        <table>
          <thead><tr><th>Client</th><th>Type</th><th className="r">Sources</th><th className="r">Open items</th><th className="r">Naira unexplained</th><th>Readiness</th><th>Status</th></tr></thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.id} className="click" tabIndex={0} onClick={() => (c.live ? go("review") : say("Sample client. Only Jessie I. has data in this prototype."))} onKeyDown={(e) => e.key === "Enter" && (c.live ? go("review") : say("Sample client. Only Jessie I. has data in this prototype."))}>
                <td><b>{c.name}</b>{c.live && <span className="label"> (live sample)</span>}</td>
                <td>{c.kind}</td><td className="r num">{c.src}</td><td className="r num">{c.open}</td><td className="r num">{c.stake ? fN(c.stake) : "None"}</td>
                <td style={{ minWidth: 130 }}><div className="progress" role="progressbar" aria-label={c.name + " readiness"} aria-valuenow={Math.round(c.ready * 100)} aria-valuemin={0} aria-valuemax={100}><i style={{ width: c.ready * 100 + "%" }} /></div></td>
                <td><Chip t={chip(c.status)}>{c.status}</Chip></td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={7}><Empty title="No clients match">Clear the search or pick another status.</Empty></td></tr>}
          </tbody>
        </table>
      </div>
      <p className="label" style={{ margin: 0 }}>Five of these clients are invented to show how a practice view would look. The 31 March date follows the “within 90 days of the end of the year” rule reported by PwC and the press. The statute wording has not been read, so confirm it with your state revenue service.</p>
    </div>
  );
}

/* ───────── Filing pack: checklist, maker-checker, export ───────── */
function Pack({ D, S, act, fp }) {
  const [step, setStep] = useState(null);
  const p = S.pack; const me = S.role === "accountant" ? "Adaeze" : "Jessie";
  const evMissing = EVIDENCE.filter((e) => !S.evidence[e.k]);
  const fresh = p.preparedFp === fp;
  const approved = p.approvedBy && p.approvedFp === fp;
  const stale = (p.preparedBy && !fresh) || (p.approvedBy && p.approvedFp !== fp);
  const canPrepare = D.blockers.length === 0 && !approved;
  const sameP = p.preparedBy === me;
  const canApprove = p.preparedBy && fresh && !approved && !sameP && S.rulesReviewed && S.role === "accountant";
  const checks = [
    ...D.checks.filter((c) => c.id !== "V6").map((c) => ({ id: c.id, ok: c.ok, text: c.ok ? c.ok_t : c.bad_t, sev: c.sev })),
    { id: "A1", ok: !!S.rulesReviewed, sev: "WARN", text: S.rulesReviewed ? "Tax rules reviewed by a tax professional" : "Tax rules not yet reviewed by a tax professional" },
    { id: "A2", ok: evMissing.length === 0, sev: "WARN", text: evMissing.length === 0 ? "All supporting documents received" : evMissing.length + " supporting document" + (evMissing.length > 1 ? "s" : "") + " not received" },
  ];
  return (
    <div className="stack">
      <div className="grid g2" style={{ alignItems: "start" }}>
        <div className="card">
          <h2>Period close checklist</h2>
          <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: 8 }}>
            {checks.map((c) => <li key={c.id} style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
              <span className={"dot " + (c.ok ? "" : c.sev === "BLOCK" ? "f" : "w")} style={{ marginTop: 6, background: c.ok ? "var(--ok)" : undefined }} aria-hidden="true" />
              <span><b className="sr">{c.ok ? "Done: " : c.sev === "BLOCK" ? "Blocks the pack: " : "Warning: "}</b>{c.text}</span>
            </li>)}
          </ul>
          <p className="label" style={{ marginBottom: 0 }}>Red items stop the pack from being prepared. Amber items do not, but your accountant will want them cleared.</p>
        </div>
        <div className="card">
          <h2>Two-person sign-off</h2>
          <ol style={{ margin: 0, paddingLeft: 20, display: "grid", gap: 14 }}>
            <li>
              <b>Prepared</b>
              <div className="label">{p.preparedBy ? "By " + p.preparedBy + ", " + p.preparedAt : "Not prepared yet"}</div>
              <button className="btn gold sm" style={{ marginTop: 6 }} disabled={!canPrepare} onClick={() => act.prepare(fp, me)}>{p.preparedBy ? "Prepare again" : "Prepare the pack"}</button>
              {!canPrepare && !approved && <div className="label" style={{ marginTop: 4 }}>Clear the red items first.</div>}
            </li>
            <li>
              <b>Reviewed and approved by a different person</b>
              <div className="label">{approved ? "Approved by " + p.approvedBy + ", " + p.approvedAt : "Waiting for a reviewer"}</div>
              <button className="btn gold sm" style={{ marginTop: 6 }} disabled={!canApprove} onClick={() => act.approve(fp, me)}>Approve the pack</button>
              {!canApprove && !approved && <div className="label" style={{ marginTop: 4 }}>{
                S.role !== "accountant" ? "Only your accountant can approve. Switch to the accountant view to try it." :
                !p.preparedBy ? "Waiting for the pack to be prepared." :
                !fresh ? "The books changed after the pack was prepared. Prepare it again." :
                sameP ? "You prepared this pack, so someone else must approve it." :
                !S.rulesReviewed ? "Confirm the tax rules on the Rules page first." : ""}</div>}
            </li>
            <li>
              <b>Locked</b>
              <div className="label">{approved ? "The books are locked. Changes need the sign-off to be reopened." : "Locks automatically when approved."}</div>
              {approved && <button className="btn sm" style={{ marginTop: 6 }} onClick={() => act.reopen()}>Reopen sign-off</button>}
            </li>
          </ol>
          {stale && <div className="note" style={{ marginTop: 14 }}><b>Out of date.</b> The books changed after the last prepare or approval, so that sign-off no longer covers what is on screen.</div>}
        </div>
      </div>

      <div className="card">
        <h2>Pack fingerprint</h2>
        <p style={{ margin: "0 0 8px" }}>A code worked out from every figure and decision in this return. If anything changes, the code changes, and an old sign-off stops matching.</p>
        <div className="cmd"><code aria-label="Pack fingerprint">{fp || "calculating…"}</code></div>
        <div className="label">Rule pack {RULEPACK} · as of {fD(AS_OF)} 2026 · computed in your browser with SHA-256</div>
      </div>

      <div className="card">
        <h2>Export and hand-off</h2>
        <p style={{ margin: "0 0 10px" }}>The export lists every transaction with its status, link and the rate used. Text cells are escaped so a spreadsheet cannot run formulas hidden in a narration.</p>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <button className="btn gold" disabled={S.role === "accountant"} onClick={() => setStep("export")}>Download transactions (CSV)</button>
          {S.role === "accountant" && <span className="label">Exports need the account owner’s confirmation. Ask Jessie.</span>}
        </div>
        <div className="note info" style={{ marginTop: 14 }}><b>Filing is done outside CeeLedger.</b> You or your accountant file with your state revenue service. CeeLedger does not submit returns to NRS or any state office, and no direct filing route for software has been confirmed.</div>
      </div>
      {step === "export" && <StepUp title="Download the transactions?" body="This file contains every bank and wallet movement in the return." ok={() => { setStep(null); act.exported(fp); deliverCsv("cee-ledger-2026-" + fp.slice(0, 8) + ".csv", buildCsv(D, S, fp), act.toast); }} cancel={() => setStep(null)} />}
    </div>
  );
}

/* ───────── Rules in use ───────── */
const RULES = [
  { r: "Tax bands for individuals", u: "0% to ₦800,000, then 15%, 18%, 21%, 23% and 25% above ₦50,000,000", s: "ok", st: "Verified", src: "Nigeria Tax Act 2025, Fourth Schedule (bill copy), cross-checked with a PwC summary. The certified text has not been read.", where: "Gains and tax" },
  { r: "Crypto gains are taxed with other income", u: "Gains are added to other income and taxed on the same bands. No separate flat rate", s: "ok", st: "Verified", src: "Tax Act, NRS Circular 2026/21 and an EY summary", where: "Gains and tax" },
  { r: "Cost method", u: "FIFO (oldest coins sold first)", s: "info", st: "NRS position", src: "NRS Circular 2026/21. The Act does not name a method", where: "Gains and tax" },
  { r: "How the gain is worked out", u: "Gain in US dollars, then converted to naira at the rate on the sale date", s: "info", st: "NRS position", src: "NRS Circular 2026/21. The Act speaks of money or money’s worth, so this is contested", where: "Gains and tax" },
  { r: "Exchange rate source", u: "“CBN/NAFEM rate” on the day. We use a sample rate", s: "warn", st: "Not verified", src: "The name is in the Circular. Which published series and which rate (buy, sell or mid) is not confirmed", where: "Reconcile, Gains and tax" },
  { r: "1% withholding on sale proceeds", u: "1% of gross proceeds credited against the tax. None for stablecoins", s: "info", st: "NRS position", src: "NRS Circular 2026/21. The legal basis is not verified and some advisers question it", where: "Today, Gains and tax" },
  { r: "Moving coins between your own wallets", u: "Not a sale. Left out of gains", s: "ok", st: "Verified", src: "NRS Circular 2026/21", where: "Transactions" },
  { r: "Return deadline", u: "31 March after the year ends (90 days)", s: "warn", st: "Secondary source", src: "PwC and press reports. The statute wording has not been read, and the NRS calendar page could not be opened", where: "Clients" },
  { r: "Late filing penalty", u: "₦100,000 for the first month, then ₦50,000 a month", s: "ok", st: "Verified", src: "Nigeria Tax Administration Act and NRS Circular 2026/21", where: "Not calculated yet" },
  { r: "Keeping records", u: "At least six years after the year of assessment", s: "ok", st: "Verified", src: "Nigeria Tax Administration Act", where: "Filing pack" },
  { r: "Which year a gain belongs to", u: "The year of sale. We assume the 2026 return carries 2026 sales", s: "bad", st: "Unresolved", src: "One reading of the Act says the preceding year is assessed. The Circular nets gains by transaction year. See the preview below", where: "Gains and tax" },
];
function Rules({ D, S, act }) {
  const prec = D.extraTax; // under a preceding-year reading, the 2026 sales are assessed on the 2027 return
  const owe = Math.max(0, D.extraTax - D.withheld);
  return (
    <div className="stack">
      <div className="note"><b>How to read this page.</b> “Verified” means we read it in the source text and a second source agrees. “NRS position” means the NRS circular says it, but the law behind it is disputed or unread. “Not verified” and “Unresolved” need a professional’s decision. Section numbers are left out on purpose until the certified Act has been read.</div>
      <div className="grid g3">
        <div className="card"><div className="label">Rule pack</div><div style={{ fontWeight: 600, marginTop: 4 }}>{RULEPACK}</div><div className="label">Effective from 1 Jan 2026</div></div>
        <div className="card"><div className="label">Confirmed by a professional</div><div style={{ fontWeight: 600, marginTop: 4 }}>{S.rulesReviewed ? "Yes, " + S.rulesReviewed : "Not yet"}</div><div className="label">{S.rulesReviewed ? "Reviewed in the accountant view" : "An accountant confirms this in the accountant view"}</div></div>
        <div className="card"><div className="label">Rules by status</div><div style={{ marginTop: 4 }}>{["ok", "info", "warn", "bad"].map((k) => <span key={k} style={{ marginRight: 8 }}><Chip t={k}>{RULES.filter((x) => x.s === k).length} {k === "ok" ? "verified" : k === "info" ? "NRS position" : k === "warn" ? "unconfirmed" : "unresolved"}</Chip></span>)}</div></div>
      </div>
      <div className="tablewrap" style={{ maxHeight: "none" }}>
        <table>
          <thead><tr><th>Rule</th><th>What this app does</th><th>Status</th><th>Source and caveat</th><th>Used in</th></tr></thead>
          <tbody>{RULES.map((x) => <tr key={x.r}><td style={{ fontWeight: 600, minWidth: 150 }}>{x.r}</td><td style={{ minWidth: 200 }}>{x.u}</td><td><Chip t={x.s}>{x.st}</Chip></td><td style={{ minWidth: 240 }} className="label">{x.src}</td><td className="label">{x.where}</td></tr>)}</tbody>
        </table>
      </div>
      <div className="card">
        <h2>What if a disputed rule goes the other way?</h2>
        <p style={{ margin: "0 0 10px" }} className="label">Two of the open questions can be tested against this return. These are previews, not advice.</p>
        <div className="tablewrap" style={{ maxHeight: "none" }}>
          <table>
            <thead><tr><th>If this rule changes</th><th className="r">Balance to pay now</th><th className="r">After the change</th><th>What moves</th></tr></thead>
            <tbody>
              <tr><td>The 1% withholding is not creditable</td><td className="r num">{fN(owe)}</td><td className="r num">{fN(D.extraTax)}</td><td>{fN(D.withheld)} less credit against the tax</td></tr>
              <tr><td>The preceding year is assessed</td><td className="r num">{fN(D.extraTax)} on the 2026 return</td><td className="r num">{fN(0)} on the 2026 return</td><td>The {fN(prec)} of tax on these sales moves to the 2027 return. The sample has no 2025 sales</td></tr>
            </tbody>
          </table>
        </div>
      </div>
      <div className="card" style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
        <div style={{ flex: 1, minWidth: 240 }}><h3>Confirm the rules</h3><span className="label">Only a tax professional can clear the “rules not confirmed” warning, and only after reading this page.</span></div>
        {S.role === "accountant" ? <button className="btn gold" disabled={!!S.rulesReviewed} onClick={() => act.rules()}>{S.rulesReviewed ? "Confirmed" : "Confirm I have reviewed the rules"}</button> : <span className="label">Switch to the accountant view to confirm.</span>}
      </div>
    </div>
  );
}

/* ───────── Accountant access and audit trail ───────── */
function Access({ S, act, chain }) {
  const { codes, store } = chain;
  const [reply, setReply] = useState(""); const [step, setStep] = useState(null); const [ok, setOk] = useState(null);
  const [scopes, setScopes] = useState({ Transactions: true, "Gains and tax": true, "Reconciliation notes": true, "Bank balances": false });
  const g = S.grant; const owner = S.role !== "accountant";
  const verify = async () => {
    const seq = [...S.log].reverse(); let bad = -1;
    for (let i = 0; i < seq.length && i < store.current.length; i++) {
      const expect = await sha256Hex((i ? store.current[i - 1] : "genesis") + "|" + seq[i].t + "|" + seq[i].who + "|" + seq[i].what);
      if (expect !== store.current[i]) { bad = i; break; }
    }
    setOk(bad === -1 ? { good: true } : { good: false, at: seq[bad] });
  };
  return (
    <div className="grid g2" style={{ alignItems: "start" }}>
      <div className="stack">
        <div className="card">
          <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
            <div aria-hidden="true" style={{ width: 40, height: 40, borderRadius: "50%", background: "var(--ink)", color: "var(--gold)", display: "grid", placeItems: "center", fontWeight: 700 }}>AO</div>
            <div style={{ flex: 1 }}><h3>Adaeze Okonkwo (sample)</h3><span className="label">Tax adviser · Reviewer · access ends {fD(g.expires)} 2027</span></div>
            {g.revoked ? <Chip t="bad">Revoked</Chip> : <Chip t="ok">Active</Chip>}
          </div>
          <div className="seal" style={{ marginTop: 14 }}>
            <div className="on"><h4>She can</h4><ul>{["View the books and workings", "Comment and ask questions", "Link sales and categorise debits", "Confirm the tax rules", "Approve a pack someone else prepared"].map((x) => <li key={x}><Icon n="check" />{x}</li>)}</ul></div>
            <div className="off"><h4>She cannot</h4><ul>{["Prepare and approve her own pack", "Download exports without you", "See or change exchange keys", "Invite others or change access"].map((x) => <li key={x}><Icon n="x" />{x}</li>)}</ul></div>
          </div>
          <h3 style={{ margin: "16px 0 8px" }}>What she can see</h3>
          <div style={{ display: "grid", gap: 6 }}>
            {Object.keys(scopes).map((k) => <label key={k} style={{ display: "flex", gap: 8, alignItems: "center", minHeight: 28 }}><input type="checkbox" disabled={!owner} checked={scopes[k]} onChange={() => { setScopes((p) => ({ ...p, [k]: !p[k] })); act.log((scopes[k] ? "Hid " : "Showed ") + k + " from the accountant"); }} />{k}</label>)}
          </div>
          {owner && <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 14 }}>
            <button className="btn" disabled={g.revoked} onClick={() => setStep("extend")}>Extend by 30 days</button>
            <button className="btn" onClick={() => setStep(g.revoked ? "restore" : "revoke")}>{g.revoked ? "Restore access" : "Revoke access"}</button>
          </div>}
          {!owner && <p className="label" style={{ marginBottom: 0 }}>Only the account owner can change access. Every view, change and download is recorded in the audit trail.</p>}
        </div>
        <div className="card">
          <h2>Discussion</h2>
          <div style={{ display: "grid", gap: 10 }}>
            {S.comments.map((c, i) => <div key={i} style={{ marginLeft: c.who === "Adaeze" ? 0 : 28 }}><b>{c.who}</b> <span className="label">{c.t}</span><div>{c.text}</div></div>)}
          </div>
          <form style={{ display: "flex", gap: 8, marginTop: 14 }} onSubmit={(e) => { e.preventDefault(); if (reply.trim()) { act.comment(reply.trim()); setReply(""); } }}>
            <label className="sr" htmlFor="rep">Reply</label>
            <input id="rep" className="field" style={{ flex: 1 }} placeholder={owner ? "Reply to Adaeze" : "Reply to Jessie"} value={reply} onChange={(e) => setReply(e.target.value)} />
            <button className="btn gold" type="submit">Send reply</button>
          </form>
        </div>
      </div>
      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap", alignItems: "center", marginBottom: 6 }}>
          <h2 style={{ margin: 0 }}>Audit trail</h2>
          <span style={{ display: "flex", gap: 6, flexWrap: "wrap" }}><button className="btn sm" onClick={verify}>Check the chain</button>{owner && <button className="btn sm ghost" onClick={() => { act.tamper(); setOk(null); }}>Demo: edit an old entry</button>}</span>
        </div>
        <p className="label" style={{ margin: "0 0 10px" }}>Each entry’s code is worked out from the entry before it. Edit or remove an old entry and every later code stops matching. This copy is computed in your browser. The live product writes an append-only log to a separate system.</p>
        {ok !== null && <div className={"note" + (ok.good ? " info" : "")} role="status" style={{ marginBottom: 10 }}>{ok.good ? "The chain is intact across " + S.log.length + " entries." : "The chain does not match. This entry was changed after it was written: “" + ok.at.what + "” (" + ok.at.t + ")."}</div>}
        <div className="tablewrap" style={{ maxHeight: "none", border: 0 }}>
          <table><thead><tr><th>When</th><th>Who</th><th>What</th><th>Code</th></tr></thead>
            <tbody>{S.log.map((l, i) => <tr key={i}><td className="num" style={{ whiteSpace: "nowrap" }}>{l.t}</td><td>{l.who}</td><td>{l.what}</td><td className="num label" style={{ fontFamily: "ui-monospace,Menlo,monospace" }}>{codes[i] ? codes[i].slice(0, 8) : "…"}</td></tr>)}</tbody></table>
        </div>
      </div>
      {step === "revoke" && <StepUp title="Revoke access?" body="Adaeze loses access to this return at once. You can restore it later." ok={() => { setStep(null); act.grant({ revoked: true }, "Revoked the accountant’s access"); }} cancel={() => setStep(null)} />}
      {step === "restore" && <StepUp title="Restore access?" body="Adaeze regains the access she had before." ok={() => { setStep(null); act.grant({ revoked: false }, "Restored the accountant’s access"); }} cancel={() => setStep(null)} />}
      {step === "extend" && <StepUp title="Extend access by 30 days?" body={"Her access would now end on " + fD(new Date(Date.parse(g.expires + "T00:00:00Z") + 30 * 864e5).toISOString().slice(0, 10)) + " 2027."} ok={() => { setStep(null); act.grant({ expires: new Date(Date.parse(g.expires + "T00:00:00Z") + 30 * 864e5).toISOString().slice(0, 10) }, "Extended the accountant’s access by 30 days"); }} cancel={() => setStep(null)} />}
    </div>
  );
}
