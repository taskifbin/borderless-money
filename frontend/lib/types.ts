export interface ParsedIntent {
  raw_text: string;
  amount: number | null;
  source_currency: string;
  dest_currency: string;
  recipient: string | null;
  payout_method: string | null;
  corridor: string;
  language_detected: string;
  confidence: number;
  defaults_applied: string[];
}

export interface Breakdown {
  amount_source: number;
  currency_source: string;
  fx_rate: number;
  fee_source: number | null;
  platform_fee_source?: number | null;
  gross_bdt: number | null;
  fees_deducted_bdt: number | null;
  govt_incentive_rate: number;
  govt_incentive_added_bdt: number | null;
  true_net_receive_bdt: number | null;
  route: string;
  settlement_time_hrs?: number;
  // exact decimal strings from the money engine (authoritative values)
  true_net_receive_exact?: string;
  gross_exact?: string;
  platform_fee_exact?: string;
  pricing_completeness?: "complete" | "incomplete";
  missing_fields?: string[];
}

export interface RouteOption {
  name: string;
  rail: string;
  payout_method: string;
  fx_rate: number;
  mid_market_rate: number;
  spread_per_source_unit: number;
  fee_total_source: number | null;
  platform_fee_source?: number | null;
  fee_source_components?: {
    rail_fee_source: number | null;
    last_mile_fee_source: number;
    platform_fee_source: number;
  };
  settlement_time_hrs: number;
  success_rate: number;
  is_best: boolean;
  advantage_bdt_vs_best: number | null;
  incentive_eligible: boolean;
  reliability_adjusted_net: number | null;
  pricing_completeness: "complete" | "incomplete";
  eligibility: { eligible: boolean; reason: string | null; note: string | null };
  breakdown: Breakdown;
}

export interface RiskAssessment {
  gnn_risk_score: number;
  risk_band: "LOW" | "MEDIUM" | "HIGH";
  graph_nodes_evaluated: string[];
  requires_manual_review: boolean;
  engine: string;
  ai_explanation: string;
  checked_at: string;
  regulatory_basis?: Array<{
    id: string;
    title: string;
    source: string;
    domain: string;
    score: number;
    snippet: string;
  }>;
  regulatory_disclaimer?: string;
}

export interface ScreenedParty {
  role: string;
  name: string;
  status: "CLEAR" | "FUZZY_MATCH_REVIEW" | "BLOCKED";
  best_match: { name: string; similarity: number } | null;
}

export interface ComplianceResult {
  ofac_match_status: ScreenedParty["status"];
  screened_parties: ScreenedParty[];
}

export interface ExecutionResult {
  status: string;
  stellar_hash: string;
  network: "TESTNET" | "SIMULATED";
  simulated: boolean;
  memo: string;
  explorer_url?: string | null;
  fallback_reason?: string;
}

export interface TransactionRecord {
  transaction_id: string;
  sender_id: string;
  sender_name: string;
  recipient_name: string;
  recipient_handle: string;
  amount_source: number;
  currency_source: string;
  fx_rate_applied: number | null;
  fee_deducted_aed?: number | null;
  fee_deducted_source?: number | null;
  govt_incentive_2_5_pct: number | null;
  true_net_receive_bdt: number | null;
  route_selected: string | null;
  quote_id?: string | null;
  quote_binding?: "bound" | "fresh_unbound_demo" | null;
  stellar_hash: string | null;
  status: string;
  created_at: string;
  breakdown: Breakdown;
  iso_20022?: Record<string, unknown>;
  hold_reason?: string;
  reconciliation_required?: boolean;
  execution_status?: string;
}

export type Decision =
  | "PENDING"
  | "CLEAR"
  | "FUZZY_MATCH_REVIEW"
  | "HIGH_RISK_REVIEW"
  | "BLOCKED";

export interface AgentStateResponse {
  mode: "quote" | "execute";
  parsed_intent: ParsedIntent | null;
  amount: number | null;
  payout_method: string | null;
  recipient_name: string | null;
  routes: RouteOption[];
  selected_route: RouteOption | null;
  risk: RiskAssessment | null;
  compliance: ComplianceResult | null;
  decision: Decision;
  execution: ExecutionResult | null;
  transaction: TransactionRecord | null;
  explanation_log: string[];
  error: string | null;
  quote_id?: string | null;
  quote_expires_at?: string | null;
  quote_binding?: "bound" | "fresh_unbound_demo" | null;
  idempotent_replay?: boolean;
}

export type DemoScenario = "default" | "fuzzy_review" | "high_risk";

export interface SavingsOption {
  id: string;
  name: string;
  partner_institution?: string;
  description: string;
  payout_channel: string;
  annual_rate_pct: number;
  eligible: boolean;
  ineligible_reason: string | null;
  monthly_deposit_bdt: number;
  monthly_deposit_exact: string;
  tenure_months: number;
  total_principal_bdt: number;
  total_principal_exact: string;
  estimated_profit_bdt: number;
  estimated_profit_exact: string;
  projected_maturity_bdt: number;
  projected_maturity_exact: string;
  incentive_share_of_deposit_pct: number;
  recommended: boolean;
}

export interface SavingsRecommendation {
  corridor: string;
  source_currency: string;
  dest_currency: string;
  monthly_remittance_source: number;
  monthly_remittance_exact: string;
  planning_fx_rate: number;
  monthly_gross_bdt: number;
  monthly_govt_incentive_bdt: number;
  monthly_govt_incentive_exact: string;
  incentive_boost_over_tenure_bdt: number;
  incentive_boost_over_tenure_exact: string;
  recommended_monthly_dps_bdt: number;
  recommended_monthly_dps_exact: string;
  tenure_months: number;
  recommended_tier: string;
  recommended_tier_id?: string;
  projected_maturity_bdt: number;
  projected_maturity_exact: string;
  options: SavingsOption[];
  illustrative_benchmark: boolean;
  disclaimer: string;
}

export interface SavingsPlanRecord {
  id: number;
  user_email: string;
  corridor: string;
  source_currency: string;
  monthly_remittance_source: number;
  monthly_remittance_exact: string;
  monthly_dps_bdt: number;
  monthly_dps_exact: string;
  tenure_months: number;
  recommended_tier: string;
  recommended_tier_id?: string;
  projected_maturity_bdt: number;
  projected_maturity_exact: string;
  incentive_boost_bdt: number;
  incentive_boost_exact: string;
  tier_id?: string;
  account_ref?: string | null;
  account_holder_name?: string | null;
  nominee_name?: string | null;
  nominee_relation?: string | null;
  payout_account?: string | null;
  auto_fund_from_remittance?: boolean;
  compliance_status?: string;
  opened_at?: string | null;
  installments_paid?: number;
  simulated?: boolean;
  partner_institution?: string;
  next_installment_date?: string | null;
  status: string;
  created_at: string;
  disclaimer: string;
}

export interface DpsInstallmentPayment {
  plan_id: number;
  account_ref: string;
  installment_number: number;
  amount_bdt: number;
  amount_exact: string;
  payment_ref: string;
  paid_at: string;
  simulated: boolean;
  message: string;
}

export interface FxOverview {
  corridor: string;
  pair: string;
  mid_market_rate: number;
  mid_market_exact: string;
  snapshot_mid_market_rate: number;
  source_mode: "public_api_live" | "partner_auto_push" | "corridor_snapshot_fallback";
  source_label: string;
  as_of: string | null;
  bangladesh_bank_reference: {
    incentive_rate: number;
    incentive_rate_exact: string;
    url: string;
    note?: string;
  };
}
