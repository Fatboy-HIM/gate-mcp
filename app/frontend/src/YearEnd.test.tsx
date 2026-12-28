import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { daysWords, defaultYear, YearEnd } from "./YearEnd";

const year = new Date().getMonth() < 3 ? new Date().getFullYear() - 1 : new Date().getFullYear();
const checklist = {
  year, deadline: `${year + 1}-03-31`, days_left: -12, late: true,
  deadline_note: "31 March is the date state tax offices announce; the Nigeria Tax Administration Act 2025 s.13 sets no day.",
  late_penalty: "₦100,000 for the first month late and ₦50,000 for each month after (NTAA 2025 s.101).",
  tax_office: { code: "OG", state: "Ogun", office: "Ogun State Internal Revenue Service", website: "", confirmed: false },
  residence_rule: "Your return goes to the tax office of the state where you lived on 1 January of the tax year.",
  ready: false, year_figures: null,
  items: [
    { key: "tax_id", title: "Tax ID entered", done: true, detail: "", why: "The return carries it.", count: null, severity: "done" },
    { key: "rates", title: "Official CBN rate for every trade date", done: false, detail: "2 dates have no official rate.", why: "Tax figures use the CBN rate.", count: 2, severity: "block" },
    { key: "wht", title: "A receipt for each 1% withheld", done: false, detail: "1 sales have no withholding receipt.", why: "Credited only with the receipt.", count: 1, severity: "warn" },
  ],
};
const sale = (id: string, tx: number, receipt: unknown = null) => ({
  id, tx, asset: "BTC", on: `${year}-11-10`, units: "0.010000000000", gross_ngn: "910000.00", expected_wht_ngn: "9100.00", description: "Sold on Quidax",
  wht_receipt: receipt, platform: { name: "Quidax", status: "registered", status_label: "Registered with SEC Nigeria", since: null, source: "SEC", checked_on: "2026-12-28" },
});
const receipt = { id: 3, tx: 6, receipt_number: "QX-77", receipt_date: `${year}-12-01`, payer_name: "Quidax", payer_tin: "1234", period: "", amount_ngn: "9100.00", remitted_on: null, kept_at: "", by: "ada", at: "" };
const wht = {
  blocked: false, rule: "Tax withheld is credited only when you hold the receipt for it.",
  rows: [sale("tx5", 5), sale("tx6", 6, receipt)],
  years: [{ year, expected_wht_ngn: "18200.00", claimable_wht_ngn: "9100.00", wht_missing_proof: 1, wht_check: null }],
};

function mock() {
  const calls: { method: string; url: string; body?: string }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ method, url, body: init?.body as string | undefined });
    if (method === "DELETE") return new Response(null, { status: 204 });
    if (method === "POST") return new Response(JSON.stringify(receipt), { status: 201 });
    if (url.includes("/filing-checklist/")) return new Response(JSON.stringify(checklist), { status: 200 });
    return new Response(JSON.stringify(wht), { status: 200 });
  }));
  return calls;
}
afterEach(() => vi.unstubAllGlobals());

describe("YearEnd", () => {
  it("picks last year until 1 April, then this year", () => {
    expect(defaultYear(new Date(2027, 2, 31))).toBe(2026);
    expect(defaultYear(new Date(2027, 3, 1))).toBe(2027);
    expect(daysWords(1)).toBe("1 day left");
    expect(daysWords(-12)).toBe("12 days late");
    expect(daysWords(0)).toBe("Due today");
  });

  it("shows the deadline as late, the unconfirmed tax office, and each item's state", async () => {
    const calls = mock();
    render(<YearEnd ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    expect(await screen.findByText("12 days late")).toBeInTheDocument();
    expect(calls.some((c) => c.url.endsWith(`/filing-checklist/?year=${year}`))).toBe(true);
    expect(screen.getByText(/Filing late costs ₦100,000 for the first month late/)).toBeInTheDocument();
    expect(screen.getByText("Ogun State Internal Revenue Service")).toBeInTheDocument();
    expect(screen.getByText("Check this office's name and portal with the state before you file.")).toBeInTheDocument();
    const rates = screen.getByText("Official CBN rate for every trade date").closest("li")!;
    expect(within(rates).getByText("To do")).toBeInTheDocument();
    expect(within(screen.getByText("Tax ID entered").closest("li")!).getByText("Done")).toBeInTheDocument();
    expect(within(screen.getByText("A receipt for each 1% withheld").closest("li")!).getByText("Warning")).toBeInTheDocument();
    expect(screen.getByText("Not ready yet")).toBeInTheDocument();
  });

  it("lets the owner add a receipt with every detail it shows", async () => {
    const calls = mock();
    const toast = vi.fn();
    render(<YearEnd ws={1} role="owner" toast={toast} onChanged={() => {}} />);
    await userEvent.click(await screen.findByRole("button", { name: /Add receipt for the sale/ }));
    expect(screen.getByLabelText("Platform name")).toHaveValue("Quidax");
    await userEvent.click(screen.getByRole("button", { name: "Save receipt" }));
    expect(screen.getByText("Enter the receipt number.")).toBeInTheDocument();
    expect(calls.filter((c) => c.method === "POST")).toHaveLength(0);
    await userEvent.type(screen.getByLabelText("Receipt number"), "QX-78");
    await userEvent.type(screen.getByLabelText("Receipt date"), `${year}-12-02`);
    await userEvent.type(screen.getByLabelText("Platform tax ID"), "TIN-9");
    await userEvent.type(screen.getByLabelText("Amount withheld (₦)"), "9,100");
    await userEvent.click(screen.getByRole("button", { name: "Save receipt" }));
    await waitFor(() => expect(toast).toHaveBeenCalled());
    const post = calls.find((c) => c.method === "POST")!;
    expect(post.url).toBe("/api/workspaces/1/wht/5/receipt/");
    expect(JSON.parse(post.body!)).toMatchObject({ receipt_number: "QX-78", payer_name: "Quidax", payer_tin: "TIN-9", amount_ngn: "9100", remitted_on: null });
  });

  it("asks before removing a receipt", async () => {
    const calls = mock();
    render(<YearEnd ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    await userEvent.click(await screen.findByRole("button", { name: /Remove receipt for the sale/ }));
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);
    expect(screen.getByRole("heading", { name: "Remove this receipt?" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove receipt" }));
    await waitFor(() => expect(calls.find((c) => c.method === "DELETE")?.url).toBe("/api/workspaces/1/wht/6/receipt/"));
  });

  it("shows an accountant the receipts without the buttons to change them", async () => {
    mock();
    render(<YearEnd ws={1} role="accountant" toast={() => {}} onChanged={() => {}} />);
    expect(await screen.findByText("QX-77", { exact: false })).toBeInTheDocument();
    expect(screen.getByText("No receipt")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Add receipt/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Remove receipt/ })).toBeNull();
    expect(screen.getByText(/Only the account owner adds or removes receipts/)).toBeInTheDocument();
  });
});
