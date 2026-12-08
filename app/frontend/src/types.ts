export type Role = "owner" | "accountant";

export interface Me { username: string; workspaces: { id: number; name: string; role: Role }[] }

export interface WorkspaceInfo {
  id: number; name: string; role: Role; method: "FIFO" | "WAC"; method_locked: boolean; deduct_fees: boolean;
  carry_back_days: number; first_dollar_year: number; other_income_ngn: string; rules_reviewed: boolean; rulepack: string;
}

export type ReviewType = "sale" | "debit" | "rate" | "basis" | "balance" | "rules";

export interface ReviewItem {
  id: string; type: ReviewType; severity: "BLOCK" | "WARN"; tx: number | null; stake: string | null;
  when: string | null; title: string; description: string;
}
export interface ReviewResponse { items: ReviewItem[]; total_stake_ngn: string }

export interface BatchResult { linked: number; left_for_review: number[]; unknown_ids: number[] }

export interface DisposalRow {
  id: string; asset: string; on: string; units: string; rate: string; rate_date: string; rate_carried: boolean;
  proceeds_usd: string; cost_usd: string; gain_usd: string; gain_ngn: string; gross_ngn: string; shortfall_units: string; complete: boolean;
  uses: { lot_id: string; units: string; cost_usd: string }[];
}
export interface LotRow {
  lot: string; asset: string; acquired: string; origin: string; units: string; cost_usd: string; sold: string; remaining: string;
  used_by: { sale: string; on: string; units: string; cost_usd: string }[];
}
export interface YearRow {
  year: number; gains_ngn: string; losses_ngn: string; net_ngn: string; disposals: number; loss_used_ngn: string; loss_added_ngn: string;
  loss_carried_ngn: string; taxable_gain_ngn: string; tax_with_gain_ngn: string; tax_without_gain_ngn: string; extra_tax_ngn: string;
  expected_wht_ngn: string; balance_ngn: string; before_start_year: boolean;
}
export interface Gains {
  method: string; blocked: boolean; missing_rates: string[]; problems: { tx: number; problem: string }[]; rulepack: string;
  disposals?: DisposalRow[]; lineage?: LotRow[]; years?: YearRow[]; shortfall_units?: string; warnings?: string[]; first_dollar_year: number;
}

export interface ProofRow {
  account: number; name: string; state?: "no_statement"; as_of?: string; opening_as_of?: string; signature?: string;
  proof?: { opening: string; money_in: string; money_out: string; expected: string; statement: string; difference: string; state: "agrees" | "explained" | "differs" };
  reason?: { reason: string; note: string; difference: string; by: string } | null;
  attested?: "none" | "attested" | "stale"; attested_by?: string | null;
}

export interface AuditResponse {
  verify: { intact: boolean; entries: number; first_bad_seq: number | null };
  entries: { seq: number; ts: string; actor: string; action: string; hash: string }[];
}
