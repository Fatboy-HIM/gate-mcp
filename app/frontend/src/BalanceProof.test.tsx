import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BalanceProof } from "./BalanceProof";
import type { ProofRow } from "./types";

const differs: ProofRow = {
  account: 4, name: "GTBank current", as_of: "2026-11-30", attested: "none",
  proof: { opening: "0.00", money_in: "500000.00", money_out: "120000.00", expected: "380000.00", statement: "375000.00", difference: "-5000.00", state: "differs" },
};

function mock(rows: ProofRow[]) {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(rows), { status: 200 })));
}
afterEach(() => vi.unstubAllGlobals());

describe("BalanceProof", () => {
  it("lets the owner record why a balance differs", async () => {
    mock([differs]);
    render(<BalanceProof ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    await userEvent.click(await screen.findByRole("button", { name: "Update statement or record a reason" }));
    expect(screen.getByRole("button", { name: "Record reason" })).toBeInTheDocument();
    expect(screen.getByLabelText("Reason for the difference")).toBeInTheDocument();
  });

  it("gives the accountant no reason form, since only the owner records why (the accountant attests)", async () => {
    mock([differs]);
    render(<BalanceProof ws={1} role="accountant" toast={() => {}} onChanged={() => {}} />);
    expect(await screen.findByText("The account owner records why this balance differs. You can attest the account once a reason is recorded.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /record a reason/i })).toBeNull();
    expect(screen.queryByRole("button", { name: "Record reason" })).toBeNull();
    expect(screen.queryByLabelText("Reason for the difference")).toBeNull();
    expect(screen.getByRole("button", { name: "Attest balances" })).toBeDisabled();
  });

  it("keeps the explanation in a supporting pane after the accounts", async () => {
    mock([differs]);
    render(<BalanceProof ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    const pane = await screen.findByRole("complementary", { name: "About balance proof" });
    expect(pane).toHaveTextContent("What this does not prove");
  });
});
