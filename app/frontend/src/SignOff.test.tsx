import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SignOff } from "./SignOff";
import type { WorkspaceInfo } from "./types";

const info = { id: 1, name: "W", role: "accountant", method: "FIFO", method_locked: false, deduct_fees: false, carry_back_days: 0, first_dollar_year: 2026, other_income_ngn: "0.00", rules_reviewed: true, rulepack: "rules-1" } as WorkspaceInfo;
afterEach(() => vi.unstubAllGlobals());

describe("SignOff", () => {
  it("names the buttons and toasts with the same verb", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ locked: true }), { status: 200 })));
    const toast = vi.fn();
    render(<SignOff ws={1} info={info} role="accountant" blockers={0} toast={toast} onChanged={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Approve pack" }));
    await waitFor(() => expect(toast).toHaveBeenCalledWith("Pack approved. The books are locked."));
  });

  it("stops the owner preparing a pack while items block it", () => {
    render(<SignOff ws={1} info={info} role="owner" blockers={2} toast={() => {}} onChanged={() => {}} />);
    expect(screen.getByRole("button", { name: "Prepare pack" })).toBeDisabled();
    expect(screen.getByText(/2 blocking items to clear first/)).toBeInTheDocument();
  });

  it("only offers the owner a request to reopen, not the reopen itself", () => {
    render(<SignOff ws={1} info={info} role="owner" blockers={0} toast={() => {}} onChanged={() => {}} />);
    expect(screen.getByRole("button", { name: "Ask the accountant to reopen" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reopen sign-off" })).toBeNull();
  });
});
