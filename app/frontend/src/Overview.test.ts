import { describe, expect, it } from "vitest";
import { bookSteps } from "./Overview";
import type { AccountRow, ProofRow, WorkspaceInfo } from "./types";

const info = (signoff: Partial<WorkspaceInfo["signoff"]> = {}): WorkspaceInfo => ({
  id: 1, name: "Ada Ventures", role: "owner", tax_id: "", taxpayer_type: "individual", method: "FIFO", method_locked: false, deduct_fees: false,
  carry_back_days: 0, first_dollar_year: 2026, other_income_ngn: "0.00", rules_reviewed: false, rulepack: "rules-1",
  signoff: { prepared_by: null, prepared_at: null, fingerprint: "", approved_by: null, approved_at: null, locked: false, ...signoff },
});
const bank = (rows: number): AccountRow => ({ id: 1, name: "GTBank", kind: "bank", opening_balance: "0.00", opening_as_of: null, archived: false, rows });
const proof = (state: "agrees" | "differs" | null, attested: ProofRow["attested"] = "none"): ProofRow => ({
  account: 1, name: "GTBank", attested,
  proof: state ? { opening: "0.00", money_in: "0.00", money_out: "0.00", expected: "0.00", statement: "0.00", difference: state === "agrees" ? "0.00" : "5.00", state } : undefined,
});

describe("bookSteps", () => {
  it("starts a new owner at adding a bank account", () => {
    const s = bookSteps({ role: "owner", info: info(), count: 0, blockers: 0, accounts: [], proof: [] });
    expect(s.map((x) => x.state)).toEqual(["todo", "done", "waiting", "todo"]);
    expect(s[0]!.action).toEqual({ href: "#settings/accounts", label: "Add a bank account" });
  });

  it("gives an accountant no import button, since only the owner imports", () => {
    const s = bookSteps({ role: "accountant", info: info(), count: 0, blockers: 0, accounts: [bank(0)], proof: [] });
    expect(s[0]!.action).toBeUndefined();
  });

  it("counts open items and holds sign-off while anything blocks", () => {
    const s = bookSteps({ role: "owner", info: info(), count: 4, blockers: 2, accounts: [bank(30)], proof: [proof(null)] });
    expect(s[0]!.state).toBe("done");
    expect(s[1]!.status).toBe("4 items open, 2 blocking the pack");
    expect(s[2]!.status).toBe("1 account not tested");
    expect(s[3]!.state).toBe("waiting");
  });

  it("asks the accountant to attest once every account agrees", () => {
    const s = bookSteps({ role: "accountant", info: info({ prepared_by: "ada" }), count: 0, blockers: 0, accounts: [bank(30)], proof: [proof("agrees")] });
    expect(s[2]!.state).toBe("todo");
    expect(s[2]!.status).toBe("0 of 1 account attested");
    expect(s[3]!.action?.label).toBe("Review and approve");
  });

  it("marks everything done once the pack is approved", () => {
    const s = bookSteps({ role: "owner", info: info({ prepared_by: "ada", approved_by: "tunde", locked: true }), count: 0, blockers: 0, accounts: [bank(30)], proof: [proof("agrees", "attested")] });
    expect(s.every((x) => x.state === "done")).toBe(true);
    expect(s[3]!.status).toContain("Approved by tunde");
  });
});
