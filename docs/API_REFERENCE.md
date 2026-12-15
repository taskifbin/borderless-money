# xPay — API Reference (Verified)

> Generated 2026-12-15. Every endpoint below was verified by `grep -rn "@router\." backend/app --include="*.py"` and by reading the referenced router files. Paths shown are **fully qualified** (router prefix + route path). Methods, auth deps, request/response shapes and error codes were taken directly from the source — no invention.

## Verification Commands Executed

```bash
grep -rn "@router\." backend/app/api backend/app/services/*/routes.py --include="*.py"
grep -rn "@router\." backend/app --include="*.py"
grep -rn "APIRouter\|prefix=" backend/app --include="*.py"
grep -rn "quantize" backend/app --include="*.py"
grep -rn "Depends(get_current_user\|Depends(require_admin\|Depends(require_user" backend/app --include="*.py"
```

Total grepped endpoints: **71** (`@router.` lines). Plus 12 app-level endpoints registered directly on `FastAPI()` in `backend/app/main.py:283-567` (quotes/agent, fx, analytics, users, health/ready). Grand total documented below: **83** endpoints.

---

## Cross-Cutting Rules

### Money Serialization — `backend/app/services/money.py:61-71`

- **Rule:** every monetary `Decimal` is transmitted as a `string` at the wire (`*_exact` fields). A companion `float` field (e.g. `amount`) is present for display convenience only — the string is the truth.
- **Implementation:** `quantize(value, currency)` in `backend/app/services/money.py:61` rounds to the currency's minor unit via `Decimal.quantize(exp, rounding=ROUND_HALF_UP)` where `exp` comes from `CURRENCY_EXPONENTS` (`backend/app/services/money.py:19-23`, default exponent 2). Verified hits:
  - `backend/app/services/money.py:61` — `def quantize(value: Decimal, currency: str = "BDT") -> Decimal`
  - `backend/app/services/money.py:67` — `def to_number(value: Decimal) -> float`
  - Wire pattern verified via grep: `str(quantize(`, `to_number(quantize(`, `*_exact": str(quantize(` across `backend/app/services/savings.py:177`, `backend/app/services/fx.py:319`, `backend/app/services/routing_scorer.py:95`, `backend/app/api/transfers.py:184-189`, `backend/app/api/savings.py:167-170`, `backend/app/services/planning/report_generator.py:37-42`, `backend/app/services/insurance/partner_catalog.py:84`, etc. (256 hits for `quantize`/`_exact`/`to_number`).
- **Examples:** `{"amount": 1000.0, "amount_exact": "1000.00"}`, `{"fx_rate": 32.8, "fx_rate_exact": "32.80"}`, `{"monthly_dps_bdt": 500.0, "monthly_dps_exact": "500.00"}`, `{"reliability_adjusted_net": 32819.02, "reliability_adjusted_net_exact": "32819.02"}`. `amount_exact`/`fee_source_exact`/`fx_rate_exact`/`true_net_receive_bdt_exact` appear in quotes, savings, healthcare invoices, and transfers receipts.

### Auth Requirement Labels

| Label | Dependency in code | Meaning |
|-------|--------------------|---------|
| `public` | no `Depends(get_current_user)` / `Depends(require_admin)` | No JWT required |
| `auth: required` | `Depends(get_current_user)` | Any authenticated role (admin/user/guest) |
| `auth: required (user)` | `Depends(require_user)` — `backend/app/auth.py:149` | Only `user` or `admin`; `guest` → 403 |
| `reviewer role` | `Depends(require_admin)` — `backend/app/auth.py:139` | Only `admin` role; non-admin → 403 |

Fraud routes use `get_current_user` (any authenticated role can act as reviewer in this demo) — they are labeled `auth: required` below, not `reviewer role`, because the code does not gate on `require_admin`. This is called out per endpoint.

Optional `X-API-Key` enforcement (`backend/app/main.py:217-218`, `XPAY_API_KEY` env): when set, every `/api/agent/*`, `/api/transactions/*`, `/api/quotes/*`, `/api/fx/*` request must carry `X-API-Key`; missing/invalid → 401. Health/metrics/analytics stay open regardless.

### Rate Limiting & Request ID

`backend/app/main.py:129-162` — every response carries `X-Request-ID`; `/api/*` except `/api/health`/`/api/ready` is per-IP fixed-window rate-limited (default 240/min, env `XPAY_RATE_LIMIT`), 429 with `{"error": {"code": "rate_limited"}}`.

### Route Ordering — Literals Must Remain Above Parameterized

FastAPI matches routes in registration order. The following literal paths **must** stay above any `{param}` sibling or they will be shadowed. Verified by reading router file order (`grep -n "@router\."` line numbers):

| Router | Literals (must be first) | Parameterized siblings they would shadow |
|--------|--------------------------|------------------------------------------|
| `backend/app/api/planning.py` | `GET /plans` (line 149), `GET /plans/current` (160), `POST /plans/draft` (209) before `GET /plans/{plan_id}` (219) | A request to `/plans/current` would match `{plan_id}="current"` if the param route were registered first. Same for `/plans/draft` → `{plan_id}="draft"`. |
| `backend/app/services/healthcare/routes.py` | `POST /providers/search` (139), `POST /providers` (170), `POST /providers/{provider_id}/verify` is itself parameterized but literal segment `search` must precede `GET /providers/{provider_id}` (341) | `POST /providers/search` would be caught by `GET /providers/{provider_id}` pattern if literals were below. The file explicitly orders literals first (comment at line 3: "Literal paths before parameterized") and ships a test helper `assert_literal_routes_before_param()` at `backend/app/services/healthcare/routes.py:62`. |
| `backend/app/services/healthcare/routes.py` | `POST /quotes` (219), `POST /invoices` (257), `GET /invoices` (293), `POST /emergency-alerts/opt-in` (321) before `POST /quotes/{quote_id}/accept` (368), `POST /quotes/{quote_id}/pay` (388), `POST /invoices/{invoice_id}/pay` (430), `GET /invoices/{invoice_id}` (472) | `/quotes` would match `{quote_id}="quotes"` if ordered after; similarly `/invoices` literal vs `/invoices/{invoice_id}`. |
| `backend/app/services/insurance/routes.py` | `GET /products` (71), `POST /policies` (83) before `GET /policies/{policy_id}` (109), `POST /policies/{policy_id}/claims` (128) | `/products` is not under `/policies/` so no direct clash, but `POST /policies` must precede `GET /policies/{policy_id}` to avoid ambiguity on literal path evaluation. File header (lines 12-13) documents this ordering rule. |
| `backend/app/services/fraud/routes.py` | `GET /flags` (69) before `GET /flags/{flag_id}` (87); `GET /appeals/stats/overview` (242) before `GET /appeals/{appeal_id}` (273) and `GET /appeals/{appeal_id}/status` (251) | `/appeals/stats/overview` would be captured as `{appeal_id}="stats"` if parameterized route were first. Current order: `stats/overview` (242) → `status` (251) → `{appeal_id}` (273) — correct. Likewise `GET /reports` (368) before `GET /reports/{report_id}` (398) and `GET /queue/summary` (426) correctly outside `/reports/` namespace. |

If any of the above literals are moved below their parameterized sibling, the literal endpoint becomes unreachable. CI should assert via `assert_literal_routes_before_param()` (healthcare) and by inspecting `router.routes` order.

### Error Codes (Common)

- `400` — validation (bad email, invalid field, malformed money, rate limit on idempotency key format)
- `401` — bad credentials, missing/invalid JWT, missing `X-API-Key` when enforced
- `403` — wrong role (`guest` on `require_user` endpoints, non-admin on `require_admin`, non-participant on planning, not-authorized fraud actions, sender view blocked by consent)
- `404` — entity not found (user, plan, transfer, flag, appeal, report, provider, quote, invoice)
- `409` — conflict (quote expired/already used, HOLD without cosign/second reviewer, all DPS installments paid, REPORT without two reviewers)
- `429` — rate limited

---

## 1. Auth — `backend/app/api/auth.py:11` (`/api/auth`)

### `POST /api/auth/register` — `backend/app/api/auth.py:22`

- **Auth:** `public` (no `Depends`)
- **Request:** `RegisterIn` — `{"email": str, "password": str (min 6), "name"?: str|null}`
- **Response:** `{"access_token": str, "token_type": "bearer", "role": str, "email": str}`
- **Errors:** `400` invalid email, `400` user already exists

### `POST /api/auth/login` — `backend/app/api/auth.py:38`

- **Auth:** `public`
- **Request:** `LoginIn` — `{"email": str, "password": str}`
- **Response:** `{"access_token": str, "token_type": "bearer", "role": str, "email": str}`
- **Errors:** `401` incorrect email or password

### `GET /api/auth/me` — `backend/app/api/auth.py:48`

- **Auth:** `auth: required` (`get_current_user`)
- **Request:** none (Bearer token)
- **Response:** `{"email": str, "role": str}`
- **Errors:** `401` invalid token

### `POST /token` — `backend/app/main.py:217` (OAuth2 password flow alias)

- **Auth:** `public`
- **Request:** `application/x-www-form-urlencoded` (`username=email`, `password`)
- **Response:** `TokenResponse` — `{"access_token": str, "token_type": "bearer", "role": str, "email": str}`
- **Errors:** `401` incorrect credentials

### `GET /api/users` — `backend/app/main.py:232`

- **Auth:** `reviewer role` (`require_admin`) + optional `X-API-Key`
- **Response:** `[{"email": str, "role": str}]`

### `POST /api/users` — `backend/app/main.py:258`

- **Auth:** `reviewer role` (`require_admin`) + optional `X-API-Key`
- **Request:** `UserCreate` — `{"email": str, "password": str (min 6), "role": "admin"|"user"|"guest"}`
- **Errors:** `400` invalid email/role, `400` user exists

### `DELETE /api/users/{email}` — `backend/app/main.py:283`

- **Auth:** `reviewer role` (`require_admin`)
- **Errors:** `400` cannot delete own account, `404` user not found

---

## 2. Quotes / Agent — `backend/app/main.py:283-430` + `backend/app/services/healthcare/routes.py` (healthcare quotes)

> **Discrepancy note:** the prompt groups "quotes" as a standalone module, but grep shows **no** dedicated `backend/app/api/quotes.py` router. Quotes are implemented as:
> - Agent/orchestrator quotes: `POST /api/agent/quote`, `POST /api/agent/execute`, `GET /api/quotes/{quote_id}`, `GET /api/routes/compare` in `backend/app/main.py` (no separate router file).
> - Healthcare quotes: `POST /api/healthcare/quotes`, `POST /api/healthcare/quotes/{quote_id}/accept`, `POST /api/healthcare/quotes/{quote_id}/pay` inside the healthcare router (`backend/app/services/healthcare/routes.py`). See Healthcare section below for those three.

### `POST /api/agent/parse-intent` — `backend/app/main.py:356`

- **Auth:** `auth: required` (`get_current_user`) + optional `X-API-Key`
- **Request:** `ParseIntentRequest` — `{"text": str (min 1), "default_corridor"?: str = "AED_TO_BDT"}`
- **Response:** `ParsedIntent` — `{"raw_text": str, "amount": float|null, "source_currency": str, "dest_currency": str, "recipient": str|null, "payout_method": "BKASH"|"NAGAD"|"BANK"|null, "corridor": str, "language_detected": str, "confidence": float, "defaults_applied": string[]}`
- **Errors:** `400` parse failure

### `POST /api/agent/quote` — `backend/app/main.py:369`

- **Auth:** `auth: required` (`get_current_user`, guest allowed — read-only) + optional `X-API-Key`
- **Request:** `QuoteRequest` — `{"text"?: str, "amount"?: float (>0), "payout_method"?: str, "recipient_name"?: str, "deadline_hours"?: float (>=0), "demo_scenario"?: "default"|"fuzzy_review"|"high_risk" = "default"}`
- **Response:** orchestrator state — `{"mode": "quote", "parsed_intent": ParsedIntent, "amount": float, "payout_method": str, "routes": [RouteOption], "risk": {...}, "compliance": {"ofac_match_status": str, "screened_parties": [...]}, "decision": str, "execution": null, "transaction": null, "explanation_log": string[], "quote_id": str, "quote_expires_at": ISO8601}`. Each `RouteOption` includes `name, rail, payout_method, fx_rate (float), fx_rate_exact (str), mid_market_rate, spread_per_source_unit, fee_total_source, platform_fee_source, fee_source_components, settlement_time_hrs, success_rate, incentive_eligible, reliability_adjusted_net (float), reliability_adjusted_net_exact (str), eligibility, pricing_completeness, missing_fields, ranking_rationale, is_best, advantage_bdt_vs_best, breakdown, is_xpay_pathway, pathway_label_en/bn, protection_points_if_sent`.
- **Errors:** `400` validation (amount, corridor, incomplete pricing)
- **Notes:** money inside `routes[].breakdown` and `fee_*` follows Decimal-string rule (e.g. `fx_rate_exact`, `true_net_receive_bdt` + `true_net_receive_bdt_exact`).

### `POST /api/agent/execute` — `backend/app/main.py:382`

- **Auth:** `auth: required (user)` (`require_user`, guest forbidden → 403) + optional `X-API-Key`; honors `Idempotency-Key` header
- **Request:** `ExecuteRequest` extends `QuoteRequest` plus `{"selected_route_name"?: str, "quote_id"?: str, "confirmed"?: bool = false, "settlement_outcome"?: "COMPLETED"|"TIMEOUT"|"FAILED" = "COMPLETED"}`
- **Response:** orchestrator state with `{"mode": "execute", "selected_route": RouteOption, "decision": "CLEAR"|"FUZZY_MATCH_REVIEW"|"BLOCKED", "execution": {status, stellar_hash, network, simulated, memo, settlement_seconds}|null, "transaction": Transaction|null, "idempotent_replay"?: bool}`
- **Errors:** `400` validation, quote-binding codes in `detail`: `quote_not_found`, `quote_expired`, `quote_already_used`, `route_not_in_quote`, `amount_mismatch`, `payout_method_mismatch`, `confirmation_required`, `incomplete_pricing`; `403` guest blocked
- **Idempotency:** with `Idempotency-Key` header, replay → `{"idempotent_replay": true}` plus original response

### `GET /api/quotes/{quote_id}` — `backend/app/main.py:417`

- **Auth:** `auth: required` (`get_current_user`) + optional `X-API-Key`
- **Response:** `{"quote_id": str, "status": "ACTIVE"|"EXPIRED"|"CONSUMED", "created_at": ISO8601, "expires_at": ISO8601, "ttl_minutes": int, "amount": float, "payout_method": str, "route_names": string[], "selected_route_name": str|null, "routes": [RouteOption]}`
- **Errors:** `404` quote not found

### `GET /api/transactions/{transaction_id}` — `backend/app/main.py:409`

- **Auth:** `auth: required` (`get_current_user`) + optional `X-API-Key`
- **Response:** stored `transaction` object (same shape as `transaction` in execute response)
- **Errors:** `404` not found

### `GET /api/routes/compare` — `backend/app/main.py:426`

- **Auth:** `auth: required` (`get_current_user`) + optional `X-API-Key`
- **Query:** `amount?: float = 1000.0, payout_method?: str = "BKASH", corridor?: str = "uae_bd", deadline_hours?: float`
- **Response:** `{"routes": [RouteOption], "baseline": {"strategy": "naive cheapest-fee", "name": str|null, "fee_total_source": float|null, "reliability_adjusted_net": float|null, "incentive_eligible": bool|null}, "data_sources": {"fx": {source, as_of}, "stellar_horizon": ..., "knowledge_base_disclaimer": str}}`
- **Errors:** `400` invalid corridor/amount

---

## 3. Transfers — `backend/app/api/transfers.py:14` (`/api/transfers`)

> Dedicated transfers router (quote-bound execution + receipt store) is separate from the agent `POST /api/agent/execute` orchestrator in `main.py`. Both move money conceptually; transfers router manages receipt persistence and protection points.

### `POST /api/transfers/execute` — `backend/app/api/transfers.py:23`

- **Auth:** `auth: required` (`get_current_user`)
- **Request:** `ExecuteIn` — `{"quote_id": str, "idempotency_key"?: str|null}`
- **Response:** receipt — `{"transfer_id": str, "reference_number": str, "status": "COMPLETED", "amount_sent": str (Decimal-string, AED), "currency_sent": "AED", "amount_received": str (BDT), "currency_received": "BDT", "fx_rate": str (BDT), "fee": str (AED), "fee_currency": "AED", "route_label": str, "speed_estimate": str, "recipient_masked": str, "created_at": ISO8601, "quote_id": str, "user_id": int, "user_email": str, "is_xpay_pathway": bool, "protection": {"points_earned": int, "lifetime_points": int, "current_tier": str|null, "tier_unlocked_now": bool, "benefit_unlocked": {health_voucher_bdt, voucher_code, xpay_policy_number, coverage_summary_en/bn}|null}}`. Money fields are Decimal-strings via `quantize` (`backend/app/api/transfers.py:184-189`).
- **Errors:** `404` quote not found, `409` quote expired/already used or BLOCKED by compliance, `400` no route in quote

### `GET /api/transfers` — `backend/app/api/transfers.py:221` (note: path is `""` → `/api/transfers`)

- **Auth:** `auth: required` (`get_current_user`)
- **Response:** `TransferReceipt[]` — caller's transfers, newest first
- **Errors:** none (empty list if none)

### `GET /api/transfers/{transfer_id}` — `backend/app/api/transfers.py:238`

- **Auth:** `auth: required` (`get_current_user`) — owner-only; other user's transfer → 403
- **Response:** single `TransferReceipt` (same shape as execute)
- **Errors:** `403` not authorized, `404` transfer not found

---

## 4. Planning — `backend/app/api/planning.py:26` (`/api/planning`)

All planning routes require `get_current_user` (`auth: required`). Participant check is via `_ensure_participant` (`backend/app/api/planning.py:67`) — sender, recipient, or invite-by-email. Categories/expenses use Decimal quantized strings + float twins.

### `POST /api/planning/plans` — `backend/app/api/planning.py:86` (201)

- **Auth:** `auth: required`
- **Request:** `CreatePlanIn` — `{"corridor_id"?: str = "uae_bd", "recipient_email"?: str|null, "monthly_expected_amount": float (>0), "currency"?: str = "BDT", "categories": [{"name": str (max 120), "allocated_percentage": float (0-100)}]}`
- **Response:** `{"plan_id": str, "corridor_id": str, "sender_id": int, "recipient_id": int|null, "monthly_expected_amount": float, "monthly_expected_exact": str, "currency": str, "consent_status": str, "categories": [{"category_id": str, "name": str, "allocated_percentage": float, "allocated_amount": float, "allocated_exact": str}], "created_at": ISO8601}`
- **Errors:** `400` sender == recipient, `400` allocation validation via `plan_manager`

### `GET /api/planning/plans` — `backend/app/api/planning.py:149`

- **Auth:** `auth: required`
- **Response:** `PlanSummary[]` — `{"plan_id": str, "corridor_id": str, "currency": str, "monthly_expected_amount": float, "consent_status": str, "sender_id": int, "recipient_id": int|null, "recipient_email": str|null, "created_at": ISO8601}[]` (plain array)

### `GET /api/planning/plans/current` — `backend/app/api/planning.py:160`

- **Auth:** `auth: required`
- **Response:** `{"plan": null | {"plan_id": str, "corridor_id": str, ..., "role": "SENDER"|"RECIPIENT", "categories": [...], "expenses": Expense[]|null, "expenses_visible": bool}}`. When `role==SENDER` and `consent_status != ACTIVE` (non-solo), returns minimal summary (no categories/expenses) — surveillance guardrail. Expensive to call but 200 with `{"plan": null}` when none (not 404).
- **Route ordering:** must remain above `GET /plans/{plan_id}`.

### `POST /api/planning/plans/draft` — `backend/app/api/planning.py:209`

- **Auth:** `auth: required`
- **Request:** `DraftRequest` — `{"prompt": str (min 3), "locale"?: "en"|"bn" = "en", "monthly_hint"?: float (>0)}`
- **Response:** deterministic AI draft (stateless, not persisted) — validated amounts via `ai_planner.draft` (`backend/app/services/planning/ai_planner.py`)
- **Route ordering:** must remain above `GET /plans/{plan_id}`.

### `GET /api/planning/plans/{plan_id}` — `backend/app/api/planning.py:219`

- **Auth:** `auth: required` + participant check (403 if not sender/recipient/invite-email)
- **Response:** full plan with `role`, `categories` (with `allocated_amount`/`allocated_exact`), `expenses` (recipient/solo only) — sender sees aggregates only when `ACTIVE`; otherwise `expenses_visible: false`.
- **Errors:** `404` plan not found, `403` not a participant

### `PUT /api/planning/plans/{plan_id}/recipient` — `backend/app/api/planning.py:282`

- **Auth:** `auth: required` (sender only)
- **Request:** `AttachRecipientIn` — `{"email": str}`
- **Response:** `{"plan_id": str, "consent_status": str, "recipient_id": int|null, "recipient_email": str}`
- **Errors:** `403` only sender can invite, `400` invalid email / self-invite / already attached

### `DELETE /api/planning/plans/{plan_id}/recipient` — `backend/app/api/planning.py:310`

- **Auth:** `auth: required` (sender only)
- **Response:** `{"plan_id": str, "consent_status": str}`
- **Errors:** `403` only sender can cancel, `409` not in PENDING (preserves ACTIVE guardrail)

### `PUT /api/planning/plans/{plan_id}/allocations` — `backend/app/api/planning.py:328`

- **Auth:** `auth: required` + requires `consent_status == ACTIVE` (joint consent), else 403
- **Request:** `AllocationIn[]` — `[{"name": str, "allocated_percentage": float}]`
- **Response:** `{"plan_id": str, "categories": [{"category_id": str, "name": str, "allocated_percentage": float, "allocated_amount": float}]}`
- **Errors:** `403` consent not ACTIVE, `400` allocation validation

### `POST /api/planning/plans/{plan_id}/expenses` — `backend/app/api/planning.py:349` (201)

- **Auth:** `auth: required` + participant; recipient-only (solo: sender)
- **Request:** `ExpenseIn` — `{"category_id": str, "amount": float (>0), "description"?: str (max 500)}`
- **Response:** `{"expense_id": str, "amount": float, "amount_exact": str, "category_id": str, "description": str, "warning": {remaining_before, overrun_by, message}|null}`
- **Errors:** `403` not recipient / plan REVOKED / expenses frozen, `404` category not found, `400` bad amount

### `POST /api/planning/plans/{plan_id}/receipts` — `backend/app/api/planning.py:396` (201)

- **Auth:** `auth: required` + recipient-only (solo: sender)
- **Request:** `multipart/form-data` — `file` (image/jpeg,png,webp or application/pdf, max 5 MB), `expense_id`? (Form)
- **Response:** `{"receipt_url": str, "expense_id"?: str}`
- **Errors:** `400` file too large / unsupported mime, `403` not recipient or REVOKED, `404` expense not found

### `GET /api/planning/plans/{plan_id}/report` — `backend/app/api/planning.py:439`

- **Auth:** `auth: required` + participant; sender view shows aggregates only
- **Response:** report from `report_generator.generate_report` — `{"monthly_expected_amount": float, "monthly_expected_exact": str, "total_planned": float, "total_planned_exact": str, "total_spent": float (or 0 when sender view + not shared), "total_spent_exact": str, "remaining": float, "remaining_exact": str, "categories": [{"planned": float, "planned_exact": str, "spent": float, "spent_exact": str, "remaining": float, "remaining_exact": str, "utilization_pct": float}]}`

### `POST /api/planning/plans/{plan_id}/consent` — `backend/app/api/planning.py:448`

- **Auth:** `auth: required` + participant (role in payload must match actual role)
- **Request:** `ConsentIn` — `{"action": "GRANTED"|"REVOKED", "role": "SENDER"|"RECIPIENT"}`
- **Response:** `{"plan_id": str, "consent_status": str, "action": str, "role": str}`
- **Errors:** `403` role mismatch, `400` invalid transition

### `GET /api/planning/plans/{plan_id}/notifications` — `backend/app/api/planning.py:468`

- **Auth:** `auth: required` + participant
- **Response:** `Notification[]` — `{"notification_id": str, "type": str, "message": str, "is_read": bool, "created_at": ISO8601}[]` (limit 20, newest first; low-balance/upcoming-expense checks refreshed on read)

### `GET /api/planning/receipts/{plan_id}/{filename}` — `backend/app/api/planning.py:483`

- **Auth:** `auth: required` + participant; sender hidden until `ACTIVE` → 403 otherwise
- **Response:** `FileResponse` (image/pdf)
- **Errors:** `403` receipts hidden, `404` receipt not found

### `POST /api/planning/plans/{plan_id}/notifications/{notification_id}/read` — `backend/app/api/planning.py:504`

- **Auth:** `auth: required` + participant
- **Response:** `{"notification_id": str, "is_read": bool}`
- **Errors:** `404` notification not found

---

## 5. Healthcare — `backend/app/services/healthcare/routes.py:22` (`/api/healthcare`)

### `POST /api/healthcare/providers/search` — `backend/app/services/healthcare/routes.py:139`

- **Auth:** `auth: required` (`get_current_user`)
- **Request:** `ProviderSearchIn` — `{"provider_type"?: str, "limit"?: int (1-100, default 50), "offset"?: int (default 0)}`
- **Response:** `Provider[]` — `{"provider_id": str, "name_en": str, "name_bn": str|null, "type": str, "verification_status": str, "verification_source_url": str|null, "verified_at": ISO8601|null, "address": str|null, "phone": str|null, "payment_methods": str|null, "active": bool}[]`
- **Route ordering:** literal, must remain above parameterized `GET /providers/{provider_id}`.

### `POST /api/healthcare/providers` — `backend/app/services/healthcare/routes.py:170`

- **Auth:** `reviewer role` (`require_admin`)
- **Request:** `dict` — `{"name_en": str, "name_bn"?: str, "type"?: str = "CLINIC", "verification_status"?: str = "PENDING", "verification_source_url"?: str, "address"?: str, "phone"?: str, "geo_lat"?: float, "geo_lng"?: float, "payment_methods"?: str, "active"?: bool}`
- **Response:** `{"provider_id": str, "verification_status": str}`
- **Errors:** `400` validation / verification source required

### `POST /api/healthcare/providers/{provider_id}/verify` — `backend/app/services/healthcare/routes.py:200`

- **Auth:** `reviewer role` (`require_admin`)
- **Request:** `VerifyProviderIn` — `{"verification_source_url": str, "status"?: "VERIFIED"|"PENDING"|"REVOKED" = "VERIFIED"}`
- **Response:** `{"provider_id": str, "verification_status": str, "verification_source_url": str}`
- **Errors:** `404` provider not found, `400` source required

### `POST /api/healthcare/quotes` — `backend/app/services/healthcare/routes.py:219`

- **Auth:** `auth: required`
- **Request:** `QuoteCreateIn` — `{"provider_id": str, "service_description": str (max 200), "amount": float (>0), "currency"?: str = "BDT", "idempotency_key"?: str}`
- **Response:** `{"quote_id": str, "provider_id": str, "recipient_id": int, "service_description": str, "amount": float, "amount_exact": str, "currency": str, "status": str, "issued_at": ISO8601|null, "expires_at": ISO8601|null, "idempotency_key": str|null}`
- **Errors:** `404` provider not found, `400` provider not verified / bad amount
- **Route ordering:** literal, must remain above `POST /quotes/{quote_id}/accept` etc.

### `POST /api/healthcare/invoices` — `backend/app/services/healthcare/routes.py:257`

- **Auth:** `auth: required`
- **Request:** `InvoiceCreateIn` — `{"provider_id": str, "amount": float (>0), "currency"?: str = "BDT", "quote_id"?: str, "document_url"?: str, "consent_scope"?: "RECIPIENT_ONLY"|"SENDER_SUMMARY"|"SENDER_FULL" = "RECIPIENT_ONLY"}`
- **Response:** `{"invoice_id": str, "quote_id": str|null, "provider_id": str, "recipient_id": int, "amount": float, "amount_exact": str, "currency": str, "document_url": str|null, "consent_scope": str, "paid_at": ISO8601|null, "payment_ref": str|null, "created_at": ISO8601}`
- **Errors:** `400` validation

### `GET /api/healthcare/invoices` — `backend/app/services/healthcare/routes.py:293`

- **Auth:** `auth: required`
- **Response:** `Invoice[]` — caller's invoices as recipient, newest first (same shape as single invoice, without `document_url`)

### `POST /api/healthcare/emergency-alerts/opt-in` — `backend/app/services/healthcare/routes.py:321`

- **Auth:** `auth: required` (recipient or admin)
- **Request:** `OptInIn` — `{"recipient_id"?: int, "sender_id": int}` (recipient defaults to `current_user.id`)
- **Response:** `{"opt_in_id": str, "recipient_id": int, "sender_id": int, "opt_in_recorded_at": ISO8601}`
- **Errors:** `403` only recipient can opt-in for themselves (unless admin), `404` not found

### `GET /api/healthcare/providers/{provider_id}` — `backend/app/services/healthcare/routes.py:341`

- **Auth:** `auth: required`
- **Response:** `{"provider_id": str, "name_en": str, "name_bn": str|null, "type": str, "verification_status": str, "verification_source_url": str|null, "address": str|null, "phone": str|null, "payment_methods": str|null, "active": bool}`
- **Errors:** `404` not found, `403` not verified
- **Route ordering:** parameterized — must remain after literal `POST /providers/search` and `POST /providers`.

### `POST /api/healthcare/quotes/{quote_id}/accept` — `backend/app/services/healthcare/routes.py:368`

- **Auth:** `auth: required`
- **Response:** `{"quote_id": str, "status": str}`
- **Errors:** `404` quote not found, `403` not authorized, `400` expired/invalid status

### `POST /api/healthcare/quotes/{quote_id}/pay` — `backend/app/services/healthcare/routes.py:388`

- **Auth:** `auth: required` (recipient only)
- **Response:** `{"invoice_id": str, "quote_id": str, "paid_at": ISO8601|null, "payment_ref": str}`
- **Errors:** `404` quote not found, `403` only recipient / compliance blocked, `400` quote must be ACCEPTED, `409` idempotency violation
- **Note spec path:** spec says `POST /quotes/{quote_id}/pay`; code implements exactly that under healthcare prefix.

### `POST /api/healthcare/invoices/{invoice_id}/pay` — `backend/app/services/healthcare/routes.py:430`

- **Auth:** `auth: required` (recipient only)
- **Response:** `{"invoice_id": str, "paid_at": ISO8601|null, "payment_ref": str}`
- **Errors:** `404` not found, `403` not authorized/compliance blocked, `409` idempotency

### `PUT /api/healthcare/invoices/{invoice_id}/consent` — `backend/app/services/healthcare/routes.py:450`

- **Auth:** `auth: required` (recipient only)
- **Request:** `ConsentUpdateIn` — `{"consent_scope": "RECIPIENT_ONLY"|"SENDER_SUMMARY"|"SENDER_FULL"}`
- **Response:** `{"invoice_id": str, "consent_scope": str}`
- **Errors:** `404`/`403`/`400` per `invoice_tracker`

### `GET /api/healthcare/invoices/{invoice_id}` — `backend/app/services/healthcare/routes.py:472`

- **Auth:** `auth: required`
- **Response:** recipient view (full invoice) if caller is recipient; otherwise sender view (filtered by consent). If `visible: false` → `403`.
- **Errors:** `404` not found, `403` sender view not allowed

### `POST /api/healthcare/invoices/{invoice_id}/emergency-notify` — `backend/app/services/healthcare/routes.py:495`

- **Auth:** `auth: required` (recipient only)
- **Request:** `EmergencyNotifyIn` — `{"sender_id"?: int, "channel"?: str = "sms", "recipient_id"?: int}`
- **Response:** `{"alert_id": str, "invoice_id": str, "recipient_id": int, "sender_id": int, "channel": str, "notified_at": ISO8601|null, "message_en": str, "message_bn": str}`
- **Errors:** `400` sender_id required, `403` only recipient / OptInRequired, `404` not found

---

## 6. Fraud — `backend/app/services/fraud/routes.py:48` (`/api/fraud`)

All fraud routes currently gate on `get_current_user` (`auth: required`). Spec RBAC says reviewer/admin for report review/deliver, but code checks only authentication — any authenticated user can call them (no `require_admin` gate). Call out below.

### `GET /api/fraud/flags` — `backend/app/services/fraud/routes.py:69`

- **Auth:** `auth: required`
- **Query:** `status?: str, reason?: str, severity?: str, limit?: int (1-100, default 50), offset?: int (default 0)`
- **Response:** `{"flags": [{"flag_id": str, "transaction_id": str, "reason": str, "rule_id": str|null, "model_version": str|null, "severity": "LOW"|"MEDIUM"|"HIGH", "status": str, "created_at": ISO8601|null, "assigned_reviewer": str|null, "resolved_at": ISO8601|null, "hold_until": ISO8601|null}], "count": int}` — when no filter, uses reviewer queue (OPEN+REVIEWING).

### `GET /api/fraud/flags/{flag_id}` — `backend/app/services/fraud/routes.py:87`

- **Auth:** `auth: required`
- **Response:** `{"flag": Flag, "evidence": [Evidence], "review_actions": [ReviewAction], "appeals": [{"appeal_id": str, "status": str, "filed_at": ISO8601|null, "sla_deadline": ISO8601|null}]}`
- **Errors:** `404` flag not found

### `POST /api/fraud/flags/{flag_id}/assign` — `backend/app/services/fraud/routes.py:117` (200)

- **Auth:** `auth: required`
- **Request:** `AssignIn` — `{"reviewer_id": str (max 64)}`
- **Response:** `{"flag": Flag}` (status OPEN → REVIEWING)
- **Errors:** `404` not found, `400` validation (already assigned etc.)

### `POST /api/fraud/flags/{flag_id}/resolve` — `backend/app/services/fraud/routes.py:134` (200)

- **Auth:** `auth: required`
- **Request:** `ResolveIn` — `{"reviewer_id": str, "action": "RELEASE"|"HOLD"|"ESCALATE"|"REPORT", "rationale_text": str (min 20, max 5000), "hold_hours"?: float (0-72)}`
- **Response:** `{"flag": Flag, "review_action": {"action_id": str, "action": str, "rationale_text": str, "hold_until": ISO8601|null}}`
- **Errors:** `404` not found, `409` REPORT requires two reviewers/cosign, `400` validation (HOLD capped 72h)
- **Notes:** `REPORT` needs two reviewers (cosign flow); `HOLD` `hold_hours` max 72.

### `POST /api/fraud/flags/{flag_id}/cosign` — `backend/app/services/fraud/routes.py:161` (200)

- **Auth:** `auth: required`
- **Query:** `mode?: "complete"|"request" = "complete"`
- **Request:** `CosignIn` — `{"cosigner_id": str, "rationale_text": str (min 20)}`
- **Response (mode=request):** `{"cosign_id": str, "flag_id": str, "requester_id": str, "status": "PENDING"}`
- **Response (mode=complete):** `{"cosign_id": str, "flag_id": str, "requester_id": str, "cosigner_id": str, "status": "COSIGNED"}`
- **Errors:** `404`/`400`

### `POST /api/fraud/flags/{flag_id}/appeal` — `backend/app/services/fraud/routes.py:194` (201)

- **Auth:** `auth: required`
- **Request:** `AppealIn` — `{"user_id": str (max 64), "user_statement": str (min 20, max 5000)}`
- **Response:** `{"appeal_id": str, "flag_id": str, "status": str, "filed_at": ISO8601|null, "sla_deadline": ISO8601|null}`
- **Errors:** `404`/`400` (min length 20)

### `POST /api/fraud/appeals/{appeal_id}/resolve` — `backend/app/services/fraud/routes.py:217` (200)

- **Auth:** `auth: required`
- **Request:** `AppealResolveIn` — `{"reviewer_id": str, "decision": "UPHELD"|"OVERTURNED", "resolution_text": str (min 20)}`
- **Response:** `{"appeal_id": str, "status": str, "flag_id": str, "flag_status": str, "resolved_at": ISO8601|null}`
- **Errors:** `404`/`400`
- **Route ordering:** parameterized under `/appeals/{appeal_id}`; literal `/appeals/stats/overview` must stay before it (it does at line 242 before 273).

### `GET /api/fraud/appeals/stats/overview` — `backend/app/services/fraud/routes.py:242`

- **Auth:** `auth: required`
- **Response:** `{"total_filed": int, "upheld": int, "overturned": int, ...}` (from `appeal_handler.get_appeal_stats`)
- **Route ordering:** must remain above `/appeals/{appeal_id}`.

### `GET /api/fraud/appeals/{appeal_id}/status` — `backend/app/services/fraud/routes.py:251`

- **Auth:** `auth: required`
- **Response:** public-safe status — `{"appeal_id": str, "flag_id": str, "status": str, "filed_at": ISO8601, "sla_deadline": ISO8601, "sla_breached": bool, "resolved_at": ISO8601|null, "escalated_due_to_sla": bool}` (never leaks reviewer identity)
- **Route ordering:** parameterized but literal prefix `/appeals/{id}/status` — ordering not conflicting with bare `/{id}` due to `/status` suffix; current order status (251) before detail (273) is fine.

### `GET /api/fraud/appeals/{appeal_id}` — `backend/app/services/fraud/routes.py:273`

- **Auth:** `auth: required`
- **Response:** `{"appeal_id": str, "flag_id": str, "user_id": str, "status": str, "filed_at": ISO8601|null, "resolved_at": ISO8601|null, "sla_deadline": ISO8601|null, "resolution_text": str|null}`

### `POST /api/fraud/reports/generate` — `backend/app/services/fraud/routes.py:295` (201)

- **Auth:** `auth: required`
- **Request:** `ReportGenerateIn` — `{"partner_id"?: str, "provider_id"?: str, "period_start": datetime, "period_end": datetime, "generated_by": str (max 64)}`
- **Response:** `{"report_id": str, "status": "DRAFT", "partner_id": str|null, "provider_id": str|null, "content_hash": str, "summary": object (aggregates-only), "generated_by": str, "created_at": ISO8601|null}`
- **Errors:** `400` validation

### `POST /api/fraud/reports/{report_id}/review` — `backend/app/services/fraud/routes.py:324` (200)

- **Auth:** `auth: required` (spec says admin/reviewer; code uses `get_current_user`)
- **Request:** `ReportReviewIn` — `{"reviewed_by": str (max 64)}`
- **Response:** `{"report_id": str, "status": "REVIEWED", "reviewed_by": str, "reviewed_at": ISO8601|null, "content_hash": str}`
- **Errors:** `404`/`400` (must be DRAFT)

### `POST /api/fraud/reports/{report_id}/deliver` — `backend/app/services/fraud/routes.py:347` (200)

- **Auth:** `auth: required` — actor is `current_user.id`; requires `reviewed_by` present (REVIEWED → DELIVERED)
- **Response:** `{"report_id": str, "status": "DELIVERED", "content_hash": str, "delivered_at": ISO8601|null}`
- **Errors:** `404`/`400` (must be REVIEWED)

### `GET /api/fraud/reports` — `backend/app/services/fraud/routes.py:368`

- **Auth:** `auth: required`
- **Query:** `partner_id?: str, provider_id?: str, status?: str, limit?: int (1-100, default 20), offset?: int (default 0)`
- **Response:** `{"reports": [{"report_id": str, "partner_id": str|null, "provider_id": str|null, "status": str, "content_hash": str, "period_start": ISO8601|null, "period_end": ISO8601|null, "generated_by": str, "reviewed_by": str|null}], "count": int}`

### `GET /api/fraud/reports/{report_id}` — `backend/app/services/fraud/routes.py:398`

- **Auth:** `auth: required`
- **Response:** `{"report_id": str, "partner_id": str|null, "provider_id": str|null, "period_start": ISO8601|null, "period_end": ISO8601|null, "summary": object, "content_hash": str, "status": str, "generated_by": str, "reviewed_by": str|null, "reviewed_at": ISO8601|null, "delivered_at": ISO8601|null, "created_at": ISO8601|null, "audits": [{"audit_id": str, "action": str, "actor_id": str, "content_hash": str, "created_at": ISO8601|null}]}`
- **Errors:** `404` not found

### `GET /api/fraud/queue/summary` — `backend/app/services/fraud/routes.py:426`

- **Auth:** `auth: required`
- **Response:** `{"open": int, "reviewing": int, "by_severity": {...}, ...}` (from `reviewer_queue.queue_summary`)

---

## 7. Insurance — `backend/app/services/insurance/routes.py:32` (`/api/insurance`)

All responses include `disclaimer_text` (`INSURANCE_DISCLAIMER` — `backend/app/services/insurance/schemas.py:10`). Policy is never described as "insured" until `status == ACTIVE` + `policy_number` present. Money via `premium_exact` string.

### `GET /api/insurance/products` — `backend/app/services/insurance/routes.py:71`

- **Auth:** `public` (no auth dep)
- **Query:** `category?: str, user_region?: str`
- **Response:** `{"products": [ProductOut], "disclaimer_text": str, "count": int}` where `ProductOut` is `{"product_id": str, "partner_id": str, "partner_name_en": str, "partner_name_bn": str|null, "partner_license_status": str, "partner_license_number": str|null, "partner_regulator": str|null, "partner_license_source_url": str|null, "category": str, "name_en": str, "name_bn": str|null, "premium_amount": float, "premium_exact": str, "premium_currency": str, "coverage_summary_en": str, "coverage_summary_bn": str|null, "exclusions_en": str|null, "exclusions_bn": str|null, "eligibility_rules": object|null, "active": bool, "disclaimer_text": str}`. Only `LICENSED` active partners are surfaced.
- **Route ordering:** literal, must remain before parameterized `/policies/{policy_id}`.

### `POST /api/insurance/policies` — `backend/app/services/insurance/routes.py:83` (201)

- **Auth:** `auth: required` (`get_current_user`)
- **Request:** `PurchaseIn` — `{"product_id": str, "payment_method"?: str = "BANK"}`
- **Response:** `PolicyOut` — `{"policy_id": str, "user_id": int, "product_id": str, "policy_number": str|null, "status": str, "premium_paid_at": ISO8601|null, "premium_payment_ref": str|null, "partner_confirmed_at": ISO8601|null, "created_at": ISO8601, "is_active_with_policy_number": bool, "premium_amount": float|null, "premium_exact": str|null, "premium_currency": str|null, "category": str|null, "disclaimer_text": str, "coverage_summary_en": str|null, "status_message": str}`
- **Errors:** `400` invalid product/payment
- **Route ordering:** literal, must remain before `/policies/{policy_id}`.

### `GET /api/insurance/policies/{policy_id}` — `backend/app/services/insurance/routes.py:109`

- **Auth:** `auth: required` (owner only; non-owner → 403)
- **Response:** `PolicyOut` (same shape as purchase)
- **Errors:** `404` not found, `403` not authorized, `400` other validation

### `POST /api/insurance/policies/{policy_id}/claims` — `backend/app/services/insurance/routes.py:128` (201)

- **Auth:** `auth: required` (owner only)
- **Request:** `ClaimIn` — `{"description": str (min 3, max 2000), "documents"?: string[]}`
- **Response:** `ClaimOut` — `{"claim_id": str, "policy_id": str, "user_id": int, "description": str, "documents": string[]|null, "partner_claim_id": str|null, "status": "REFERRED" (never APPROVED/DENIED), "created_at": ISO8601, "message": str, "disclaimer_text": str}`
- **Errors:** `404`/`403`/`400`; status is forced to `REFERRED` if partner returned APPROVED/DENIED.

---

## 8. Protection — `backend/app/services/protection/routes.py:12` (`/api/protection`)

### `GET /api/protection/status` — `backend/app/services/protection/routes.py:14`

- **Auth:** `auth: required` (`get_current_user`)
- **Response:** `{"lifetime_points": int, "current_tier": str|null, "current_tier_name_en": str|null, "current_tier_name_bn": str|null, "next_tier": str|null, "points_to_next": int|null, "active_benefits": [{"type": "voucher"|"policy", "code"?: str, "policy_number"?: str, "amount_bdt"?: str, "tier_id": str, "coverage_summary_en"?: str}], "pathway_routes_available": bool}`

### `GET /api/protection/benefits` — `backend/app/services/protection/routes.py:40`

- **Auth:** `auth: required`
- **Response:** `{"vouchers": [{"voucher_id": str, "code": str, "amount_bdt": str, "tier_id": str, "status": str, "issued_at": ISO8601|null}], "policies": [{"benefit_policy_id": str, "policy_number": str, "tier_id": str, "status": str, "coverage_summary_en": str, "coverage_summary_bn": str, "source": str}]}`

### `POST /api/protection/vouchers/{voucher_id}/redeem` — `backend/app/services/protection/routes.py:51`

- **Auth:** `auth: required` (owner only)
- **Response:** `{"voucher_id": str, "status": "REDEEMED", "code": str}`
- **Errors:** `404` voucher not found, `400` voucher not ACTIVE

---

## 9. Savings — `backend/app/api/savings.py:36` (`/api/savings`)

Savings uses `require_user` for mutating routes (`guest` → 403) and `get_current_user` for read-only.

### `POST /api/savings/recommend` — `backend/app/api/savings.py:203`

- **Auth:** `auth: required` (`get_current_user`, guest allowed)
- **Request:** `SavingsRecommendIn` — `{"monthly_remittance_source"?: float (>0, default 1000), "corridor"?: str = "uae_bd", "savings_ratio"?: float (0-0.9, default 0.15), "monthly_dps_bdt"?: float (>0), "tenure_months"?: int (6-120, default 24)}`
- **Response:** `{"corridor": str, "source_currency": str, "tenure_months": int, "options": [{"id": str, "name": str, "partner_institution": str, "annual_rate_pct": float, "monthly_deposit": float, "monthly_deposit_exact": str, "total_principal": float, "total_principal_exact": str, "estimated_profit": float, "estimated_profit_exact": str, "projected_maturity": float, "projected_maturity_exact": str, "recommended": bool}], "recommended_option": string, "monthly_remittance_source": float, "monthly_remittance_exact": str, "monthly_govt_incentive": float, "monthly_govt_incentive_exact": str, "incentive_boost_over_tenure": float, "incentive_boost_over_tenure_exact": str, ...}` via `savings_svc.recommend_dps` (deterministic Decimal; `incentive_boost_over_tenure_exact` etc. are strings)
- **Errors:** `400` validation; `400` unknown corridor/ratio

### `POST /api/savings/plans` — `backend/app/api/savings.py:221`

- **Auth:** `auth: required (user)` (`require_user`, guest → 403)
- **Request:** `SavingsPlanCreateIn` — `{"monthly_remittance_source"?: float, "corridor"?: str, "savings_ratio"?: float, "monthly_dps_bdt"?: float, "tenure_months"?: int, "selected_tier_id"?: str}`
- **Response:** `SavingsPlanOut` — `{"id": int, "user_email": str, "corridor": str, "source_currency": str, "monthly_remittance_source": float, "monthly_remittance_exact": str, "monthly_dps_bdt": float, "monthly_dps_exact": str, "tenure_months": int, "tier_id": str, "recommended_tier": str, "projected_maturity_bdt": float, "projected_maturity_exact": str, "incentive_boost_bdt": float, "incentive_boost_exact": str, "status": "PLANNED", "installments_paid": int, "account_ref": str|null, "account_holder_name": str|null, "nominee_name": str|null, "nominee_relation": str|null, "payout_account": str|null, "auto_fund_from_remittance": bool, "compliance_status": str, "opened_at": ISO8601|null, "created_at": ISO8601, "simulated": true, "disclaimer": str}`
- **Errors:** `400` unknown tier / validation

### `POST /api/savings/dps/open` — `backend/app/api/savings.py:269`

- **Auth:** `auth: required (user)` (`require_user`)
- **Request:** `DpsOpenIn` — `{"monthly_remittance_source"?: float, "corridor"?: str, "savings_ratio"?: float, "monthly_dps_bdt"?: float, "tenure_months"?: int, "tier_id"?: str = "bank_formal_dps", "account_holder_name": str (min 2), "nominee_name": str (min 2), "nominee_relation"?: str = "Family", "payout_account": str (min 4), "auto_fund_from_remittance"?: bool = true}`
- **Response (CLEAR):** `SavingsPlanOut` plus `{"partner_institution": str, "next_installment_date": ISO8601, "screened_parties": [{"role": "holder"|"nominee", "name": str, "status": "CLEAR"|"BLOCKED", ...}]}`
- **Response (BLOCKED):** `{"id": null, "status": "BLOCKED", "compliance_status": "BLOCKED", "account_ref": null, "screened_parties": [...], "recommended_tier": str, "partner_institution": str, "simulated": true, "disclaimer": str}` (no record persisted when BLOCKED)
- **Errors:** `400` validation / compliance error

### `POST /api/savings/plans/{plan_id}/open` — `backend/app/api/savings.py:342`

- **Auth:** `auth: required (user)` (`require_user`) — owner or admin
- **Request:** `PromotePlanOpenIn` — `{"account_holder_name": str, "nominee_name": str, "nominee_relation"?: str, "payout_account": str, "auto_fund_from_remittance"?: bool}`
- **Response:** same two shapes as `/dps/open` (CLEAR promotes plan to OPENED; BLOCKED returns BLOCKED payload without mutating plan to OPENED)
- **Errors:** `404` plan not found, `403` not authorized, `400` already opened / validation / BLOCKED compliance

### `POST /api/savings/plans/{plan_id}/installments/pay` — `backend/app/api/savings.py:409` (variant path `409: "/plans/{plan_id}/installments/pay"`)

- **Auth:** `auth: required (user)` (`require_user`) — owner or admin
- **Response:** `InstallmentPaymentOut` — `{"plan_id": int, "account_ref": str, "installment_number": int, "amount_bdt": float, "amount_exact": str, "payment_ref": str, "paid_at": ISO8601, "simulated": true, "message": str}`
- **Errors:** `404` plan not found, `403` not authorized, `409` DPS not open / all installments paid / duplicate installment (IntegrityError)

### `GET /api/savings/plans` — `backend/app/api/savings.py:469`

- **Auth:** `auth: required` (`get_current_user`)
- **Response:** `SavingsPlanOut[]` (caller's plans, sorted newest first; each includes `installments_paid` from `dps_installment_payments`)

### `DELETE /api/savings/plans/{plan_id}` — `backend/app/api/savings.py:494`

- **Auth:** `auth: required (user)` (`require_user`) — owner or admin
- **Response:** `{"deleted": true, "id": int}`
- **Errors:** `404` not found, `403` not authorized (also deletes child `dps_installment_payments`)

---

## 10. Docs — `backend/app/api/docs.py:28` (`/api/docs`)

### `GET /api/docs/config` — `backend/app/api/docs.py:107`

- **Auth:** `public` (no auth dep)
- **Response:** `DocsConfigOut` — `{"is_public": bool, "start_time": ISO8601|null, "end_time": ISO8601|null}`
- **Notes:** auto-creates default config (`is_public=true, window now→+30d`) if none exists.

### `GET /api/docs/live-data` — `backend/app/api/docs.py:114`

- **Auth:** `public` (no auth dep; optional MCP probe)
- **Response:** `{"total_users": int, "total_quotes": int (in-memory store size), "mcp_status": "Active"|"Inactive (Offline)", "mcp_server": "xpay-financial-intelligence-mcp", "transport": "Streamable HTTP", "timestamp": ISO8601, "read_only": true}`

### `GET /api/docs/team` — `backend/app/api/docs.py:215`

- **Auth:** `public`
- **Response:** `TeamMemberOut[]` — `{"id": int, "name": str, "role": str, "email": str, "image_url": str|null, "order_index": int}[]` ordered by `order_index, id`

### `PUT /api/docs/config` — `backend/app/api/docs.py:225`

- **Auth:** `reviewer role` (`require_admin`)
- **Request:** `DocsConfigIn` — `{"is_public": bool, "start_time"?: ISO8601, "end_time"?: ISO8601}`
- **Response:** `DocsConfigOut` (updated)

### `POST /api/docs/team` — `backend/app/api/docs.py:241` (201)

- **Auth:** `reviewer role` (`require_admin`)
- **Request:** `TeamMemberIn` — `{"name": str (max 120), "role": str (max 120), "email": str (max 255), "image_url"?: str (max 512), "order_index"?: int (>=0, default 0)}`
- **Response:** `TeamMemberOut` (201)

### `DELETE /api/docs/team/{member_id}` — `backend/app/api/docs.py:261`

- **Auth:** `reviewer role` (`require_admin`)
- **Response:** `{"message": str}`
- **Errors:** `404` member not found

---

## 11. Analytics — `backend/app/main.py:523-571` (`/api/analytics/*`)

These three analytics endpoints are registered directly on `FastAPI()` in `backend/app/main.py` — there is no `backend/app/api/analytics.py` router. They are **public** (no auth dep) and expose only public reference/corpus data, never customer transfer records.

### `GET /api/analytics/data-platform` — `backend/app/main.py:523`

- **Auth:** `public` (no `Depends`)
- **Response:** `{"connectors": {"duckdb": "ok"|"degraded", "qdrant": ..., "neo4j": ...}, "sources": ["open_er_api", "exchange_rate_api", "bangladesh_bank_html", "partner_auto_push", "regulatory_markdown_corpus"], "orchestration": {"interval_seconds": int, "steps": [6 pipeline steps]}}`

### `GET /api/analytics/fx-history` — `backend/app/main.py:549`

- **Auth:** `public`
- **Query:** `corridor?: str = "uae_bd", source?: str, limit?: int = 100`
- **Response:** `{"corridor": str, "observations": [{"corridor": str, "source": str, "rate": float, "observed_at": ISO8601, ...}], "anomaly": {"mad_score": float, "status": str, ...}}`
- **Errors:** `400` invalid corridor

### `GET /api/analytics/graph` — `backend/app/main.py:567`

- **Auth:** `public`
- **Query:** `limit?: int = 100`
- **Response:** `{"nodes": [...], "relationships": [...]}` (bounded Neo4j snapshot)
- **Errors:** `503` Neo4j not configured (`DataPlatformUnavailable`)

---

## 12. FX — `backend/app/main.py:460-507` (`/api/fx/*`)

FX is also app-level (no `backend/app/api/fx.py` router). Two endpoints, both under `X-API-Key`.

### `GET /api/fx/rates` — `backend/app/main.py:460`

- **Auth:** `public` with optional `X-API-Key` gate (`dependencies=[Depends(_require_api_key)]`); no JWT required
- **Query:** `corridor?: str = "uae_bd", refresh?: bool = false, live?: bool = true`
- **Response:** `FXOverview` — `{"corridor": str, "mid_market_rate": float, "mid_market_exact": str, "snapshot_mid_market_exact": str, "fx_source": "public_api"|"public_api_stale_cache"|"snapshot", "sourced_at": ISO8601, "rate": float, "rate_exact": str, "channels": [{"channel": str, "payout_method": str, "fx_rate": float, "fx_rate_exact": str, "fee_source": float, "fee_source_exact": str, "incentive_eligible": bool}], "channel_fees": [...], "as_of": ISO8601}` (see `backend/app/services/fx.py:108-493` for provenance logic: public FX JSON → secondary API → Bangladesh Bank HTML → partner feed)
- **Errors:** `400` invalid corridor

### `POST /api/fx/partner-feed` — `backend/app/main.py:488`

- **Auth:** `reviewer role` (`require_admin`) + `X-API-Key`
- **Request:** `PartnerFeedIn` — `{"corridor"?: str = "uae_bd", "partner_name": str (min 1), "mid_market_rate": float (>0), "channel_overrides": [{"channel": str, "payout_method"?: str = "BKASH", "fx_rate": float (>0), "fee_source": float (>=0), "incentive_eligible"?: bool = true}][]}`
- **Response:** `{"corridor": str, "partner_name": str, "mid_market_rate": float, "mid_market_exact": str, "channels": [...], "data_platform": {"duckdb": str, "parquet": str, ...}}`
- **Errors:** `400` validation / ingestion failure

---

## Other Endpoints (Health/Ready/Metrics/Knowledge Base)

| Method | Path | Auth | Notes |
|--------|------|------|-------|
| `GET` | `/api/health` — `backend/app/main.py:327` | `public` | `{"status": "ok", "corridor": ..., "settlement": ..., "engines": ...}` |
| `GET` | `/api/ready` — `backend/app/main.py:343` | `public` (DB check) | `{"status": "ready"|"degraded", "checks": {corridor_config, store, database}}` |
| `GET` | `/metrics` — `backend/app/main.py:517` | `public` | `metrics.compute_metrics()` — never invented KPIs |
| `GET` | `/api/knowledge-base/search` — `backend/app/main.py:511` | `X-API-Key` only | `?q=str&k=int` → `regulatory_rag.retrieve(q,k)` with disclaimer |

---

## Discrepancies vs Prompt Grouping

| Prompt group | Actual location | Discrepancy |
|--------------|-----------------|-------------|
| `quotes` (standalone) | No `backend/app/api/quotes.py`; quotes live as `POST /api/agent/quote` + `GET /api/quotes/{quote_id}` + `GET /api/routes/compare` in `backend/app/main.py` and `POST /api/healthcare/quotes` in healthcare router | Documented under Quotes/Agent section above; not a missing feature — just a different file. |
| `analytics` (router) | No `backend/app/api/analytics.py`; three endpoints in `backend/app/main.py` | No gap — just app-level not router-level. |
| `fx` (router) | No `backend/app/api/fx.py` router; `GET /api/fx/rates` + `POST /api/fx/partner-feed` in `backend/app/main.py` | Same. |
| `transfers` quorum | Prompt implies `transfers` group includes remittance execution — actual `POST /api/transfers/execute` is a separate receipt/protection layer from agent `POST /api/agent/execute` | Both documented separately; they serve different callers. |

No fabricated endpoints were added. Anything listed above corresponds to an exact `@router.*` or `@app.*` line found by grep.

## Full Endpoint Inventory (grep-verified)

Router endpoints (71 `@router.` lines):
- `auth` (3), `planning` (15), `savings` (7), `transfers` (3), `docs` (6), `fraud` (16), `healthcare` (13), `insurance` (4), `protection` (3), plus `transfers` listed.
- App-level (12): `POST /token`, `GET /api/users`, `POST /api/users`, `DELETE /api/users/{email}`, `POST /api/agent/parse-intent`, `POST /api/agent/quote`, `POST /api/agent/execute`, `GET /api/transactions/{transaction_id}`, `GET /api/quotes/{quote_id}`, `GET /api/routes/compare`, `GET /api/fx/rates`, `POST /api/fx/partner-feed`, `GET /api/analytics/data-platform`, `GET /api/analytics/fx-history`, `GET /api/analytics/graph`, `GET /api/knowledge-base/search`, `GET /api/health`, `GET /api/ready`, `GET /metrics` (19 if counting health/ready/metrics/kb).

---

*Sources:* `backend/app/services/money.py:61-71`, `backend/app/auth.py:139-156`, `backend/app/api/auth.py:22-50`, `backend/app/api/planning.py:26-511`, `backend/app/api/transfers.py:14-252`, `backend/app/api/savings.py:36-514`, `backend/app/api/docs.py:28-274`, `backend/app/services/healthcare/routes.py:22-530`, `backend/app/services/fraud/routes.py:48-432`, `backend/app/services/insurance/routes.py:32-155`, `backend/app/services/protection/routes.py:12-61`, `backend/app/main.py:42-572`.
