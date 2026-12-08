// Money handling without floats. The API sends every amount as a decimal string ("877250.00"); we keep it a
// string or a BigInt number of minor units and only format it for display.

const DEC = /^-?\d+(\.\d+)?$/;

export function assertDecimal(s: string): string {
  if (!DEC.test(s)) throw new Error(`not a decimal string: ${JSON.stringify(s)}`);
  return s;
}

/** Split into sign, whole digits and fraction digits. */
function parts(s: string): { neg: boolean; whole: string; frac: string } {
  assertDecimal(s);
  const neg = s.startsWith("-");
  const [w = "0", f = ""] = (neg ? s.slice(1) : s).split(".");
  return { neg, whole: w.replace(/^0+(?=\d)/, ""), frac: f };
}

const group = (digits: string) => digits.replace(/\B(?=(\d{3})+(?!\d))/g, ",");

/** Exact minor units (hundredths) rounded half away from zero, as a BigInt. */
export function toMinor(s: string): bigint {
  const { neg, whole, frac } = parts(s);
  const f3 = (frac + "000").slice(0, 3);
  let v = BigInt(whole) * 100n + BigInt(f3.slice(0, 2));
  if (Number(f3[2]) >= 5) v += 1n;
  return neg ? -v : v;
}

export function fromMinor(v: bigint): string {
  const neg = v < 0n;
  const a = neg ? -v : v;
  const s = a.toString().padStart(3, "0");
  return `${neg ? "-" : ""}${s.slice(0, -2)}.${s.slice(-2)}`;
}

export function sumMinor(values: string[]): bigint {
  return values.reduce((t, s) => t + toMinor(s), 0n);
}

/** ₦1,234.50. Negative amounts use a true minus sign. */
export function naira(s: string, decimals: 0 | 2 = 2): string {
  let v = toMinor(s);
  const neg = v < 0n;
  if (neg) v = -v;
  const [w = "0", f = "00"] = fromMinor(v).split(".");
  const sign = neg ? "−" : "";
  if (decimals === 0) {
    const whole = Number(f) >= 50 ? BigInt(w) + 1n : BigInt(w);
    return `${sign}₦${group(whole.toString())}`;
  }
  return `${sign}₦${group(w)}.${f}`;
}

export function nairaMinor(v: bigint, decimals: 0 | 2 = 2): string {
  return naira(fromMinor(v), decimals);
}

/** Drop trailing zeros from a quantity such as "0.010000000000" -> "0.01". */
export function trimUnits(s: string): string {
  assertDecimal(s);
  return s.includes(".") ? s.replace(/0+$/, "").replace(/\.$/, "") : s;
}

/** $1,313.33. Rounds half away from zero, like naira(). */
export function usd(s: string): string {
  let v = toMinor(s);
  const neg = v < 0n;
  if (neg) v = -v;
  const [w = "0", f = "00"] = fromMinor(v).split(".");
  return `${neg ? "−" : ""}$${group(w)}.${f}`;
}
