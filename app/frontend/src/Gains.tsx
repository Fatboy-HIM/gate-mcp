import { api } from "./api";
import type { Gains as GainsData } from "./types";
import { naira, trimUnits, usd } from "./money";
import { Callout, Card, Chip, Empty, Loading, LoadError, formatDate, plural, useLoad } from "./ui";

/** A tax figure the engine could not give (a company, or a year before the method applies) is said to be missing, never shown as nil. */
const figure = (v: string | null, digits?: 0 | 2) => (v === null ? "Not worked out" : naira(v, digits));
const balance = (v: string | null, digits?: 0 | 2) => (v === null ? "Not worked out" : Number(v) < 0 ? `${naira(v.replace("-", ""), digits)} refundable` : naira(v, digits));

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
            <p>There is no official CBN (NAFEM) exchange rate on file for {data.missing_rates.map(formatDate).join(", ")}. Cee Ledger does not estimate rates. Ask your administrator to load them.</p>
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
  return (
    <>
      <p className="lede">
        Each sale is worked out in US dollars, then converted to naira at the official rate for the day of sale.
      </p>
      <Callout tone="warn" title="Draft figures, not tax advice">
        <p>
          These figures follow the dollar-referenced method in NRS Information Circular 2026/21, using {METHOD[data.method] ?? data.method} to match sales to purchases.
          The rules are a prototype and a tax professional has not confirmed them. Have your accountant review every figure before you rely on it.
        </p>
        {warnings.length > 0 && <ul style={{ margin: "4px 0 0", paddingLeft: 18, fontSize: "var(--step--1)" }}>{warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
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
          <div className="row"><a className="btn sm" href="#review">Open the review queue</a></div>
        </Callout>
      )}
      {latest && (
        <section className="grid3" aria-label={`Summary for ${latest.year}`}>
          <Card className="stat tight"><span className="label">Net gain in {latest.year}</span><span className="big num">{naira(latest.net_ngn, 0)}</span></Card>
          <Card className="stat tight"><span className="label">Extra tax from gains in {latest.year}</span><span className="big num">{figure(latest.extra_tax_ngn, 0)}</span></Card>
          <Card className="stat tight raised"><span className="label">Balance to pay for {latest.year}</span><span className="big num">{balance(latest.balance_ngn, 0)}</span></Card>
        </section>
      )}
      <section className="stack tight" aria-labelledby="by-year">
        <h2 id="by-year">By year</h2>
        {years.length === 0 ? (
          <Empty title="No sales yet">Once a sale is recorded, the gain for its year appears here.</Empty>
        ) : (
          <>
            <div className="tablewrap sticky-first">
              <table>
                <thead>
                  <tr>
                    <th>Year</th><th className="r">Net gain</th><th className="r">Loss used</th><th className="r">Loss carried forward</th>
                    <th className="r">Taxable gain</th><th className="r">Extra tax</th><th className="r">1% withholding</th><th className="r">Balance to pay</th>
                  </tr>
                </thead>
                <tbody>
                  {years.map((y) => (
                    <tr key={y.year}>
                      <td>
                        <b className="num">{y.year}</b>
                        {y.before_start_year && <div><Chip t="warn">Before {data.first_dollar_year}</Chip></div>}
                      </td>
                      <td className="r num">{naira(y.net_ngn)}</td><td className="r num">{naira(y.loss_used_ngn)}</td><td className="r num">{naira(y.loss_carried_ngn)}</td>
                      <td className="r num">{naira(y.taxable_gain_ngn)}</td><td className="r num">{figure(y.extra_tax_ngn)}</td>
                      <td className="r num">{figure(y.expected_wht_ngn)}</td><td className="r num"><b>{balance(y.balance_ngn)}</b></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="label">
              Extra tax is the increase in personal income tax caused by the gains. 1% withholding is what a registered exchange or platform should have taken from sales of category 1, 3 and 5 assets.
              Sales you made off a platform have no withholding to credit, so the real balance can be higher. Balance to pay is extra tax less that withholding. If the withholding is larger, the difference is shown as refundable.
              {early.length > 0 && ` Years marked Before ${data.first_dollar_year} fall under the earlier capital gains rules, so no tax is worked out for them. Ask your accountant.`}
            </p>
          </>
        )}
      </section>
      <section className="stack tight" aria-labelledby="by-sale">
        <h2 id="by-sale">Each sale</h2>
        {disposals.length === 0 ? <p className="label">No sales are recorded yet. Each crypto sale appears here with its cost, gain and the rate used.</p> : (
        <div className="tablewrap sticky-first">
          <table>
            <thead>
              <tr>
                <th>Sold on</th><th className="r">Quantity</th><th className="r">Proceeds (USD)</th><th className="r">Cost (USD)</th>
                <th className="r">Gain (USD)</th><th className="r">Rate (₦ per $)</th><th className="r">Gain (₦)</th>
              </tr>
            </thead>
            <tbody>
              {disposals.map((d) => (
                <tr key={d.id}>
                  <td className="num">{formatDate(d.on)}{!d.complete && <div><Chip t="bad">Cost missing</Chip></div>}</td>
                  <td className="r num">{trimUnits(d.units)} {d.asset}</td><td className="r num">{usd(d.proceeds_usd)}</td><td className="r num">{usd(d.cost_usd)}</td>
                  <td className="r num">{usd(d.gain_usd)}</td>
                  <td className="r num">{naira(d.rate)}{d.rate_carried && <div className="label">carried from {formatDate(d.rate_date)}</div>}</td>
                  <td className="r num"><b>{naira(d.gain_ngn)}</b></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        )}
      </section>
      <section className="stack tight" aria-labelledby="by-lot">
        <h2 id="by-lot">Purchase lots</h2>
        <p className="label">Each lot is one purchase. The last column shows which sales used it, so every sale can be traced to what it cost.</p>
        {(data.lineage ?? []).length === 0 ? <p className="label">No purchases are recorded yet. Import your exchange history so each sale has a cost to draw on.</p> : (
        <div className="tablewrap sticky-first">
          <table>
            <thead>
              <tr><th>Lot</th><th className="r">Bought</th><th className="r">Cost (USD)</th><th className="r">Sold</th><th className="r">Still held</th><th>Used by</th></tr>
            </thead>
            <tbody>
              {(data.lineage ?? []).map((l) => (
                <tr key={l.lot}>
                  <td><b>{l.lot}</b><div className="label num">{formatDate(l.acquired)}</div></td>
                  <td className="r num">{trimUnits(l.units)} {l.asset}</td><td className="r num">{usd(l.cost_usd)}</td>
                  <td className="r num">{trimUnits(l.sold)}</td><td className="r num">{trimUnits(l.remaining)}</td>
                  <td className="label">{l.used_by.length
                    ? l.used_by.map((u) => <div key={u.sale + u.on}>{formatDate(u.on)}: {trimUnits(u.units)} for {usd(u.cost_usd)}</div>)
                    : "Not sold yet"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        )}
      </section>
      <p className="label">{plural(disposals.length, "sale")} across {plural(years.length, "year")}, worked out under rules {data.rulepack}.</p>
    </>
  );
}
