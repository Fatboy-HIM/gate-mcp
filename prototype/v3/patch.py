import json, re, sys
d = "/tmp/claude-0/s/443427491454/scratchpad/ceeledger-v3/"
s = open(d + "base.html").read()
ext = open(d + "ext.jsx").read()
logo = json.load(open(d + "logo.json"))

def rep(old, new, count=1):
    global s
    n = s.count(old)
    assert n == count, ("expected %d got %d" % (count, n), old[:90])
    s = s.replace(old, new)

# ── head ──
rep("<title>Cee Ledger v2 — Prototype</title>", "<title>Cee Ledger by Ceetrine — Prototype v3</title>")
s = re.sub(r'<meta name="claude:search" content="[^"]*">',
  '<meta name="claude:search" content="Interactive prototype of Cee Ledger by Ceetrine, a bookkeeping and tax-prep app for crypto and bank activity in Nigeria, in gold and black. Switch between the account owner and the accountant: work a review queue ranked by naira at stake, match P2P crypto sales to bank credits, read which tax rules are verified, and run a two-person sign-off with a tamper-evident audit trail. Sample data only; resembles Koinly or Zoho Books for Nigerian crypto.">\n<link rel="icon" type="image/png" href="' + logo["fav"] + '">', s, count=1)

css = """
/* v3 */
.brand{padding:0 12px 16px}
.tile{display:flex;align-items:center;gap:10px;background:var(--paper);border-radius:12px;padding:8px 12px;width:100%}
.tile img{display:block;width:68px;height:auto;flex:none}
.tile .tx{border-left:1px solid var(--line-2);padding-left:10px;min-width:0}
.tile b{font-family:var(--display);font-size:16px;color:var(--ink);letter-spacing:-.3px;display:block;line-height:1.1;font-weight:700}
.tile small{color:var(--muted);font-size:11px}
.roleseg{margin-left:auto}
.who{margin-left:12px!important}
.nav a .count.f{background:#C9564C;color:#fff}
@media (max-width:820px){.brand{padding:0 6px}.tile{padding:4px 8px}.tile .tx small{display:none}.tile img{width:52px}.roleseg{margin-left:0}}
"""
rep("@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}", css + "@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}")

# ── icons ──
rep('  x: "M6 6l12 12M18 6L6 18",\n};',
    '  x: "M6 6l12 12M18 6L6 18",\n  review: "M9 6h11M9 12h11M9 18h11M3.5 6l1.5 1.5L7 5M3.5 12l1.5 1.5L7 11M3.5 18l1.5 1.5L7 17",\n  rules: "M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2zM4 19V5M9 7h6M9 11h6",\n  pack: "M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8zM14 3v5h5M9 14l2 2 4-4",\n};')

# ── V6 check now follows the accountant's confirmation ──
rep('{ id: "V6", sev: "WARN", ok: false, bad_t: "Tax rules and filing date not yet confirmed by a tax professional", to: "gains", permanent: true },',
    '{ id: "V6", sev: "WARN", ok: !!S.rulesReviewed, ok_t: "Tax rules reviewed by a tax professional", bad_t: "Tax rules and filing date not yet confirmed by a tax professional", to: "rules" },')

# ── Today: sign-off status ──
rep("""        </ul>
      </section>

      <div className="grid g3">
        <div className="balance">""", """        </ul>
        <p style={{ marginTop: 14, fontSize: 13 }}>Sign-off: {signoff}. <button className="more" style={{ color: "var(--gold-line)" }} onClick={() => go("pack")}>Open the filing pack</button></p>
      </section>

      <div className="grid g3">
        <div className="balance">""")
rep("function Today({ D, go, open }) {", "function Today({ D, go, open, signoff }) {")

# ── Gains: tax-year labels ──
rep('      <div className="note"><b>Prototype rules, unverified.</b>',
    '      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}><Chip t="gold">Disposal year 2026</Chip><Chip t="gold">Year of assessment 2026 (assumed)</Chip><Chip t="mute">Dates read in Lagos time</Chip><button className="btn ghost sm" onClick={() => act.go("rules")}>Which rules are verified?</button></div>\n      <div className="note"><b>Prototype rules, unverified.</b>')

# ── drawer: show recorded difference ──
rep('{S.matches[t.id] && <><dt>Linked to</dt><dd>{TX.find((x) => x.id === S.matches[t.id]).desc}</dd></>}',
    '{S.matches[t.id] && <><dt>Linked to</dt><dd>{TX.find((x) => x.id === S.matches[t.id]).desc}</dd></>}\n          {S.adjust && S.adjust[t.id] !== undefined && <><dt>Difference</dt><dd className="num">{fN(Math.abs(S.adjust[t.id]), true)} recorded as {S.adjust[t.id] < 0 ? "a fee or short payment" : "an over-payment"}</dd></>}')

# ── insert extension before the App section ──
logo_js = 'const LOGO = "' + logo["mark"] + '";\n'
rep("/* ───────── App ───────── */", logo_js + ext + "\n/* ───────── App ───────── */")

# ── pages by role ──
a = s.index("const PAGES = [")
b = s.index("const nowT")
pages = '''const PAGES_OWN = [
  { g: "Workspace", k: "today", l: "Today", icon: "today", sub: "What needs doing before you can file" },
  { k: "review", l: "Review queue", icon: "review", sub: "Everything we could not settle alone, biggest naira first" },
  { k: "transactions", l: "Transactions", icon: "list", sub: "Every bank and wallet movement in one list" },
  { k: "reconcile", l: "Reconcile", icon: "link", sub: "Link each crypto sale to the bank credit it produced" },
  { g: "Tax and filing", k: "gains", l: "Gains and tax", icon: "bars", sub: "Workings behind your estimate, step by step" },
  { k: "rules", l: "Rules in use", icon: "rules", sub: "Which tax rules are confirmed, and which are not" },
  { k: "pack", l: "Filing pack", icon: "pack", sub: "Check, sign off, export and hand over to file" },
  { g: "People", k: "accountant", l: "Accountant", icon: "users", sub: "Who can see your books, and everything they have done" },
  { g: "Setup", k: "sources", l: "Sources", icon: "plug", sub: "Connect accounts and check files before importing" },
];
const PAGES_ACC = [
  { g: "Practice", k: "clients", l: "Clients", icon: "users", sub: "Every client, what is open, and what is ready to sign" },
  { g: "Jessie I.", k: "review", l: "Review queue", icon: "review", sub: "Everything left to settle, biggest naira first" },
  { k: "reconcile", l: "Reconcile", icon: "link", sub: "Link each crypto sale to the bank credit it produced" },
  { k: "transactions", l: "Transactions", icon: "list", sub: "Every bank and wallet movement in one list" },
  { k: "gains", l: "Gains and tax", icon: "bars", sub: "Workings behind the estimate, step by step" },
  { k: "rules", l: "Rules in use", icon: "rules", sub: "Which tax rules are confirmed, and which are not" },
  { k: "pack", l: "Sign-off", icon: "pack", sub: "Checklist, second-person approval and lock" },
  { k: "accountant", l: "Access and audit", icon: "users", sub: "What you can see, and the tamper-evident record" },
];
'''
s = s[:a] + pages + s[b:]

# ── initial state lives outside App so the review baseline can be computed once ──
init = '''const S0 = {
  role: "owner", rulesReviewed: null, evidence: { ...INIT_EVIDENCE },
  pack: { preparedBy: null, preparedAt: null, preparedFp: null, approvedBy: null, approvedAt: null, approvedFp: null, locked: false },
  grant: { expires: "2027-02-28", revoked: false },
  matches: { ...INIT_MATCH }, adjust: {}, resolved: {}, rateFix: {}, excluded: {}, otherIncome: 240000000,
  comments: [
    { who: "Adaeze", t: "10 Nov", text: "The Bybit sale BY-3310 from 8 Nov is still unlinked, so the pack stays blocked until it is matched." },
    { who: "Jessie", t: "11 Nov", text: "Found the GTBank credit. Will link it today." },
  ],
  log: [
    { t: "11 Nov 09:14", who: "Adaeze", what: "Viewed Gains and tax" }, { t: "10 Nov 15:42", who: "Adaeze", what: "Commented on BY-3310" }, { t: "8 Nov 11:05", who: "Adaeze", what: "Viewed Reconcile" },
  ],
};
const BASE = { stake: totalStake(reviewItems(derive(S0), S0)) };

'''
rep("const nowT = ", init + "const nowT = ")

# ── App state: replace the inline initial object ──
a = s.index("  const [S, setS] = useState({")
b = s.index("  const [page, setPage]")
s = s[:a] + "  const [S, setS] = useState(S0);\n" + s[b:]

# ── App body: role, fingerprint, chain, guards ──
rep("  const D = useMemo(() => derive(S), [S]);",
    """  const D = useMemo(() => derive(S), [S]);
  const fp = useFingerprint(S, D);
  const chain = useChain(S.log);
  const items = useMemo(() => reviewItems(D, S), [D, S]);
  const me = S.role === "accountant" ? "Adaeze" : "Jessie";
  const pages = S.role === "accountant" ? PAGES_ACC : PAGES_OWN;
  const signoff = S.pack.approvedBy && S.pack.locked ? "approved by " + S.pack.approvedBy + " and locked" : S.pack.preparedBy ? "prepared by " + S.pack.preparedBy + ", waiting for a second person to approve" : D.blockers.length ? "not started (red items first)" : "ready to prepare";""")

rep("  const cur = PAGES.find((p) => p.k === page) || PAGES[0];", "  const cur = pages.find((p) => p.k === page) || pages[0];")

# who -> me inside act, then add new handlers and guards
a = s.index("  const act = {")
b = s.index("  const open = (id) =>")
act = s[a:b]
act = act.replace('who: "You"', "who: me")
act = act.replace('{ who: me, t: "Today", you: true, text }', '{ who: me, t: "Today", text }')
act = act.rstrip()
assert act.endswith("};")
act = act[:-2] + '''  matchAdj: (sid, cid, diff) => { setS((p) => ({ ...p, matches: { ...p.matches, [sid]: cid }, adjust: { ...p.adjust, [sid]: diff }, log: [{ t: "Today " + nowT(), who: me, what: "Linked " + TX.find((t) => t.id === sid).ref + " and recorded the " + fN(Math.abs(diff), true) + " difference" }, ...p.log] })); say("Linked, with the difference recorded."); },
    evidence: (k) => { setS((p) => ({ ...p, evidence: { ...p.evidence, [k]: true }, log: [{ t: "Today " + nowT(), who: me, what: "Marked received: " + EVIDENCE.find((e) => e.k === k).l.split(",")[0].split(" (")[0] }, ...p.log] })); say("Marked as received."); },
    rules: () => { setS((p) => ({ ...p, rulesReviewed: "by " + me + ", " + nowT(), log: [{ t: "Today " + nowT(), who: me, what: "Confirmed the tax rules were reviewed" }, ...p.log] })); say("Rules confirmed. This is recorded in the audit trail."); },
    prepare: (code, who) => { setS((p) => ({ ...p, pack: { ...p.pack, preparedBy: who, preparedAt: "Today " + nowT(), preparedFp: code, approvedBy: null, approvedAt: null, approvedFp: null, locked: false }, log: [{ t: "Today " + nowT(), who: me, what: "Prepared the filing pack (" + code.slice(0, 8) + ")" }, ...p.log] })); say("Pack prepared. A different person must approve it."); },
    approve: (code, who) => { setS((p) => ({ ...p, pack: { ...p.pack, approvedBy: who, approvedAt: "Today " + nowT(), approvedFp: code, locked: true }, log: [{ t: "Today " + nowT(), who: me, what: "Approved the filing pack (" + code.slice(0, 8) + ") and locked the books" }, ...p.log] })); say("Approved. The books are locked."); },
    reopen: () => { setS((p) => ({ ...p, pack: { ...p.pack, approvedBy: null, approvedAt: null, approvedFp: null, locked: false }, log: [{ t: "Today " + nowT(), who: me, what: "Reopened the sign-off" }, ...p.log] })); say("Reopened. The pack needs approving again."); },
    exported: (code) => { setS((p) => ({ ...p, log: [{ t: "Today " + nowT(), who: me, what: "Exported transactions as CSV (" + code.slice(0, 8) + ")" }, ...p.log] })); },
    grant: (patch, what) => { setS((p) => ({ ...p, grant: { ...p.grant, ...patch }, log: [{ t: "Today " + nowT(), who: me, what }, ...p.log] })); say(what + "."); },
    tamper: () => { setS((p) => { const l = [...p.log]; const i = l.length - 1; l[i] = { ...l[i], what: l[i].what + " (edited)" }; return { ...p, log: l }; }); say("An old entry was edited. Now check the chain."); },
  };
  ["match", "matchAdj", "bulk", "resolve", "rate", "exclude"].forEach((k) => {
    const f = act[k];
    act[k] = (...a) => (S.pack.locked ? say("This return is signed off and locked. Reopen the sign-off on the Filing pack page to change it.") : f(...a));
  });
  const setRole = (r) => { setS((p) => ({ ...p, role: r })); const list = r === "accountant" ? PAGES_ACC : PAGES_OWN; if (!list.some((p) => p.k === page)) go(list[0].k); };
'''
s = s[:a] + act + s[b:]

# ── palette ──
rep("    ...PAGES.map((p) => ({ label: \"Go to \" + p.l, icon: p.icon, run: () => go(p.k) })),",
    "    ...pages.map((p) => ({ label: \"Go to \" + p.l, icon: p.icon, run: () => go(p.k) })),")
rep('run: () => (D.unmatchedSales.length ? go("reconcile") : D.unknownDebits[0] ? open(D.unknownDebits[0].id) : D.rateGaps[0] ? open(D.rateGaps[0].id) : say("Nothing left to review.")) },',
    'run: () => (items.length ? go("review") : say("Nothing left to review.")) },')

# ── rail brand + nav ──
rep('<div className="brand"><div><b>CeeLedger</b><small>Ceetrine</small></div></div>',
    '<div className="brand"><div className="tile"><img src={LOGO} alt="Ceetrine" width="68" height="24" /><div className="tx"><b>CeeLedger</b><small>by Ceetrine</small></div></div></div>')
rep("          {PAGES.map((p) => (\n            <React.Fragment key={p.k}>", "          {pages.map((p) => (\n            <React.Fragment key={p.k}>")
rep("""              {p.k === "reconcile" && D.unmatchedSales.length > 0 && <span className="count" aria-label={D.unmatchedSales.length + " sales to link"}>{D.unmatchedSales.length}</span>}""",
    """              {p.k === "review" && items.length > 0 && <span className={"count" + (D.blockers.length ? " f" : "")} aria-label={items.length + " items to review"}>{items.length}</span>}
              {p.k === "reconcile" && D.unmatchedSales.length > 0 && <span className="count" aria-label={D.unmatchedSales.length + " sales to link"}>{D.unmatchedSales.length}</span>}""")

# ── top bar: role switch + identity ──
a = s.index('          <div className="who">')
b = s.index("\n", a)
s = s[:a] + '''          <div className="seg roleseg" role="group" aria-label="View the prototype as"><button aria-pressed={S.role === "owner"} onClick={() => setRole("owner")}>Owner</button><button aria-pressed={S.role === "accountant"} onClick={() => setRole("accountant")}>Accountant</button></div>
          <div className="who"><div style={{ textAlign: "right", lineHeight: 1.25 }}><b style={{ fontSize: 13 }}>{S.role === "accountant" ? "Adaeze O." : "Jessie I."}</b><br /><span className="label" style={{ fontSize: 12 }}>{S.role === "accountant" ? "Tax adviser (sample)" : "Merchant"}</span></div><div className="av" aria-hidden="true">{S.role === "accountant" ? "AO" : "JI"}</div></div>''' + s[b:]

# ── routes ──
a = s.index('          {cur.k === "today"')
b = s.index("        </main>")
routes = '''          {S.role === "accountant" && S.grant.revoked ? <div className="card"><Empty title="Your access to this client has ended">The account owner revoked it. Ask them to restore access.</Empty></div> : <>
          {cur.k === "today" && <Today D={D} go={go} open={open} signoff={signoff} />}
          {cur.k === "clients" && <Clients D={D} S={S} go={go} items={items} fp={fp} say={say} />}
          {cur.k === "review" && <Review D={D} S={S} act={act} base={BASE} />}
          {cur.k === "transactions" && <Transactions D={D} open={open} />}
          {cur.k === "reconcile" && <Reconcile D={D} S={S} act={act} />}
          {cur.k === "gains" && <Gains D={D} S={S} setOther={(v) => (S.pack.locked ? say("This return is signed off and locked. Reopen the sign-off to change it.") : setS((p) => ({ ...p, otherIncome: v })))} act={act} />}
          {cur.k === "rules" && <Rules D={D} S={S} act={act} />}
          {cur.k === "pack" && <Pack D={D} S={S} act={act} fp={fp} />}
          {cur.k === "accountant" && <Access S={S} act={act} chain={chain} />}
          {cur.k === "sources" && <Sources act={act} />}
          </>}
'''
s = s[:a] + routes + s[b:]

# banner copy
rep("Sample data as of {fD(AS_OF)} 2026. Nothing here is real, and nothing is tax advice.", "Sample data as of {fD(AS_OF)} 2026. Nothing here is real, and nothing is tax advice. Use the Owner and Accountant buttons to see both sides.")

open(d + "index.html", "w").write(s)
print("built", len(s))
