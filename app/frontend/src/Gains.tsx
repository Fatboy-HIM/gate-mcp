import { api } from "./api";
import type { Gains as GainsData } from "./types";
import { naira, trimUnits, usd } from "./money";
import { Callout, Card, Chip, Empty, Loading, LoadError, formatDate, plural, rulesLabel, useLoad } from "./ui";
import type { DisposalRow } from "./types";

/** A tax figure the engine could not give (a company, or a year before the method applies) is said to be missing, never shown as nil. */
const figure = (v: string | null, digits?: 0 | 2) => (v === null ? "Not worked out" : naira(v, digits));
const balance = (v: string | null, digits?: 0 | 2) => (v === null ? "Not worked out" : Number(v) < 0 ? `${naira(v.replace("-", ""), digits)} refundable` : naira(v, digits));

/** Where a rate came from, in words a person can check against their own papers. */
export function officialSource(d: Pick<DisposalRow, "rate_date" | "rate_carried" | "rate_source" | "rate_substitute" | "on">): string {
  const who = d.rate_substitute ? "Substitute rate" : "CBN";
  return d.rate_carried ? `${who}, from ${formatDate(d.rate_date)}` : who;
}
export const OWN_SOURCE: Record<"record" | "stablecoin", string> = {
  record: "Your record",
  stablecoin: "Trade price",
};
/** "+₦5,000" or "−₦1,200", whole naira, for a table cell. */
export const gapShort = (v: string) => (v.startsWith("-") ? `−${naira(v.slice(1), 0)}` : `+${naira(v, 0)}`);
/** "₦5,000.00 more" or "₦1,200.00 less", from a signed naira string. */
export function gapWords(v: string): string {
  return v.startsWith("-") ? `${naira(v.slice(1))} less` : `${naira(v)} more`;
}

const ORIGIN: Record<string, string> = { purchase: "Purchase", swap: "Received in a swap", reward: "Reward or airdrop", other: "Received" };
const METHOD: Record<string, string> = { FIFO: "first in, first out (FIFO)", WAC: "weighted average cost (WAC)" };

export function Gains({ ws }: { ws: number }) {
  const { data, error, reload } = useLoad(() => api.get<GainsData>(`/workspaces/${ws}/gains/`), [ws]);
  if (error) return <LoadError what="The gains schedule" error={error} onRetry={reload} />;
  if (!data) return <Loading label="Working out the gains" rows={4} />;
  if (!data.years) {
    return (
      <>
        <Callout tone="danger" title="Gains cannot be worked out yet">
          {data.missing_rates.length > 0 && (
            <p>There is no official Central Bank of Nigeria rate (NFEM, which NRS Circular 2026/21 calls NAFEM) on file for {data.missing_rates.map(formatDate).join(", ")}. Tax figures must use that rate, so Cee Ledger does not guess one. Ask Ceetrine support to load it.</p>
          )}
          {data.problems.map((p) => <p key={p.tx}>Transaction {p.tx}: {p.problem}</p>)}
          <div className="row"><a className="btn sm" href="#review">Open the review queue</a></div>
        </Callout>
      </>
    );
  }
  const years = data.years;
  const disposals = data.disposals ?? [];
  const gaps = disposals.filter((d) => !d.complete);
  const latest = years.length ? years.reduce((a, b) => (b.year > a.year ? b : a)) : null;
  const early = years.filter((y) => y.before_start_year);
  const warnings = data.warnings ?? [];
  const gapTotal = data.rate_gap_total_ngn ?? "0.00";
  const withOwn = disposals.filter((d) => d.own_rate);
  const rewards = data.rewards ?? [];
  const selfReported = data.self_reported ?? [];
  if (years.length === 0 && (data.lineage ?? []).length === 0) {
    return (
      <Empty title="No crypto or investment sales in your books"
        action={<a className="btn" href="#add">Add a transaction</a>}>
        This page only matters if you buy, sell, swap or earn crypto. Gains on those are taxed separately, using the official CBN dollar rate for each day.
        Your salary, sales and business payments are handled on the other pages.
      </Empty>
    );
  }
  return (
    <>
      <p className="lede">
        Each crypto sale is worked out in US dollars, then turned into naira at the official Central Bank of Nigeria rate for the day of the sale, as NRS rules ask.
        Where your own record shows the rate you actually got, it is shown beside the official one.
      </p>
      <Callout tone="warn" title="Draft figures, not tax advice">
        <p>
          These figures follow the dollar-referenced method in NRS Information Circular 2026/21, using {METHOD[data.method] ?? data.method} to match sales to purchases.
          The rules are a prototype and a tax professional has not confirmed them. Have your accountant review every figure before you rely on it.
        </p>
        {warnings.length > 0 && <ul className="callout-list">{warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
      </Callout>
      {data.taxpayer_type === "company" && (
        <Callout tone="warn" title="Company tax is not worked out here">
          <p>Cee Ledger only knows the personal income tax bands, so the tax columns below are left empty. Companies are taxed at a different rate, and a small company may pay none. Your accountant applies the right rule to the gains shown.</p>
        </Callout>
      )}
      {gaps.length > 0 && (
        <Callout tone="danger" title="Some sales have no purchase on record" role="alert">
          <p>
            {trimUnits(data.shortfall_units ?? "0")} units were sold without a recorded purchase. The gains below leave them out, and the filing pack stays blocked until the purchase is added.
            Affected: {gaps.map((d) => `${trimUnits(d.shortfall_units)} ${d.asset} sold on ${formatDate(d.on)}`).join("; ")}.
          </p>
          <div className="row"><a className="btn sm" href="#add">Add the purchase</a><a className="btn sm ghost" href="#review">Open the review queue</a></div>
        </Callout>
      )}
      {latest && (
        <section className="grid3" aria-label={`Summary for ${latest.year}`}>
          <Card className="stat tight"><span className="label">Net gain in {latest.year}</span><span className="big num">{naira(latest.net_ngn, 0)}</span></Card>
          <Card className="stat tight"><span className="label">Extra tax from crypto in {latest.year}</span><span className="big num">{figure(latest.extra_tax_ngn, 0)}</span></Card>
          <Card className="stat tight raised"><span className="label">Balance to pay for {latest.year}</span><span className="big num">{balance(latest.balance_ngn, 0)}</span></Card>
        </section>
      )}
      <section className="two-rates card tight" aria-labelledby="two-rates">
        <h2 id="two-rates" className="h-small">Two rates, each with its own job</h2>
        <dl className="rate-pair">
          <div>
            <dt><Chip t="info">Official rate</Chip></dt>
            <dd>The Central Bank of Nigeria's daily rate (the NFEM rate, called NAFEM in the NRS circular). Every tax figure uses it, because NRS Circular 2026/21 and section 20(4) of the Nigeria Tax Act 2025 name it.</dd>
          </div>
          <div>
            <dt><Chip t="gold">Your rate</Chip></dt>
            <dd>The rate your own record shows: a bank conversion slip, or the price per coin on a USDT or USDC trade (one stablecoin is about one dollar), marked "Trade price". It is kept so the books show what really happened. It never changes the tax.</dd>
          </div>
        </dl>
        {withOwn.length > 0 && (
          <p className="rate-gap-total">
            Across {plural(withOwn.length, "sale")} with your own rate, you received <b className="num">{gapWords(gapTotal)}</b> than the official rate would give.
            On a coin sold for naira, this gap is not a separate exchange gain or loss: it is already part of that sale's gain or loss in your accounts, and it never changes the tax.
            The term <i>exchange difference</i> applies only when dollars held in an account are converted to naira.
          </p>
        )}
        <a className="btn ghost sm" href="#rates">See every rate your books use</a>
      </section>
      <section className="stack tight" aria-labelledby="by-year">
        <h2 id="by-year">By year</h2>
        {years.length === 0 ? <p className="label">No sales yet. Once a sale is recorded, the gain for its year appears here.</p> : <>
        <div className="tablewrap sticky-first">
          <table className="stackable">
            <thead>
              <tr>
                <th>Year</th><th className="r">Net gain</th><th className="r">Loss used</th><th className="r">Loss carried forward</th>
                <th className="r">Taxable gain</th><th className="r">Reward income</th><th className="r">Extra tax</th><th className="r">1% withholding</th><th className="r">Balance to pay</th>
              </tr>
            </thead>
            <tbody>
              {years.map((y) => (
                <tr key={y.year}>
                  <td data-label="Year">
                    <b className="num">{y.year}</b>
                    {y.before_start_year && <div><Chip t="warn">Before {data.first_dollar_year}</Chip></div>}
                  </td>
                  <td className="r num" data-label="Net gain">{naira(y.net_ngn)}</td>
                  <td className="r num" data-label="Loss used">{naira(y.loss_used_ngn)}</td>
                  <td className="r num" data-label="Loss carried forward">{naira(y.loss_carried_ngn)}</td>
                  <td className="r num" data-label="Taxable gain">{naira(y.taxable_gain_ngn)}</td>
                  <td className="r num" data-label="Reward income">{naira(y.reward_income_ngn ?? "0")}</td>
                  <td className="r num" data-label="Extra tax">{figure(y.extra_tax_ngn)}</td>
                  <td className="r num" data-label="1% withholding">{figure(y.expected_wht_ngn)}</td>
                  <td className="r num" data-label="Balance to pay"><b>{balance(y.balance_ngn)}</b></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="label">
          Reward income is staking, mining, DeFi and airdrop rewards at their value on the day you received them. Crypto losses are only set against crypto gains, so they never reduce it.
          Extra tax is the increase in personal income tax caused by the gains and rewards together. 1% withholding is what a registered exchange or platform should have taken from sales of category 1, 3 and 5 assets.
          Sales you marked as made directly with a person get no withholding credit, because nobody took any. Balance to pay is extra tax less that withholding. If the withholding is larger, the difference is shown as refundable.
          {early.length > 0 && ` Years marked Before ${data.first_dollar_year} fall under the earlier capital gains rules, so no tax is worked out for them. Ask your accountant.`}
        </p>
        </>}
      </section>
      {rewards.length > 0 && (
        <section className="stack tight" aria-labelledby="rewards">
          <h2 id="rewards">Rewards counted as income</h2>
          <p className="label">
            NRS Circular 2026/21 taxes a reward when you receive it, not when you sell it: its dollar value on the day it became yours, at the official CBN rate for that day
            (paras 9.5(4) and 9.6). That same value becomes the coins' cost, so it is not taxed again when you sell them.
          </p>
          <div className="tablewrap sticky-first">
            <table className="stackable">
              <thead>
                <tr><th>Received on</th><th className="r">Quantity</th><th className="r">Dollar value</th><th className="r">Official rate (₦ per $)</th><th className="r">Income</th></tr>
              </thead>
              <tbody>
                {rewards.map((r) => (
                  <tr key={r.tx}>
                    <td className="num" data-label="Received on">{formatDate(r.on)}{r.description && <div className="label">{r.description}</div>}</td>
                    <td className="r num" data-label="Quantity">{trimUnits(r.units)} {r.asset}</td>
                    <td className="r num" data-label="Dollar value">{r.no_market_value ? <span className="label">No market price</span> : usd(r.usd ?? "0")}</td>
                    <td className="r num" data-label="Official rate">{r.rate ? <>{naira(r.rate)}{r.rate_carried && r.rate_date && <div className="label">CBN, from {formatDate(r.rate_date)}</div>}</> : <span className="label">Not needed</span>}</td>
                    <td className="r num" data-label="Income"><b>{naira(r.income_ngn)}</b>{r.no_market_value && <div className="label">Taxed in full when sold</div>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {selfReported.length > 0 && (
        <section className="stack tight" aria-labelledby="self-reported">
          <h2 id="self-reported">Trades you report yourself</h2>
          <p className="label">
            Trades you made directly with a person, with no platform in between. No platform reports them or takes tax on them, so you declare them on your own annual return
            (NRS Circular 2026/21, para 8.2). Their gains are already in the yearly figures above. These totals are what to check them against.
          </p>
          <div className="tablewrap sticky-first">
            <table className="stackable">
              <thead>
                <tr><th>Year</th><th className="r">Sales and swaps</th><th className="r">Received</th><th className="r">Gain in naira</th><th className="r">Purchases</th><th className="r">Paid</th></tr>
              </thead>
              <tbody>
                {selfReported.map((y) => (
                  <tr key={y.year}>
                    <td data-label="Year"><b className="num">{y.year}</b></td>
                    <td className="r num" data-label="Sales and swaps">{y.sales}</td>
                    <td className="r num" data-label="Received">{naira(y.proceeds_ngn)}</td>
                    <td className="r num" data-label="Gain in naira"><b>{naira(y.gain_ngn)}</b></td>
                    <td className="r num" data-label="Purchases">{y.purchases}</td>
                    <td className="r num" data-label="Paid">{naira(y.paid_ngn)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      <section className="stack tight" aria-labelledby="by-sale">
        <h2 id="by-sale">Each sale</h2>
        {disposals.length === 0 ? <p className="label">No sales are recorded yet. Each sale appears here with its cost, gain and the rates used.</p> : (
        <div className="tablewrap sticky-first">
          <table className="stackable">
            <thead>
              <tr>
                <th>Sold on</th><th className="r">Quantity</th><th className="r">Proceeds</th><th className="r">Cost</th>
                <th className="r">Gain in dollars</th><th className="r">Official rate (₦ per $)</th><th className="r">Your rate (₦ per $)</th><th className="r">Gain in naira</th>
              </tr>
            </thead>
            <tbody>
              {disposals.map((d) => (
                <tr key={d.id}>
                  <td className="num" data-label="Sold on">
                    {formatDate(d.on)}
                    {d.description && <div className="label">{d.description}</div>}
                    {!d.complete && <div><Chip t="bad">Cost missing</Chip></div>}
                    {d.off_platform && <div><Chip t="warn">Self-reported</Chip></div>}
                  </td>
                  <td className="r num" data-label="Quantity">{trimUnits(d.units)} {d.asset}</td>
                  <td className="r num" data-label="Proceeds">{usd(d.proceeds_usd)}</td>
                  <td className="r num" data-label="Cost">{usd(d.cost_usd)}</td>
                  <td className="r num" data-label="Gain in dollars">{usd(d.gain_usd)}</td>
                  <td className="r num" data-label="Official rate">{naira(d.rate)}<div className="label">{officialSource(d)}</div></td>
                  <td className="r num" data-label="Your rate">
                    {d.own_rate ? <>{naira(d.own_rate)}<div className="label">{OWN_SOURCE[d.own_rate_source ?? "record"]}</div>
                      {d.rate_gap_ngn && <div className="label">{gapShort(d.rate_gap_ngn)} vs official</div>}</> : <span className="label">Not on the record</span>}
                  </td>
                  <td className="r num" data-label="Gain in naira"><b>{naira(d.gain_ngn)}</b></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        )}
      </section>
      <section className="stack tight" aria-labelledby="by-lot">
        <h2 id="by-lot">Purchases and what used them</h2>
        <p className="label">Each row is one purchase, swap or reward. The last column shows which sales used it, so every sale can be traced to what it cost.</p>
        {(data.lineage ?? []).length === 0 ? <p className="label">No purchases are recorded yet. Add them, or import your exchange history, so each sale has a cost to draw on.</p> : (
        <div className="tablewrap sticky-first">
          <table className="stackable">
            <thead>
              <tr><th>Purchase</th><th className="r">Bought</th><th className="r">Cost</th><th className="r">Sold</th><th className="r">Still held</th><th>Used by</th></tr>
            </thead>
            <tbody>
              {(data.lineage ?? []).map((l) => (
                <tr key={l.lot}>
                  <td data-label="Purchase"><b>{l.description || ORIGIN[l.origin] || "Purchase"}</b><div className="label num">{formatDate(l.acquired)}</div></td>
                  <td className="r num" data-label="Bought">{trimUnits(l.units)} {l.asset}</td>
                  <td className="r num" data-label="Cost">{usd(l.cost_usd)}</td>
                  <td className="r num" data-label="Sold">{trimUnits(l.sold)}</td>
                  <td className="r num" data-label="Still held">{trimUnits(l.remaining)}</td>
                  <td className="label" data-label="Used by">{l.used_by.length
                    ? l.used_by.map((u) => <div key={u.sale + u.on}>{formatDate(u.on)}: {trimUnits(u.units)} for {usd(u.cost_usd)}</div>)
                    : "Not sold yet"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        )}
      </section>
      <p className="label">{plural(disposals.length, "sale")} across {plural(years.length, "year")}, worked out under the {rulesLabel(data.rulepack)}.</p>
    </>
  );
}
