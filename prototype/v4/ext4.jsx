/* ───────── v4: batch bar, lot lineage, balance proof, reopen reason ───────── */

/* Balance proof data. Opening balances are as at 29 Oct 2026, the first day of the sample.
   Closing balances come from BALANCES (what the bank statement says). Opay is built to be ₦1,358 out on purpose. */
const OPENING_AS_OF = "2026-10-29";
const ATT_ACCTS = [
  { acct: "GTBank", open: 43300000 },
  { acct: "Opay", open: 47000000 },
  { acct: "Kuda", open: 47500000 },
];
const BREAK_REASONS = [
  "A bank charge is missing from the imported file",
  "A transaction is missing from the imported file",
  "An item is pending and not on the statement yet",
  "The statement is for a different date",
  "Something else (explain below)",
];
function parseKobo(s) {
  const m = /^\s*(\d[\d,]*)(?:\.(\d{1,2}))?\s*$/.exec(String(s));
  if (!m) return null;
  const v = Number(m[1].replace(/,/g, "")) * 100 + Number((m[2] || "").padEnd(2, "0") || 0);
  return Number.isSafeInteger(v) ? v : null;
}
function attestRows(S) {
  const stmt = S.stmt || {}, breaks = S.breaks || {}, att = S.attest || {};
  const rows = ATT_ACCTS.map((a) => {
    const lines = TX.filter((t) => t.acct === a.acct && t.asset === "NGN" && !t.own && t.fiat).sort((x, y) => x.d.localeCompare(y.d));
    const inn = lines.filter((t) => t.fiat > 0).reduce((s, t) => s + t.fiat, 0);
    const out = lines.filter((t) => t.fiat < 0).reduce((s, t) => s - t.fiat, 0);
    const expected = a.open + inn - out;
    const st = stmt[a.acct] !== undefined ? stmt[a.acct] : BALANCES.find((b) => b.name === a.acct).v;
    const diff = st - expected;
    const br = breaks[a.acct];
    const state = diff === 0 ? "agrees" : br && br.diff === diff ? "explained" : "differs";
    const sig = [a.open, inn, out, st].join("|");
    const at = att[a.acct];
    return { acct: a.acct, open: a.open, inn, out, expected, stmt: st, diff, state, lines, br, at, sig, att: !at ? "none" : at.sig === sig ? "attested" : "stale" };
  });
  return { rows, differs: rows.filter((r) => r.state === "differs") };
}

/* Lot lineage: every purchase lot, what was sold from it, what is still held. */
function lineage(f) {
  const lots = f.lots.map((l) => ({ ...l, usedBy: [] }));
  f.disposals.forEach((x) => x.used.forEach((u) => { const l = lots.find((z) => z.id === u.lot); if (l) l.usedBy.push({ sale: x.id, d: x.d, take: u.take, c: u.c }); }));
  return lots.map((l) => ({ ...l, sold: l.qty - l.left, held: l.left, heldCost: Math.round((l.cost * l.left) / l.qty), perBtc: Math.round((l.cost * 1e8) / l.qty) }));
}

/* ───────── Reason dialog (reopen) ───────── */
function ReasonDialog({ title, body, label, confirm, min = 8, onOk, onCancel }) {
  const [v, setV] = useState(""); const r = useRef(null);
  useEffect(() => { r.current && r.current.focus(); }, []);
  const ok = v.trim().length >= min;
  return (
    <>
      <div className="scrim" onClick={onCancel} />
      <div className="pal" role="dialog" aria-modal="true" aria-label={title} onKeyDown={(e) => e.key === "Escape" && onCancel()} style={{ top: "20vh", padding: 22 }}>
        <h2 style={{ marginBottom: 6 }}>{title}</h2>
        <p style={{ margin: "0 0 12px", color: "var(--muted)" }}>{body}</p>
        <label htmlFor="rsn" className="label" style={{ display: "block", marginBottom: 4 }}>{label}</label>
        <textarea id="rsn" ref={r} className="field" rows={3} style={{ width: "100%", padding: 10, resize: "vertical" }} value={v} onChange={(e) => setV(e.target.value)} />
        <div className="label" style={{ margin: "4px 0 14px" }}>{ok ? "The reason goes into the audit trail." : "At least " + min + " characters. It goes into the audit trail."}</div>
        <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
          <button className="btn" onClick={onCancel}>Cancel</button>
          <button className="btn gold" disabled={!ok} onClick={() => onOk(v.trim())}>{confirm}</button>
        </div>
      </div>
    </>
  );
}

/* ───────── Batch bar ───────── */
const BATCHABLE = { sale: true, debit: true, rate: true };
function planBatch(picked, D) {
  const used = new Set(); const link = [];
  picked.filter((i) => i.type === "sale").sort((a, b) => b.stake - a.stake).forEach((i) => {
    const cs = D.credits.filter((c) => c.status === "review" && !used.has(c.id)).map((c) => ({ c, ...scoreCand(i.tx, c) })).filter((x) => x.score >= 0.3).sort((a, b) => b.score - a.score);
    const b = cs[0];
    if (b && b.diff === 0 && b.score >= 0.95 && (cs.length === 1 || b.score - cs[1].score >= 0.15)) { used.add(b.c.id); link.push({ k: "match", sid: i.tx.id, cid: b.c.id }); }
  });
  const salesN = picked.filter((i) => i.type === "sale").length;
  const debits = picked.filter((i) => i.type === "debit").map((i) => ({ k: "resolve", id: i.tx.id, note: "Categorised as business expense" }));
  const rates = picked.filter((i) => i.type === "rate").map((i) => ({ k: "rate", id: i.tx.id }));
  return { link, salesN, debits, rates };
}
function BatchBar({ picked, D, act, clear }) {
  const [why, setWhy] = useState(false);
  const plan = planBatch(picked, D);
  const total = totalStake(picked);
  const seen = new Set();
  const rowsWhy = picked.map((i) => { const key = i.tx ? i.tx.id : i.id; const dup = seen.has(key); seen.add(key); return { i, dup }; });
  const counts = [["sale", "unlinked sale"], ["debit", "uncategorised debit"], ["rate", "missing rate"]].map(([k, l]) => { const n = picked.filter((i) => i.type === k).length; return n ? n + " " + l + (n > 1 ? "s" : "") : null; }).filter(Boolean).join(", ");
  const run = (ops, label, skipped) => { act.batch(ops, label, skipped); clear(); };
  return (
    <div className="batch" role="region" aria-label="Actions for the selected items">
      <div style={{ flex: "1 1 220px", minWidth: 0 }}>
        <b className="num" style={{ fontSize: 18 }}>{fN(total)}</b>
        <span style={{ color: "#CFCFCF" }}> across {picked.length} selected</span>
        <div style={{ fontSize: 12.5, color: "#CFCFCF" }}>{counts}. <button className="more" style={{ color: "var(--gold-line)" }} aria-expanded={why} onClick={() => setWhy((w) => !w)}>Why this total</button></div>
      </div>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
        {plan.salesN > 0 && <button className="btn gold" disabled={plan.link.length === 0} onClick={() => run(plan.link, "Batch: linked " + plan.link.length + " exact match" + (plan.link.length > 1 ? "es" : ""), plan.salesN - plan.link.length)} title={plan.link.length === 0 ? "None of the selected sales has one clear bank credit of exactly the same amount." : ""}>Link {plan.link.length} exact match{plan.link.length === 1 ? "" : "es"}</button>}
        {plan.debits.length > 0 && <button className="btn" onClick={() => run(plan.debits, "Batch: categorised " + plan.debits.length + " debit" + (plan.debits.length > 1 ? "s" : "") + " as business expense", 0)}>Mark {plan.debits.length} as business expense</button>}
        {plan.rates.length > 0 && <button className="btn" onClick={() => run(plan.rates, "Batch: used the Quidax rate and disclosed it for " + plan.rates.length + " sale" + (plan.rates.length > 1 ? "s" : ""), 0)}>Use the Quidax rate for {plan.rates.length}</button>}
        <button className="btn ghost" onClick={clear}>Clear selection</button>
      </div>
      {why && (
        <div className="why" role="region" aria-label="How the total is worked out">
          <b>How this total is worked out</b>
          <p className="label" style={{ margin: "4px 0 8px" }}>It adds the naira value of each selected transaction once. These are transaction amounts, not tax owed.</p>
          <table style={{ width: "100%" }}>
            <thead><tr><th>Item</th><th>Flag</th><th className="r">Counted</th></tr></thead>
            <tbody>{rowsWhy.map(({ i, dup }) => <tr key={i.id}><td>{i.tx.desc}</td><td>{TYPE_LABEL[i.type]}</td><td className="r num">{dup ? "Already counted" : fN(i.stake)}</td></tr>)}</tbody>
          </table>
          {rowsWhy.some((x) => x.dup) && <p className="label" style={{ margin: "8px 0 0" }}>One transaction can carry two flags. It is counted once, so the total is not inflated.</p>}
          {plan.salesN > 0 && <p className="label" style={{ margin: "8px 0 0" }}>“Link exact matches” only links a sale when exactly one unlinked bank credit has the same amount on the same day or the next. Sales with an amount difference or more than one candidate stay in the queue.</p>}
        </div>
      )}
    </div>
  );
}

/* ───────── Review item details for the two new item types ───────── */
function BalanceFix({ r, act }) {
  const [reason, setReason] = useState(BREAK_REASONS[0]); const [note, setNote] = useState("");
  const need = reason === BREAK_REASONS[4];
  const ok = !need || note.trim().length >= 5;
  const same = r.lines.filter((t) => Math.abs(t.fiat) === Math.abs(r.diff));
  return (
    <>
      <h3 style={{ margin: "16px 0 4px" }}>Why this is flagged</h3>
      <p style={{ margin: 0 }}>Opening balance plus every movement we hold gives {fN(r.expected, true)}. The statement says {fN(r.stmt, true)}. Our books are {fN(Math.abs(r.diff), true)} {r.diff < 0 ? "higher" : "lower"} than the bank.</p>
      <h3 style={{ margin: "14px 0 4px" }}>Where to look</h3>
      <p style={{ margin: 0 }}>{r.diff < 0 ? "A bank charge or a debit missing from the import, or a credit counted twice." : "A credit missing from the import."}{same.length ? " A line of exactly this amount exists: " + same.map((t) => t.desc + " on " + fD(t.d)).join("; ") + "." : ""}</p>
      <h3 style={{ margin: "14px 0 8px" }}>Record the reason</h3>
      <div style={{ display: "grid", gap: 8, maxWidth: 520 }}>
        <label className="label" htmlFor="brk">Reason</label>
        <select id="brk" className="field" value={reason} onChange={(e) => setReason(e.target.value)}>{BREAK_REASONS.map((x) => <option key={x}>{x}</option>)}</select>
        <label className="label" htmlFor="brkn">Note{need ? " (required)" : " (optional)"}</label>
        <input id="brkn" className="field" value={note} onChange={(e) => setNote(e.target.value)} />
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button className="btn gold" disabled={!ok} onClick={() => act.explain(r.acct, reason, note.trim(), r.diff)}>Record the reason</button>
          <button className="btn ghost" onClick={() => act.go("attest")}>Open Balance proof</button>
        </div>
        <span className="label">A recorded reason does not make the difference disappear. It stays on the page until the books and the statement agree.</span>
      </div>
    </>
  );
}
function BasisFix({ x, S, act }) {
  return (
    <>
      <h3 style={{ margin: "16px 0 4px" }}>Why this is flagged</h3>
      <p style={{ margin: 0 }}>The sale on {fD(x.d)} used {fBTC(x.short)} that no purchase on record covers. The app will not guess a cost of zero, because that would count the whole proceeds as gain and overstate the tax.</p>
      <h3 style={{ margin: "14px 0 4px" }}>What fixes it</h3>
      <p style={{ margin: 0 }}>Add the missing purchase (date, amount and dollar cost), or import the exchange history that holds it. A transfer in from another wallet needs the original purchase, not the transfer.</p>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 12 }}>
        <button className="btn gold" onClick={() => act.toast("Prototype only: adding a purchase is not built here.")}>Add the missing purchase</button>
        <button className="btn" onClick={() => act.go("sources")}>Import exchange history</button>
        {S.demoGap && <button className="btn ghost" onClick={() => act.demoGap(false)}>Demo: restore the 3 Sep purchase</button>}
      </div>
    </>
  );
}

/* ───────── Lot lineage (Gains page) ───────── */
function Lineage({ D, S, act }) {
  const lots = lineage(D.f);
  const bought = lots.reduce((s, l) => s + l.qty, 0), sold = lots.reduce((s, l) => s + l.sold, 0), held = lots.reduce((s, l) => s + l.held, 0);
  const gaps = D.f.disposals.filter((x) => x.short > 0);
  return (
    <div className="card">
      <h2>Where each coin came from</h2>
      <p className="label" style={{ margin: "0 0 10px" }}>Every purchase, what was sold from it (oldest first), and what you still hold. Each row ties back to the Step 1 figures.</p>
      {gaps.length > 0 && (
        <div className="note" role="alert" style={{ marginBottom: 12, borderColor: "#E3B4AE", background: "#FDF1EF", color: "#8A2F27" }}>
          <b>{fBTC(D.f.shortfall)} sold with no purchase on record.</b> {gaps.map((x) => fD(x.d) + " sale: " + fBTC(x.short)).join("; ")}. The gain below is overstated until the purchase is added. This blocks the filing pack.
          <div style={{ marginTop: 8 }}><button className="btn sm" onClick={() => act.go("review")}>Open in the review queue</button></div>
        </div>
      )}
      <div className="tablewrap" style={{ maxHeight: "none" }}>
        <table>
          <thead><tr><th>Lot</th><th className="r">Bought</th><th className="r">Cost</th><th className="r">Per BTC</th><th className="r">Sold</th><th className="r">Still held</th><th>Sold on</th></tr></thead>
          <tbody>
            {lots.map((l) => (
              <tr key={l.id}>
                <td className="num"><b>#{l.id.slice(1)}</b> · {fD(l.d)}</td>
                <td className="r num">{fBTC(l.qty)}</td><td className="r num">{fUSD(l.cost)}</td><td className="r num">{fUSD(l.perBtc)}</td>
                <td className="r num">{fBTC(l.sold)}</td><td className="r num">{l.held ? <><b>{fBTC(l.held)}</b><div className="label" style={{ fontSize: 12 }}>cost {fUSD(l.heldCost)}</div></> : "None"}</td>
                <td className="label">{l.usedBy.length ? l.usedBy.map((u) => fD(u.d) + ": " + fBTC(u.take) + " (cost " + fUSD(u.c) + ")").join("; ") : "Not sold yet"}</td>
              </tr>
            ))}
            <tr><td colSpan={7} className="label">Check: bought {fBTC(bought)} = sold {fBTC(sold)} + still held {fBTC(held)}{bought === sold + held ? ". Ties out." : ". Does not tie out."}{D.f.shortfall ? " Sales also include " + fBTC(D.f.shortfall) + " with no purchase on record." : ""}</td></tr>
          </tbody>
        </table>
      </div>
      <div style={{ marginTop: 10 }}>
        <button className="btn ghost sm" onClick={() => act.demoGap(!S.demoGap)}>{S.demoGap ? "Demo: restore the 3 Sep purchase" : "Demo: remove the 3 Sep purchase to see a gap"}</button>
      </div>
    </div>
  );
}

/* ───────── Balance proof page ───────── */
function Attest({ D, S, act }) {
  const [openRow, setOpenRow] = useState(null); const [edit, setEdit] = useState({});
  const rows = D.attest.rows; const acc = S.role === "accountant";
  const nAgree = rows.filter((r) => r.state !== "differs").length, nAtt = rows.filter((r) => r.att === "attested").length;
  const gap = rows.reduce((s, r) => s + Math.abs(r.diff), 0);
  const chip = (r) => r.state === "agrees" ? <Chip t="ok"><Icon n="check" />Agrees</Chip> : r.state === "explained" ? <Chip t="info">Differs, reason recorded</Chip> : <Chip t="warn"><Icon n="alert" />Differs</Chip>;
  const attChip = (r) => r.att === "attested" ? <Chip t="ok">Attested by {r.at.by}</Chip> : r.att === "stale" ? <Chip t="warn">Out of date</Chip> : <Chip t="mute">Not attested</Chip>;
  const ready = rows.filter((r) => r.state !== "differs" && r.att !== "attested");
  const setStmt = (r) => { const v = parseKobo(edit[r.acct] === undefined ? "" : edit[r.acct]); if (v === null) { act.toast("Enter the closing balance as a number, for example 875,892.00."); return; } if (v === r.stmt) { act.toast("That is the balance already on file."); return; } act.stmt(r.acct, v, r.stmt); setEdit((e) => { const n = { ...e }; delete n[r.acct]; return n; }); };
  return (
    <div className="stack">
      <div className="grid g3">
        <div className="card"><div className="label">Bank balances tested</div><div className="big num" style={{ margin: "6px 0" }}>{rows.length}</div><div className="label">as at {fD(AS_OF)} 2026, from the opening balance on {fD(OPENING_AS_OF)}</div></div>
        <div className="card"><div className="label">Agree with the statement</div><div className="big num" style={{ margin: "6px 0" }}>{nAgree} of {rows.length}</div><div className="label">{gap ? fN(gap, true) + " apart in total" : "No differences"}</div></div>
        <div className="card"><div className="label">Attested by your accountant</div><div className="big num" style={{ margin: "6px 0" }}>{nAtt} of {rows.length}</div><div className="label">{nAtt < rows.length ? "An attestation stops counting if the numbers change" : "All current"}</div></div>
      </div>
      <div className="note"><b>What this proves.</b> If the opening balance plus every movement we hold equals the bank statement, nothing is missing or doubled for that account. It does not prove each line is correct. Wallet balances (Binance, CeeSwap) are not tested here yet: they need an exchange balance snapshot on the year-end date.</div>
      <div className="tablewrap" style={{ maxHeight: "none" }}>
        <table>
          <thead><tr><th>Account</th><th className="r">Opening</th><th className="r">Money in</th><th className="r">Money out</th><th className="r">We expect</th><th className="r">Statement</th><th className="r">Difference</th><th>Result</th><th>Accountant</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <React.Fragment key={r.acct}>
                <tr>
                  <td><button className="more" aria-expanded={openRow === r.acct} onClick={() => setOpenRow(openRow === r.acct ? null : r.acct)} style={{ textTransform: "none", fontSize: 14 }}>{r.acct}</button></td>
                  <td className="r num">{fN(r.open, true)}</td><td className="r num">{fN(r.inn, true)}</td><td className="r num">−{fN(r.out, true)}</td>
                  <td className="r num">{fN(r.expected, true)}</td><td className="r num">{fN(r.stmt, true)}</td>
                  <td className="r num"><b>{r.diff === 0 ? "None" : (r.diff < 0 ? "−" : "+") + fN(Math.abs(r.diff), true)}</b></td>
                  <td>{chip(r)}</td><td>{attChip(r)}</td>
                </tr>
                {openRow === r.acct && (
                  <tr><td colSpan={9} style={{ background: "var(--paper)" }}>
                    <div style={{ display: "grid", gap: 14, padding: "6px 0" }}>
                      <div>
                        <b>Movements we hold for {r.acct}</b>
                        <table style={{ width: "100%", marginTop: 6 }}>
                          <tbody>
                            {r.lines.map((t) => <tr key={t.id}><td className="num">{fD(t.d)}</td><td>{t.desc}</td><td className="r num">{t.fiat < 0 ? "−" : "+"}{fN(Math.abs(t.fiat), true)}</td></tr>)}
                          </tbody>
                        </table>
                      </div>
                      {r.state === "differs" && <div><BalanceFix r={r} act={act} /></div>}
                      {r.state === "explained" && <div className="label">Reason recorded by {r.br.by}, {r.br.at}: {r.br.reason}{r.br.note ? ". " + r.br.note : ""}.</div>}
                      {r.att === "stale" && <div className="note" role="status">The numbers changed after {r.at.by} attested on {r.at.at}. Attest again once the difference is understood.</div>}
                      <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "end" }}>
                        {!acc ? <>
                          <div><label className="label" htmlFor={"st-" + r.acct} style={{ display: "block" }}>Closing balance on the statement (₦)</label>
                            <input id={"st-" + r.acct} className="field num" inputMode="decimal" placeholder={String(r.stmt / 100)} value={edit[r.acct] === undefined ? "" : edit[r.acct]} onChange={(e) => setEdit((x) => ({ ...x, [r.acct]: e.target.value }))} onKeyDown={(e) => e.key === "Enter" && setStmt(r)} /></div>
                          <button className="btn" onClick={() => setStmt(r)}>Update statement balance</button>
                          <span className="label">Changes are recorded in the audit trail.</span>
                        </> : <button className="btn gold" disabled={r.state === "differs" || r.att === "attested"} onClick={() => act.attest(r.acct, r.sig)}>{r.att === "attested" ? "Attested" : r.att === "stale" ? "Attest again" : "Attest this balance"}</button>}
                        {acc && r.state === "differs" && <span className="label">Needs a recorded reason or a correction first.</span>}
                      </div>
                    </div>
                  </td></tr>
                )}
              </React.Fragment>
            ))}
          </tbody>
        </table>
      </div>
      <div className="card" style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
        <div style={{ flex: 1, minWidth: 240 }}><h3>Attest the balances</h3><span className="label">{acc ? (ready.length ? ready.length + " account" + (ready.length > 1 ? "s" : "") + " can be attested now. Differences need a reason first." : "Nothing is waiting to be attested.") : "Only your accountant can attest. Switch to the accountant view to try it."}</span></div>
        {acc && <button className="btn gold" disabled={ready.length === 0} onClick={() => act.attestAll(ready.map((r) => [r.acct, r.sig]))}>Attest {ready.length || ""} balance{ready.length === 1 ? "" : "s"}</button>}
      </div>
      <div className="card">
        <h2>Break log</h2>
        {Object.keys(S.breaks || {}).length === 0 ? <p className="label" style={{ margin: 0 }}>No reasons recorded yet. A reason is saved here when a balance does not agree.</p> : (
          <div className="tablewrap" style={{ maxHeight: "none", border: 0 }}>
            <table><thead><tr><th>Account</th><th className="r">Difference</th><th>Reason</th><th>By</th><th>Status</th></tr></thead>
              <tbody>{Object.entries(S.breaks).map(([a, b]) => { const r = rows.find((x) => x.acct === a); const cur = r && r.diff === b.diff; return <tr key={a}><td>{a}</td><td className="r num">{(b.diff < 0 ? "−" : "+") + fN(Math.abs(b.diff), true)}</td><td>{b.reason}{b.note ? ". " + b.note : ""}</td><td>{b.by}, {b.at}</td><td>{cur ? <Chip t="info">Still applies</Chip> : <Chip t="mute">Out of date</Chip>}</td></tr>; })}</tbody></table>
          </div>
        )}
      </div>
    </div>
  );
}
