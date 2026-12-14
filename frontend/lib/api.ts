import type { AgentStateResponse, DemoScenario, DpsInstallmentPayment, FxOverview, SavingsPlanRecord, SavingsRecommendation } from "./types";

// Production uses NEXT_PUBLIC_API_BASE_URL (Render), fallback to NEXT_PUBLIC_API_BASE for local dev
const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL || process.env.NEXT_PUBLIC_API_BASE || "";

// Helper to get auth headers from localStorage (client-side only)
function authHeaders(): Record<string, string> {
  if (typeof window === "undefined") return {};
  const token = localStorage.getItem("xpay_token");
  if (token) return { Authorization: `Bearer ${token}` };
  return {};
}

async function post<T>(path: string, body: unknown, onSlow?: () => void): Promise<T> {
  // Free-tier cold starts can take well over 5s; onSlow lets the UI show a
  // "waking up" state while the request is still in flight.
  let slowTimer: ReturnType<typeof setTimeout> | undefined;
  if (onSlow) slowTimer = setTimeout(onSlow, 5000);
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(body),
    });
  } catch {
    if (slowTimer) clearTimeout(slowTimer);
    // fetch only throws on network-level failure (server down/asleep/DNS)
    throw new Error("API_UNREACHABLE");
  }
  if (slowTimer) clearTimeout(slowTimer);
  if (!res.ok) {
    let detail: string | null = null;
    try {
      const err = await res.json();
      detail = err.detail ?? null;
    } catch {
      /* no JSON body */
    }
    if (detail) throw new Error(detail);
    // A 5xx with no error detail means the backend itself was not reached
    // (local proxy ECONNREFUSED, gateway 502/503, or an unhandled crash) —
    // surface the friendly "server may be asleep" message, not "Internal Server Error".
    if (res.status >= 500) throw new Error("API_UNREACHABLE");
    throw new Error(res.statusText);
  }
  return res.json() as Promise<T>;
}

export interface QuoteParams {
  text?: string;
  amount?: number;
  payout_method?: string;
  recipient_name?: string;
  deadline_hours?: number;
  demo_scenario?: DemoScenario;
}

export function getQuote(params: QuoteParams, onSlow?: () => void): Promise<AgentStateResponse> {
  return post<AgentStateResponse>("/api/agent/quote", params, onSlow);
}

export interface ExecuteParams extends QuoteParams {
  selected_route_name?: string;
  /** Bind execution to the quote the user confirmed (from the quote response). */
  quote_id?: string;
  /** Must be true when quote_id is supplied — the explicit confirmation gate. */
  confirmed?: boolean;
  /** Demo hook: inject an uncertain settlement outcome (reconciliation path). */
  settlement_outcome?: "COMPLETED" | "TIMEOUT" | "FAILED";
}

export function executeTransfer(params: ExecuteParams, onSlow?: () => void): Promise<AgentStateResponse> {
  return post<AgentStateResponse>("/api/agent/execute", params, onSlow);
}

/** Fetch a persisted quote with its live expiry status. */
export function getQuoteById(quoteId: string): Promise<Record<string, unknown>> {
  return fetch(`${API_BASE}/api/quotes/${encodeURIComponent(quoteId)}`, {
    headers: { ...authHeaders() },
  }).then(res => {
    if (!res.ok) throw new Error(res.statusText);
    return res.json() as Promise<Record<string, unknown>>;
  });
}

export const fmtBDT = (v: number | null | undefined) =>
  v == null
    ? "—"
    : `৳${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export const fmtAED = (v: number | null | undefined) =>
  v == null
    ? "—"
    : `AED ${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export const fmtCurrency = (v: number | null | undefined, cur = "AED") =>
  v == null
    ? "—"
    : `${cur} ${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export interface SavingsRecommendParams {
  monthly_remittance_source: number;
  corridor?: string;
  savings_ratio?: number;
  monthly_dps_bdt?: number;
  tenure_months: number;
}

export function recommendSavings(params: SavingsRecommendParams): Promise<SavingsRecommendation> {
  return post<SavingsRecommendation>("/api/savings/recommend", params);
}

export function createSavingsPlan(
  params: SavingsRecommendParams & { selected_tier_id?: string },
): Promise<SavingsPlanRecord> {
  return post<SavingsPlanRecord>("/api/savings/plans", params);
}

export interface DpsOpenParams extends SavingsRecommendParams {
  tier_id: string;
  account_holder_name: string;
  nominee_name: string;
  nominee_relation?: string;
  payout_account: string;
  auto_fund_from_remittance?: boolean;
}

export function openDpsAccount(params: DpsOpenParams): Promise<SavingsPlanRecord> {
  return post<SavingsPlanRecord>("/api/savings/dps/open", params);
}

export function openSavedPlan(
  planId: number,
  params: {
    account_holder_name: string;
    nominee_name: string;
    nominee_relation?: string;
    payout_account: string;
    auto_fund_from_remittance?: boolean;
  },
): Promise<SavingsPlanRecord> {
  return post<SavingsPlanRecord>(`/api/savings/plans/${planId}/open`, params);
}

export function payDpsInstallment(planId: number): Promise<DpsInstallmentPayment> {
  return post<DpsInstallmentPayment>(
    `/api/savings/plans/${planId}/installments/pay`,
    {},
  );
}

export async function listSavingsPlans(): Promise<SavingsPlanRecord[]> {
  const res = await fetch(`${API_BASE}/api/savings/plans`, {
    headers: { ...authHeaders() },
  });
  if (!res.ok) throw new Error(res.statusText);
  return res.json() as Promise<SavingsPlanRecord[]>;
}

export async function deleteSavingsPlan(planId: number): Promise<{ deleted: boolean; id: number }> {
  const res = await fetch(`${API_BASE}/api/savings/plans/${planId}`, {
    method: "DELETE",
    headers: { ...authHeaders() },
  });
  if (!res.ok) throw new Error(res.statusText);
  return res.json() as Promise<{ deleted: boolean; id: number }>;
}

export async function getFxOverview(corridor = "uae_bd", refresh = false): Promise<FxOverview> {
  const res = await fetch(`${API_BASE}/api/fx/rates?corridor=${encodeURIComponent(corridor)}&refresh=${refresh}`, {
    headers: { ...authHeaders() },
  });
  if (!res.ok) throw new Error(res.statusText);
  return res.json() as Promise<FxOverview>;
}
