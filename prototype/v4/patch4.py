"""Build prototype/v4/index.html from prototype/v3/index.html plus ext4.jsx.

Every replacement is asserted to match exactly once, so a drifting anchor fails loudly.
Run from anywhere:  python3 prototype/v4/patch4.py
"""
import pathlib, re

HERE = pathlib.Path(__file__).resolve().parent
s = (HERE.parent / "v3" / "index.html").read_text()
ext = (HERE / "ext4.jsx").read_text()


def rep(old, new, count=1):
    global s
    n = s.count(old)
    assert n == count, ("expected %d got %d" % (count, n), old[:100])
    s = s.replace(old, new)


# ── head ──
rep("<title>Cee Ledger by Ceetrine — Prototype v3</title>", "<title>Cee Ledger by Ceetrine — Prototype v4</title>")
s = re.sub(
    r'<meta name="claude:search" content="[^"]*">',
    '<meta name="claude:search" content="Interactive prototype of Cee Ledger by Ceetrine, a bookkeeping and tax-prep app for crypto and bank activity in Nigeria, in gold and black. Work a review queue with a batch bar, trace every coin back to its purchase, prove each bank balance against its statement, run a two-person sign-off with a tamper-evident audit trail, and read which NRS virtual-asset tax rules are verified. Sample data only; resembles Koinly or Zoho Books for Nigerian crypto.">',
    s, count=1)

css = """
/* v4 */
.qrow{display:grid;grid-template-columns:30px 1fr;gap:2px;align-items:start}
.pick{display:grid;place-items:center;min-height:46px}
.pick input{width:18px;height:18px;accent-color:var(--gold-dim)}
.selrow{padding:2px 4px}
.selrow label{display:flex;gap:8px;align-items:center;font-size:13px;color:var(--muted);min-height:30px}
.selrow input{width:18px;height:18px;accent-color:var(--gold-dim)}
.batch{position:sticky;bottom:14px;z-index:30;background:var(--ink);color:#fff;border-radius:var(--r-m);padding:12px 16px;display:flex;gap:10px 16px;flex-wrap:wrap;align-items:center;box-shadow:0 10px 30px rgba(20,16,10,.35)}
.batch .btn:not(.gold){background:transparent;color:#fff;border-color:#555}
.batch .btn[disabled]{opacity:.45}
.batch .why{flex-basis:100%;background:#fff;color:var(--ink);border-radius:var(--r-m);padding:14px;overflow:auto;max-height:40vh}
.batch .why table{border-collapse:collapse;font-size:13px}
.batch .why th,.batch .why td{padding:4px 8px;text-align:left}
.batch .why th.r,.batch .why td.r{text-align:right}
body:has(.batch) .toast{bottom:96px}
"""
rep("@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}", css + "@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}")

# ── icon ──
rep('  pack: "M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8zM14 3v5h5M9 14l2 2 4-4",\n};',
    '  pack: "M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8zM14 3v5h5M9 14l2 2 4-4",\n  scale: "M12 3v18M7 21h10M4 7h16M4 7l-2.5 7a3 3 0 0 0 5 0zM20 7l-2.5 7a3 3 0 0 0 5 0z",\n};')

# ── data: the GTBank statement closing balance is raised so that opening balances are positive (see ATT_ACCTS) ──
rep('{ name: "GTBank", kind: "fiat", v: 120000000 }', '{ name: "GTBank", kind: "fiat", v: 200000000 }')

# ── engine: per-disposal shortfall, optional demo gap, attestation, V7 ──
rep("    if (need) shortfall += need;\n", "    if (need) shortfall += need;\n    const short = need;\n")
rep("    out.push({ id: s.id, d: s.d,", "    out.push({ short, id: s.id, d: s.d,")
rep("  const f = fifo(TX);\n", "  const f = fifo(S.demoGap ? TX.filter((t) => t.id !== \"t19\") : TX);\n  const attest = attestRows(S);\n")
rep('    { id: "V6", sev: "WARN", ok: !!S.rulesReviewed,',
    '    { id: "V7", sev: "WARN", ok: attest.differs.length === 0, ok_t: "Every bank balance agrees with its statement or has a recorded reason", bad_t: attest.differs.length + " bank balance" + (attest.differs.length > 1 ? "s differ" : " differs") + " from the statement (" + attest.differs.map((r) => r.acct + " by " + fN(Math.abs(r.diff), true)).join(", ") + ")", to: "attest" },\n    { id: "V6", sev: "WARN", ok: !!S.rulesReviewed,')
rep("  return { rows, sales, credits,", "  return { attest, rows, sales, credits,")

# ── insert extension before the App section ──
rep("/* ───────── App ───────── */", ext + "\n/* ───────── App ───────── */")

# ── fingerprint covers the balance proof and any gap ──
rep("  gain: D.gainNgn, extra: D.extraTax, wht: D.withheld,\n",
    "  gain: D.gainNgn, extra: D.extraTax, wht: D.withheld,\n  attest: D.attest.rows.map((r) => [r.acct, r.expected, r.stmt, r.state]), short: D.f.shortfall,\n")
rep('const RULEPACK = "ng-pit-2026.12.07-proto";', 'const RULEPACK = "ng-pit-2026.12.08-proto";')

# ── review items: two new kinds, labels ──
rep("  const missing = EVIDENCE.filter((e) => !S.evidence[e.k]);",
    '''  D.f.disposals.filter((x) => x.short > 0).forEach((x) => it.push({ id: "r-basis-" + x.id, type: "basis", sev: "BLOCK", d: x, stake: Math.round((((x.proceeds * x.short) / x.qty) * x.cbn) / 100), when: x.d, title: "Sale with no purchase on record" }));
  D.attest.differs.forEach((r) => it.push({ id: "r-bal-" + r.acct, type: "balance", sev: "WARN", row: r, stake: Math.abs(r.diff), when: AS_OF, title: r.acct + " balance differs from the statement" }));
  const missing = EVIDENCE.filter((e) => !S.evidence[e.k]);''')
rep('const TYPE_LABEL = { sale: "Unlinked sale", debit: "Uncategorised", rate: "Missing rate", evidence: "Documents", rules: "Rules" };',
    'const TYPE_LABEL = { sale: "Unlinked sale", debit: "Uncategorised", rate: "Missing rate", evidence: "Documents", rules: "Rules", basis: "Missing purchase", balance: "Balance break" };')

# ── Review: selection, select-all, batch bar, details for new kinds ──
rep('const [f, setF] = useState("all"); const [sort, setSort] = useState("impact"); const [sel, setSel] = useState(null); const [ask, setAsk] = useState("");',
    'const [f, setF] = useState("all"); const [sort, setSort] = useState("impact"); const [sel, setSel] = useState(null); const [ask, setAsk] = useState(""); const [chk, setChk] = useState({});')
rep("  const stake = totalStake(items);\n  const cleared",
    "  const stake = totalStake(items);\n  const batchable = list.filter((i) => BATCHABLE[i.type]);\n  const allSel = batchable.length > 0 && batchable.every((i) => chk[i.id]);\n  const toggleAll = () => setChk(allSel ? {} : Object.fromEntries(batchable.map((i) => [i.id, true])));\n  const picked = list.filter((i) => chk[i.id] && BATCHABLE[i.type]);\n  const cleared")
rep('      if (e.key === "k") setSel((list[Math.max(0, i - 1)] || {}).id);',
    '      if (e.key === "k") setSel((list[Math.max(0, i - 1)] || {}).id);\n      if (e.key === "x" && cur && BATCHABLE[cur.type]) setChk((c) => ({ ...c, [cur.id]: !c[cur.id] }));')
rep('<ul className="queue" aria-label="Items to review">',
    '<ul className="queue" aria-label="Items to review">\n            {batchable.length > 0 && <li className="selrow"><label><input type="checkbox" checked={allSel} onChange={toggleAll} />Select all {batchable.length} that can be handled together</label></li>}')
rep('<li key={i.id}><button aria-pressed={cur.id === i.id} onClick={() => setSel(i.id)}>',
    '<li key={i.id} className="qrow">{BATCHABLE[i.type] ? <label className="pick"><input type="checkbox" checked={!!chk[i.id]} onChange={() => setChk((c) => ({ ...c, [i.id]: !c[i.id] }))} aria-label={"Select " + TYPE_LABEL[i.type].toLowerCase() + ": " + i.tx.desc} /></label> : <span className="pick" />}<button aria-pressed={cur.id === i.id} onClick={() => setSel(i.id)}>')
rep('              {cur.type === "rules" && <>',
    '              {cur.type === "balance" && <BalanceFix r={cur.row} act={act} />}\n              {cur.type === "basis" && <BasisFix x={cur.d} S={S} act={act} />}\n\n              {cur.type === "rules" && <>')
rep("      )}\n    </div>\n  );\n}\n\n/* ───────── Clients (accountant's home) ───────── */",
    "      )}\n      {picked.length > 0 && <BatchBar picked={picked} D={D} act={act} clear={() => setChk({})} />}\n    </div>\n  );\n}\n\n/* ───────── Clients (accountant's home) ───────── */")

# ── Gains: lineage card, updated questions ──
rep('      <div className="card">\n        <h2>Step 2. Add it to your other income and apply the bands</h2>',
    '      <Lineage D={D} S={S} act={act} />\n\n      <div className="card">\n        <h2>Step 2. Add it to your other income and apply the bands</h2>')
a = s.index("        <h2>Questions for your tax professional</h2>")
b = s.index("</ul>", a) + len("</ul>")
s = s[:a] + '''        <h2>Questions for your tax professional</h2>
        <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 6 }}>
          <li>From which tax year does the dollar-referenced method apply? The NRS circular as read states no start date.</li>
          <li>Which price source counts? The circular requires an aggregator approved by the NRS, and no list is published yet.</li>
          <li>How is a stablecoin premium treated: when you pay ₦1,600 for a dollar of USDT and the official rate is ₦1,500, is the ₦100 part of cost, a deduction, or ignored?</li>
          <li>The 1.5% stamp duty falls on the buyer of the tokens and is withheld in tokens. Who bears it when you sell USDT to a buyer off a regulated platform, and is there a threshold for tokens? The ₦10 million figure found in commentary belongs to property conveyances in the NRS text we read.</li>
          <li>What is the legal basis for the 1% withholding, and is it fully creditable against the annual tax?</li>
          <li>Companies get no own-wallet transfer relief in the circular. How should a company treat moves between its own wallets?</li>
          <li>Are exchange fees an allowable cost? The virtual-asset circular is silent, and the general chargeable-gains circular allows incidental costs of disposal. This prototype deducts the fee shown on the sale.</li>
          <li>Which date applies to the 2026 return, and does it go to the NRS or to your state revenue service? This prototype shows no filing date for that reason.</li>
        </ul>''' + s[b:]

# ── Rules: rewritten from the primary text (NRS Information Circular 2026/21) ──
a = s.index("const RULES = [")
b = s.index("function Rules(")
s = s[:a] + '''const RULES = [
  { r: "Tax bands for individuals", u: "0% to ₦800,000, then 15%, 18%, 21%, 23% and 25% above ₦50,000,000", s: "ok", st: "Verified", src: "Nigeria Tax Act 2025, Fourth Schedule (bill copy), cross-checked with a PwC summary. The certified text has not been read.", where: "Gains and tax" },
  { r: "Crypto gains are taxed with other income", u: "Gains are added to other income and taxed on the same bands. No separate flat rate", s: "ok", st: "Verified", src: "Tax Act, NRS Circular 2026/21 and an EY summary", where: "Gains and tax" },
  { r: "How the gain is worked out", u: "Cost in US dollars at the CBN/NAFEM rate on the buying date. Proceeds in dollars at the rate on the selling date. Gain = proceeds − cost, then × the rate on the selling date", s: "info", st: "NRS position", src: "NRS Circular 2026/21, para 9.1.2 and Illustration 2. The Act speaks of money or money’s worth, so advisers may contest it", where: "Gains and tax" },
  { r: "Cost method", u: "FIFO (oldest coins sold first). Weighted average is allowed if chosen from the start and kept. This app only does FIFO so far", s: "info", st: "NRS position", src: "NRS Circular 2026/21, para 9.3.3(3). No switching afterwards", where: "Gains and tax" },
  { r: "Netting across the year", u: "Each sale is worked out in dollars, converted at its own date’s rate, then the naira amounts are netted", s: "info", st: "NRS position", src: "NRS Circular 2026/21, para 9.4", where: "Gains and tax" },
  { r: "Losses", u: "Virtual-asset losses offset only virtual-asset gains, and carry forward with no time limit. Not built yet", s: "info", st: "NRS position", src: "NRS Circular 2026/21, para 9.4(5) to (9)", where: "Not calculated yet" },
  { r: "Exchange rate and price source", u: "“CBN/NAFEM rate” on the day. We use a sample rate. Prices must come from an aggregator approved by the NRS", s: "warn", st: "Not verified", src: "Named in the circular, para 9.2(2). Which published series, and which of buy, sell or mid, is not confirmed. No approved list is published yet", where: "Reconcile, Gains and tax" },
  { r: "1% withholding on sale proceeds", u: "1% of gross proceeds, taken in tokens by the exchange or P2P platform, for categories 1, 3 and 5. Credited on the annual return. None for stablecoins", s: "info", st: "NRS position", src: "NRS Circular 2026/21, paras 8.1 and 9.1.2. Its legal basis is questioned by some advisers", where: "Today, Gains and tax" },
  { r: "1.5% stamp duty on tokens", u: "Paid by the buyer of the tokens, taken in tokens by the platform, and added to the cost of the tokens. Not deducted again when sold. Not calculated yet", s: "warn", st: "Not verified", src: "NRS Circular 2026/21, paras 6.3, 8.1 and 9.3.1. Who bears it when you sell off a regulated platform, and any threshold for tokens, is unclear", where: "Not calculated yet" },
  { r: "Staking, mining and airdrop income", u: "Income at the dollar value on the day received, converted at that day’s rate. 10% withheld. The value becomes the cost of those coins. Not built yet", s: "info", st: "NRS position", src: "NRS Circular 2026/21, paras 6.1.1, 8.1, 9.5 and 9.6", where: "Not calculated yet" },
  { r: "Stablecoin sales", u: "Gain is measured against the pegged naira value, described as nil or negligible. No 1% withholding. The sample leaves USDT sales out of gains", s: "warn", st: "Not verified", src: "NRS Circular 2026/21, paras 9.1.1(2) and 9.5(1). The treatment of a premium over the official rate is not stated", where: "Gains and tax" },
  { r: "Moving coins between your own wallets", u: "Not a sale for an individual. Left out of gains. A company gets no such relief in the circular", s: "info", st: "NRS position", src: "NRS Circular 2026/21, para 7.2.2", where: "Transactions" },
  { r: "When the rules start", u: "The first year the dollar method applies. This app assumes the 2026 return", s: "bad", st: "Unresolved", src: "The circular as read states no effective date, and adviser commentary says the same", where: "Gains and tax" },
  { r: "Return deadline", u: "31 March after the year ends (90 days)", s: "warn", st: "Secondary source", src: "PwC and press reports. The statute wording has not been read, and the NRS calendar page could not be opened", where: "Clients" },
  { r: "Late filing penalty", u: "₦100,000 for the first month, then ₦50,000 a month", s: "ok", st: "Verified", src: "Nigeria Tax Administration Act and NRS Circular 2026/21, para 13.0", where: "Not calculated yet" },
  { r: "Keeping records", u: "At least six years. Keep the valuation method and any evidence of missing prices as well", s: "ok", st: "Verified", src: "Nigeria Tax Administration Act and NRS Circular 2026/21, paras 9.2(4) and 9.6(5)", where: "Filing pack" },
  { r: "Which year a gain belongs to", u: "The year of sale. We assume the 2026 return carries 2026 sales", s: "bad", st: "Unresolved", src: "One reading of the Act says the preceding year is assessed. The Circular nets gains by transaction year. See the preview below", where: "Gains and tax" },
  { r: "Platform reporting to the NRS", u: "Exchanges and P2P platforms must register on the NRS VASP Tax Portal. Form by 30 Nov 2026, technical integration by 31 Dec 2026. No public technical specification yet", s: "warn", st: "Legal question", src: "NRS public notice. Whether Cee Ledger itself is in scope is a question for counsel, and it never moves your assets", where: "Sources" },
];
''' + s[b:]

# ── pages: Balance proof after Reconcile in both views ──
rep('  { k: "reconcile", l: "Reconcile", icon: "link", sub: "Link each crypto sale to the bank credit it produced" },\n  { g: "Tax and filing", k: "gains"',
    '  { k: "reconcile", l: "Reconcile", icon: "link", sub: "Link each crypto sale to the bank credit it produced" },\n  { k: "attest", l: "Balance proof", icon: "scale", sub: "Does each bank balance agree with its statement?" },\n  { g: "Tax and filing", k: "gains"')
rep('  { k: "transactions", l: "Transactions", icon: "list", sub: "Every bank and wallet movement in one list" },\n  { k: "gains", l: "Gains and tax", icon: "bars", sub: "Workings behind the estimate, step by step" },',
    '  { k: "attest", l: "Balance proof", icon: "scale", sub: "Does each bank balance agree with its statement? Attest the ones that do" },\n  { k: "transactions", l: "Transactions", icon: "list", sub: "Every bank and wallet movement in one list" },\n  { k: "gains", l: "Gains and tax", icon: "bars", sub: "Workings behind the estimate, step by step" },')

# ── state: new fields ──
rep('  role: "owner", rulesReviewed: null,', '  role: "owner", rulesReviewed: null, stmt: {}, breaks: {}, attest: {}, demoGap: false,')

# ── App: reopen needs a reason ──
rep("  const [toast, setToast] = useState(null);\n", "  const [toast, setToast] = useState(null);\n  const [reopenAsk, setReopenAsk] = useState(false);\n")
a = s.index("    reopen: () => { setS((p) => ({ ...p, pack:")
b = s.index("\n", a)
s = s[:a] + '''    reopen: () => setReopenAsk(true),
    reopenNow: (reason) => { setS((p) => ({ ...p, pack: { ...p.pack, approvedBy: null, approvedAt: null, approvedFp: null, locked: false }, log: [{ t: "Today " + nowT(), who: me, what: "Reopened the sign-off. Reason: " + reason }, ...p.log] })); setReopenAsk(false); say("Reopened. The pack needs approving again."); },''' + s[b:]

new_handlers = '''    batch: (ops, label, skipped) => {
      const stamp = "Today " + nowT();
      setS((p) => { const m = { ...p.matches }, r = { ...p.resolved }, x = { ...p.rateFix };
        ops.forEach((o) => { if (o.k === "match") m[o.sid] = o.cid; if (o.k === "resolve") r[o.id] = o.note; if (o.k === "rate") x[o.id] = true; });
        return { ...p, matches: m, resolved: r, rateFix: x, log: [{ t: stamp, who: me, what: label }, ...p.log] }; });
      say(label.replace("Batch: ", "") + "." + (skipped ? " " + skipped + " left in the queue for you to check." : ""), () => {
        setS((p) => { const m = { ...p.matches }, r = { ...p.resolved }, x = { ...p.rateFix };
          ops.forEach((o) => { if (o.k === "match" && m[o.sid] === o.cid) delete m[o.sid]; if (o.k === "resolve" && r[o.id] === o.note) delete r[o.id]; if (o.k === "rate") delete x[o.id]; });
          return { ...p, matches: m, resolved: r, rateFix: x, log: [{ t: "Today " + nowT(), who: me, what: "Undid: " + label }, ...p.log] }; });
        setToast(null); });
    },
    explain: (acct, reason, note, diff) => { setS((p) => ({ ...p, breaks: { ...p.breaks, [acct]: { reason, note, diff, by: me, at: "Today " + nowT() } }, log: [{ t: "Today " + nowT(), who: me, what: "Recorded a reason for the " + acct + " balance difference of " + fN(Math.abs(diff), true) + ": " + reason }, ...p.log] })); say("Reason recorded. The difference stays visible until the books agree."); },
    stmt: (acct, v, was) => { setS((p) => ({ ...p, stmt: { ...p.stmt, [acct]: v }, log: [{ t: "Today " + nowT(), who: me, what: "Changed the " + acct + " statement balance from " + fN(was, true) + " to " + fN(v, true) }, ...p.log] })); say("Statement balance updated. Earlier attestations of this account no longer count."); },
    attest: (acct, sig) => { setS((p) => ({ ...p, attest: { ...p.attest, [acct]: { by: me, at: "Today " + nowT(), sig } }, log: [{ t: "Today " + nowT(), who: me, what: "Attested the " + acct + " balance" }, ...p.log] })); say(acct + " balance attested."); },
    attestAll: (pairs) => { setS((p) => { const at = { ...p.attest }; pairs.forEach(([a, sig]) => (at[a] = { by: me, at: "Today " + nowT(), sig })); return { ...p, attest: at, log: [{ t: "Today " + nowT(), who: me, what: "Attested " + pairs.length + " balance" + (pairs.length > 1 ? "s" : "") + ": " + pairs.map((x) => x[0]).join(", ") }, ...p.log] }; }); say("Attested " + pairs.length + " balance" + (pairs.length > 1 ? "s" : "") + "."); },
    demoGap: (on) => { setS((p) => ({ ...p, demoGap: on, log: [{ t: "Today " + nowT(), who: me, what: on ? "Demo: removed the 3 Sep purchase" : "Demo: restored the 3 Sep purchase" }, ...p.log] })); say(on ? "The 3 Sep purchase is hidden. See the red notice." : "Purchase restored."); },
'''
rep("    tamper: () => { setS((p) => { const l = [...p.log];", new_handlers + "    tamper: () => { setS((p) => { const l = [...p.log];")
rep('["match", "matchAdj", "bulk", "resolve", "rate", "exclude"].forEach((k) => {', '["match", "matchAdj", "bulk", "resolve", "rate", "exclude", "batch", "explain", "stmt", "demoGap"].forEach((k) => {')

# ── nav badge, route, dialog ──
rep('''              {p.k === "reconcile" && D.unmatchedSales.length > 0 &&''',
    '''              {p.k === "attest" && D.attest.differs.length > 0 && <span className="count" aria-label={D.attest.differs.length + " balances differ"}>{D.attest.differs.length}</span>}
              {p.k === "reconcile" && D.unmatchedSales.length > 0 &&''')
rep('          {cur.k === "reconcile" && <Reconcile D={D} S={S} act={act} />}',
    '          {cur.k === "reconcile" && <Reconcile D={D} S={S} act={act} />}\n          {cur.k === "attest" && <Attest D={D} S={S} act={act} />}')
rep("      {pal && <Palette items={paletteItems} close={() => setPal(false)} />}",
    '      {pal && <Palette items={paletteItems} close={() => setPal(false)} />}\n      {reopenAsk && <ReasonDialog title="Reopen the sign-off?" body="Reopening unlocks the books. The pack must be prepared and approved again." label="Why is it being reopened?" confirm="Reopen the sign-off" onOk={(reason) => act.reopenNow(reason)} onCancel={() => setReopenAsk(false)} />}')

# ── Pack checklist: attestation row ──
rep('    { id: "A2", ok: evMissing.length === 0,',
    '    { id: "A3", ok: D.attest.rows.every((r) => r.att === "attested"), sev: "WARN", text: D.attest.rows.every((r) => r.att === "attested") ? "Bank balances attested by the accountant" : D.attest.rows.filter((r) => r.att !== "attested").length + " of " + D.attest.rows.length + " bank balances not attested by the accountant" },\n    { id: "A2", ok: evMissing.length === 0,')

# ── Rules page copy must match the new rows ──
rep("Section numbers are left out on purpose until the certified Act has been read.", "Paragraph numbers are the circular’s own. Section numbers of the Acts are left out on purpose until the certified text has been read.")
rep('<div className="label">Effective from 1 Jan 2026</div>', '<div className="label">Assumed to start 1 Jan 2026. The circular gives no date</div>')

(HERE / "index.html").write_text(s)
print("built", len(s))
