import { useEffect, useMemo, useState, type ReactNode } from "react";
import { motion, useReducedMotion, type Variants } from "motion/react";
import { api } from "./api";
import { Breakdown, sharePct } from "./breakdown";
import { CashFlowChart, ChartCard, CountUp, Headline, Segmented, Sparkline, monthLabel, runningTotal, useChartColors, type CashFlowMode } from "./charts";
import { Icon } from "./layout";
import { PageActions } from "./pageActions";
import { fromMinor, naira, sumMinor, toMinor, trimUnits, usd } from "./money";
import { firstAccountAdvice, ProfilePicker, profileSkipped, quickLinks, reviewAdvice, skipProfile, type QuickLink } from "./profile";
import type { AccountRow, FilingChecklist, Profile, ProofRow, Role, Summary, SummaryAccount, SummaryTax, WorkspaceInfo } from "./types";
import { Chip, LoadError, formatDate, formatDateTime, plural, useLoad } from "./ui";
import { daysWords, defaultYear } from "./YearEnd";

/*
 * Home: the first screen. What it shows and why (decided from Xero's and Koinly's dashboards, Dec 2026):
 *  - Xero opens on the money (bank accounts with their reconcile count, cash in and out by month) and the tasks waiting.
 *  - Koinly opens on the year's figures and a tax summary, with the transactions that need review called out.
 * Cee Ledger's own difference is proof of funds: how much of the money that came in is explained. So Home leads with the
 * year's four figures, then proof of funds, then what needs you, cash flow, the accounts, where the money came from and
 * went, and the four-step workflow. Every figure comes from GET /workspaces/<id>/summary/; nothing is worked out here
 * except display shares (bar widths and percents), the running total (an exact sum of the server's monthly figures) and
 * the naira total of the bank balances listed.
 */

type State = "done" | "todo" | "waiting";

export interface Step {
  key: string;
  title: string;
  short: string;
  state: State;
  status: string;
  detail: string;
  action?: { href: string; label: string };
}

/**
 * Works out where the books stand, step by step. Pure, so it can be tested without a server.
 * `count` and `blockers` are the open review items; `proof` and `accounts` are the API rows.
 */
export function bookSteps({ role, info, count, blockers, accounts, proof }: {
  role: Role; info: WorkspaceInfo; count: number | null; blockers: number; accounts: AccountRow[]; proof: ProofRow[];
}): Step[] {
  const owner = role === "owner";
  const first = firstAccountAdvice(info.profile);
  const banks = accounts.filter((a) => a.kind === "bank" && !a.archived);
  const rows = banks.reduce((n, a) => n + (a.rows ?? 0), 0);

  const imported: Step = banks.length === 0
    ? { key: "import", short: "Import", title: "Bring in your bank statements", state: "todo", status: "No bank account yet",
        detail: owner ? first.detail : "The account owner adds a bank account and imports its statement.",
        action: owner ? { href: "#settings/accounts", label: first.label } : undefined }
    : rows === 0
      ? { key: "import", short: "Import", title: "Bring in your bank statements", state: "todo", status: "Nothing imported yet",
          detail: owner ? "Import a PDF, CSV or Excel statement. You see what Cee Ledger read before anything is saved." : "The account owner imports the bank statements.",
          action: owner ? { href: "#import", label: "Import a statement" } : undefined }
      : { key: "import", short: "Import", title: "Bring in your bank statements", state: "done", status: `${plural(rows, "line")} across ${plural(banks.length, "account")}`,
          detail: "Import a newer statement whenever one arrives. Lines you already imported are skipped.",
          action: owner ? { href: "#import", label: "Import another" } : undefined };

  const review: Step = count === null
    ? { key: "review", short: "Review", title: "Clear the review queue", state: "waiting", status: "Not checked yet", detail: "The queue could not be counted just now.", action: { href: "#review", label: "Open the review queue" } }
    : count === 0
      ? { key: "review", short: "Review", title: "Clear the review queue", state: "done", status: "Nothing to review", detail: "Every sale has its bank credit and every debit has a category." }
      : { key: "review", short: "Review", title: "Clear the review queue", state: "todo", status: `${plural(count, "item")} open, ${blockers} blocking the pack`,
          detail: reviewAdvice(info.profile), action: { href: "#review", label: "Open the review queue" } };

  const tested = proof.filter((r) => r.proof);
  const differs = tested.filter((r) => r.proof!.state === "differs").length;
  const untested = proof.length - tested.length;
  const attested = proof.filter((r) => r.attested === "attested").length;
  const proved: Step = proof.length === 0
    ? { key: "proof", short: "Balance proof", title: "Prove each bank balance", state: "waiting", status: "No bank account yet", detail: "Once a statement is in, its closing balance is checked against the books." }
    : untested > 0 || differs > 0
      ? { key: "proof", short: "Balance proof", title: "Prove each bank balance", state: "todo",
          status: [untested ? `${plural(untested, "account")} not tested` : "", differs ? `${plural(differs, "account")} with a difference` : ""].filter(Boolean).join(", "),
          detail: untested ? "Enter the closing balance from each bank statement so Cee Ledger can check nothing is missing." : "Find what is missing, or record why the books and the statement differ.",
          action: { href: "#proof", label: "Open balance proof" } }
      : attested < proof.length
        ? { key: "proof", short: "Balance proof", title: "Prove each bank balance", state: role === "accountant" ? "todo" : "waiting", status: `${attested} of ${plural(proof.length, "account")} attested`,
            detail: role === "accountant" ? "Every account agrees or has a reason recorded. Attest the balances you have checked." : "Every account agrees or has a reason recorded. Your accountant attests them next.",
            action: { href: "#proof", label: role === "accountant" ? "Attest balances" : "Open balance proof" } }
        : { key: "proof", short: "Balance proof", title: "Prove each bank balance", state: "done", status: "Every account agrees and is attested", detail: "If the books or a statement change, the attestation goes out of date and shows here again." };

  const so = info.signoff;
  const signed: Step = so.locked
    ? { key: "signoff", short: "Sign-off", title: "Sign off the filing pack", state: "done", status: `Approved by ${so.approved_by ?? "your accountant"}${so.approved_at ? ", " + formatDateTime(so.approved_at) : ""}`,
        detail: "The books are locked. Changing a figure needs a recorded reopen.", action: { href: "#signoff", label: "View sign-off" } }
    : so.prepared_by
      ? { key: "signoff", short: "Sign-off", title: "Sign off the filing pack", state: role === "accountant" ? "todo" : "waiting", status: `Prepared by ${so.prepared_by}, waiting for approval`,
          detail: role === "accountant" ? "Confirm the tax rules, then approve the pack." : "Your accountant confirms the tax rules and approves the pack.", action: { href: "#signoff", label: role === "accountant" ? "Review and approve" : "View sign-off" } }
      : { key: "signoff", short: "Sign-off", title: "Sign off the filing pack", state: blockers > 0 ? "waiting" : owner ? "todo" : "waiting", status: blockers > 0 ? "Waiting for the review queue" : "Ready to prepare",
          detail: owner ? "You prepare the pack, then your accountant approves it. Approval is an internal check, not a filing." : "The account owner prepares the pack, then you approve it.",
          action: { href: "#signoff", label: owner && blockers === 0 ? "Prepare the pack" : "View sign-off" } };

  return [imported, review, proved, signed];
}

/** What the Estimated tax card says: the figure and which income it used. Never presented as tax owed. */
export function taxCard(t: SummaryTax): { value: string | null; note: string; link?: { href: string; label: string } } {
  if (t.status === "company") return { value: null, note: "Company tax is not estimated yet" };
  if (t.status === "blocked") return { value: null, note: "Clear the review queue to see an estimate", link: { href: "#review", label: "Open the review queue" } };
  const noIncome = !t.other_income_ngn || toMinor(t.other_income_ngn) === 0n;
  if (t.status === "none" || t.estimate_ngn === null || t.estimate_ngn === undefined) {
    return { value: null, note: "Add your yearly income in Settings for a full estimate", link: { href: "#settings/workspace", label: "Open Settings" } };
  }
  if (noIncome) return { value: t.estimate_ngn, note: "Add your yearly income in Settings for a full estimate", link: { href: "#settings/workspace", label: "Open Settings" } };
  return { value: t.estimate_ngn, note: `Draft. On ${naira(t.other_income_ngn!, 0)} other income from Settings plus crypto gains` };
}

/** Percent of a part in a whole, for the width of a bar segment. Display only. */
const share = (part: string, whole: string): number => {
  const w = Number(whole);
  return w > 0 ? Math.max(0, Math.min(100, (Number(part) / w) * 100)) : 0;
};

const ACCOUNT_STATE: Record<NonNullable<SummaryAccount["state"]>, { t: "ok" | "info" | "bad" | "mute"; l: string }> = {
  agrees: { t: "ok", l: "Agrees with statement" },
  explained: { t: "info", l: "Difference explained" },
  differs: { t: "bad", l: "Differs from statement" },
  no_statement: { t: "mute", l: "No statement balance yet" },
};
const KIND: Record<SummaryAccount["kind"], string> = { bank: "Bank account", exchange: "Exchange", wallet: "Wallet" };

/**
 * How far through the stretch from 1 January of the tax year to its return date today is, for the countdown bar under
 * What needs you. Display only; the days left come from the server's filing checklist.
 */
export function deadlineProgress(year: number, deadline: string, daysLeft: number): number {
  const start = Date.UTC(year, 0, 1);
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(deadline);
  if (!m) return 0;
  const end = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  const total = Math.round((end - start) / 86400000);
  if (total <= 0) return 100;
  return Math.max(0, Math.min(100, Math.round(((total - daysLeft) / total) * 1000) / 10));
}

const card: Variants = {
  hidden: { opacity: 0, y: 10 },
  show: { opacity: 1, y: 0, transition: { duration: 0.28, ease: [0.22, 1, 0.36, 1] } },
};
const grid: Variants = { hidden: {}, show: { transition: { staggerChildren: 0.045 } } };

function Kpi({ label, value, note, chip, tone, link, trend, trendColor }: {
  label: string; value: string | null; note?: ReactNode; chip?: ReactNode; tone?: "neg"; link?: { href: string; label: string }; trend?: number[]; trendColor?: string;
}) {
  return (
    <motion.div className="card kpi" variants={card}>
      <div className="kpi-label"><span>{label}</span>{chip}</div>
      {value === null ? <span className="kpi-value muted">Not estimated</span> : <CountUp className={"kpi-value" + (tone === "neg" ? " neg" : "")} value={value} format={(s) => naira(s, 0)} />}
      {trend && trendColor && <Sparkline values={trend} color={trendColor} />}
      {note && <p className="kpi-note">{note}</p>}
      {link && <a className="kpi-link" href={link.href}>{link.label}</a>}
    </motion.div>
  );
}

function ProofOfFunds({ s }: { s: Summary }) {
  const p = s.proof;
  const c = useChartColors();
  const reduce = useReducedMotion();
  const none = p.percent === null || toMinor(p.credits_ngn) === 0n;
  const parts = [
    { k: "sale", label: "Linked to a sale", amount: p.by.linked_to_sale, color: c.in, cls: "" },
    { k: "cat", label: "Given a category", amount: p.by.categorised, color: c.out, cls: "" },
    { k: "note", label: "Noted in review", amount: p.by.noted_in_review, color: c.muted, cls: "" },
    { k: "open", label: "Not explained yet", amount: p.unexplained_ngn, color: c.loss, cls: "stripe" },
  ];
  return (
    <motion.section className="card proof-card" variants={card} aria-labelledby="pof-h">
      <div className="card-head">
        <div>
          <h2 id="pof-h">Proof of funds</h2>
          <p className="label">Where the money that came in during {s.year} came from</p>
        </div>
        {!none && <Chip t={p.unexplained > 0 ? "warn" : "ok"}>{p.unexplained > 0 ? plural(p.unexplained, "credit") + " to explain" : "All explained"}</Chip>}
      </div>
      {none ? (
        <p className="label pof-none">Nothing came in during {s.year}, so there is nothing to explain yet.</p>
      ) : (
        <>
          <div className="pof-figure">
            <span className="pof-percent">{p.percent}%</span>
            <span className="pof-of">of money in is explained: <b className="num">{naira(p.explained_ngn, 0)}</b> of <b className="num">{naira(p.credits_ngn, 0)}</b>, {p.explained} of {plural(p.credits, "credit")}</span>
          </div>
          <div className="pof-bar" role="img" aria-label={`${p.percent}% explained. ${parts.map((x) => `${x.label} ${naira(x.amount, 0)}`).join(", ")}.`}>
            {parts.map((x) => {
              const w = share(x.amount, p.credits_ngn);
              return w > 0 ? <motion.span key={x.k} className={"seg " + x.cls} style={{ ["--seg" as string]: x.color }} initial={reduce ? false : { flexGrow: 0 }} animate={{ flexGrow: w }} transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }} /> : null;
            })}
          </div>
          <ul className="pof-legend">
            {parts.map((x) => (
              <li key={x.k} className={x.k === "open" && toMinor(x.amount) > 0n ? "attention" : undefined}>
                <span className={"key " + (x.cls || "bar")} style={{ ["--key" as string]: x.color }} aria-hidden="true" />
                <span className="pof-name">{x.label}</span>
                <span className="pof-amt num">{naira(x.amount, 0)}</span>
                <span className="pof-share num">{sharePct(share(x.amount, p.credits_ngn))}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      <div className="pof-foot">
        <p className="label pof-rule">{p.rule}</p>
        {!none && p.unexplained > 0 && <a className="btn gold" href="#review">Explain the rest in the review queue</a>}
      </div>
    </motion.section>
  );
}

interface Task { key: string; href: string; title: string; detail?: string; tone: "bad" | "warn" | "ok" | "info"; icon: "alert" | "check" | "calendar" | "rate" | "review" }

function Needs({ tasks, deadline }: { tasks: Task[]; deadline: FilingChecklist | null }) {
  const progress = deadline?.deadline ? deadlineProgress(deadline.year, deadline.deadline, deadline.days_left) : null;
  const tone = deadline ? (deadline.late ? "bad" : deadline.days_left <= 30 ? "warn" : "info") : "info";
  return (
    <motion.section className="card needs-card" variants={card} aria-labelledby="needs-h">
      <div className="card-head"><h2 id="needs-h">What needs you</h2></div>
      <ul className="task-list">
        {tasks.map((t) => (
          <li key={t.key}>
            <a href={t.href} className={"task " + t.tone}>
              <span className="task-icon" aria-hidden="true"><Icon name={t.icon} size={18} /></span>
              <span className="task-text"><b>{t.title}</b>{t.detail && <small>{t.detail}</small>}</span>
              <span className="task-go" aria-hidden="true"><Icon name="next" size={18} /></span>
            </a>
          </li>
        ))}
      </ul>
      {deadline?.deadline && progress !== null && (
        <a className={"deadline " + tone} href="#yearend">
          <span className="deadline-head">
            <span className="task-icon" aria-hidden="true"><Icon name="calendar" size={18} /></span>
            <span className="task-text"><b>Return for {deadline.year} due {formatDate(deadline.deadline)}</b><small>{daysWords(deadline.days_left)}</small></span>
            <span className="task-go" aria-hidden="true"><Icon name="next" size={18} /></span>
          </span>
          <span className="deadline-meter" role="img" aria-label={`${progress}% of the way from 1 January ${deadline.year} to the return date`}><span style={{ width: `${progress}%` }} /></span>
          <span className="deadline-ends"><span>1 Jan {deadline.year}</span><span>{formatDate(deadline.deadline)}</span></span>
        </a>
      )}
    </motion.section>
  );
}

function Accounts({ accounts }: { accounts: SummaryAccount[] }) {
  const banks = accounts.filter((a) => a.balance_ngn !== null);
  const total = sumMinor(banks.map((a) => a.balance_ngn!));
  const bars = banks.length > 0 && total > 0n && banks.every((a) => !a.balance_ngn!.startsWith("-"));
  const tested = accounts.filter((a) => a.state && a.state !== "no_statement");
  const fine = tested.filter((a) => a.state === "agrees" || a.state === "explained").length;
  return (
    <motion.section className="card accounts-card" variants={card} aria-labelledby="acc-h">
      <div className="card-head">
        <div><h2 id="acc-h">Accounts</h2><p className="label">{plural(accounts.length, "account")}</p></div>
        <a className="btn ghost sm" href="#proof">Balance proof</a>
      </div>
      {accounts.length === 0 ? <p className="label">No accounts yet. Add one in Settings, under Accounts.</p> : (
        <>
          {banks.length > 0 && (
            <p className="acct-total"><span className="fig">{naira(fromMinor(total), 0)}</span> <span className="label">in naira {banks.length === 1 ? "in one account" : `across ${banks.length} accounts`}</span></p>
          )}
          <ul className="acct-list">
            {accounts.map((a) => (
              <li key={a.id} className={a.balance_ngn === null ? "coins" : undefined}>
                <div className="acct-row">
                  <div className="acct-main">
                    <b>{a.name}</b>
                    {a.balance_ngn !== null && <small>{KIND[a.kind]}{a.as_of ? `, as of ${formatDate(a.as_of)}` : ""}</small>}
                  </div>
                  {a.balance_ngn !== null ? <span className={"num acct-bal" + (a.balance_ngn.startsWith("-") ? " neg" : "")}>{naira(a.balance_ngn, 0)}</span> : <span className="label acct-coins">{KIND[a.kind]}, held in coins</span>}
                </div>
                {bars && a.balance_ngn !== null && <span className="acct-meter" aria-hidden="true"><span style={{ width: `${Math.max(1, share(a.balance_ngn, fromMinor(total)))}%` }} /></span>}
                {a.state && <div className="acct-state"><Chip t={ACCOUNT_STATE[a.state].t}>{ACCOUNT_STATE[a.state].l}</Chip></div>}
              </li>
            ))}
          </ul>
          {tested.length > 0 && <p className="label acct-foot">{fine} of {plural(tested.length, "statement balance")} {fine === 1 && tested.length === 1 ? "agrees or is explained" : "agree or are explained"}.</p>}
        </>
      )}
    </motion.section>
  );
}

function Workflow({ steps }: { steps: Step[] }) {
  const done = steps.filter((s) => s.state === "done").length;
  const next = steps.find((s) => s.state === "todo");
  return (
    <motion.section className="card flow-card" variants={card} aria-labelledby="flow-h">
      <div className="card-head">
        <div><h2 id="flow-h">From statements to a signed-off pack</h2><p className="label num">{done} of {steps.length} steps done</p></div>
        {next?.action && <a className="btn sm" href={next.action.href}>{next.action.label}</a>}
      </div>
      <ol className="flow" aria-label="Steps to a filing pack">
        {steps.map((s, i) => (
          <li key={s.key} className={"flow-step " + s.state + (s === next ? " next" : "")} aria-current={s === next ? "step" : undefined}>
            <span className="flow-mark" aria-hidden="true">{s.state === "done" ? <Icon name="check" size={16} /> : i + 1}</span>
            <span className="flow-text">
              <b>{s.short}</b>
              <small>{s.status}</small>
            </span>
            <span className="sr">{s.state === "done" ? "Done" : s.state === "todo" ? "To do" : "Waiting"}</span>
          </li>
        ))}
      </ol>
      {next && <p className="label flow-next">Next: <b>{next.title.toLowerCase()}</b>. {next.detail}</p>}
    </motion.section>
  );
}

function Holdings({ s }: { s: Summary }) {
  const h = s.holdings ?? [];
  return (
    <motion.section className="card holdings-card" variants={card} aria-labelledby="hold-h">
      <div className="card-head"><h2 id="hold-h">Holdings at cost</h2><a className="btn ghost sm" href="#gains">Gains and tax</a></div>
      <div className="tablewrap">
        <table>
          <thead><tr><th>Coin</th><th className="r">Quantity</th><th className="r">Cost</th></tr></thead>
          <tbody>
            {h.map((x) => <tr key={x.asset}><td><b>{x.asset}</b></td><td className="r num">{trimUnits(x.units)}</td><td className="r num">{usd(x.cost_usd)}</td></tr>)}
          </tbody>
        </table>
      </div>
      <p className="label">{s.holdings_note}</p>
    </motion.section>
  );
}

/** The other places, most useful first for who the books are for (profile.tsx). */
function Shortcuts({ links }: { links: QuickLink[] }) {
  return (
    <motion.section className="card links-card" variants={card} aria-labelledby="links-h">
      <div className="card-head"><h2 id="links-h">Also here</h2></div>
      <ul className="link-list">
        {links.map((l) => (
          <li key={l.href}><a href={l.href}><span><b>{l.title}</b><small>{l.text}</small></span><Icon name="next" size={18} /></a></li>
        ))}
      </ul>
    </motion.section>
  );
}

function CashFlowCard({ s }: { s: Summary }) {
  const c = useChartColors();
  const [mode, setMode] = useState<CashFlowMode>("bars");
  const [sel, setSel] = useState<number | null>(null);
  useEffect(() => { setSel(null); }, [s]);
  const running = useMemo(() => runningTotal(s.months), [s.months]);
  const m = sel !== null ? s.months[sel] : undefined;
  const period = m ? monthLabel(m.month, true) : String(s.year);
  const fig = m ?? { money_in: s.totals.money_in, money_out: s.totals.money_out, net: s.totals.net };
  const runTo = sel !== null ? running[sel] : running[running.length - 1];
  const bars = mode === "bars";
  const items = [
    { label: "Money in", value: naira(fig.money_in, 0), color: bars ? c.in : undefined },
    { label: "Money out", value: naira(fig.money_out, 0), color: bars ? c.out : undefined },
    { label: "Net", value: naira(fig.net, 0), tone: fig.net.startsWith("-") ? "neg" as const : undefined },
    ...(!bars && runTo ? [{ label: `Running total, end of ${monthLabel(runTo.month)}`, value: naira(runTo.total, 0), color: c.net, kind: "line" as const, tone: runTo.total.startsWith("-") ? "neg" as const : undefined }] : []),
  ];
  const table = (
    <div className="tablewrap">
      <table>
        <caption className="sr">Cash flow by month, {s.year}</caption>
        <thead><tr><th>Month</th><th className="r">Money in</th><th className="r">Money out</th><th className="r">Net</th><th className="r">Running total</th></tr></thead>
        <tbody>
          {s.months.map((x, i) => (
            <tr key={x.month} className={i === sel ? "current" : undefined}><td>{monthLabel(x.month, true)}</td><td className="r num">{naira(x.money_in, 0)}</td><td className="r num">{naira(x.money_out, 0)}</td><td className="r num">{naira(x.net, 0)}</td><td className="r num">{naira(running[i]!.total, 0)}</td></tr>
          ))}
        </tbody>
        <tfoot><tr><td>Year</td><td className="r num">{naira(s.totals.money_in, 0)}</td><td className="r num">{naira(s.totals.money_out, 0)}</td><td className="r num">{naira(s.totals.net, 0)}</td><td className="r num">{naira(running[running.length - 1]?.total ?? "0.00", 0)}</td></tr></tfoot>
      </table>
    </div>
  );
  const step = (d: number) => setSel((i) => (i === null ? (d > 0 ? 0 : s.months.length - 1) : Math.max(0, Math.min(s.months.length - 1, i + d))));
  return (
    <motion.div variants={card} className="chart-wrap cashflow-wrap">
      <ChartCard
        id="cash-h" title="Cash flow" className="cashflow-card"
        sub={bars ? `Money in and money out by month, ${s.year}, across every account` : `Money in less money out, added up month by month through ${s.year}`}
        actions={<Segmented label="Show cash flow as" value={mode} onChange={setMode} options={[{ value: "bars", label: "In and out" }, { value: "total", label: "Running total" }]} />}
        headline={
          <div className="cf-top">
            <div className="month-nav">
              <button type="button" className="icon-btn sm" aria-label="Previous month" disabled={sel === 0} onClick={() => step(-1)}><Icon name="back" size={18} /></button>
              <label className="sr" htmlFor="month-select">Month</label>
              <select id="month-select" className="field month-select" value={sel ?? ""} onChange={(e) => setSel(e.target.value === "" ? null : Number(e.target.value))}>
                <option value="">Whole year {s.year}</option>
                {s.months.map((x, i) => <option key={x.month} value={i}>{monthLabel(x.month, true)}</option>)}
              </select>
              <button type="button" className="icon-btn sm" aria-label="Next month" disabled={sel === s.months.length - 1} onClick={() => step(1)}><Icon name="next" size={18} /></button>
            </div>
            <div aria-live="polite"><Headline label={`Figures for ${period}`} items={items} /></div>
          </div>
        }
        table={table}
      >
        <CashFlowChart months={s.months} mode={mode} selected={sel} onSelect={setSel} />
      </ChartCard>
    </motion.div>
  );
}

/** The return date for the year being filed, from the server's filing checklist, so the date is never typed in twice. */
function useDeadline(ws: number) {
  const year = defaultYear();
  return useLoad(() => api.get<FilingChecklist>(`/workspaces/${ws}/filing-checklist/?year=${year}`), [ws, year]);
}

/** Home while it loads: the same grid and card heights as the real page, so nothing jumps when the figures arrive. */
function HomeSkeleton() {
  const sk = (cls: string, w?: string) => <span className={"skeleton " + cls} style={w ? { width: w } : undefined} aria-hidden="true" />;
  return (
    <div className="home" role="status" aria-busy="true">
      <span className="sr">Working out where your books stand</span>
      <div className="home-grid skeleton-grid">
        <div className="kpis">
          {[0, 1, 2, 3].map((i) => <div key={i} className="card kpi">{sk("line", "45%")}{sk("title", "70%")}{sk("spark")}{sk("line", "80%")}</div>)}
        </div>
        <div className="card proof-card">{sk("title", "30%")}{sk("hero", "40%")}{sk("bar")}{sk("line", "90%")}{sk("line", "75%")}</div>
        <div className="card needs-card">{sk("title", "50%")}{sk("line", "85%")}{sk("line", "70%")}{sk("line", "80%")}</div>
        <div className="card chart-wrap">{sk("title", "25%")}{sk("line", "50%")}{sk("chart")}</div>
        <div className="card accounts-card">{sk("title", "40%")}{sk("line", "80%")}{sk("line", "60%")}</div>
      </div>
    </div>
  );
}

export function Home({ ws, role, info, count, blockers, rateGaps = 0, onProfileChanged }: {
  ws: number; role: Role; info: WorkspaceInfo; count: number | null; blockers: number; rateGaps?: number; onProfileChanged?: (p: Profile) => void;
}) {
  const [year, setYear] = useState<number | null>(null);
  const summary = useLoad(() => api.get<Summary>(`/workspaces/${ws}/summary/${year ? `?year=${year}` : ""}`), [ws, year]);
  const accounts = useLoad(() => api.get<AccountRow[]>(`/workspaces/${ws}/accounts/`), [ws]);
  const proof = useLoad(() => api.get<ProofRow[]>(`/workspaces/${ws}/balance-proof/`), [ws]);
  const deadline = useDeadline(ws);
  const [skipped, setSkipped] = useState(() => profileSkipped(ws));
  const steps = useMemo(
    () => (accounts.data && proof.data ? bookSteps({ role, info, count, blockers, accounts: accounts.data, proof: proof.data }) : null),
    [role, info, count, blockers, accounts.data, proof.data],
  );
  const c = useChartColors();

  const err = summary.error ?? accounts.error ?? proof.error;
  if (err && !summary.data) return <LoadError what="Your home page" error={err} onRetry={() => { summary.reload(); accounts.reload(); proof.reload(); }} />;
  const s = summary.data;
  if (!s || !steps) return <HomeSkeleton />;

  const askProfile = role === "owner" && !info.profile && !skipped;
  const tax = taxCard(s.tax);
  const dl = deadline.data;

  const tasks: Task[] = [];
  if (count === null) tasks.push({ key: "review", href: "#review", title: "Review queue not counted", detail: "Open it to see what is waiting.", tone: "info", icon: "review" });
  else if (count > 0) tasks.push({ key: "review", href: "#review", title: `${plural(count, "item")} to review`, detail: blockers ? `${blockers} blocking the filing pack` : "None blocks the filing pack", tone: blockers ? "bad" : "warn", icon: "review" });
  if (s.proof.unexplained > 0) tasks.push({ key: "unexplained", href: "#review", title: `${plural(s.proof.unexplained, "credit")} not explained`, detail: `${naira(s.proof.unexplained_ngn, 0)} of money in, ${s.year}`, tone: "warn", icon: "alert" });
  if (rateGaps > 0) tasks.push({ key: "rates", href: "#rates", title: `${plural(rateGaps, "date")} without an official rate`, detail: "Tax figures wait for the CBN rate", tone: "bad", icon: "rate" });
  if (count === 0 && s.proof.unexplained === 0 && rateGaps === 0) tasks.unshift({ key: "clear", href: "#review", title: "The review queue is clear", detail: "Every sale is linked and every payment has a category", tone: "ok", icon: "check" });

  const neg = s.totals.net.startsWith("-");
  const holdings = (s.holdings ?? []).length > 0;
  const trend = (k: "money_in" | "money_out" | "net") => s.months.map((m) => Number(m[k]) || 0);

  return (
    <div className="home">
      <PageActions>
        <span className="label home-rows">{plural(s.totals.rows, "record")}</span>
        <label className="year-pick">
          <span className="label">Year</span>
          <select className="field" value={s.year} onChange={(e) => setYear(Number(e.target.value))} disabled={s.years.length < 2} aria-describedby={s.years.length < 2 ? "one-year" : undefined}>
            {[...s.years].sort((a, b) => b - a).map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
          {s.years.length < 2 && <span id="one-year" className="sr">Your books hold records for {s.year} only.</span>}
        </label>
      </PageActions>
      {askProfile && (
        <section className="card raised" aria-label="Who are these books for">
          <ProfilePicker ws={ws} value="" onSaved={(p) => onProfileChanged?.(p)} onSkip={() => { skipProfile(ws); setSkipped(true); }} />
          <p className="label" style={{ marginTop: 12 }}>You can change this at any time in Settings, under Workspace and rules.</p>
        </section>
      )}
      <motion.div className={"home-grid" + (holdings ? " with-holdings" : "")} variants={grid} initial="hidden" animate="show" key={`${ws}-${s.year}`}>
        <section className="kpis" aria-label={`The year ${s.year} in figures`}>
          <Kpi label="Money in" value={s.totals.money_in} note="Every credit across your accounts" trend={trend("money_in")} trendColor={c.in} />
          <Kpi label="Money out" value={s.totals.money_out} note="Every payment out across your accounts" trend={trend("money_out")} trendColor={c.out} />
          <Kpi label="Net" value={s.totals.net} tone={neg ? "neg" : undefined} note="Money in less money out" trend={trend("net")} trendColor={c.net} />
          <Kpi label="Estimated tax" chip={<Chip t="gold">Draft</Chip>} value={tax.value} note={tax.note} link={tax.link} />
        </section>
        <ProofOfFunds s={s} />
        <Needs tasks={tasks} deadline={dl ?? null} />
        <CashFlowCard s={s} />
        <div className="side-stack">
          <Accounts accounts={s.accounts} />
          <Shortcuts links={quickLinks(info.profile, role)} />
        </div>
        <Breakdown id="came-h" title="Where the money came from" sub={`Money in during ${s.year}, by source`} direction="in" list={s.money_in_by ?? []} year={s.year} />
        <Breakdown id="went-h" title="Where the money went" sub={`Money out during ${s.year}, by category`} direction="out" list={s.money_out_by ?? []} year={s.year} />
        <Workflow steps={steps} />
        {holdings && <Holdings s={s} />}
      </motion.div>
    </div>
  );
}
