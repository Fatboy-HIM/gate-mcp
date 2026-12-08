import { api } from "./api";
import type { Gains as GainsData } from "./types";
import { naira, trimUnits, usd } from "./money";
import { Card, Chip, Empty, useLoad } from "./ui";

export function Gains({ ws }: { ws: number }) {
  const { data, error } = useLoad(() => api.get<GainsData>(`/workspaces/${ws}/gains/`), [ws]);
  if (error) return <Card><div role="alert">{error}</div></Card>;
  if (!data) return <Card>Working out the gains…</Card>;
  if (!data.years) {
    return (
      <Card>
        <h2>Gains cannot be worked out yet</h2>
        {data.missing_rates.length > 0 && <p>No CBN/NAFEM rate on file for: {data.missing_rates.join(", ")}. The app does not guess a rate.</p>}
        {data.problems.map((p) => <p key={p.tx}>{p.problem}</p>)}
      </Card>
    );
  }
  const gaps = (data.disposals ?? []).filter((d) => !d.complete);
  return (
    <>
      <div className="note">
        <b>Prototype rules, not tax advice.</b> Dollar-referenced method per NRS Information Circular 2026/21; method {data.method}. {data.warnings?.join(" ")}
      </div>
      {gaps.length > 0 && (
        <div className="note bad" role="alert">
          <b>{trimUnits(data.shortfall_units ?? "0")} units sold with no purchase on record.</b> The gain below leaves that part out and the filing pack is blocked until the purchase is added.
        </div>
      )}
      <Card>
        <h2>By year</h2>
        {data.years.length === 0 ? <Empty title="No disposals yet" /> : (
          <div className="tablewrap">
            <table>
              <thead><tr><th>Year</th><th className="r">Net gain</th><th className="r">Loss used</th><th className="r">Loss carried on</th><th className="r">Taxable gain</th><th className="r">Extra tax</th><th className="r">1% withholding</th><th className="r">Balance to pay</th></tr></thead>
              <tbody>
                {data.years.map((y) => (
                  <tr key={y.year}>
                    <td>{y.year} {y.before_start_year && <Chip t="warn">Before the start year</Chip>}</td>
                    <td className="r num">{naira(y.net_ngn)}</td><td className="r num">{naira(y.loss_used_ngn)}</td><td className="r num">{naira(y.loss_carried_ngn)}</td>
                    <td className="r num">{naira(y.taxable_gain_ngn)}</td><td className="r num">{naira(y.extra_tax_ngn)}</td>
                    <td className="r num">−{naira(y.expected_wht_ngn)}</td><td className="r num"><b>{naira(y.balance_ngn)}</b></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <Card>
        <h2>Each sale</h2>
        <div className="tablewrap">
          <table>
            <thead><tr><th>Sold</th><th className="r">Units</th><th className="r">Proceeds</th><th className="r">Cost</th><th className="r">Gain in USD</th><th className="r">Rate used</th><th className="r">Gain in naira</th></tr></thead>
            <tbody>
              {(data.disposals ?? []).map((d) => (
                <tr key={d.id}>
                  <td className="num">{d.on}</td><td className="r num">{trimUnits(d.units)} {d.asset}</td><td className="r num">{usd(d.proceeds_usd)}</td><td className="r num">{usd(d.cost_usd)}</td>
                  <td className="r num">{usd(d.gain_usd)}</td>
                  <td className="r num">{naira(d.rate)}{d.rate_carried && <div className="label">carried from {d.rate_date}</div>}</td>
                  <td className="r num"><b>{naira(d.gain_ngn)}</b></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <Card>
        <h2>Where each coin came from</h2>
        <div className="tablewrap">
          <table>
            <thead><tr><th>Lot</th><th className="r">Bought</th><th className="r">Cost</th><th className="r">Sold</th><th className="r">Still held</th><th>Sold on</th></tr></thead>
            <tbody>
              {(data.lineage ?? []).map((l) => (
                <tr key={l.lot}>
                  <td className="num"><b>{l.lot}</b> · {l.acquired}</td>
                  <td className="r num">{trimUnits(l.units)} {l.asset}</td><td className="r num">{usd(l.cost_usd)}</td>
                  <td className="r num">{trimUnits(l.sold)}</td><td className="r num">{trimUnits(l.remaining)}</td>
                  <td className="label">{l.used_by.length ? l.used_by.map((u) => `${u.on}: ${trimUnits(u.units)} (cost ${usd(u.cost_usd)})`).join("; ") : "Not sold yet"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  );
}
