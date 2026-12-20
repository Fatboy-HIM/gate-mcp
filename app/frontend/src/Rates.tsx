import { api } from "./api";
import { naira } from "./money";
import type { RatesResponse } from "./types";
import { Callout, Card, Chip, Empty, LoadError, Loading, formatDate, plural, useLoad } from "./ui";

/** Every date the books need a dollar rate for: the official CBN rate on file (or that it is missing) and the rate your own records show. */
export function Rates({ ws }: { ws: number }) {
  const { data, error, reload } = useLoad(() => api.get<RatesResponse>(`/workspaces/${ws}/rates/`), [ws]);
  if (error) return <LoadError what="Exchange rates" error={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading exchange rates" rows={4} />;
  const t = data.table;
  return (
    <>
      <p className="lede">
        Money in dollars has to be turned into naira twice: once to show what really happened, and once for tax. Cee Ledger keeps both rates and shows where each came from.
      </p>
      <section className="grid3" aria-label="Rates on file">
        <Card className="stat tight">
          <span className="label">Latest official rate</span>
          <span className="big num">{t.latest ? naira(t.latest.rate) : "None yet"}</span>
          {t.latest && <span className="label">per US dollar, {formatDate(t.latest.on)}</span>}
        </Card>
        <Card className="stat tight">
          <span className="label">Official rates on file</span>
          <span className="big num">{t.count.toLocaleString("en-NG")}</span>
          {t.first && t.last && <span className="label">{formatDate(t.first)} to {formatDate(t.last)}</span>}
        </Card>
        <Card className={"stat tight" + (data.missing ? " raised" : "")}>
          <span className="label">Days still missing a rate</span>
          <span className="big num">{data.missing}</span>
          <span className="label">{data.missing ? "Tax figures wait for these" : "Every day your books need is covered"}</span>
        </Card>
      </section>
      <Card className="tight">
        <dl className="rate-pair">
          <div>
            <dt><Chip t="info">Official rate</Chip></dt>
            <dd>
              The Central Bank of Nigeria publishes one rate a day for the official market, the Nigerian Foreign Exchange Market (NFEM, which NRS Circular 2026/21 calls NAFEM).
              CBN describes it as a volume-weighted average that "stands as the official exchange rate for the day". Tax figures must use it.
              CBN offers no data feed, so Ceetrine support loads the published figures, and a stand-in is always marked as one.
            </dd>
          </div>
          <div>
            <dt><Chip t="gold">Your rate</Chip></dt>
            <dd>
              The rate on your own papers: what your bank gave you when it converted dollars, or the price per coin on a stablecoin trade.
              Add it when you record a transaction. It shows what you really received, and the difference from the official rate is reported, but it never changes your tax.
            </dd>
          </div>
        </dl>
      </Card>
      {data.missing > 0 && (
        <Callout tone="danger" title={`${plural(data.missing, "day")} without an official rate`}>
          <p>Tax figures for these days cannot be worked out, and Cee Ledger does not guess a rate. Ask Ceetrine support to load them from CBN's published figures.</p>
        </Callout>
      )}
      <section className="stack tight" aria-labelledby="rate-days">
        <h2 id="rate-days">Days your books use</h2>
        {data.rows.length === 0 ? (
          <Empty title="No dollar amounts yet" action={<a className="btn" href="#add">Add a transaction</a>}>
            When you record a purchase or sale in dollars or crypto, or a payment with a rate on it, the day appears here with both rates.
          </Empty>
        ) : (
          <div className="tablewrap sticky-first">
            <table className="stackable">
              <thead>
                <tr><th>Day</th><th className="r">Official rate (₦ per $)</th><th>Source</th><th className="r">Your rate (₦ per $)</th><th>From</th></tr>
              </thead>
              <tbody>
                {data.rows.map((r) => (
                  <tr key={r.on}>
                    <td className="num" data-label="Day"><b>{formatDate(r.on)}</b>{!r.needed && <div className="label">Not needed for tax</div>}</td>
                    <td className="r num" data-label="Official rate">
                      {r.official ? naira(r.official.rate) : r.needed ? <Chip t="bad">Missing</Chip> : <span className="label">Not needed</span>}
                    </td>
                    <td data-label="Source" className="label">
                      {r.official ? <>
                        {r.official.substitute ? <Chip t="warn">Substitute</Chip> : null} {r.official.source || "Official table"}
                        {r.official.carried && <div>Last published rate, from {formatDate(r.official.on)}</div>}
                      </> : "—"}
                    </td>
                    <td className="r num" data-label="Your rate">
                      {r.own.length === 0 ? <span className="label">Not on your records</span> : r.own.map((o) => (
                        <div key={o.tx}>
                          {naira(o.rate)}
                          {o.gap_per_usd && <div className="label">{o.gap_per_usd.startsWith("-") ? `${naira(o.gap_per_usd.slice(1))} below` : `${naira(o.gap_per_usd)} above`} official</div>}
                        </div>
                      ))}
                    </td>
                    <td data-label="From" className="label">
                      {r.own.map((o) => <div key={o.tx}>{o.description} · {o.account}<br />{o.source === "stablecoin" ? "Trade price, one stablecoin taken as one dollar" : "Typed from your record"}</div>)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
