import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { AnimatePresence, animate, motion, useReducedMotion } from "motion/react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ReferenceArea, ReferenceDot, ReferenceLine, Tooltip, XAxis, YAxis } from "recharts";
import { fromMinor, naira, nairaCompact, toMinor } from "./money";
import { useTheme } from "./theme";

/*
 * Charts (Recharts 3) and the small pieces around them.
 *
 * The method is the dataviz skill used for this redesign (form first, colour last, then mark specs, the hover layer and
 * accessibility), plus Stripe's chart layout pattern (docs.stripe.com/stripe-apps/patterns/chart-layout):
 *  - Every chart sits under its headline figure, so the answer comes before the trend, and in a fixed-height box, so the
 *    layout never shifts while data loads. Loading and empty states take the same height.
 *  - Colours come from the CSS tokens at run time (getComputedStyle), so a change of theme repaints the chart. Money in
 *    and money out were checked with the skill's validator against each theme's card (styles.css lists the results).
 *  - Colour is never the only cue: the headline and legend name every series, tooltips label every figure, and every
 *    chart has a "Show as table" switch with the exact numbers for everyone, screen-reader users included.
 *  - Recharts' accessibilityLayer is left on (its default): Tab into the chart and the arrow keys move between months.
 *  - One y-axis per chart, in naira, with short labels (₦1.2m); hairline solid grid; a firmer baseline at zero.
 *  - Columns at most 24 px wide, 4 px rounded at the data end and square at the baseline, 2 px apart; lines 2 px;
 *    markers at least 8 px across with a 2 px ring in the card colour; area fills a light wash of the line's colour.
 *  - Recharts' own animation is off. It restarts whenever the chart re-renders mid-way (a table opening, a resize, a
 *    tooltip) and could leave columns drawn at zero height. Columns grow in with a CSS animation instead (home.css,
 *    .chart-draw), played once when a chart appears (useDrawIn), never leaving a mark missing, and off under
 *    prefers-reduced-motion.
 */

export interface ChartColors { in: string; out: string; net: string; gain: string; loss: string; grid: string; base: string; axis: string; card: string; text: string; muted: string }

const VARS: Record<keyof ChartColors, string> = {
  in: "--chart-in", out: "--chart-out", net: "--chart-net", gain: "--chart-gain", loss: "--chart-loss",
  grid: "--chart-grid", base: "--chart-base", axis: "--chart-axis", card: "--card", text: "--text", muted: "--muted",
};
/** Used where styles are not loaded (tests): the light theme's values. */
const FALLBACK: ChartColors = { in: "#b07c00", out: "#4a6bb8", net: "#121417", gain: "#1f7a44", loss: "#b3362c", grid: "#e9ebee", base: "#c3c8ce", axis: "#575d66", card: "#ffffff", text: "#121417", muted: "#575d66" };

export function readChartColors(): ChartColors {
  if (typeof window === "undefined" || typeof getComputedStyle !== "function") return FALLBACK;
  const cs = getComputedStyle(document.documentElement);
  const out = { ...FALLBACK };
  (Object.keys(VARS) as (keyof ChartColors)[]).forEach((k) => {
    const v = cs.getPropertyValue(VARS[k]).trim();
    if (v) out[k] = v;
  });
  return out;
}

/** The chart colours for the theme on screen, read again whenever the theme changes. */
export function useChartColors(): ChartColors {
  const { theme } = useTheme();
  const [c, setC] = useState<ChartColors>(readChartColors);
  useEffect(() => { setC(readChartColors()); }, [theme]);
  return c;
}

/** The width of an element in CSS px, kept up to date as the window or pane changes size. A width of 0 is ignored. */
export function useWidth<T extends HTMLElement>(fallback = 640) {
  const ref = useRef<T>(null);
  const [w, setW] = useState(fallback);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const read = () => { const x = el.clientWidth; if (x > 0) setW((old) => (old === x ? old : x)); };
    read();
    if (typeof ResizeObserver === "function") {
      const ro = new ResizeObserver(read);
      ro.observe(el);
      return () => ro.disconnect();
    }
    window.addEventListener("resize", read);
    return () => window.removeEventListener("resize", read);
  }, []);
  return [ref, w] as const;
}

/** Width and height of an element, for a chart that fills the space its card is given. Zero sizes are ignored. */
export function useSize<T extends HTMLElement>(fallback: { w: number; h: number }) {
  const ref = useRef<T>(null);
  const [size, setSize] = useState(fallback);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const read = () => {
      const w = el.clientWidth, h = el.clientHeight;
      if (w > 0 && h > 0) setSize((old) => (old.w === w && old.h === h ? old : { w, h }));
    };
    read();
    if (typeof ResizeObserver === "function") {
      const ro = new ResizeObserver(read);
      ro.observe(el);
      return () => ro.disconnect();
    }
    window.addEventListener("resize", read);
    return () => window.removeEventListener("resize", read);
  }, []);
  return [ref, size] as const;
}

/**
 * True for the first moments after a chart appears (or `key` changes), so the CSS draw-in plays once. Recharts re-keys
 * columns when their position changes (a resize, a full-page screenshot), and a draw-in that played again then would
 * show empty columns for a moment; after this window a remounted column is simply drawn.
 */
export function useDrawIn(key: unknown, ms = 520) {
  const [on, setOn] = useState(true);
  useEffect(() => {
    setOn(true);
    const t = setTimeout(() => setOn(false), ms);
    return () => clearTimeout(t);
  }, [key, ms]);
  return on;
}

const toNum = (s: string | null | undefined) => {
  const n = Number(s ?? 0);
  return Number.isFinite(n) ? n : 0;
};

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MONTHS_LONG = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
/** "2026-03" becomes "Mar" (short) or "March 2026" (long). */
export function monthLabel(ym: string, long = false): string {
  const m = /^(\d{4})-(\d{2})/.exec(ym);
  if (!m) return ym;
  const i = Number(m[2]) - 1;
  return long ? `${MONTHS_LONG[i] ?? m[2]} ${m[1]}` : MONTHS[i] ?? m[2]!;
}

/** A number that counts up to its value when it first appears. The exact figure is what screen readers get. */
export function CountUp({ value, format, className }: { value: string; format: (s: string) => string; className?: string }) {
  const reduce = useReducedMotion();
  const target = toNum(value);
  const final = format(value);
  const [shown, setShown] = useState<string>(reduce ? final : format("0.00"));
  useEffect(() => {
    if (reduce || target === 0) { setShown(final); return; }
    const controls = animate(0, target, {
      duration: 0.4, ease: [0.22, 1, 0.36, 1],
      onUpdate: (v) => setShown(format(v.toFixed(2))),
      onComplete: () => setShown(final),
    });
    return () => controls.stop();
  }, [target, final, reduce]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <span className={className}>
      <span aria-hidden="true">{shown}</span>
      <span className="sr">{final}</span>
    </span>
  );
}

/** A legend in words, with a mark beside each name (a square for bars, a short line for a line). */
export function Legend({ items }: { items: { label: string; color: string; kind?: "bar" | "line" | "stripe" }[] }) {
  return (
    <ul className="chart-legend" aria-label="Legend">
      {items.map((i) => (
        <li key={i.label}>
          <span className={"key " + (i.kind ?? "bar")} style={{ ["--key" as string]: i.color }} aria-hidden="true" />
          {i.label}
        </li>
      ))}
    </ul>
  );
}

/** The figures above a chart (Stripe: the headline before the trend). A key beside a label makes it the legend too. */
export function Headline({ items, label }: { items: { label: string; value: string; color?: string; kind?: "bar" | "line"; tone?: "neg" | "pos" }[]; label?: string }) {
  return (
    <dl className="headline" aria-label={label}>
      {items.map((i) => (
        <div key={i.label} className="headline-item">
          <dt>{i.color && <span className={"key " + (i.kind ?? "bar")} style={{ ["--key" as string]: i.color }} aria-hidden="true" />}{i.label}</dt>
          <dd className={i.tone ?? undefined}>{i.value}</dd>
        </div>
      ))}
    </dl>
  );
}

/**
 * A chart card: title and controls, then the headline figures, the chart in a fixed-height box, and a "Show as table"
 * switch whose table opens with a smooth height change. The table is the accessible version of the chart.
 */
export function ChartCard({ title, sub, id, actions, headline, legend, children, table, footer, className = "" }: {
  title: string; sub?: ReactNode; id: string; actions?: ReactNode; headline?: ReactNode; legend?: ReactNode; children: ReactNode; table?: ReactNode; footer?: ReactNode; className?: string;
}) {
  const [open, setOpen] = useState(false);
  const reduce = useReducedMotion();
  const tid = useId();
  return (
    <section className={("card chart-card " + className).trim()} aria-labelledby={id}>
      <div className="chart-head">
        <div className="chart-title">
          <h2 id={id}>{title}</h2>
          {sub && <p className="label">{sub}</p>}
        </div>
        {actions && <div className="chart-actions">{actions}</div>}
      </div>
      {headline}
      {legend}
      <div className="chart-body">{children}</div>
      {footer}
      {table && (
        <>
          <div className="chart-foot">
            <button type="button" className="btn ghost sm" aria-expanded={open} aria-controls={tid} onClick={() => setOpen((o) => !o)}>
              {open ? "Hide the table" : "Show as table"}
            </button>
          </div>
          <AnimatePresence initial={false}>
            {open && (
              <motion.div id={tid} key="t" className="chart-table" initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: reduce ? 0 : 0.24, ease: [0.22, 1, 0.36, 1] }}>
                {table}
              </motion.div>
            )}
          </AnimatePresence>
        </>
      )}
    </section>
  );
}

/** A segmented control: one choice pressed at a time. */
export function Segmented<T extends string>({ value, options, onChange, label }: { value: T; options: { value: T; label: string }[]; onChange: (v: T) => void; label: string }) {
  return (
    <div className="seg seg-sm" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={value === o.value} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}

function TipBox({ title, rows }: { title: string; rows: { label: string; value: string; color?: string; kind?: "bar" | "line" }[] }) {
  return (
    <div className="chart-tip">
      <b>{title}</b>
      {rows.map((r) => (
        <div key={r.label} className="tip-row">
          <span>{r.color && <span className={"key " + (r.kind ?? "line")} style={{ ["--key" as string]: r.color }} aria-hidden="true" />}{r.label}</span>
          <span className="num">{r.value}</span>
        </div>
      ))}
    </div>
  );
}

const axisTick = (c: ChartColors) => ({ fill: c.axis, fontSize: 12, fontFamily: "inherit" });

export interface MonthPoint { month: string; money_in: string; money_out: string; net: string }

/**
 * The running total of money in less money out, month by month, as exact decimal strings (summed in minor units, never
 * floating point). This is the "is cash building or eroding" view that Xero users ask for beside the in-and-out bars.
 */
export function runningTotal(months: MonthPoint[]): { month: string; total: string }[] {
  let t = 0n;
  return months.map((m) => {
    t += toMinor(m.money_in) - toMinor(m.money_out);
    return { month: m.month, total: fromMinor(t) };
  });
}

/** A nonzero column is never drawn shorter than 2 px, so a small amount next to a large one still shows. */
const minVisible = (v: number | null | undefined) => (v ? 2 : 0);

export type CashFlowMode = "bars" | "total";

/**
 * Cash flow by month, in one of two forms:
 *  - "bars": money in and money out side by side for each month (Xero's Cash in and out), one axis, no net line on top.
 *  - "total": the running total of money in less money out as a single area (Koinly leads with a value-over-time area;
 *    Xero users ask for this net trend). Monotone interpolation, which never overshoots the data.
 * Clicking a month selects it (`onSelect`); clicking it again goes back to the whole year.
 */
export function CashFlowChart({ months, mode, selected, onSelect, height }: { months: MonthPoint[]; mode: CashFlowMode; selected: number | null; onSelect: (i: number | null) => void; height?: number }) {
  const c = useChartColors();
  const [ref, size] = useSize<HTMLDivElement>({ w: 640, h: 300 });
  const width = size.w;
  const narrow = width < 480;
  // At least 220 px (phone) or 300 px, and up to 360 px when the card beside it makes the row taller, so little space is
  // left dead while the chart stays within Stripe's featured-chart height.
  const min = height ?? (narrow ? 220 : 300);
  const h = Math.min(Math.max(min, size.h), Math.max(min, 360));
  const drawing = useDrawIn(mode);
  const running = useMemo(() => runningTotal(months), [months]);
  const data = useMemo(() => months.map((m, i) => ({
    label: monthLabel(m.month), month: m.month, in: toNum(m.money_in), out: toNum(m.money_out), net: toNum(m.net), total: toNum(running[i]?.total),
  })), [months, running]);
  const sel = selected !== null && data[selected] ? data[selected]! : null;
  const click = (s: { activeIndex?: unknown } | null | undefined) => {
    const i = Number(s?.activeIndex);
    if (Number.isInteger(i) && i >= 0) onSelect(i === selected ? null : i);
  };
  const common = {
    width, height: h, data, margin: { top: 12, right: mode === "total" ? 12 : 4, bottom: 0, left: 0 },
    accessibilityLayer: true, onClick: click, style: { cursor: "pointer" },
  };
  const yAxis = <YAxis tickFormatter={(v: number) => nairaCompact(v)} tickLine={false} axisLine={false} tick={axisTick(c)} width={narrow ? 46 : 58} tickCount={5} />;
  const xAxis = <XAxis dataKey="label" tickLine={false} axisLine={false} tick={axisTick(c)} interval={narrow ? 1 : 0} tickMargin={8} />;
  const band = sel && <ReferenceArea x1={sel.label} x2={sel.label} fill={c.grid} fillOpacity={0.7} stroke="none" ifOverflow="hidden" />;
  return (
    <div ref={ref} className={"chart-box chart-fill" + (drawing ? " chart-draw" : "") + (mode === "total" ? " is-area" : "")} style={{ minHeight: min }} data-mode={mode}>
      <div className="chart-abs">
      {mode === "bars" ? (
        <BarChart {...common} title="Money in and money out by month" barGap={2} barCategoryGap={narrow ? "16%" : "26%"}>
          <CartesianGrid vertical={false} stroke={c.grid} />
          {xAxis}{yAxis}
          {band}
          <ReferenceLine y={0} stroke={c.base} />
          <Tooltip
            cursor={{ fill: c.grid, fillOpacity: 0.5 }}
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const p = payload[0]!.payload as (typeof data)[number];
              const m = months.find((x) => x.month === p.month)!;
              return <TipBox title={monthLabel(p.month, true)} rows={[
                { label: "Money in", value: naira(m.money_in, 0), color: c.in, kind: "bar" },
                { label: "Money out", value: naira(m.money_out, 0), color: c.out, kind: "bar" },
                { label: "Net", value: naira(m.net, 0) },
              ]} />;
            }}
          />
          <Bar dataKey="in" name="Money in" fill={c.in} maxBarSize={24} radius={[4, 4, 0, 0]} minPointSize={minVisible} isAnimationActive={false}>
            {data.map((d, i) => <Cell key={d.month} fillOpacity={sel && i !== selected ? 0.45 : 1} />)}
          </Bar>
          <Bar dataKey="out" name="Money out" fill={c.out} maxBarSize={24} radius={[4, 4, 0, 0]} minPointSize={minVisible} isAnimationActive={false}>
            {data.map((d, i) => <Cell key={d.month} fillOpacity={sel && i !== selected ? 0.45 : 1} />)}
          </Bar>
        </BarChart>
      ) : (
        <AreaChart {...common} title="Running total of money in less money out">
          <defs>
            <linearGradient id="cf-wash" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={c.net} stopOpacity={0.14} />
              <stop offset="100%" stopColor={c.net} stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <CartesianGrid vertical={false} stroke={c.grid} />
          {xAxis}{yAxis}
          {band}
          <ReferenceLine y={0} stroke={c.base} />
          <Tooltip
            cursor={{ stroke: c.axis, strokeWidth: 1 }}
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const p = payload[0]!.payload as (typeof data)[number];
              const i = months.findIndex((x) => x.month === p.month);
              return <TipBox title={`By the end of ${monthLabel(p.month, true)}`} rows={[
                { label: "Running total", value: naira(running[i]!.total, 0), color: c.net, kind: "line" },
                { label: "Net that month", value: naira(months[i]!.net, 0) },
              ]} />;
            }}
          />
          <Area type="monotone" dataKey="total" name="Running total" stroke={c.net} strokeWidth={2} fill="url(#cf-wash)" baseValue={0}
            dot={false} activeDot={{ r: 5, fill: c.net, stroke: c.card, strokeWidth: 2 }} isAnimationActive={false} strokeLinejoin="round" strokeLinecap="round" />
          {data.length > 0 && <ReferenceDot x={data[data.length - 1]!.label} y={data[data.length - 1]!.total} r={4} fill={c.net} stroke={c.card} strokeWidth={2} />}
          {sel && <ReferenceDot x={sel.label} y={sel.total} r={5} fill={c.card} stroke={c.net} strokeWidth={2} />}
        </AreaChart>
      )}
      </div>
    </div>
  );
}

/**
 * Gain or loss per month: columns above the zero line for gains and below it for losses, in the gain and loss colours,
 * with the sign in every label so colour is never the only cue.
 */
export function GainBars({ points, title, height, layout = "columns" }: { points: { label: string; long: string; value: string }[]; title: string; height?: number; layout?: "columns" | "rows" }) {
  const c = useChartColors();
  const [ref, width] = useWidth<HTMLDivElement>();
  const data = useMemo(() => points.map((p) => ({ ...p, v: toNum(p.value) })), [points]);
  const rows = layout === "rows";
  const h = height ?? (rows ? Math.max(200, data.length * 40 + 40) : width < 480 ? 200 : 240);
  const drawing = useDrawIn(layout);
  const tip = ({ active, payload }: { active?: boolean; payload?: readonly { payload?: unknown }[] }) => {
    if (!active || !payload?.length) return null;
    const p = payload[0]!.payload as (typeof data)[number];
    return <TipBox title={p.long} rows={[{ label: p.v < 0 ? "Loss" : "Gain", value: signed(p.value), color: p.v < 0 ? c.loss : c.gain, kind: "bar" }]} />;
  };
  return (
    <div ref={ref} className={"chart-box" + (drawing ? " chart-draw" : "")} style={{ height: h }}>
      <BarChart width={width} height={h} data={data} layout={rows ? "vertical" : "horizontal"} margin={{ top: 12, right: rows ? 16 : 4, bottom: 0, left: 0 }} accessibilityLayer title={title} barCategoryGap={rows ? "30%" : "26%"}>
        <CartesianGrid vertical={rows} horizontal={!rows} stroke={c.grid} />
        {rows ? <>
          <XAxis type="number" tickFormatter={(v: number) => nairaCompact(v)} tickLine={false} axisLine={false} tick={axisTick(c)} />
          <YAxis type="category" dataKey="label" tickLine={false} axisLine={false} tick={axisTick(c)} width={64} />
        </> : <>
          <XAxis dataKey="label" tickLine={false} axisLine={false} tick={axisTick(c)} interval={width < 480 ? 1 : 0} tickMargin={8} />
          <YAxis tickFormatter={(v: number) => nairaCompact(v)} tickLine={false} axisLine={false} tick={axisTick(c)} width={60} tickCount={5} />
        </>}
        <Tooltip cursor={{ fill: c.grid, fillOpacity: 0.5 }} content={tip} />
        <Bar dataKey="v" name="Gain or loss" maxBarSize={24} radius={rows ? [0, 4, 4, 0] : [4, 4, 0, 0]} minPointSize={minVisible} isAnimationActive={false}>
          {data.map((d) => <Cell key={d.label} fill={d.v < 0 ? c.loss : c.gain} className={d.v < 0 ? "neg" : undefined} />)}
        </Bar>
        {rows ? <ReferenceLine x={0} stroke={c.base} /> : <ReferenceLine y={0} stroke={c.base} />}
      </BarChart>
    </div>
  );
}

/**
 * Points for a sparkline: x evenly spaced across `w`, y scaled between the series' own lowest and highest value inside
 * `h` less `pad` on each side (a flat series sits in the middle). Shape only: a sparkline has no axis.
 */
export function sparkPoints(values: number[], w: number, h: number, pad = 4): [number, number][] {
  if (values.length === 0) return [];
  const lo = Math.min(...values), hi = Math.max(...values);
  const span = hi - lo;
  const step = values.length > 1 ? (w - pad * 2) / (values.length - 1) : 0;
  return values.map((v, i) => [
    Math.round((pad + i * step) * 100) / 100,
    Math.round((span === 0 ? h / 2 : pad + (1 - (v - lo) / span) * (h - pad * 2)) * 100) / 100,
  ]);
}

/**
 * A small line with no axes under a figure (Stripe's sparkline pattern): it shows the direction of the months only, so it
 * is hidden from screen readers, and the figure above it stays the answer. The last month ends in a marker.
 */
export function Sparkline({ values, color, height = 32 }: { values: number[]; color: string; height?: number }) {
  const [ref, width] = useWidth<HTMLDivElement>(160);
  const c = useChartColors();
  const pts = sparkPoints(values, width, height);
  if (pts.length < 2) return <div ref={ref} className="spark" style={{ height }} aria-hidden="true" />;
  const d = pts.map(([x, y], i) => `${i ? "L" : "M"}${x},${y}`).join(" ");
  const last = pts[pts.length - 1]!;
  return (
    <div ref={ref} className="spark" style={{ height }} aria-hidden="true">
      <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} focusable="false">
        <path d={`${d} L${last[0]},${height} L${pts[0]![0]},${height} Z`} fill={color} fillOpacity={0.08} stroke="none" />
        <path d={d} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        <circle cx={last[0]} cy={last[1]} r={4} fill={color} stroke={c.card} strokeWidth={2} />
      </svg>
    </div>
  );
}

/** "+₦12,000" or "−₦3,400" from a signed decimal string, whole naira. */
export const signed = (v: string) => (v.startsWith("-") ? naira(v, 0) : `+${naira(v, 0)}`);
