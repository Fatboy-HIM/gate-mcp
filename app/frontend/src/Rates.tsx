import { useState, type FormEvent } from "react";
import { api } from "./api";
import { naira } from "./money";
import { isCancelled, useReauth } from "./reauth";
import type { RateFileSummary, RatesResponse, RatesSummary } from "./types";
import { Callout, Card, Chip, Empty, Field, LoadError, Loading, formatDate, message, plural, useLoad } from "./ui";

const RECENT = 5;

/** Weekdays inside the loaded table that have no rate. Each may be a public holiday or a day nobody loaded. */
function MissingWeekdays() {
  const { data } = useLoad(() => api.get<RatesSummary>("/rates/summary/"), []);
  const days = data?.missing_weekdays ?? [];
  if (days.length === 0) return null;
  const recent = days.slice(-RECENT).reverse();
  return (
    <Callout tone="warn" title={`${plural(days.length, "weekday")} in the rate table with no rate`}>
      <p>
        The most recent: {recent.map(formatDate).join(", ")}. Some may be public holidays, when there is no trading. Any other day needs its rate loaded from CBN's figures.
        A day only stops a tax figure if your books need it, as the table below shows.
      </p>
    </Callout>
  );
}

const MAX_FILE = 2 * 1024 * 1024;

/**
 * Load the official rates from a CBN export (CSV or Excel). Staff only: the server refuses anyone else, and asks for the
 * password again before either step. The file is checked first, with nothing saved, so the person sees what would change.
 */
export function RateFileUpload({ onSaved }: { onSaved: () => void }) {
  const confirmed = useReauth();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<RateFileSummary | null>(null);
  const [saved, setSaved] = useState<RateFileSummary | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function send(check: boolean) {
    if (!file) return;
    setBusy(true);
    setErr(null);
    try {
      const r = await confirmed(() => {
        const form = new FormData();
        form.append("file", file);
        if (check) form.append("preview", "true");
        return api.upload<RateFileSummary>("/rates/file/", form);
      });
      if (check) setPreview(r);
      else { setSaved(r); setPreview(null); setFile(null); onSaved(); }
    } catch (x) {
      if (!isCancelled(x)) setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  function check(e: FormEvent) {
    e.preventDefault();
    void send(true);
  }

  const tooBig = file !== null && file.size > MAX_FILE;
  return (
    <form className="stack" onSubmit={check} noValidate>
      <p className="label">
        For Ceetrine staff. Export the rates from CBN's exchange rate page as CSV or Excel. The file is checked first and nothing is saved until you choose Save these rates.
        A day used by an approved, locked filing pack keeps its rate.
      </p>
      <Field label="CBN rates file" hint="CSV or .xlsx, up to 2 MB." error={tooBig ? "The file is larger than 2 MB. Export a shorter date range." : null}>
        {(p) => (
          <input {...p} className="field" type="file" accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            onChange={(e) => { setFile(e.target.files?.[0] ?? null); setPreview(null); setSaved(null); setErr(null); }} />
        )}
      </Field>
      <div className="row">
        <button className="btn" type="submit" disabled={busy || !file || tooBig}>{busy && !preview ? "Checking…" : "Check the file"}</button>
      </div>
      {preview && (
        <Card className="raised stack tight">
          <h3>What this file would load</h3>
          <dl className="dl">
            <div><dt>Layout</dt><dd>CBN {preview.layout}</dd></div>
            <div><dt>Rows</dt><dd className="num">{preview.rows}</dd></div>
            <div><dt>Dates</dt><dd>{formatDate(preview.first)} to {formatDate(preview.last)}</dd></div>
            <div><dt>New days</dt><dd className="num">{preview.new}</dd></div>
            <div><dt>Days whose rate changes</dt><dd>{preview.changes.length === 0 ? "None" : <>{preview.changes.length}: {preview.changes.map(formatDate).join(", ")}</>}</dd></div>
            <div><dt>Weekdays with no rate</dt><dd>{preview.missing_weekdays.length === 0 ? "None" : <>{preview.missing_weekdays.length}: {preview.missing_weekdays.map(formatDate).join(", ")}</>}</dd></div>
          </dl>
          {preview.missing_weekdays.length > 0 && <p className="label">{preview.missing_note}</p>}
          <div className="row">
            <button className="btn gold" type="button" disabled={busy} onClick={() => void send(false)}>{busy ? "Saving…" : "Save these rates"}</button>
            <button className="btn ghost" type="button" disabled={busy} onClick={() => setPreview(null)}>Cancel</button>
          </div>
        </Card>
      )}
      {saved && (
        <Callout tone="info" title="Rates saved" role="status">
          <p>{plural(saved.rows, "rate")} from {formatDate(saved.first)} to {formatDate(saved.last)} are loaded. {saved.new} new, {saved.changes.length} changed. Every change is recorded.</p>
        </Callout>
      )}
      {err && <Callout tone="danger" title="Not loaded" role="alert"><p>{err}</p></Callout>}
    </form>
  );
}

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
      <MissingWeekdays />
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
      <details className="card">
        <summary>Upload CBN rates file</summary>
        <RateFileUpload onSaved={reload} />
      </details>
    </>
  );
}
