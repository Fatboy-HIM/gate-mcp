export type Role = "owner" | "accountant";

export type SetupStep = "email" | "mfa" | "phone";

export interface PendingInvitation { id: number; workspace: string; from: string; access_ends: string | null; expires_at: string }
/**
 * Who the books are for, chosen by the owner. Display only: it orders and words the suggested next steps and never
 * changes a tax figure or hides a page. "" means not chosen yet.
 */
export type Profile = "" | "personal" | "freelancer" | "trader" | "business" | "multicurrency";
export interface WorkspaceRef { id: number; name: string; role: Role; profile?: Profile }
export interface Me { username: string; setup_needed: SetupStep[]; workspaces: WorkspaceRef[]; invitations?: PendingInvitation[] }
export interface SentInvitation { id: number; email: string; masked_email: string; access_ends: string | null; created_at: string; expires_at: string; status: string }

export interface LoginResult { step: "done" | "code"; username?: string }

export interface SecurityEvent { kind: string; at: string; ip: string | null; agent: string }
export interface SecurityStatus {
  email: { address: string; verified: boolean };
  phone: { number: string; verified: boolean; available: boolean };
  mfa: { enabled: boolean; recovery_left: number };
  required: { email: boolean; phone: boolean; mfa: boolean };
  missing: SetupStep[];
  password_changed_at: string | null;
  events: SecurityEvent[];
}
export interface MfaStart { secret: string; uri: string; qr_svg: string }

export interface TeamMember { id: number; username: string; email: string; role: Role; access_ends: string | null; revoked: boolean }
/** SEC Nigeria's status for an exchange or wallet provider, as Cee Ledger's reference list recorded it on checked_on. */
export type SecStatus = "registered" | "approval_in_principle" | "not_registered" | "not_found";
export interface PlatformStatus { key?: string; name: string; status: SecStatus; status_label: string; since: string | null; source: string; checked_on: string }
export interface AccountRow {
  id: number; name: string; kind: "bank" | "exchange" | "wallet"; opening_balance: string; opening_as_of: string | null; archived: boolean; rows: number;
  /** Which exchange or wallet provider this is, a key from the reference list. Never set on a bank account. */
  platform?: string; platform_status?: PlatformStatus | null;
}
export interface DataRequestRow { id: number; kind: string; kind_label: string; detail: string; status: "open" | "done" | "declined"; response: string; created_at: string; due_on: string | null; closed_at: string | null }
export interface RatesSummary { count: number; first: string | null; last: string | null; substitutes: number; missing_weekdays?: string[] }

/** The state tax office that takes an individual's return. `confirmed` is false where Cee Ledger has not checked the name against the office's own material. */
export interface TaxOffice { code: string; state: string; office: string; website: string; confirmed: boolean }
export type TurnoverBand = "large" | "medium" | "emerging";
export interface EinvoicingTiming { band?: TurnoverBand; label: string; go_live: string | null; go_live_note: string; enforcement: string; source: string; secondary: boolean }
export interface ReferenceLists {
  platforms: (PlatformStatus & { key: string })[]; sec_checked_on: string;
  states: TaxOffice[]; states_checked_on: string; residence_rule: string;
  einvoicing: Record<TurnoverBand, EinvoicingTiming>;
}
export interface DataLocation { what: string; service: string; country: string }

export interface AccountantOverview {
  workspace: { id: number; name: string; taxpayer_type: string; method: string; deduct_fees: boolean; carry_back_days: number; first_dollar_year: number };
  signoff: { prepared_by: string | null; prepared_at: string | null; approved_by: string | null; approved_at: string | null; locked: boolean };
  rules: { reviewed: boolean; by: string | null; at: string | null; rulepack: string };
  open_items: { block: number; total: number };
  accounts: { account: number; name: string; state: "no_statement" | "agrees" | "difference"; as_of?: string; difference?: string; reason?: string | null; attested?: "none" | "attested" | "stale"; attested_by?: string | null }[];
  reopen_requests: { at: string; by: string; text: string }[];
  notes: { id: number; author: string; body: string; at: string }[];
}

export interface WorkspaceInfo {
  id: number; name: string; role: Role; tax_id: string; taxpayer_type: "individual" | "company"; method: "FIFO" | "WAC"; method_locked: boolean; deduct_fees: boolean;
  carry_back_days: number; first_dollar_year: number; other_income_ngn: string; rules_reviewed: boolean; rulepack: string;
  signoff: SignOffState;
  /** Two-letter code of the state (or FCT) where the person lived on 1 January, or "". */
  residence_state?: string; tax_office?: TaxOffice | null;
  turnover_band?: TurnoverBand | ""; einvoicing_timing?: EinvoicingTiming | null;
  profile?: Profile;
}

export interface SignOffState { prepared_by: string | null; prepared_at: string | null; fingerprint: string; approved_by: string | null; approved_at: string | null; locked: boolean }

export type ReviewType = "sale" | "debit" | "rate" | "basis" | "balance" | "rules" | "detail" | "wht";

export interface ReviewItem {
  id: string; type: ReviewType; severity: "BLOCK" | "WARN"; tx: number | null; stake: string | null;
  when: string | null; title: string; description: string;
  /** A fix the queue can offer in place. "reward_value": give a reward its dollar value, or mark that it had no market price. */
  action?: "reward_value" | null;
}
export interface ReviewResponse { items: ReviewItem[]; total_stake_ngn: string }

export interface BatchResult { linked: number; left_for_review: number[]; unknown_ids: number[] }

export interface DisposalRow {
  id: string; asset: string; on: string; units: string; rate: string; rate_date: string; rate_carried: boolean;
  proceeds_usd: string; cost_usd: string; gain_usd: string; gain_ngn: string; gross_ngn: string; shortfall_units: string; complete: boolean;
  uses: { lot_id: string; units: string; cost_usd: string }[];
  /** Where the official rate came from (the loaded table's source label), and whether it is a disclosed stand-in. */
  rate_source?: string; rate_substitute?: boolean;
  /** The naira-per-dollar rate the person's own record shows: typed on the record, or the price of a dollar stablecoin. Never used for tax. */
  own_rate?: string | null; own_rate_source?: "record" | "stablecoin" | null;
  /** Naira received less the same dollars at the official rate. Positive: the person got more naira than the official rate gives. */
  rate_gap_ngn?: string | null; description?: string;
  /** Made directly with another person, with no platform in between (NRS Circular 2026/21 para 8.2, Category C). */
  off_platform?: boolean;
  /** The transaction id, for actions on this sale. */
  tx?: number | null;
  /** 1% of gross proceeds a platform should have withheld, the receipt held for it, and whether that receipt is missing. */
  expected_wht_ngn?: string; wht_receipt?: WhtReceipt | null; wht_missing_proof?: boolean;
  /** A deal with a connected person, and whether its loss was worked out on market value (Circular 2026/21 para 9.4(9)). */
  connected_person?: boolean; valued_at_market?: boolean;
  /** NFTs: "creator" or "investor". A creator's sale is business income, kept out of the gains. */
  nft_role?: "" | "creator" | "investor"; business_income?: boolean;
  platform?: PlatformStatus | null;
  /** Given away. Not taxed, so the gain is nil. */
  gift?: boolean;
}
export interface WhtReceipt {
  id: number; tx: number; receipt_number: string; receipt_date: string; payer_name: string; payer_tin: string; period: string;
  amount_ngn: string; remitted_on: string | null; kept_at: string; by: string; at: string;
}
export interface WhtCheck { expected_ngn: string; reported_ngn: string; difference_ngn: string; state: "agrees" | "platform_withheld_more" | "platform_withheld_less" }
export interface LotRow {
  lot: string; asset: string; acquired: string; origin: string; units: string; cost_usd: string; sold: string; remaining: string;
  used_by: { sale: string; on: string; units: string; cost_usd: string }[];
  description?: string;
}
export interface YearRow {
  year: number; gains_ngn: string; losses_ngn: string; net_ngn: string; disposals: number; loss_used_ngn: string; loss_added_ngn: string;
  loss_carried_ngn: string; taxable_gain_ngn: string; tax_with_gain_ngn: string | null; tax_without_gain_ngn: string | null; extra_tax_ngn: string | null;
  expected_wht_ngn: string | null; balance_ngn: string | null; before_start_year: boolean;
  /** Staking, mining, DeFi and airdrop rewards received in the year, at their naira value on the day received. Added to income. */
  reward_income_ngn?: string;
  /** Withholding backed by a receipt, which is all that can be credited. balance_ngn uses this, not the 1% expected. */
  claimable_wht_ngn?: string | null; wht_missing_proof?: number; wht_check?: WhtCheck | null;
  /** An NFT creator's sales less their cost, which is business income, not a gain. */
  nft_business_income_ngn?: string;
}
export interface GiftRow { tx: number; on: string; kind: "gift_in" | "gift_out"; asset: string; units: string; cost_usd: string | null; description: string }
export interface FeeYear { year: number; fees_usd: string; vat_usd: string; fees: number; fees_without_vat_figure: number }
export interface PlatformAccount { account: number; name: string; kind: "exchange" | "wallet"; platform: PlatformStatus | null }
/** One reward as income: its dollar value on the day it became the person's, at the official rate for that day. */
export interface RewardRow {
  tx: number; on: string; asset: string; units: string; usd: string | null; description: string; no_market_value: boolean;
  rate: string | null; rate_date: string | null; rate_carried: boolean; income_ngn: string;
}
/** A year's trades made directly with another person, which the person declares on their own return. */
export interface SelfReportedYear { year: number; sales: number; proceeds_ngn: string; gain_ngn: string; purchases: number; paid_ngn: string }
export interface Gains {
  method: string; taxpayer_type?: "individual" | "company"; blocked: boolean; missing_rates: string[]; problems: { tx: number; problem: string }[]; rulepack: string;
  disposals?: DisposalRow[]; lineage?: LotRow[]; rate_gap_total_ngn?: string; years?: YearRow[]; shortfall_units?: string; warnings?: string[]; first_dollar_year: number;
  rewards?: RewardRow[]; self_reported?: SelfReportedYear[];
  gifts?: GiftRow[]; fees?: FeeYear[]; platforms?: PlatformAccount[];
}

export interface WhtYear { year: number; expected_wht_ngn: string | null; claimable_wht_ngn: string | null; wht_missing_proof: number; wht_check: WhtCheck | null }
export interface WhtResponse { blocked: boolean; rows: DisposalRow[]; years: WhtYear[]; rule: string }

export interface ChecklistItem { key: string; title: string; done: boolean; detail: string; why: string; count: number | null; severity: "done" | "block" | "warn" }
export interface FilingChecklist {
  year: number; deadline: string; days_left: number; late: boolean; deadline_note: string; late_penalty: string;
  tax_office: TaxOffice | null; residence_rule: string; ready: boolean; items: ChecklistItem[]; year_figures: YearRow | null;
}

export interface RateFileSummary {
  layout: string; rows: number; first: string; last: string; changes: string[]; new: number;
  missing_weekdays: string[]; missing_note: string; saved: boolean;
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

export interface CreditCandidate { id: number; on: string; amount: string; difference: string; days: number; score: string; account: string; description: string; reference: string }

export interface ImportRow { line: number; on: string; description: string; reference: string; amount: string; status: "new" | "duplicate" | "possible" | "empty"; balance_break: boolean }
export interface ImportResult {
  kind: "pdf" | "csv" | "xlsx"; rows_total: number; rows: ImportRow[]; counts: { new: number; duplicate: number; possible: number; empty: number };
  warnings: string[]; skipped_lines: number; opening: string | null; closing: string | null; balance_breaks: number[];
  first: string | null; last: string | null; money_in: string; money_out: string; committed: boolean; added: number;
}
export interface DebitSuggestion { id: number; on: string; amount: string; description: string; label: string; reason: string }

export interface OwnRate { tx: number; description: string; account: string; rate: string; source: "record" | "stablecoin"; gap_per_usd: string | null }
export interface RateDay {
  on: string; needed: boolean; own: OwnRate[];
  official: { rate: string; on: string; carried: boolean; source: string; substitute: boolean } | null;
}
export interface RatesResponse {
  rows: RateDay[]; missing: number;
  table: { count: number; first: string | null; last: string | null; latest: { on: string; rate: string; source: string } | null };
}

export type TxKind = "buy" | "sale" | "p2p_sale" | "swap" | "reward" | "gift_in" | "gift_out" | "bank_in" | "bank_out" | "own_transfer";

/** GET /workspaces/<id>/summary/?year=YYYY: the Home screen's figures. Money is a decimal string, as everywhere. */
export interface SummaryMonth { month: string; money_in: string; money_out: string; net: string }
export interface SummaryAccount {
  id: number; name: string; kind: "bank" | "exchange" | "wallet"; platform: string;
  /** Null for an exchange or wallet, whose balance is in coins rather than naira. */
  balance_ngn: string | null; as_of: string | null;
  state: "agrees" | "explained" | "differs" | "no_statement" | null;
}
export interface SummaryProof {
  credits_ngn: string; explained_ngn: string; unexplained_ngn: string; credits: number; explained: number; unexplained: number;
  /** Share of money in that is explained, as a decimal string ("95.8"), or null when nothing came in. */
  percent: string | null;
  by: { linked_to_sale: string; categorised: string; noted_in_review: string };
  rule: string;
}
export interface SummaryTax {
  status: "draft" | "company" | "blocked" | "none";
  estimate_ngn?: string | null; extra_from_gains_ngn?: string; other_income_ngn?: string;
}
/** One row of money in by source or money out by category: largest first, the top five, then "Everything else". */
export interface SummaryCategory { name: string; amount_ngn: string; count: number }
export interface Summary {
  year: number; years: number[];
  totals: { money_in: string; money_out: string; net: string; rows: number };
  months: SummaryMonth[];
  /** Names include "Crypto sales", "Not explained yet", "No category yet", "Everything else" or the person's own category. */
  money_in_by: SummaryCategory[];
  money_out_by: SummaryCategory[];
  proof: SummaryProof;
  accounts: SummaryAccount[];
  holdings: { asset: string; units: string; cost_usd: string }[] | null;
  holdings_note: string;
  tax: SummaryTax;
}

/** GET /workspaces/<id>/transactions/: one row of the books. */
export interface TransactionRow {
  id: number; account: number; occurred_on: string; kind: TxKind; description: string; reference: string;
  asset: string; units: string | null; fiat_amount: string | null; usd_amount: string | null; fee_usd: string | null;
  counter_asset: string; counter_units: string | null; category: number | null; label: string; source: string; source_ref: string;
  own_rate: string | null; off_platform: boolean; no_market_value: boolean; nft_role: "" | "creator" | "investor";
  connected_person: boolean; market_usd: string | null; fee_vat_usd: string | null;
}
