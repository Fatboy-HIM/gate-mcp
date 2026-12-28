import { useEffect, useMemo, useRef, useState } from "react";
import { Icon, twoPane, useSubRoute, useWindowClass } from "./layout";
import { api } from "./api";
import type { BatchResult, ReviewItem, ReviewResponse } from "./types";
import { naira } from "./money";
import { BATCHABLE, TYPE_LABEL } from "./review";
import { BatchBar } from "./BatchBar";
import { CreditPicker } from "./CreditPicker";
import { DebitSuggestions } from "./DebitSuggestions";
import { RewardValue } from "./RewardValue";
import { Chip, Empty, Loading, LoadError, formatDate, message, plural, useFlip, useLoad } from "./ui";

const WHY: Record<ReviewItem["type"], string> = {
  sale: "This sale has no bank payment linked to it. Without one, nothing shows where the naira went, and a tax reviewer will ask.",
  debit: "This payment out has no category, so the books cannot say whether it is a business cost, personal spending or a transfer between your own accounts.",
  rate: "There is no official Central Bank of Nigeria rate (NFEM, which NRS Circular 2026/21 calls NAFEM) on file for this date. Tax figures must use that rate, and Cee Ledger does not guess one.",
  basis: "A sale used coins that no recorded purchase covers. Cee Ledger does not assume a cost of zero, so the gain on this sale is left out until the purchase is added.",
  balance: "The opening balance plus every movement on record does not equal the bank statement.",
  rules: "The tax rules in use have not been confirmed by a tax professional, so every figure stays unverified until they are.",
  detail: "A transaction is missing a figure the tax rules need, so the gains and income cannot be worked out until it is added.",
  wht: "A platform should have withheld 1% of this sale. Tax withheld is credited against your year's tax only when you hold its receipt (WHT Regulations 2024 reg. 8).",
};

const NEXT: Record<ReviewItem["type"], string> = {
  sale: "Link it to the bank payment it brought in. Link exact match works when one unlinked payment has the same amount and arrives the same day or the next. If not, choose the payment yourself from your bank statement.",
  debit: "Mark it as a business expense, or leave it here until you know what it was.",
  rate: "Ask Ceetrine support to load the official rate for this date, or a substitute rate that is disclosed as one. See Exchange rates for every date your books need.",
  basis: "Add the missing purchase, or import the exchange history that contains it.",
  balance: "Open Balance proof to see the difference and record a reason for it.",
  rules: "Your accountant confirms the rules on the Sign-off page.",
  detail: "For a reward, enter its dollar value on the day it became yours, or tick that it had no market price that day. For anything else, ask your accountant how to correct the record.",
  wht: "Ask the platform for its withholding receipt, then add it on the Year end page. Until then the 1% is not credited, so the balance to pay is higher.",
};

const GIFT_NEXT = "A gift you received needs its cost in dollars: what the giver last paid in an arm's-length deal, or its market value on the day if that can't be found (Nigeria Tax Act 2025 s.36(2)). Ask your accountant how to correct the record.";

/** What to do next. A gift with no cost is a "detail" item with its own title, so it gets its own advice. */
export const nextStep = (i: ReviewItem) => (i.type === "detail" && i.title === "Gift needs its cost" ? GIFT_NEXT : NEXT[i.type]);

/** The line a person recognises the item by: the bank narration for sales and debits, the server title for the rest. */
const headline = (i: ReviewItem) => (i.type === "sale" || i.type === "debit" ? i.description || i.title : i.title);
const sev = (i: ReviewItem) => (i.severity === "BLOCK" ? "Blocks pack" : "Warning");

/**
 * The review queue as a Material 3 list-detail layout. Compact and medium windows show one pane: the queue, or the open
 * item with a Back button. Expanded and larger windows show both: the queue on the leading side with the open item
 * marked, and the item's detail beside it, or a placeholder until an item is chosen. The open item is kept in the
 * address (#review/<item>), so the browser's Back button returns from the item to the queue on a phone.
 */
export function Review({ ws, role, toast, onChanged }: { ws: number; role: "owner" | "accountant"; toast: (m: string) => void; onChanged: () => void }) {
  const { data, error, reload } = useLoad(() => api.get<ReviewResponse>(`/workspaces/${ws}/review/`), [ws]);
  const [filter, setFilter] = useState<"all" | "block" | "warn">("all");
  const [chk, setChk] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState(false);
  const [picking, setPicking] = useState(false);
  const two = twoPane(useWindowClass());
  const { sub, open, close } = useSubRoute("review");
  const [moved, setMoved] = useState(0);
  const lastOpened = useRef<string | null>(null);
  const queueRef = useRef<HTMLUListElement>(null);
  const detailHeading = useRef<HTMLHeadingElement>(null);
  const items = data?.items ?? [];
  const list = useMemo(() => items.filter((i) => filter === "all" || (filter === "block" ? i.severity === "BLOCK" : i.severity === "WARN")), [items, filter]);
  useFlip(queueRef, list.map((i) => i.id).join("|"));
  const batchable = list.filter((i) => BATCHABLE.has(i.type));
  const allSel = batchable.length > 0 && batchable.every((i) => chk[i.id]);
  const picked = list.filter((i) => chk[i.id] && BATCHABLE.has(i.type));
  const cur = list.find((i) => i.id === sub) ?? null;
  const canAct = role === "owner";
  const blocking = items.filter((i) => i.severity === "BLOCK").length;

  // One pane: opening an item moves focus to its heading, and Back returns focus to the item in the queue.
  useEffect(() => {
    if (moved === 0 || two) return;
    if (cur) detailHeading.current?.focus();
    else if (lastOpened.current) {
      const id = lastOpened.current;
      Array.from(queueRef.current?.querySelectorAll<HTMLButtonElement>("button[data-item]") ?? []).find((b) => b.dataset.item === id)?.focus();
    }
  }, [cur?.id, two, moved]); // eslint-disable-line react-hooks/exhaustive-deps

  async function run(action: "link_exact" | "categorise", ids: number[]) {
    setBusy(true);
    try {
      const body = action === "categorise" ? { action, ids, note: "Categorised as business expense" } : { action, ids };
      if (action === "link_exact") {
        const r = await api.post<BatchResult>(`/workspaces/${ws}/review/batch/`, body);
        const left = r.left_for_review.length;
        toast(r.linked === 0
          ? `No exact match found. ${left === 1 ? "The sale stays" : "The sales stay"} in the queue for you to check.`
          : `Linked ${plural(r.linked, "exact match", "exact matches")}.${left ? ` ${left} left in the queue for you to check.` : ""}`);
      } else {
        const r = await api.post<{ categorised: number }>(`/workspaces/${ws}/review/batch/`, body);
        toast(`Marked ${plural(r.categorised, "debit")} as business expense.`);
      }
      setChk({});
      reload();
      onChanged();
    } catch (e) {
      toast(message(e));
    } finally {
      setBusy(false);
    }
  }

  function choose(id: string) {
    lastOpened.current = id;
    open(id, !two);
    setMoved((n) => n + 1);
  }
  function back() {
    close();
    setMoved((n) => n + 1);
  }

  if (error) return <LoadError what="The review queue" error={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading the review queue" rows={4} />;

  const at = cur ? list.indexOf(cur) : -1;
  const detail = cur && (
    <section className={"card raised detail" + (two ? "" : " single")} aria-labelledby="review-item-h">
      {!two && (
        <div className="detail-bar">
          <button type="button" className="btn ghost back" onClick={back}><Icon name="back" size={20} />Back to the queue</button>
          <span className="label num">Item {at + 1} of {list.length}</span>
        </div>
      )}
      <div className="panel-body" key={cur.id}>
        <div className="row" style={{ ["--gap" as string]: "8px" }}>
          <Chip t="gold">{TYPE_LABEL[cur.type]}</Chip>
          <Chip t={cur.severity === "BLOCK" ? "bad" : "warn"}>{cur.severity === "BLOCK" ? "Blocks the filing pack" : "Warning"}</Chip>
        </div>
        <h2 id="review-item-h" ref={detailHeading} tabIndex={-1}>{headline(cur)}</h2>
        <dl className="dl">
          {cur.stake && <div><dt>Transaction value</dt><dd className="num">{naira(cur.stake)}</dd></div>}
          {cur.when && <div><dt>Date</dt><dd className="num">{formatDate(cur.when)}</dd></div>}
          {cur.description && !["sale", "debit", "rate"].includes(cur.type) && <div><dt>Detail</dt><dd>{cur.description}</dd></div>}
          <div><dt>Why it is flagged</dt><dd>{WHY[cur.type]}</dd></div>
          <div><dt>What to do</dt><dd>{nextStep(cur)}</dd></div>
        </dl>
        {cur.tx != null && cur.type === "detail" && cur.action === "reward_value" && (
          canAct ? <RewardValue key={cur.id} ws={ws} tx={cur.tx} onSaved={(text) => { toast(text); reload(); onChanged(); }} />
            : <p className="label" style={{ marginTop: 16 }}>The account owner adds the value. You can review it here.</p>
        )}
        {cur.type === "wht" && (
          <div className="row" style={{ marginTop: 16 }}>
            <a className="btn gold" href="#yearend">{canAct ? "Add the receipt on Year end" : "Open Year end"}</a>
          </div>
        )}
        {cur.tx != null && (cur.type === "sale" || cur.type === "debit") && (
          canAct ? (
            <div className="row" style={{ marginTop: 16 }}>
              <button className="btn gold" disabled={busy} onClick={() => run(cur.type === "sale" ? "link_exact" : "categorise", [cur.tx as number])}>
                {cur.type === "sale" ? "Link exact match" : "Mark as business expense"}
              </button>
              {cur.type === "sale" && <button className="btn" disabled={busy} onClick={() => setPicking(true)}>Choose a bank credit</button>}
            </div>
          ) : <p className="label" style={{ marginTop: 16 }}>The account owner links and categorises items. You can review them here.</p>
        )}
      </div>
    </section>
  );
  const firstBlock = list.find((i) => i.severity === "BLOCK") ?? list[0];
  const placeholder = (
    <section className="card detail placeholder" aria-labelledby="review-none-h">
      <h2 id="review-none-h" className="h-small">No item open</h2>
      <p className="label">Choose an item in the queue to see why it is flagged and what to do about it.</p>
      {firstBlock && (
        <div className="row" style={{ marginTop: 12 }}>
          <button type="button" className="btn" onClick={() => choose(firstBlock.id)}>
            {firstBlock.severity === "BLOCK" ? "Open the first item that blocks the pack" : "Open the first item"}
          </button>
        </div>
      )}
    </section>
  );

  const queue = (
    <div className="stack tight list-pane">
      <div className="seg fill" role="group" aria-label="Filter the queue">
        {([["all", "All", items.length], ["block", "Blocks pack", blocking], ["warn", "Warnings", items.length - blocking]] as const).map(([k, l, n]) => (
          <button key={k} aria-pressed={filter === k} onClick={() => setFilter(k)}>{l} <span className="num">{n}</span></button>
        ))}
      </div>
      {list.length === 0 ? (
        <Empty title="No items in this filter" action={<button className="btn" onClick={() => setFilter("all")}>Show all items</button>}>
          Nothing here is marked {filter === "block" ? "Blocks pack" : "Warning"} right now.
        </Empty>
      ) : (
        <ul className="queue" ref={queueRef} style={{ position: "relative" }} aria-label="Items to review">
          {canAct && batchable.length > 0 && (
            <li className="selrow">
              <label>
                <input type="checkbox" checked={allSel} onChange={() => setChk(allSel ? {} : Object.fromEntries(batchable.map((i) => [i.id, true])))} />
                Select all {batchable.length} that can be handled together
              </label>
            </li>
          )}
          {list.map((i) => {
            const on = two && cur?.id === i.id;
            return (
              <li key={i.id} className={"qrow" + (on ? " current" : "")} data-flip={i.id}>
                {canAct && BATCHABLE.has(i.type) ? (
                  <label className="pick">
                    <input type="checkbox" checked={!!chk[i.id]} onChange={() => setChk((c) => ({ ...c, [i.id]: !c[i.id] }))} aria-label={`Select ${TYPE_LABEL[i.type].toLowerCase()}: ${headline(i)}`} />
                  </label>
                ) : <span className="pick" />}
                <div className="qitem">
                  <button className="item" data-item={i.id} aria-current={on ? "true" : undefined} onClick={() => choose(i.id)}>
                    <span className="line">
                      {i.stake ? <b className="num">{naira(i.stake, 0)}</b> : <b>{TYPE_LABEL[i.type] ?? "To check"}</b>}
                      <Chip t={i.severity === "BLOCK" ? "bad" : "warn"}>{sev(i)}</Chip>
                    </span>
                    <span className="what">{headline(i)}</span>
                    <span className="meta line"><span>{TYPE_LABEL[i.type]}</span><span className="when num">{formatDate(i.when)}</span></span>
                  </button>
                  {canAct && (i.type === "sale" || i.type === "debit") && i.tx != null && (
                    <span className="row-actions">
                      <button
                        className="btn sm"
                        disabled={busy}
                        aria-label={`${i.type === "sale" ? "Link exact match" : "Mark as business expense"}: ${headline(i)}`}
                        onClick={() => run(i.type === "sale" ? "link_exact" : "categorise", [i.tx as number])}
                      >
                        {i.type === "sale" ? "Link exact match" : "Mark as business expense"}
                      </button>
                    </span>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );

  const extras = (
    <>
      {cur && cur.type === "sale" && cur.tx != null && (
        <CreditPicker
          open={picking} onClose={() => setPicking(false)} ws={ws}
          sale={{ tx: cur.tx, amount: cur.stake, when: cur.when, label: headline(cur) }}
          onLinked={(text) => { toast(text); reload(); onChanged(); }}
        />
      )}
      {canAct && picked.length > 0 && (
        <BatchBar picked={picked} busy={busy} onLinkExact={(ids) => run("link_exact", ids)} onCategorise={(ids) => run("categorise", ids)} onClear={() => setChk({})} />
      )}
    </>
  );

  // One pane with an item open: only the item, as Material 3 shows the detail alone on compact and medium windows.
  if (!two && cur) return <>{detail}{extras}</>;

  return (
    <>
      <p className="lede">
        These are the transactions the books cannot yet explain. Items marked Blocks pack must be cleared before the filing pack can be prepared.
        The filing pack is the set of figures your accountant approves before the return is filed. Amounts are the value of the transactions, not tax owed.
      </p>
      {canAct && <DebitSuggestions ws={ws} toast={toast} onChanged={() => { reload(); onChanged(); }} />}
      <section className="summary" aria-label="Review summary">
        <div>
          <div className="label">Value of flagged transactions</div>
          <div className="big num">{naira(data.total_stake_ngn, 0)}</div>
        </div>
        <div className="label">
          {items.length === 0 ? "No items open." : `${plural(items.length, "item")} open, ${blocking} blocking the pack. Each transaction counts once.`}
        </div>
      </section>
      {items.length === 0 ? (
        <Empty title="Nothing to review" action={<a className="btn gold" href="#signoff">Go to sign-off</a>}>
          Every flagged item is resolved. The next step is to prepare the filing pack.
        </Empty>
      ) : two ? (
        <div className="rec">{queue}{detail || placeholder}</div>
      ) : queue}
      {extras}
    </>
  );
}
