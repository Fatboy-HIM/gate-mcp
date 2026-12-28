import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { AnimatePresence, animate, motion, useReducedMotion } from "motion/react";
import { Bar, BarChart, CartesianGrid, Cell, ComposedChart, Line, ReferenceArea, ReferenceLine, Tooltip, XAxis, YAxis } from "recharts";
import { naira, nairaCompact } from "./money";
import { useTheme } from "./theme";

/*
 * Charts (Recharts 3) and the small pieces around them.
 *
 * Rules every chart here keeps, from WCAG 2.1 and the dataviz checks used for this redesign:
 *  - Colours come from the CSS tokens at run time (getComputedStyle), so a change of theme repaints the chart. Every mark
 *    is at least 3:1 against the card in both themes (the table in styles.css).
 *  - Colour is never the only cue: each chart has a legend in words, a tooltip with labelled figures, and a
 *    "Show as table" switch that gives the exact numbers to everyone, screen-reader users included.
 *  - Recharts' accessibilityLayer is left on (its default): Tab into the chart and the arrow keys move between months.
 *  - One y-axis per chart, in naira, with short labels (₦1.2m). Exact figures, from the decimal strings, are in the
 *    tooltip and the table.
 *  - Bars are at most 24 px wide with 4 px rounded ends; lines are 2 px; markers carry a ring in the card colour.
 *  - The draw-in animation is 400 ms and is off when the device asks for reduced motion.
 */

export interface ChartColors { in: string; out: string; net: string; gain: string; loss: string; grid: string; axis: string; card: string; text: string; muted: string }

const VARS: Record<keyof ChartColors, string> = {
  in: "--chart-in", out: "--chart-out", net: "--chart-net", gain: "--chart-gain", loss: "--chart-loss",
  grid: "--chart-grid", axis: "--chart-axis", card: "--card", text: "--text", muted: "--muted",
};
/** Used where styles are not loaded (tests): the light theme's values. */
const FALLBACK: ChartColors = { in: "#b07c00", out: "#5b6b88", net: "#121417", gain: "#1f7a44", loss: "#b3362c", grid: "#e9ebee", axis: "#575d66", card: "#ffffff", text: "#121417", muted: "#575d66" };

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

/** The width of an element in CSS px, kept up to date as the window or pane changes size. */
export function useWidth<T extends HTMLElement>(fallback = 640) {
  const ref = useRef<T>(null);
  const [w, setW] = useState(fallback);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const read = () => { const x = el.clientWidth; if (x > 0) setW(x); };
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
      duration: 0.6, ease: [0.22, 1, 0.36, 1],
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

/**
 * A chart card: title, optional controls, the chart, and a "Show as table" switch whose table opens with a smooth
 * height change. The table is the accessible version of the chart.
 */
export function ChartCard({ title, sub, id, actions, legend, children, table, footer, className = "" }: {
  title: string; sub?: ReactNode; id: string; actions?: ReactNode; legend?: ReactNode; children: ReactNode; table: ReactNode; footer?: ReactNode; className?: string;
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
      {legend}
      <div className="chart-body">{children}</div>
      {footer}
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
    </section>
  );
}

function TipBox({ title, rows }: { title: string; rows: { label: string; value: string; color?: string; kind?: "bar" | "line" }[] }) {
  return (
    <div className="chart-tip">
      <b>{title}</b>
      {rows.map((r) => (
        <div key={r.label} className="tip-row">
          <span>{r.color && <span className={"key " + (r.kind ?? "bar")} style={{ ["--key" as string]: r.color }} aria-hidden="true" />}{r.label}</span>
          <span className="num">{r.value}</span>
        </div>
      ))}
    </div>
  );
}

const axisTick = (c: ChartColors) => ({ fill: c.axis, fontSize: 12, fontFamily: "inherit" });

export interface MonthPoint { month: string; money_in: string; money_out: string; net: string }

/**
 * Money in and out by month: a bar each for money in and money out, and a line for the net. Clicking a month, or picking
 * it with the keyboard in the controls beside the chart, selects it (`onSelect`).
 */
export function MoneyChart({ months, selected, onSelect, height = 260 }: { months: MonthPoint[]; selected: number | null; onSelect: (i: number) => void; height?: number }) {
  const c = useChartColors();
  const reduce = useReducedMotion();
  const [ref, width] = useWidth<HTMLDivElement>();
  const data = useMemo(() => months.map((m) => ({ label: monthLabel(m.month), month: m.month, in: toNum(m.money_in), out: toNum(m.money_out), net: toNum(m.net) })), [months]);
  const narrow = width < 480;
  return (
    <div ref={ref} className="chart-box" style={{ height }}>
      <ComposedChart
        width={width} height={height} data={data} margin={{ top: 8, right: 4, bottom: 0, left: 0 }} barGap={2} barCategoryGap={narrow ? "18%" : "28%"}
        accessibilityLayer title="Money in and out by month"
        onClick={(s) => { const i = Number(s?.activeIndex); if (Number.isInteger(i) && i >= 0) onSelect(i); }}
        style={{ cursor: "pointer" }}
      >
        <CartesianGrid vertical={false} stroke={c.grid} />
        <XAxis dataKey="label" tickLine={false} axisLine={{ stroke: c.grid }} tick={axisTick(c)} interval={narrow ? 1 : 0} tickMargin={8} />
        <YAxis tickFormatter={(v: number) => nairaCompact(v)} tickLine={false} axisLine={false} tick={axisTick(c)} width={narrow ? 48 : 60} tickCount={5} />
        <ReferenceLine y={0} stroke={c.grid} />
        {selected !== null && data[selected] && <ReferenceArea x1={data[selected]!.label} x2={data[selected]!.label} fill={c.grid} fillOpacity={0.8} stroke="none" />}
        <Tooltip
          cursor={{ fill: c.grid, fillOpacity: 0.6 }}
          content={({ active, label, payload }) => {
            if (!active || !payload?.length) return null;
            const p = payload[0]!.payload as (typeof data)[number];
            const m = months.find((x) => x.month === p.month)!;
            return <TipBox title={monthLabel(p.month, true) || String(label)} rows={[
              { label: "Money in", value: naira(m.money_in, 0), color: c.in },
              { label: "Money out", value: naira(m.money_out, 0), color: c.out },
              { label: "Net", value: naira(m.net, 0), color: c.net, kind: "line" },
            ]} />;
          }}
        />
        <Bar dataKey="in" name="Money in" fill={c.in} maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={!reduce} animationDuration={400} />
        <Bar dataKey="out" name="Money out" fill={c.out} maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={!reduce} animationDuration={400} />
        <Line dataKey="net" name="Net" type="monotone" stroke={c.net} strokeWidth={2} dot={{ r: 3.5, fill: c.net, stroke: c.card, strokeWidth: 2 }} activeDot={{ r: 5, fill: c.net, stroke: c.card, strokeWidth: 2 }} isAnimationActive={!reduce} animationDuration={400} />
      </ComposedChart>
    </div>
  );
}

/** Gain or loss per bar, green above the line and red below it, with the sign in every label so colour is never the only cue. */
export function GainBars({ points, title, height = 220, layout = "columns" }: { points: { label: string; long: string; value: string }[]; title: string; height?: number; layout?: "columns" | "rows" }) {
  const c = useChartColors();
  const reduce = useReducedMotion();
  const [ref, width] = useWidth<HTMLDivElement>();
  const data = useMemo(() => points.map((p) => ({ ...p, v: toNum(p.value) })), [points]);
  const rows = layout === "rows";
  const h = rows ? Math.max(120, data.length * 40 + 40) : height;
  const tip = ({ active, payload }: { active?: boolean; payload?: readonly { payload?: unknown }[] }) => {
    if (!active || !payload?.length) return null;
    const p = payload[0]!.payload as (typeof data)[number];
    return <TipBox title={p.long} rows={[{ label: p.v < 0 ? "Loss" : "Gain", value: signed(p.value), color: p.v < 0 ? c.loss : c.gain }]} />;
  };
  return (
    <div ref={ref} className="chart-box" style={{ height: h }}>
      <BarChart width={width} height={h} data={data} layout={rows ? "vertical" : "horizontal"} margin={{ top: 8, right: rows ? 16 : 4, bottom: 0, left: 0 }} accessibilityLayer title={title}>
        <CartesianGrid vertical={rows} horizontal={!rows} stroke={c.grid} />
        {rows ? <>
          <XAxis type="number" tickFormatter={(v: number) => nairaCompact(v)} tickLine={false} axisLine={false} tick={axisTick(c)} />
          <YAxis type="category" dataKey="label" tickLine={false} axisLine={false} tick={axisTick(c)} width={64} />
          <ReferenceLine x={0} stroke={c.axis} />
        </> : <>
          <XAxis dataKey="label" tickLine={false} axisLine={false} tick={axisTick(c)} interval={width < 480 ? 1 : 0} tickMargin={8} />
          <YAxis tickFormatter={(v: number) => nairaCompact(v)} tickLine={false} axisLine={false} tick={axisTick(c)} width={60} tickCount={5} />
          <ReferenceLine y={0} stroke={c.axis} />
        </>}
        <Tooltip cursor={{ fill: c.grid, fillOpacity: 0.6 }} content={tip} />
        <Bar dataKey="v" name="Gain or loss" maxBarSize={24} radius={rows ? [0, 4, 4, 0] : [4, 4, 0, 0]} isAnimationActive={!reduce} animationDuration={400}>
          {data.map((d) => <Cell key={d.label} fill={d.v < 0 ? c.loss : c.gain} />)}
        </Bar>
      </BarChart>
    </div>
  );
}

/** "+₦12,000" or "−₦3,400" from a signed decimal string, whole naira. */
export const signed = (v: string) => (v.startsWith("-") ? naira(v, 0) : `+${naira(v, 0)}`);
