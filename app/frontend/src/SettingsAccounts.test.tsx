import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SettingsAccounts } from "./SettingsAccounts";

const quidax = { key: "quidax", name: "Quidax", status: "registered", status_label: "Registered with SEC Nigeria", since: "2026-12-10", source: "SEC statement of 10 Dec 2026", checked_on: "2026-12-28" };
const binance = { key: "binance", name: "Binance", status: "not_registered", status_label: "Not registered with SEC Nigeria", since: "2023-07-28", source: "SEC warning of 28 Jul 2023", checked_on: "2026-12-28" };
const accounts = [
  { id: 7, name: "GTBank", kind: "bank", opening_balance: "0.00", opening_as_of: null, archived: false, rows: 0, platform: "", platform_status: null },
  { id: 8, name: "Main exchange", kind: "exchange", opening_balance: "0.00", opening_as_of: null, archived: false, rows: 3, platform: "binance", platform_status: binance },
];

function mock() {
  const sent: { method: string; body: Record<string, unknown> }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method && init.method !== "GET") { sent.push({ method: init.method, body: JSON.parse(String(init.body)) }); return new Response("{}", { status: 201 }); }
    if (url.endsWith("/reference/")) return new Response(JSON.stringify({ platforms: [quidax, binance], states: [], einvoicing: {} }), { status: 200 });
    return new Response(JSON.stringify(accounts), { status: 200 });
  }));
  return sent;
}
afterEach(() => vi.unstubAllGlobals());

describe("SettingsAccounts: exchange platforms", () => {
  it("shows each exchange's SEC status, its source and the date the list was checked", async () => {
    mock();
    render(<SettingsAccounts ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    const row = (await screen.findByText("Main exchange")).closest("tr")!;
    expect(within(row).getByText("Not SEC registered").className).toContain("bad");
    expect(within(row).getByText(/SEC warning of 28 Jul 2023. Checked on 28 Dec 2026./)).toBeInTheDocument();
    const bank = screen.getByText("GTBank").closest("tr")!;
    expect(within(bank).queryByText(/SEC/)).toBeNull();
  });

  it("offers a platform for an exchange but not for a bank account, and sends it", async () => {
    const sent = mock();
    render(<SettingsAccounts ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    await userEvent.click(await screen.findByRole("button", { name: "Add account" }));
    expect(screen.queryByLabelText("Platform")).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("Type"), "exchange");
    await userEvent.type(screen.getByLabelText("Name"), "Quidax account");
    await userEvent.selectOptions(screen.getByLabelText("Platform"), "quidax");
    expect(screen.getByText("SEC registered").className).toContain("ok");
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Add account" }));
    await waitFor(() => expect(sent[0]?.body).toMatchObject({ name: "Quidax account", kind: "exchange", platform: "quidax" }));
  });
});
