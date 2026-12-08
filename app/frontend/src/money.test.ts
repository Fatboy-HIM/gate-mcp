import { describe, expect, it } from "vitest";
import { fromMinor, naira, nairaMinor, sumMinor, toMinor, trimUnits, usd } from "./money";

describe("money", () => {
  it("formats naira with grouping and a true minus", () => {
    expect(naira("877250.00")).toBe("₦877,250.00");
    expect(naira("-1358.00")).toBe("−₦1,358.00");
    expect(naira("0.5")).toBe("₦0.50");
    expect(naira("1000000")).toBe("₦1,000,000.00");
  });
  it("rounds half away from zero, never through a float", () => {
    expect(naira("0.005")).toBe("₦0.01");
    expect(naira("-0.005")).toBe("−₦0.01");
    expect(naira("0.004999")).toBe("₦0.00");
    expect(naira("1.005")).toBe("₦1.01"); // a float would give 1.00
    expect(usd("313.333333333333333333333333333333")).toBe("$313.33");
    expect(usd("313.339999")).toBe("$313.34");
  });
  it("shows whole naira when asked", () => {
    expect(naira("546000.49", 0)).toBe("₦546,000");
    expect(naira("546000.50", 0)).toBe("₦546,001");
    expect(naira("-1621110.00", 0)).toBe("−₦1,621,110");
  });
  it("keeps exact minor units for very large amounts", () => {
    expect(toMinor("90071992547409.93")).toBe(9007199254740993n); // beyond 2^53 as a float
    expect(fromMinor(9007199254740993n)).toBe("90071992547409.93");
    expect(nairaMinor(-5n)).toBe("−₦0.05");
  });
  it("sums without drift", () => {
    expect(sumMinor(["0.10", "0.20"])).toBe(30n);
    expect(fromMinor(sumMinor(["546000.00", "398640.00", "329220.00"]))).toBe("1273860.00");
  });
  it("trims trailing zeros from quantities", () => {
    expect(trimUnits("0.010000000000")).toBe("0.01");
    expect(trimUnits("300.000000000000")).toBe("300");
    expect(trimUnits("5")).toBe("5");
  });
  it("rejects anything that is not a plain decimal string", () => {
    for (const bad of ["", "1e5", "NaN", "1,000.00", " 1", "1.", ".5", "--1"]) expect(() => toMinor(bad)).toThrow();
  });
});
