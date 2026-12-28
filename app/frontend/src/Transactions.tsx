import { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { api } from "./api";
import { KINDS } from "./AddTransaction";
import { Icon, twoPane, useSubRoute, useWindowClass } from "./layout";
import { naira, nairaMinor, sumMinor, toMinor, trimUnits, usd } from "./money";
import type { AccountRow, TransactionRow, TxKind } from "./types";
import { Chip, Empty, LoadError, Loading, formatDate, plural, useLoad } from "./ui";

/*
 * Every record in the books, searchable, as a Material 3 list-detail screen with the same rules as the review queue:
 * one pane below 840 px (the list, or one record with a Back button), two panes from 840 px (the list with the open record
 * marked, and the record beside it, or a placeholder). The open record is kept in the address (#transactions/<id>), so the
 * browser's Back button returns from the record to the list on a phone.
 */

export const KIND_LABEL: Record<TxKind, string> = {
  ...(Object.fromEntries(KINDS.map((k) => [k.k, k.l])) as Record<TxKind, string>),
  own_transfer: "Moved between your own accounts",
};
const TRADES: TxKind[] = ["buy", "sale", "p2p_sale", "swap", "reward", "gift_in", "gift_out"];

export type Direction = "all" | "in" | "out" | "trades";
export type Sort = "newest" | "oldest" | "largest" | "smallest";
export interface Filters { q: string; account: string; kind: string; from: string; to: string; direction: Direction; sort: Sort }
export const NO_FILTERS: Filters = { q: "", account: "", kind: "", from: "", to: "", direction: "all", sort: "newest" };

const PAGE = 100;

/** The naira size of a record, for sorting by amount. */
const size = (t: TransactionRow): bigint => {
  if (!t.fiat_amount) return 0n;
  const v = toMinor(t.fiat_amount);
  return v < 0n ? -v : v;
};

/** Records that match the filters, in the chosen order. Pure, so the search can be tested without a screen. */
export function filterTransactions(rows: TransactionRow[], f: Filters, accountName: (id: number) => string = () => ""): TransactionRow[] {
  const q = f.q.trim().toLowerCase();
  const qDigits = q.replace(/[₦,\s]/g, "");
  const amountQuery = /^\d+(\.\d+)?$/.test(qDigits) ? qDigits : null;
  const out = rows.filter((t) => {
    if (f.account && String(t.account) !== f.account) return false;
    if (f.kind && t.kind !== f.kind) return false;
    if (f.from && t.occurred_on < f.from) return false;
    if (f.to && t.occurred_on > f.to) return false;
    if (f.direction === "in" && t.kind !== "bank_in") return false;
    if (f.direction === "out" && t.kind !== "bank_out") return false;
    if (f.direction === "trades" && !TRADES.includes(t.kind)) return false;
    if (q) {
      const text = [t.description, t.reference, t.label, t.asset, accountName(t.account)].join(" ").toLowerCase();
      const amount = (t.fiat_amount ?? "").replace("-", "");
      const hit = text.includes(q) || (amountQuery !== null && (amount.startsWith(amountQuery) || amount.split(".")[0] === amountQuery));
      if (!hit) return false;
    }
    return true;
  });
  const byDate = (a: TransactionRow, b: TransactionRow) => (a.occurred_on < b.occurred_on ? -1 : a.occurred_on > b.occurred_on ? 1 : a.id - b.id);
  const cmp = (a: bigint, b: bigint) => (a < b ? -1 : a > b ? 1 : 0);
  out.sort((a, b) => {
    switch (f.sort) {
      case "oldest": return byDate(a, b);
      case "largest": return cmp(size(b), size(a)) || -byDate(a, b);
      case "smallest": return cmp(size(a), size(b)) || -byDate(a, b);
      default: return -byDate(a, b);
    }
  });
  return out;
}

/** Totals of what is shown: naira in and out of bank accounts, and how many crypto records. */
export function shownTotals(rows: TransactionRow[]) {
  const ins = rows.filter((t) => t.kind === "bank_in" && t.fiat_amount).map((t) => t.fiat_amount!);
  const outs = rows.filter((t) => t.kind === "bank_out" && t.fiat_amount).map((t) => t.fiat_amount!.replace("-", ""));
  return { in: sumMinor(ins), out: sumMinor(outs), trades: rows.filter((t) => TRADES.includes(t.kind)).length };
}

const activeCount = (f: Filters) => [f.account, f.kind, f.from, f.to].filter(Boolean).length + (f.direction !== "all" ? 1 : 0);

function Amount({ t }: { t: TransactionRow }) {
  if (t.kind === "bank_in" && t.fiat_amount) return <b className="num amt in">+{naira(t.fiat_amount)}</b>;
  if (t.kind === "bank_out" && t.fiat_amount) return <b className="num amt">{naira(t.fiat_amount)}</b>;
  if (t.units && t.asset) return <b className="num amt">{trimUnits(t.units)} {t.asset}</b>;
  if (t.fiat_amount) return <b className="num amt">{naira(t.fiat_amount)}</b>;
  return <b className="amt">—</b>;
}

function Detail({ t, account, two, at, total, onBack, headingRef }: {
  t: TransactionRow; account: string; two: boolean; at: number; total: number; onBack: () => void; headingRef: React.RefObject<HTMLHeadingElement | null>;
}) {
  const crypto = TRADES.includes(t.kind);
  const rows: [string, React.ReactNode][] = [];
  const add = (l: string, v: React.ReactNode | null | false | undefined) => { if (v !== null && v !== undefined && v !== false && v !== "") rows.push([l, v]); };
  add("Date", formatDate(t.occurred_on));
  add("What happened", KIND_LABEL[t.kind] ?? t.kind);
  add("Account", account || `Account ${t.account}`);
  add("Reference", t.reference);
  add("Category", t.label || (t.kind === "bank_in" || t.kind === "bank_out" ? "None yet" : null));
  if (t.fiat_amount) {
    const label = t.kind === "bank_out" ? "Amount paid" : t.kind === "buy" ? "Naira paid" : t.kind === "bank_in" ? "Amount received" : "Naira received";
    add(label, <span className="num">{naira(t.fiat_amount.replace("-", ""))}</span>);
  }
  if (crypto) {
    add("Coin", t.asset);
    add(t.kind === "buy" || t.kind === "reward" || t.kind === "gift_in" ? "Coins received" : t.kind === "swap" || t.kind === "gift_out" ? "Coins given" : "Coins sold", t.units ? <span className="num">{trimUnits(t.units)}</span> : null);
    add("Coin received", t.counter_asset);
    add("Quantity received", t.counter_units ? <span className="num">{trimUnits(t.counter_units)}</span> : null);
  }
  add("Dollar value", t.usd_amount ? <span className="num">{usd(t.usd_amount)}</span> : null);
  add("Fee paid in dollars", t.fee_usd && toMinor(t.fee_usd) !== 0n ? <span className="num">{usd(t.fee_usd)}</span> : null);
  add("VAT shown in the fee", t.fee_vat_usd && toMinor(t.fee_vat_usd) !== 0n ? <span className="num">{usd(t.fee_vat_usd)}</span> : null);
  add("Rate on your record", t.own_rate ? <span className="num">{naira(t.own_rate)} per $1</span> : null);
  add("Market value in dollars", t.market_usd ? <span className="num">{usd(t.market_usd)}</span> : null);
  if (crypto) add("Made directly with a person", t.off_platform ? "Yes, no platform in between" : "No");
  add("Market price", t.no_market_value ? "It had no market price that day" : null);
  add("NFT role", t.nft_role === "creator" ? "Creator" : t.nft_role === "investor" ? "Investor" : null);
  add("Connected person", t.connected_person ? "Yes" : null);
  add("Where it came from", t.source ? `${t.source === "sample" ? "Sample books" : t.source}${t.source_ref ? `, ${t.source_ref}` : ""}` : null);
  add("Record number", <span className="num">{t.id}</span>);
  const uncategorisedCredit = t.kind === "bank_in" && !t.label;
  return (
    <section className={"card raised detail" + (two ? "" : " single")} aria-labelledby="tx-h">
      {!two && (
        <div className="detail-bar">
          <button type="button" className="btn ghost back" onClick={onBack}><Icon name="back" size={20} />All transactions</button>
          <span className="label num">{at + 1} of {total}</span>
        </div>
      )}
      <div className="panel-body" key={t.id}>
        <div className="row" style={{ ["--gap" as string]: "8px" }}>
          <Chip t={t.kind === "bank_in" ? "ok" : t.kind === "bank_out" ? "mute" : "gold"}>{KIND_LABEL[t.kind] ?? t.kind}</Chip>
          {t.off_platform && <Chip t="warn">Self-reported</Chip>}
        </div>
        <h2 id="tx-h" ref={headingRef} tabIndex={-1}>{t.description || KIND_LABEL[t.kind]}</h2>
        <div className="tx-amount"><Amount t={t} /></div>
        <dl className="dl">
          {rows.map(([l, v]) => <div key={l}><dt>{l}</dt><dd>{v}</dd></div>)}
        </dl>
        {uncategorisedCredit && (
          <div className="callout info" style={{ marginTop: 16 }}>
            <b className="callout-title">No category on this credit</b>
            <p>If it is not linked to the sale that produced it, it waits in the review queue, where you can link it or say what it was.</p>
            <div className="row"><a className="btn sm" href="#review">Open the review queue</a></div>
          </div>
        )}
      </div>
    </section>
  );
}

export function Transactions({ ws }: { ws: number }) {
  const tx = useLoad(() => api.get<TransactionRow[]>(`/workspaces/${ws}/transactions/`), [ws]);
  const accounts = useLoad(() => api.get<AccountRow[]>(`/workspaces/${ws}/accounts/`), [ws]);
  const [f, setF] = useState<Filters>(NO_FILTERS);
  const [shown, setShown] = useState(PAGE);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const reduce = useReducedMotion();
  const two = twoPane(useWindowClass());
  const { sub, open, close } = useSubRoute("transactions");
  const [moved, setMoved] = useState(0);
  const lastOpened = useRef<string | null>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);

  const names = useMemo(() => new Map((accounts.data ?? []).map((a) => [a.id, a.name])), [accounts.data]);
  const nameOf = (id: number) => names.get(id) ?? "";
  const rows = useMemo(() => filterTransactions(tx.data ?? [], f, (id) => names.get(id) ?? ""), [tx.data, f, names]);
  const totals = useMemo(() => shownTotals(rows), [rows]);
  const cur = rows.find((t) => String(t.id) === sub) ?? (tx.data ?? []).find((t) => String(t.id) === sub) ?? null;
  const set = (patch: Partial<Filters>) => { setF((x) => ({ ...x, ...patch })); setShown(PAGE); };
  const kinds = useMemo(() => Array.from(new Set((tx.data ?? []).map((t) => t.kind))), [tx.data]);

  useEffect(() => {
    if (moved === 0 || two) return;
    if (cur) headingRef.current?.focus();
    else if (lastOpened.current) {
      const id = lastOpened.current;
      Array.from(listRef.current?.querySelectorAll<HTMLButtonElement>("button[data-item]") ?? []).find((b) => b.dataset.item === id)?.focus();
    }
  }, [cur?.id, two, moved]); // eslint-disable-line react-hooks/exhaustive-deps

  if (tx.error) return <LoadError what="Your transactions" error={tx.error} onRetry={tx.reload} />;
  if (!tx.data) return <Loading label="Loading your transactions" rows={6} />;

  const choose = (id: number) => { lastOpened.current = String(id); open(String(id), !two); setMoved((n) => n + 1); };
  const back = () => { close(); setMoved((n) => n + 1); };
  const at = cur ? rows.indexOf(cur) : -1;
  const n = activeCount(f);

  if (tx.data.length === 0) {
    return (
      <Empty title="No transactions yet" action={<a className="btn gold" href="#import">Import a statement</a>}>
        Import a bank statement or add a transaction, and every record shows here, ready to search.
      </Empty>
    );
  }

  const detail = cur && <Detail t={cur} account={nameOf(cur.account)} two={two} at={at < 0 ? 0 : at} total={rows.length} onBack={back} headingRef={headingRef} />;
  if (!two && cur) return detail;

  const filters = (
    <div className="tx-filters">
      <label className="field-group">
        <span className="lbl">Account</span>
        <select className="field" value={f.account} onChange={(e) => set({ account: e.target.value })}>
          <option value="">All accounts</option>
          {(accounts.data ?? []).map((a) => <option key={a.id} value={String(a.id)}>{a.name}</option>)}
        </select>
      </label>
      <label className="field-group">
        <span className="lbl">What happened</span>
        <select className="field" value={f.kind} onChange={(e) => set({ kind: e.target.value })}>
          <option value="">Anything</option>
          {kinds.map((k) => <option key={k} value={k}>{KIND_LABEL[k] ?? k}</option>)}
        </select>
      </label>
      <label className="field-group">
        <span className="lbl">From</span>
        <input type="date" className="field" value={f.from} onChange={(e) => set({ from: e.target.value })} />
      </label>
      <label className="field-group">
        <span className="lbl">To</span>
        <input type="date" className="field" value={f.to} onChange={(e) => set({ to: e.target.value })} />
      </label>
      {n > 0 && <div className="tx-clear"><button type="button" className="btn ghost sm" onClick={() => set({ ...NO_FILTERS, q: f.q, sort: f.sort })}>Clear filters</button></div>}
    </div>
  );

  const list = (
    <div className="stack tight list-pane tx-list-pane">
      <div className="tx-search">
        <span className="tx-search-icon" aria-hidden="true"><Icon name="search" size={18} /></span>
        <label className="sr" htmlFor="tx-q">Search transactions</label>
        <input id="tx-q" className="field" type="search" placeholder="Search by name, reference or amount" value={f.q} onChange={(e) => set({ q: e.target.value })} />
      </div>
      <div className="seg fill" role="group" aria-label="Show">
        {([["all", "All"], ["in", "Money in"], ["out", "Money out"], ["trades", "Trades"]] as const).map(([k, l]) => (
          <button key={k} type="button" aria-pressed={f.direction === k} onClick={() => set({ direction: k })}>{l}</button>
        ))}
      </div>
      <div className="row between tx-tools">
        <button type="button" className="btn sm" aria-expanded={filtersOpen} aria-controls="tx-filters" onClick={() => setFiltersOpen((o) => !o)}>
          Filters{n > 0 && <span className="badge-count">{n}</span>}
        </button>
        <label className="tx-sort">
          <span className="label">Sort</span>
          <select className="field" value={f.sort} onChange={(e) => set({ sort: e.target.value as Sort })}>
            <option value="newest">Newest first</option>
            <option value="oldest">Oldest first</option>
            <option value="largest">Largest amount</option>
            <option value="smallest">Smallest amount</option>
          </select>
        </label>
      </div>
      <AnimatePresence initial={false}>
        {filtersOpen && (
          <motion.div id="tx-filters" key="f" className="tx-filters-wrap" initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: reduce ? 0 : 0.22, ease: [0.22, 1, 0.36, 1] }}>
            {filters}
          </motion.div>
        )}
      </AnimatePresence>
      <p className="tx-count label num" role="status" aria-live="polite">
        {rows.length === tx.data.length ? plural(rows.length, "record") : `${rows.length} of ${plural(tx.data.length, "record")}`}
        {" · "}in {nairaMinor(totals.in, 0)} · out {nairaMinor(totals.out, 0)}{totals.trades ? ` · ${plural(totals.trades, "crypto record")}` : ""}
      </p>
      {rows.length === 0 ? (
        <Empty title="Nothing matches" action={<button className="btn" onClick={() => set(NO_FILTERS)}>Clear the search and filters</button>}>
          No record matches what you searched for. Try fewer words, or clear the filters.
        </Empty>
      ) : (
        <>
          <ul className="tx-list" ref={listRef} aria-label="Transactions">
            {rows.slice(0, shown).map((t) => {
              const on = two && cur?.id === t.id;
              return (
                <li key={t.id}>
                  <button type="button" className={"tx-row" + (on ? " current" : "")} data-item={String(t.id)} aria-current={on ? "true" : undefined} onClick={() => choose(t.id)}>
                    <span className="tx-date num" aria-hidden="true"><b>{Number(t.occurred_on.slice(8, 10))}</b><small>{formatDate(t.occurred_on).split(" ")[1]}</small></span>
                    <span className="tx-main">
                      <span className="tx-desc">{t.description || KIND_LABEL[t.kind]}</span>
                      <span className="tx-meta">
                        <span className="sr">{formatDate(t.occurred_on)}, </span>
                        {KIND_LABEL[t.kind] ?? t.kind}{nameOf(t.account) ? ` · ${nameOf(t.account)}` : ""}{t.label ? ` · ${t.label}` : ""}
                      </span>
                    </span>
                    <span className="tx-amt"><Amount t={t} />{TRADES.includes(t.kind) && t.fiat_amount && <small className="num">{naira(t.fiat_amount, 0)}</small>}</span>
                  </button>
                </li>
              );
            })}
          </ul>
          {rows.length > shown && (
            <div className="row tx-more">
              <button type="button" className="btn" onClick={() => setShown((s) => s + PAGE)}>Show more ({rows.length - shown} left)</button>
            </div>
          )}
        </>
      )}
    </div>
  );

  const placeholder = (
    <section className="card detail placeholder" aria-labelledby="tx-none-h">
      <h2 id="tx-none-h" className="h-small">No record open</h2>
      <p className="label">Choose a record in the list to see every detail the books hold for it.</p>
    </section>
  );

  return two ? <div className="rec tx-rec">{list}{detail || placeholder}</div> : list;
}
