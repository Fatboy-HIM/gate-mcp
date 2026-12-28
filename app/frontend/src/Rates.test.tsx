import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Rates } from "./Rates";
import { ReauthProvider } from "./reauth";

const rates = { rows: [], missing: 0, table: { count: 10, first: "2026-11-02", last: "2026-11-30", latest: { on: "2026-11-30", rate: "1490.0000", source: "CBN" } } };
const summary = { layout: "NFEM page, NFEM rate", rows: 21, first: "2026-11-02", last: "2026-11-30", changes: ["2026-11-10"], new: 20,
  missing_weekdays: ["2026-11-27"], missing_note: "Weekdays with no rate. Check each against CBN's page.", saved: false };

function mock(opts: { reauthOnce?: boolean } = {}) {
  const uploads: FormData[] = [];
  let asked = false;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status });
    if (url.endsWith("/auth/reauth/")) return json({ ok: true });
    if (url.endsWith("/rates/file/")) {
      if (opts.reauthOnce && !asked) { asked = true; return json({ error: "For your protection, confirm your password to continue.", code: "reauth" }, 403); }
      const form = init!.body as FormData;
      uploads.push(form);
      return json({ ...summary, saved: form.get("preview") !== "true" });
    }
    if (url.endsWith("/rates/summary/")) return json({ count: 10, first: "2026-11-02", last: "2026-11-30", substitutes: 0, missing_weekdays: ["2026-10-01", "2026-11-26", "2026-11-27"] });
    return json(rates);
  }));
  return uploads;
}
afterEach(() => vi.unstubAllGlobals());

const file = () => new File(["Date,NFEM Rate (N/US$)\n30/11/2026,1490.00\n"], "rates.csv", { type: "text/csv" });

describe("Rates", () => {
  it("lists weekdays in the rate table that have no rate, most recent first", async () => {
    mock();
    render(<ReauthProvider><Rates ws={1} /></ReauthProvider>);
    expect(await screen.findByText("3 weekdays in the rate table with no rate")).toBeInTheDocument();
    expect(screen.getByText(/The most recent: 27 Nov 2026, 26 Nov 2026, 1 Oct 2026/)).toBeInTheDocument();
  });

  it("checks a CBN file first, shows what would change, then saves it on a second step", async () => {
    const uploads = mock({ reauthOnce: true });
    render(<ReauthProvider><Rates ws={1} /></ReauthProvider>);
    await userEvent.click(await screen.findByText("Upload CBN rates file"));
    await userEvent.upload(screen.getByLabelText("CBN rates file"), file());
    await userEvent.click(screen.getByRole("button", { name: "Check the file" }));
    // staff steps ask for the password again first
    await userEvent.type(await screen.findByLabelText("Password"), "secret");
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    expect(await screen.findByText("What this file would load")).toBeInTheDocument();
    expect(uploads[0]!.get("preview")).toBe("true");
    expect(screen.getByText("CBN NFEM page, NFEM rate")).toBeInTheDocument();
    expect(screen.getByText(/1: 10 Nov 2026/)).toBeInTheDocument();
    expect(screen.getByText(/1: 27 Nov 2026/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Save these rates" }));
    await waitFor(() => expect(uploads).toHaveLength(2));
    expect(uploads[1]!.get("preview")).toBeNull();
    expect(await screen.findByText("Rates saved")).toBeInTheDocument();
  });
});
