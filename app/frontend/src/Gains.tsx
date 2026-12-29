import { useState } from "react";
import { api } from "./api";
import type { Gains as GainsData } from "./types";
import { fromMinor, naira, sumMinor, toMinor, trimUnits, usd } from "./money";
import { Callout, Card, Chip, Empty, Loading, LoadError, formatDate, plural, rulesLabel, useLoad } from "./ui";
import { WithPane } from "./layout";
import type { DisposalRow, YearRow } from "./types";
import { PlatformChip } from "./platform";
import { ChartCard, GainBars, Headline, Legend, monthLabel, signed } from "./charts";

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

const ORIGIN: Record<string, string> = { purchase: "Purchase", swap: "Received in a swap", reward: "Reward or airdrop", gift: "Received as a gift", other: "Received" };

/** The small marks on a sale: who it was with, what kind of income it is, and how it was valued. */
export function saleMarks(d: DisposalRow): string[] {
  const out: string[] = [];
  if (d.gift) out.push("Gift, not taxed");
  if (d.connected_person) out.push(d.valued_at_market ? "Connected person, valued at market" : "Connected person");
  if (d.business_income) out.push("NFT creator: business income");
  else if (d.nft_role === "investor") out.push("NFT investor: gain");
  return out;
}

/** Withholding with no receipt in a year, said once above the table. */
function whtNote(y: YearRow): string | null {
  const n = y.wht_missing_proof ?? 0;
  if (n === 0) return null;
  return `${y.year}: ${plural(n, "sale")} with 1% expected ${n === 1 ? "has" : "have"} no withholding receipt, so ${n === 1 ? "its" : "their"} tax is not credited yet.`;
}
/** Sales that count in the gains charts: gifts (not taxed) and NFT creator sales (business income) are left out. */
const counted = (d: DisposalRow) => !d.gift && !d.business_income;

/**
 * Each sale's gain in naira, added up by month (for one year) and by coin, ranked from the largest gain to the largest
 * loss. Exact sums from the decimal strings.
 */
export function gainSeries(disposals: DisposalRow[], year: number) {
  const inYear = disposals.filter((d) => counted(d) && d.on.startsWith(String(year)));
  const months = Array.from({ length: 12 }, (_, i) => `${year}-${String(i + 1).padStart(2, "0")}`).map((m) => ({
    label: monthLabel(m), long: monthLabel(m, true), value: fromMinor(sumMinor(inYear.filter((d) => d.on.startsWith(m)).map((d) => d.gain_ngn))),
  }));
  const assets = Array.from(new Set(inYear.map((d) => d.asset))).map((a) => {
    const rows = inYear.filter((d) => d.asset === a);
    return { label: a, long: a, value: fromMinor(sumMinor(rows.map((d) => d.gain_ngn))), sales: rows.length };
  }).sort((x, y) => { const d = toMinor(y.value) - toMinor(x.value); return d > 0n ? 1 : d < 0n ? -1 : x.label.localeCompare(y.label); });
  return { months, assets, sales: inYear.length, total: fromMinor(sumMinor(inYear.map((d) => d.gain_ngn))) };
}

/** What the by-coin card says when every sale in the year was of one coin: a sentence and a figure, never a one-bar chart. */
export function oneCoinLine(a: { label: string; value: string; sales: number }, year: number): string {
  const v = toMinor(a.value);
  const what = v > 0n ? "gain" : v < 0n ? "loss" : null;
  return what
    ? `All of ${year}'s ${what} came from ${a.label}: ${signed(a.value)} over ${plural(a.sales, "sale")}.`
    : `Every sale in ${year} was ${a.label}, with no gain or loss over ${plural(a.sales, "sale")}.`;
}

function GainCharts({ disposals }: { disposals: DisposalRow[] }) {
  const years = Array.from(new Set(disposals.filter(counted).map((d) => Number(d.on.slice(0, 4))))).sort((a, b) => b - a);
  const [year, setYear] = useState<number | null>(years[0] ?? null);
  if (year === null) return null;
  const g = gainSeries(disposals, year);
  const picker = years.length > 1 ? (
    <label className="year-pick"><span className="label">Year</span>
      <select className="field" value={year} onChange={(e) => setYear(Number(e.target.value))}>{years.map((y) => <option key={y} value={y}>{y}</option>)}</select>
    </label>
  ) : null;
  const note = "Each sale's gain in naira, as listed under Each sale below. Gifts and NFT creator sales are left out, as they are not gains.";
  const totalNeg = g.total.startsWith("-");
  const gainMonths = g.months.filter((m) => toMinor(m.value) > 0n).length;
  const lossMonths = g.months.filter((m) => toMinor(m.value) < 0n).length;
  const one = g.assets.length === 1 ? g.assets[0]! : null;
  return (
    <div className="gain-charts-wrap"><div className="gain-charts">
      <ChartCard id="gain-month-h" title="Gain or loss by month" sub={`${plural(g.sales, "sale")} in ${year}. Gains above the line, losses below.`} actions={picker}
        headline={<Headline label={`Gain or loss in ${year}`} items={[{ label: `Net gain or loss, ${year}`, value: signed(g.total), tone: totalNeg ? "neg" : undefined }]} />}
        legend={<Legend items={[{ label: `Gain (${plural(gainMonths, "month")})`, color: "var(--chart-gain)" }, { label: `Loss (${plural(lossMonths, "month")})`, color: "var(--chart-loss)" }]} />}
        table={<div className="tablewrap"><table><caption className="sr">Gain or loss by month, {year}</caption><thead><tr><th>Month</th><th className="r">Gain or loss</th></tr></thead>
          <tbody>{g.months.map((m) => <tr key={m.long}><td>{m.long}</td><td className="r num">{signed(m.value)}</td></tr>)}</tbody>
          <tfoot><tr><td>{year}</td><td className="r num">{signed(g.total)}</td></tr></tfoot></table></div>}
        footer={<p className="label">{note}</p>}>
        <GainBars title={`Gain or loss by month, ${year}`} points={g.months} />
      </ChartCard>
      {one ? (
        <section className="card chart-card gain-one" aria-labelledby="gain-asset-h">
          <div className="chart-head"><div className="chart-title"><h2 id="gain-asset-h">Gain or loss by coin</h2><p className="label">{year}, every sale of each coin added together</p></div></div>
          <div className="gain-one-body">
            <p className="gain-one-fig"><span className={"fig" + (totalNeg ? " neg" : "")}>{signed(one.value)}</span><span className="label">{one.label}, {plural(one.sales, "sale")}</span></p>
            <p>{oneCoinLine(one, year)}</p>
            <p className="label">A chart by coin appears once you sell a second coin in {year}.</p>
          </div>
        </section>
      ) : (
        <ChartCard id="gain-asset-h" title="Gain or loss by coin" sub={`${year}, every sale of each coin added together, largest gain first`}
          headline={<Headline label={`Coins sold in ${year}`} items={[{ label: "Coins sold", value: String(g.assets.length) }, { label: "Largest gain", value: g.assets[0] && toMinor(g.assets[0].value) > 0n ? `${g.assets[0].label} ${signed(g.assets[0].value)}` : "None" }]} />}
          table={<div className="tablewrap"><table><caption className="sr">Gain or loss by coin, {year}</caption><thead><tr><th>Coin</th><th className="r">Sales</th><th className="r">Gain or loss</th></tr></thead>
            <tbody>{g.assets.map((a) => <tr key={a.label}><td>{a.label}</td><td className="r num">{a.sales}</td><td className="r num">{signed(a.value)}</td></tr>)}</tbody></table></div>}>
          <GainBars title={`Gain or loss by coin, ${year}`} points={g.assets} layout="rows" height={Math.max(200, g.assets.length * 40 + 40)} />
        </ChartCard>
      )}
    </div></div>
  );
}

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
  const gifts = data.gifts ?? [];
  const fees = data.fees ?? [];
  const platforms = (data.platforms ?? []).filter((p) => p.platform);
  const nftIncome = years.some((y) => y.nft_business_income_ngn && y.nft_business_income_ngn !== "0" && y.nft_business_income_ngn !== "0.00");
  const whtNotes = years.map(whtNote).filter((n): n is string => n !== null);
  if (years.length === 0 && (data.lineage ?? []).length === 0) {
    return (
      <Empty title="No crypto or investment sales in your books"
        action={<a className="btn" href="#add">Add a transaction</a>}>
        This page only matters if you buy, sell, swap or earn crypto. Gains on those are taxed separately, using the official CBN dollar rate for each day.
        Your salary, sales and business payments are handled on the other pages.
      </Empty>
    );
  }
  const pane = (
    <>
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
      {platforms.length > 0 && (
        <section className="card tight stack tight" aria-labelledby="platforms">
          <h2 id="platforms" className="h-small">Platforms you trade on</h2>
          <p className="label">Each exchange account's registration with SEC Nigeria, from Cee Ledger's own list, with where each status came from and when it was checked.</p>
          <ul className="todo">
            {platforms.map((p) => (
              <li key={p.account}><span className="grow"><b>{p.name}</b><div className="label">{p.platform!.name}</div></span><PlatformChip p={p.platform!} /></li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
  return (
    <WithPane label="How the figures are worked out" pane={pane}>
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
      {disposals.some(counted) && <GainCharts disposals={disposals} />}
      <section className="stack tight" aria-labelledby="by-year">
        <h2 id="by-year">By year</h2>
        {years.length === 0 ? <p className="label">No sales yet. Once a sale is recorded, the gain for its year appears here.</p> : <>
        <div className="tablewrap sticky-first">
          <table className="stackable">
            <thead>
              <tr>
                <th>Year</th><th className="r">Net gain</th><th className="r">Loss used</th><th className="r">Loss carried forward</th>
                <th className="r">Taxable gain</th><th className="r">Reward income</th>{nftIncome && <th className="r">NFT business income</th>}<th className="r">Extra tax</th>
                <th className="r">1% expected</th><th className="r">Credit with receipts</th><th className="r">Balance to pay</th>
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
                  {nftIncome && <td className="r num" data-label="NFT business income">{naira(y.nft_business_income_ngn ?? "0")}</td>}
                  <td className="r num" data-label="Extra tax">{figure(y.extra_tax_ngn)}</td>
                  <td className="r num" data-label="1% expected">{figure(y.expected_wht_ngn)}</td>
                  <td className="r num" data-label="Credit with receipts">
                    {figure(y.claimable_wht_ngn ?? null)}
                    {(y.wht_missing_proof ?? 0) > 0 && <div><Chip t="warn">{plural(y.wht_missing_proof ?? 0, "receipt")} missing</Chip></div>}
                  </td>
                  <td className="r num" data-label="Balance to pay"><b>{balance(y.balance_ngn)}</b></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="label">
          Reward income is staking, mining, DeFi and airdrop rewards at their value on the day you received them. Crypto losses are only set against crypto gains, so they never reduce it.
          Extra tax is the increase in personal income tax caused by the gains and rewards together. 1% expected is what a registered exchange or platform should have taken from sales of category 1, 3 and 5 assets.
          Credit with receipts is the part of it you hold receipts for, and only that part can be set against your tax (WHT Regulations 2024 reg. 8).
          Sales you marked as made directly with a person get no withholding credit, because nobody took any. Balance to pay is extra tax less the credit with receipts. If the credit is larger, the difference is shown as refundable.
          {nftIncome && " NFT business income is what an NFT's creator made on its sales, less the NFT's own cost. It is income, not a gain, so crypto losses do not reduce it."}
          {early.length > 0 && ` Years marked Before ${data.first_dollar_year} fall under the earlier capital gains rules, so no tax is worked out for them. Ask your accountant.`}
        </p>
        {whtNotes.length > 0 && (
          <Callout tone="warn" title="Withholding receipts missing">
            {whtNotes.map((n) => <p key={n}>{n}</p>)}
            <p>Ask each platform for its receipt and add it on the Year end page. Until then the balance to pay is higher than it may need to be.</p>
            <div className="row"><a className="btn sm" href="#yearend">Open Year end</a></div>
          </Callout>
        )}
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
      {gifts.length > 0 && (
        <section className="stack tight" aria-labelledby="gifts">
          <h2 id="gifts">Gifts</h2>
          <p className="label">
            A gift is not taxed for the giver (Nigeria Tax Act 2025 s.54). Coins you receive as a gift are not taxed when you get them either. Their cost to you is what the giver
            last paid in an arm's-length deal, or their market value on the day if that can't be found (s.36(2)), and that cost is used when you sell them.
          </p>
          <div className="tablewrap sticky-first">
            <table className="stackable">
              <thead><tr><th>Date</th><th>Gift</th><th className="r">Quantity</th><th className="r">Your cost</th></tr></thead>
              <tbody>
                {gifts.map((g) => (
                  <tr key={g.tx}>
                    <td className="num" data-label="Date">{formatDate(g.on)}{g.description && <div className="label">{g.description}</div>}</td>
                    <td data-label="Gift">{g.kind === "gift_in" ? "Received" : "Given away"}</td>
                    <td className="r num" data-label="Quantity">{trimUnits(g.units)} {g.asset}</td>
                    <td className="r num" data-label="Your cost">
                      {g.kind === "gift_out" ? <span className="label">Not taxed</span> : g.cost_usd ? usd(g.cost_usd) : <Chip t="bad">Cost needed</Chip>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {fees.length > 0 && (
        <section className="stack tight" aria-labelledby="fee-vat">
          <h2 id="fee-vat">VAT inside platform fees</h2>
          <p className="label">
            VAT at 7.5% is due on a platform's own fees, though not on the coins moved (NRS Circular 2026/21 paras 6.2 and 8.1). The rules don't say whether a fee shown to you includes that VAT,
            so Cee Ledger records only the VAT a platform's statement shows and never works it out.
          </p>
          <div className="tablewrap sticky-first">
            <table className="stackable">
              <thead><tr><th>Year</th><th className="r">Fees</th><th className="r">Total fees</th><th className="r">VAT shown</th><th className="r">Fees with no VAT figure</th></tr></thead>
              <tbody>
                {fees.map((f) => (
                  <tr key={f.year}>
                    <td data-label="Year"><b className="num">{f.year}</b></td>
                    <td className="r num" data-label="Fees">{f.fees}</td>
                    <td className="r num" data-label="Total fees">{usd(f.fees_usd)}</td>
                    <td className="r num" data-label="VAT shown">{usd(f.vat_usd)}</td>
                    <td className="r num" data-label="Fees with no VAT figure">{f.fees_without_vat_figure}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {fees.some((f) => f.fees_without_vat_figure > 0) && (
            <p className="label">For fees with no VAT figure, check the platform's statement to see whether it shows one.</p>
          )}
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
                <th className="r">1% withholding</th>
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
                    {saleMarks(d).filter((m) => m !== "Gift, not taxed").map((m) => <div key={m}><Chip t="info">{m}</Chip></div>)}
                    {d.platform && <div><span className="label">{d.platform.name}</span> <PlatformChip p={d.platform} note={false} /></div>}
                  </td>
                  <td className="r num" data-label="Quantity">{trimUnits(d.units)} {d.asset}</td>
                  <td className="r num" data-label="Proceeds">{d.gift ? <span className="label">Given away</span> : usd(d.proceeds_usd)}</td>
                  <td className="r num" data-label="Cost">{usd(d.cost_usd)}</td>
                  <td className="r num" data-label="Gain in dollars">{d.gift ? <span className="label">Not taxed</span> : usd(d.gain_usd)}</td>
                  <td className="r num" data-label="Official rate">{d.gift ? <span className="label">Not needed</span> : <>{naira(d.rate)}<div className="label">{officialSource(d)}</div></>}</td>
                  <td className="r num" data-label="Your rate">
                    {d.own_rate ? <>{naira(d.own_rate)}<div className="label">{OWN_SOURCE[d.own_rate_source ?? "record"]}</div>
                      {d.rate_gap_ngn && <div className="label">{gapShort(d.rate_gap_ngn)} vs official</div>}</> : <span className="label">Not on the record</span>}
                  </td>
                  <td className="r num" data-label="Gain in naira">{d.gift ? <Chip t="mute">Gift, not taxed</Chip> : <b>{naira(d.gain_ngn)}</b>}</td>
                  <td className="r num" data-label="1% withholding">
                    {d.expected_wht_ngn && d.expected_wht_ngn !== "0.00" ? <>
                      {naira(d.expected_wht_ngn)}
                      <div>{d.wht_receipt ? <Chip t="ok">Receipt held</Chip> : <Chip t="warn">No receipt</Chip>}</div>
                    </> : <span className="label">None</span>}
                  </td>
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
    </WithPane>
  );
}
