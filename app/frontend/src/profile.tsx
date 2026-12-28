import { useState, type FormEvent } from "react";
import { api } from "./api";
import type { Profile, Role } from "./types";
import { Callout, message } from "./ui";

/*
 * Who the books are for. The six kinds of customer from the product research are the five below plus their
 * accountants, who have their own role rather than a profile. The profile only orders and words suggestions on the
 * Overview and labels the workspace in the switcher. It never changes a tax figure and never hides a page.
 */
export const PROFILES: { k: Exclude<Profile, "">; l: string; d: string }[] = [
  { k: "personal", l: "Salary and personal investments", d: "You are paid a salary and keep savings, shares or crypto on the side." },
  { k: "freelancer", l: "Freelancer or remote worker", d: "Clients pay you, often in dollars, USDT or another foreign currency." },
  { k: "trader", l: "Trader or P2P merchant", d: "You buy and sell crypto for naira, often directly with other people." },
  { k: "business", l: "Small business", d: "You sell goods or services and use one or more naira bank accounts." },
  { k: "multicurrency", l: "Business paid in several currencies", d: "Customers pay you in naira and in foreign currencies." },
];

export const profileLabel = (p: Profile | undefined): string => PROFILES.find((x) => x.k === p)?.l ?? "";
export const roleLabel = (r: Role): string => (r === "owner" ? "Account owner" : "Accountant");

/** The first step's advice when the owner has no bank account yet, worded for who the books are for. */
export function firstAccountAdvice(p: Profile | undefined): { detail: string; label: string } {
  switch (p) {
    case "personal": return { detail: "Add the account your salary is paid into, then import its statement. Add your savings or investment accounts the same way.", label: "Add your salary account" };
    case "freelancer": return { detail: "Import the account your clients pay into: add it first, whether it is a naira account, a domiciliary account or an exchange wallet, then import its statement.", label: "Add the account clients pay into" };
    case "trader": return { detail: "Add the bank account your buyers pay into, then import its statement. Each credit is then matched to the sale that produced it.", label: "Add a bank account" };
    case "business": return { detail: "Add each business bank account, then import its statement, so the books hold every naira that came in and went out.", label: "Add each business bank account" };
    case "multicurrency": return { detail: "Add each account your customers pay into, in naira and in other currencies, then import its statement.", label: "Add each account" };
    default: return { detail: "Add the naira bank or wallet account your money comes into, then import its statement.", label: "Add a bank account" };
  }
}

/** The review step's advice while items are open. */
export function reviewAdvice(p: Profile | undefined): string {
  switch (p) {
    case "trader": return "Match each sale to the bank credit it produced, and say what each payment out was for. That is how you show where every naira came from.";
    case "freelancer": return "Link each dollar or USDT sale to the naira credit it produced, and say what each payment out was for.";
    case "business": return "Say what each payment out was for, and link each sale to the payment it brought in.";
    default: return "Link each sale to the payment it brought in, and say what each payment out was for.";
  }
}

export interface QuickLink { href: string; title: string; text: string; owner?: boolean }

const LINKS: Record<"add" | "gains" | "rates" | "yearend" | "audit", QuickLink> = {
  add: { href: "#add", title: "Add a transaction", text: "A cash sale, a client payment or a crypto trade your statement does not show.", owner: true },
  gains: { href: "#gains", title: "Gains and tax", text: "Only if you buy, sell or earn crypto: each gain, in dollars and naira." },
  rates: { href: "#rates", title: "Exchange rates", text: "The official CBN rate and your own rate for every day your books use." },
  yearend: { href: "#yearend", title: "Year end", text: "The return date, your tax office and what is left before you file." },
  audit: { href: "#audit", title: "Audit trail", text: "Every change, who made it and when, in a record that cannot be edited." },
};

const ORDER: Record<Profile, (keyof typeof LINKS)[]> = {
  "": ["add", "gains", "rates", "audit"],
  personal: ["add", "gains", "yearend", "rates", "audit"],
  freelancer: ["rates", "add", "gains", "yearend", "audit"],
  trader: ["gains", "rates", "add", "yearend", "audit"],
  business: ["yearend", "add", "audit", "rates", "gains"],
  multicurrency: ["rates", "add", "gains", "yearend", "audit"],
};

const ADD_TEXT: Partial<Record<Profile, string>> = {
  personal: "A salary payment, a dividend or a purchase your statement does not show.",
  freelancer: "A client payment or a USDT conversion your statement does not show.",
  trader: "A cash sale or a P2P trade your statement does not show.",
  business: "A cash sale or a payment your statement does not show.",
  multicurrency: "A payment in another currency that your statement does not show.",
};

/**
 * The two-rates rule in the app's existing words (the hint on Add a transaction), so nothing is restated:
 * each line keeps the rate its own record shows, and the tax uses the official rate.
 */
export const TWO_RATES_NOTE = "Each foreign-currency line keeps the rate your bank slip or trade shows. It is shown beside the official CBN rate. Tax always uses the official rate.";

/** The Overview's other places, most useful first for who the books are for. Owner-only links are left out for accountants. */
export function quickLinks(p: Profile | undefined, role: Role): QuickLink[] {
  const prof = p ?? "";
  return ORDER[prof]
    .map((k) => {
      const l = LINKS[k];
      if (k === "add" && ADD_TEXT[prof]) return { ...l, text: ADD_TEXT[prof]! };
      if (k === "rates" && prof === "multicurrency") return { ...l, text: TWO_RATES_NOTE };
      return l;
    })
    .filter((l) => !l.owner || role === "owner");
}

/** Remembers on this device that the owner chose to skip the question for a workspace, so it is not asked on every visit. */
const SKIP_KEY = (ws: number) => `cee-ledger-profile-skip-${ws}`;
export function profileSkipped(ws: number): boolean {
  try { return localStorage.getItem(SKIP_KEY(ws)) === "1"; } catch { return false; }
}
export function skipProfile(ws: number) {
  try { localStorage.setItem(SKIP_KEY(ws), "1"); } catch { /* storage can be blocked; the card then shows again next visit */ }
}

/**
 * Five radio cards and a Save button. Saving sends only the profile, so nothing else in the workspace changes.
 * The server lets only the owner change it; callers show this to owners only.
 */
export function ProfilePicker({ ws, value, onSaved, onSkip, legend = "Who are these books for?", quiet = false }: {
  ws: number; value: Profile; onSaved: (p: Profile) => void; onSkip?: () => void; legend?: string;
  /** A plain Save button, for pages whose one gold action is something else (Settings has Save settings). */
  quiet?: boolean;
}) {
  const [pick, setPick] = useState<Profile>(value);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  async function save(e: FormEvent) {
    e.preventDefault();
    if (!pick) return;
    setBusy(true);
    setErr(null);
    try {
      await api.patch(`/workspaces/${ws}/`, { profile: pick });
      onSaved(pick);
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="stack" onSubmit={save}>
      <fieldset className="profile-set">
        <legend className="h-small">{legend}</legend>
        <div className="profile-grid">
          {PROFILES.map((p) => (
            <label key={p.k} className={"choice" + (pick === p.k ? " on" : "")}>
              <input type="radio" name={`profile-${ws}`} value={p.k} checked={pick === p.k} onChange={() => setPick(p.k)} />
              <span className="choice-main"><b>{p.l}</b><span className="choice-meta">{p.d}</span></span>
            </label>
          ))}
        </div>
      </fieldset>
      <p className="label">This only changes the order and wording of the suggestions you see. Every page and every figure stays the same.</p>
      {err && <Callout tone="danger" title="Not saved" role="alert"><p>{err}</p></Callout>}
      <div className="row">
        <button className={"btn" + (quiet ? "" : " gold")} disabled={busy || !pick || pick === value}>{busy ? "Saving…" : "Save"}</button>
        {onSkip && <button type="button" className="btn ghost" onClick={onSkip}>Skip for now</button>}
      </div>
    </form>
  );
}
