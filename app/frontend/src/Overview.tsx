import { useState } from "react";
import { api } from "./api";
import { WithPane } from "./layout";
import { firstAccountAdvice, ProfilePicker, profileSkipped, quickLinks, reviewAdvice, skipProfile } from "./profile";
import type { AccountRow, FilingChecklist, Profile, ProofRow, Role, WorkspaceInfo } from "./types";
import { Card, Chip, LoadError, Loading, formatDate, formatDateTime, plural, useLoad } from "./ui";
import { daysWords, defaultYear } from "./YearEnd";

type State = "done" | "todo" | "waiting";

export interface Step {
  key: string;
  title: string;
  state: State;
  status: string;
  detail: string;
  action?: { href: string; label: string };
}

const CHIP: Record<State, { t: "ok" | "warn" | "mute"; l: string }> = {
  done: { t: "ok", l: "Done" },
  todo: { t: "warn", l: "To do" },
  waiting: { t: "mute", l: "Waiting" },
};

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
    ? { key: "import", title: "Bring in your bank statements", state: "todo", status: "No bank account yet",
        detail: owner ? first.detail : "The account owner adds a bank account and imports its statement.",
        action: owner ? { href: "#settings/accounts", label: first.label } : undefined }
    : rows === 0
      ? { key: "import", title: "Bring in your bank statements", state: "todo", status: "Nothing imported yet",
          detail: owner ? "Import a PDF, CSV or Excel statement. You see what Cee Ledger read before anything is saved." : "The account owner imports the bank statements.",
          action: owner ? { href: "#import", label: "Import a statement" } : undefined }
      : { key: "import", title: "Bring in your bank statements", state: "done", status: `${plural(rows, "line")} across ${plural(banks.length, "account")}`,
          detail: "Import a newer statement whenever one arrives. Lines you already imported are skipped.",
          action: owner ? { href: "#import", label: "Import another" } : undefined };

  const review: Step = count === null
    ? { key: "review", title: "Clear the review queue", state: "waiting", status: "Not checked yet", detail: "The queue could not be counted just now.", action: { href: "#review", label: "Open the review queue" } }
    : count === 0
      ? { key: "review", title: "Clear the review queue", state: "done", status: "Nothing to review", detail: "Every sale has its bank credit and every debit has a category." }
      : { key: "review", title: "Clear the review queue", state: "todo", status: `${plural(count, "item")} open, ${blockers} blocking the pack`,
          detail: reviewAdvice(info.profile), action: { href: "#review", label: "Open the review queue" } };

  const tested = proof.filter((r) => r.proof);
  const differs = tested.filter((r) => r.proof!.state === "differs").length;
  const untested = proof.length - tested.length;
  const attested = proof.filter((r) => r.attested === "attested").length;
  const proved: Step = proof.length === 0
    ? { key: "proof", title: "Prove each bank balance", state: "waiting", status: "No bank account yet", detail: "Once a statement is in, its closing balance is checked against the books." }
    : untested > 0 || differs > 0
      ? { key: "proof", title: "Prove each bank balance", state: "todo",
          status: [untested ? `${plural(untested, "account")} not tested` : "", differs ? `${plural(differs, "account")} with a difference` : ""].filter(Boolean).join(", "),
          detail: untested ? "Enter the closing balance from each bank statement so Cee Ledger can check nothing is missing." : "Find what is missing, or record why the books and the statement differ.",
          action: { href: "#proof", label: "Open balance proof" } }
      : attested < proof.length
        ? { key: "proof", title: "Prove each bank balance", state: role === "accountant" ? "todo" : "waiting", status: `${attested} of ${plural(proof.length, "account")} attested`,
            detail: role === "accountant" ? "Every account agrees or has a reason recorded. Attest the balances you have checked." : "Every account agrees or has a reason recorded. Your accountant attests them next.",
            action: { href: "#proof", label: role === "accountant" ? "Attest balances" : "Open balance proof" } }
        : { key: "proof", title: "Prove each bank balance", state: "done", status: "Every account agrees and is attested", detail: "If the books or a statement change, the attestation goes out of date and shows here again." };

  const so = info.signoff;
  const signed: Step = so.locked
    ? { key: "signoff", title: "Sign off the filing pack", state: "done", status: `Approved by ${so.approved_by ?? "your accountant"}${so.approved_at ? ", " + formatDateTime(so.approved_at) : ""}`,
        detail: "The books are locked. Changing a figure needs a recorded reopen.", action: { href: "#signoff", label: "View sign-off" } }
    : so.prepared_by
      ? { key: "signoff", title: "Sign off the filing pack", state: role === "accountant" ? "todo" : "waiting", status: `Prepared by ${so.prepared_by}, waiting for approval`,
          detail: role === "accountant" ? "Confirm the tax rules, then approve the pack." : "Your accountant confirms the tax rules and approves the pack.", action: { href: "#signoff", label: role === "accountant" ? "Review and approve" : "View sign-off" } }
      : { key: "signoff", title: "Sign off the filing pack", state: blockers > 0 ? "waiting" : owner ? "todo" : "waiting", status: blockers > 0 ? "Waiting for the review queue" : "Ready to prepare",
          detail: owner ? "You prepare the pack, then your accountant approves it. Approval is an internal check, not a filing." : "The account owner prepares the pack, then you approve it.",
          action: { href: "#signoff", label: owner && blockers === 0 ? "Prepare the pack" : "View sign-off" } };

  return [imported, review, proved, signed];
}

/** The return date for the year being filed, from the server's filing checklist, so the date is never typed in twice. */
function Deadline({ ws }: { ws: number }) {
  const year = defaultYear();
  const { data } = useLoad(() => api.get<FilingChecklist>(`/workspaces/${ws}/filing-checklist/?year=${year}`), [ws, year]);
  if (!data?.deadline) return null;
  return (
    <section className="card tight stack tight" aria-labelledby="deadline-h">
      <h2 id="deadline-h" className="h-small">Return for {data.year}</h2>
      <div className="deadline">
        <span className="pane-figure num">{formatDate(data.deadline)}</span>
        <Chip t={data.late ? "bad" : data.days_left <= 30 ? "warn" : "info"}>{daysWords(data.days_left)}</Chip>
      </div>
      {data.deadline_note && <p className="label">{data.deadline_note}</p>}
      <div><a className="btn sm" href="#yearend">Open Year end</a></div>
    </section>
  );
}

export function Overview({ ws, role, info, count, blockers, onProfileChanged }: {
  ws: number; role: Role; info: WorkspaceInfo; count: number | null; blockers: number; onProfileChanged?: (p: Profile) => void;
}) {
  const accounts = useLoad(() => api.get<AccountRow[]>(`/workspaces/${ws}/accounts/`), [ws]);
  const proof = useLoad(() => api.get<ProofRow[]>(`/workspaces/${ws}/balance-proof/`), [ws]);
  const [skipped, setSkipped] = useState(() => profileSkipped(ws));
  const err = accounts.error ?? proof.error;
  if (err) return <LoadError what="Your progress" error={err} onRetry={() => { accounts.reload(); proof.reload(); }} />;
  if (!accounts.data || !proof.data) return <Loading label="Working out where your books stand" rows={4} />;

  const steps = bookSteps({ role, info, count, blockers, accounts: accounts.data, proof: proof.data });
  const done = steps.filter((s) => s.state === "done").length;
  const next = steps.find((s) => s.state === "todo");
  const askProfile = role === "owner" && !info.profile && !skipped;
  const links = quickLinks(info.profile, role);

  const pane = (
    <>
      <section className="card tight stack tight" aria-labelledby="open-h">
        <h2 id="open-h" className="h-small">Open items</h2>
        <p className="num">
          {count === null ? "Not counted yet." : count === 0 ? "Nothing to review." : <><b>{plural(count, "item")}</b> open, {blockers} blocking the pack.</>}
        </p>
        {count ? <div><a className="btn sm" href="#review">See the open items</a></div> : null}
      </section>
      <Deadline ws={ws} />
    </>
  );

  return (
    <WithPane label="Deadlines and open items" pane={pane}>
      <p className="lede">
        Four steps take your records, from bank statements to a filing pack your accountant has approved. It works the same for a salary, a shop, a freelance business or crypto trading. Each step shows what is left.
      </p>
      {askProfile && (
        <section className="card raised" aria-label="Who are these books for">
          <ProfilePicker
            ws={ws} value=""
            onSaved={(p) => onProfileChanged?.(p)}
            onSkip={() => { skipProfile(ws); setSkipped(true); }}
          />
          <p className="label" style={{ marginTop: 12 }}>You can change this at any time in Settings, under Workspace and rules.</p>
        </section>
      )}
      <Card className="raised">
        <div className="row between">
          <div>
            <div className="label">Progress</div>
            <div className="progress-figure num"><b>{done}</b> of {steps.length} steps done</div>
          </div>
          <p className="label grow progress-next">
            {next ? <>Next: <b>{next.title.toLowerCase()}</b>.</> : done === steps.length ? "Everything is done for now." : "The next step is with someone else."}
          </p>
        </div>
        <div className="meter ok" role="progressbar" aria-label="Steps done" aria-valuemin={0} aria-valuemax={steps.length} aria-valuenow={done} style={{ marginTop: 12 }}>
          <span style={{ width: `${(done / steps.length) * 100}%` }} />
        </div>
      </Card>
      <ol className="journey feed" aria-label="Steps to a filing pack">
        {steps.map((s, i) => (
          <li key={s.key} className={"journey-step " + s.state + (s === next ? " next" : "")} aria-current={s === next ? "step" : undefined}>
            <span className="journey-mark" aria-hidden="true">{s.state === "done" ? "✓" : i + 1}</span>
            <div className="stack tight">
              <div className="row between" style={{ ["--gap" as string]: "8px" }}>
                <h2 className="journey-title">{s.title}</h2>
                <Chip t={CHIP[s.state].t}>{CHIP[s.state].l}</Chip>
              </div>
              <p className="journey-status">{s.status}</p>
              <p className="label">{s.detail}</p>
              {s.action && (
                <div><a className={"btn sm" + (s === next && !askProfile ? " gold" : "")} href={s.action.href}>{s.action.label}</a></div>
              )}
            </div>
          </li>
        ))}
      </ol>
      <section className="quick" aria-labelledby="quick-h">
        <h2 id="quick-h" className="h-small">Also here</h2>
        <div className="quick-grid feed">
          {links.map((l) => <a key={l.href} className="quick-link" href={l.href}><b>{l.title}</b><span>{l.text}</span></a>)}
        </div>
      </section>
    </WithPane>
  );
}
