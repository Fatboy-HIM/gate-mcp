import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SettingsWorkspace } from "./SettingsWorkspace";
import type { WorkspaceInfo } from "./types";

const info: WorkspaceInfo = {
  id: 1, name: "Ada Ventures", role: "owner", tax_id: "", taxpayer_type: "individual", method: "FIFO", method_locked: false, deduct_fees: false,
  carry_back_days: 0, first_dollar_year: 2026, other_income_ngn: "0.00", rules_reviewed: false, rulepack: "ng-pit-2026.12.28-proto",
  signoff: { prepared_by: null, prepared_at: null, fingerprint: "", approved_by: null, approved_at: null, locked: false },
  residence_state: "", tax_office: null, turnover_band: "", einvoicing_timing: null,
};
const source = "NRS public notice on e-invoicing roll-out, as summarised by KPMG Nigeria (Feb 2026); NTAA 2025 s.23";
export const reference = {
  platforms: [], sec_checked_on: "2026-12-28", states_checked_on: "2026-12-28",
  residence_rule: "Your return goes to the tax office of the state where you lived on 1 January of the tax year.",
  states: [
    { code: "LA", state: "Lagos", office: "Lagos State Internal Revenue Service (LIRS)", website: "https://lirs.net", confirmed: true },
    { code: "OY", state: "Oyo", office: "Oyo State Board of Internal Revenue", website: "", confirmed: false },
  ],
  einvoicing: {
    large: { band: "large", label: "Turnover above ₦5 billion", go_live: null, go_live_note: "Already live", enforcement: "April to June 2026", source, secondary: true },
    medium: { band: "medium", label: "Turnover ₦1 billion to ₦5 billion", go_live: "2026-07-01", go_live_note: "", enforcement: "January to March 2027", source, secondary: true },
    emerging: { band: "emerging", label: "Turnover below ₦1 billion", go_live: "2027-07-01", go_live_note: "", enforcement: "January to March 2028", source, secondary: true },
  },
};

function mock() {
  const patches: Record<string, unknown>[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === "PATCH") { patches.push(JSON.parse(String(init.body))); return new Response("{}", { status: 200 }); }
    if (url.endsWith("/reference/")) return new Response(JSON.stringify(reference), { status: 200 });
    return new Response(JSON.stringify({ count: 0, first: null, last: null, substitutes: 0, missing_weekdays: [] }), { status: 200 });
  }));
  return patches;
}
afterEach(() => vi.unstubAllGlobals());

describe("SettingsWorkspace: where you file", () => {
  it("names the tax office for the chosen state, and says when it has not been confirmed", async () => {
    mock();
    render(<SettingsWorkspace ws={1} info={info} toast={() => {}} onChanged={() => {}} />);
    const select = screen.getByLabelText("State where you lived on 1 January");
    await screen.findByRole("option", { name: "Oyo" });
    expect(screen.getByText(/where you lived on 1 January of the tax year/)).toBeInTheDocument();
    await userEvent.selectOptions(select, "OY");
    expect(screen.getByText("Oyo State Board of Internal Revenue")).toBeInTheDocument();
    expect(screen.getByText("Check this office's name and portal with the state before you file.")).toBeInTheDocument();
    await userEvent.selectOptions(select, "LA");
    expect(screen.getByRole("link", { name: "lirs.net" })).toHaveAttribute("href", "https://lirs.net");
    expect(screen.queryByText("Check this office's name and portal with the state before you file.")).toBeNull();
  });

  it("shows when e-invoicing applies to a turnover band, with its source, and saves both choices", async () => {
    const patches = mock();
    const toast = vi.fn();
    render(<SettingsWorkspace ws={1} info={info} toast={toast} onChanged={() => {}} />);
    await screen.findByRole("option", { name: "Turnover below ₦1 billion" });
    await userEvent.selectOptions(screen.getByLabelText("Turnover band (for businesses)"), "emerging");
    expect(screen.getByText("1 Jul 2027")).toBeInTheDocument();
    expect(screen.getByText(/Enforcement window: January to March 2028/)).toBeInTheDocument();
    expect(screen.getByText(`Source: ${source}. NRS's own notice was not found online, so confirm the date with your access point provider.`)).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Turnover band (for businesses)"), "large");
    expect(screen.getByText("Already live")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("State where you lived on 1 January"), "LA");
    await userEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(patches[0]).toMatchObject({ residence_state: "LA", turnover_band: "large" });
  });
});
