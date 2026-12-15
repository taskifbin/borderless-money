# xPay — Architecture (Verified)

All claims below were verified via `read`/`grep` before writing. Line numbers are exact at time of generation; if a claim is absent, it is flagged as regression — no invention.

---

## 1. Component Diagram: Frontend → Backend (FastAPI) → Services → PostgreSQL / MCP / LLM

```
┌──────────────────────────────────────────────────────────────────────┐
│ Frontend (Next.js 14 App Router)                                     │
│ frontend/app/layout.tsx:3  `import { AuthProvider } from            │
│                              "@/context/AuthContext"`               │
│ frontend/app/layout.tsx:21-22 `<LanguageProvider><AuthProvider>     │
│                              {children}</AuthProvider>`              │
│ + Voice (Web Speech API) + B2B REST callers                          │
└──────────────────────────────┬───────────────────────────────────────┘
                               │ fetch → Authorization: Bearer <JWT>
                               │       → X-API-Key (optional)
                               │       → Idempotency-Key / X-Request-ID
                               ▼
┌──────────────────────────────────────────────────────────────────────┐
│ Backend — FastAPI (backend/app/main.py)                              │
│ backend/app/main.py:79 `app = FastAPI(title="xPay API", ...)`       │
│ backend/app/main.py:86-94 `app.include_router(auth_router)` +       │
│   docs_router + planning_router + savings_router + transfers_router  │
│   + protection_router + healthcare_router + insurance_router +       │
│   fraud_router                                                       │
│ Middleware:                                                          │
│  backend/app/main.py:110 request_id_middleware (X-Request-ID)        │
│  backend/app/main.py:131 rate_limit_middleware (per-IP fixed window) │
│  backend/app/main.py:96  CORSMiddleware (allow_origins =             │
│                              config.CORS_ORIGINS)                    │
│ Lifespan: backend/app/main.py:64 `data_platform.run_scheduled_ingestion()` │
└──────────────────────────────┬───────────────────────────────────────┘
                               │ direct Python imports (fallback) +
                               │ MCP Streamable HTTP (when available)
                               ▼
┌──────────────────────────────────────────────────────────────────────┐
│ Services (backend/app/services — verified via glob listing)          │
│  routing_scorer.py   corridor rail pricing & EV ranking              │
│  compliance.py       OFAC fuzzy screening + pacs.008 mapping         │
│  gnn_risk.py         pre_settlement_check (RegTech)                  │
│  incentive.py        True Net Receive + 2.5% BD incentive            │
│  money.py            exact Decimal (DB is storage only)              │
│  corridor.py         JSON corridor configs + sanctions lists         │
│  llm.py              bounded LLM gateway (is_enabled() gate)         │
│  explainer.py        grounded bilingual explanations                 │
│  quotes.py           quote lifecycle (TTL, revalidate, consume)      │
│  protection/tiers.py + points_ledger.py + eligibility.py            │
│  planning/ai_planner.py + default_planner.py + plan_manager.py      │
│  savings.py / healthcare/* / insurance/* / fraud/* / mcp/*           │
└──────────────┬────────────────────┬──────────────────┬───────────────┘
               │                    │                  │
               ▼                    ▼                  ▼
     ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐
     │ PostgreSQL      │  │ MCP Servers     │  │ LLM Gateway     │
     │ (AsyncSession)  │  │ (read-only)     │  │ (optional)      │
     │ users, plans,   │  │ corridors:8002  │  │ OpenAI-compat   │
     │ categories,     │  │ compliance:8003 │  │ XPAY_LLM_API_KEY│
     │ expenses,       │  │ financial-intel │  │ XPAY_LLM_BASE_URL│
     │ savings_plans,  │  │  :8001          │  │ XPAY_LLM_MODEL  │
     │ protection_     │  │                 │  │ gpt-4o-mini     │
     │ ledger etc.     │  │                 │  │ (default)       │
     └─────────────────┘  └─────────────────┘  └─────────────────┘
```

### Verification trail

- **Frontend entry**: `frontend/app/layout.tsx:3` imports `AuthProvider` from `@/context/AuthContext`; `frontend/app/layout.tsx:21-22` wraps children with `<LanguageProvider><AuthProvider>`. Alternative provider exists at `frontend/app/providers/AuthProvider.tsx:6` (legacy/alternate shape).
- **Backend entry**: `backend/app/main.py:1-27` module docstring lists contracts; `backend/app/main.py:79` creates `FastAPI`; `backend/app/main.py:86-94` mounts all routers; `backend/app/main.py:58-60` imports `auth, corridor, ... llm, routing_scorer, compliance, orchestrator`.
- **Services exist**: `glob backend/app/services/**` returns `routing_scorer.py`, `compliance.py`, `protection/tiers.py`, `planning/ai_planner.py`, `gnn_risk.py`, `money.py`, `quotes.py`, `healthcare/*`, `insurance/*`, `fraud/*`, `mcp/*` — all present on disk.
- **MCP wiring**: `backend/app/agent/orchestrator.py:29-38` tries `from app.mcp import client`; `backend/app/agent/orchestrator.py:49-66` defines `_mcp_call_or_fallback` (MCP first, direct import fallback); call sites at `orchestrator.py:256` (`score_route`), `orchestrator.py:369` (`screen_ofac`), `orchestrator.py:444` (`check_bb_incentive`/`risk_score`).
- **LLM wiring**: `backend/app/agent/orchestrator.py:188` gated by `llm.is_enabled()`; `backend/app/services/planning/ai_planner.py:174-180` gates on `llm_mod.is_enabled()`.
- **DB**: `backend/app/auth.py:23` `from app.db.database import get_db`; `backend/app/main.py:326-346` `ready()` probes `AsyncSession` + `select(User)`; `backend/app/api/planning.py:18,20` imports `get_db` + `AsyncSession`.

---

## 2. Orchestrator Flow: Intent → LangGraph → Tool Calls → Compliance → Execute

`backend/app/agent/orchestrator.py:1-19` header declares: Layer B is a LangGraph state machine over deterministic Layer A tools; agent never does math itself.

### State

`backend/app/agent/orchestrator.py:114` `LANGGRAPH_AVAILABLE = True` (import guard at `orchestrator.py:113` `from langgraph.graph import END, StateGraph`).
`backend/app/agent/orchestrator.py:120` `class AgentState(TypedDict, total=False)` with fields `mode`, `text`, `amount`, `payout_method`, `parsed_intent`, `routes`, `selected_route`, `risk`, `compliance`, `decision`, `execution`, `transaction`, `explanation_log`, `quote_id`, `bound_quote_id`, `confirmed`, `deadline_hours`, plus optional `planning_result`/`healthcare_result`/`insurance_result`.

### Nodes (all verified as functions)

| Node | Defined at | Layer A tool(s) called | State written |
|------|------------|------------------------|---------------|
| `parse_intent_node` | `orchestrator.py:176` | `intent_parser.parse_intent` (`orchestrator.py:181`) + bounded LLM fallback (`orchestrator.py:188-205` `llm.complete_json` + schema validation) | `parsed_intent`, `amount`, `payout_method`, `recipient_name`, `deadline_hours`, `llm_used` |
| `score_routes_node` | `orchestrator.py:226` | Corridors MCP `score_route` (`orchestrator.py:256-260`) → fallback `corridors_server.score_route` (`orchestrator.py:246`) → fallback `routing_scorer.score_routes` (`orchestrator.py:253`); also issues quote via `quotes.create_quote` (`orchestrator.py:315`) | `routes`, `selected_route`, `quote_id`, `quote_expires_at` |
| `check_compliance_node` | `orchestrator.py:333` | Compliance MCP `screen_ofac` (`orchestrator.py:369`), `check_bb_incentive` (`orchestrator.py:444`), `risk_score` (`orchestrator.py:449`) with fallbacks to `compliance.screen_party` / `gnn_risk.pre_settlement_check` (`orchestrator.py:362,441,457`); RAG via `regulatory_rag.retrieve` / MCP `search_regulatory_guidance` (`orchestrator.py:503-512`) | `risk`, `compliance`, `decision` (`CLEAR`/`FUZZY_MATCH_REVIEW`/`HIGH_RISK_REVIEW`/`BLOCKED`) |
| `execute_node` | `orchestrator.py:518` | Quote-binding gate (`orchestrator.py:528-566` `quotes.revalidate`/`consume_quote`); `settlement_adapter.get_settlement_adapter` + `settlement.execute` (`orchestrator.py:522,577`); `compliance.to_pacs_008` (`orchestrator.py:622`); `store.save_transaction` (`orchestrator.py:623`) | `execution`, `transaction`, `quote_binding` |
| `record_hold_node` | `orchestrator.py:638` | `store.save_transaction` audit-only, no settlement (`orchestrator.py:666`) | `transaction` with `status` `COMPLIANCE_REVIEW`/`BLOCKED` |
| `explain_decision_node` | `orchestrator.py:670` | `explainer.build_explanations` (`orchestrator.py:715`); optional LLM paraphrase via `llm.complete_text` (`orchestrator.py:716`) | `explanation_en`, `explanation_bn`, `explanation_meta`, `explanation_log` |
| `planning_node` / `healthcare_quote_node` / `insurance_browse_node` | `orchestrator.py:789,757,773` | deterministic preview/catalog only | `planning_result` / `healthcare_result` / `insurance_result` |

### Graph wiring

`backend/app/agent/orchestrator.py:873` `def _build_graph()`:
- `orchestrator.py:874` `workflow = StateGraph(AgentState)`
- `orchestrator.py:875-883` `add_node` for 9 nodes
- `orchestrator.py:884` `set_entry_point("parse_intent")`
- `orchestrator.py:885` conditional edge `parse_intent → _route_after_parse` (`orchestrator.py:828`) branching to `planning`/`healthcare`/`insurance`/`score_routes`
- `orchestrator.py:889-891` edges `planning|healthcare|insurance → explain_decision`
- `orchestrator.py:892` `score_routes → check_compliance`
- `orchestrator.py:893` conditional edge `check_compliance → _should_execute` (`orchestrator.py:838`) branching to `execute` (only when `mode=="execute"` and `decision=="CLEAR"`) / `record_hold` / `explain`
- `orchestrator.py:897-899` edges `execute|record_hold → explain_decision → END`
- `orchestrator.py:906` `run()` invokes `_COMPILED.invoke(state)` when LangGraph available, else `orchestrator.py:939` `_run_sequential` with identical node order (verified branch checks at `orchestrator.py:846-870`).

### Gate rule (verbatim)

`backend/app/agent/orchestrator.py:838-843`:
```python
def _should_execute(state):
    if state.get("mode") != "execute" or state.get("error"):
        return "explain"
    if state.get("decision") == "CLEAR":
        return "execute"
    return "record_hold"
```
Enforced in `backend/app/main.py:382-406` `POST /api/agent/execute` which also enforces `require_user` (guest 403), `Idempotency-Key` replay, and `quote_id + confirmed=true` binding.

---

## 3. Auth Flow: JWT + Cookie, AuthProvider Hydration, Protected Layouts

### Backend — JWT issuance & validation

`backend/app/auth.py:27-32`:
- `SECRET_KEY = os.environ.get("XPAY_JWT_SECRET", "CHANGE_ME_SECRET_KEY_XPAY_DEMO_INSECURE_...")`
- `ALGORITHM = "HS256"`, `ACCESS_TOKEN_EXPIRE_MINUTES = 60`, `oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")`.

`backend/app/auth.py:65-70` `create_access_token(data, expires_delta)` copies claims, adds `exp = now + delta`, encodes with `HS256`.
`backend/app/auth.py:73-82` `decode_token(token)` decodes or raises 401.
`backend/app/auth.py:118-136` `get_current_user(token=Depends(oauth2_scheme), db=Depends(get_db))` decodes, checks `sub`+`role`, queries `User` via `AsyncSession` (`select(User).where(User.email==email_lower)`), 401 if missing.
`backend/app/auth.py:139-146` `require_admin` checks `role=="admin"` else 403.
`backend/app/auth.py:149-156` `require_user` checks `role in ("user","admin")` else 403 with message *"Guest role has read-only access."*

`backend/app/main.py:188-212` `POST /token` uses `OAuth2PasswordRequestForm`, queries `User` via `AsyncSession`, `verify_password`, returns `{access_token, token_type:"bearer", role, email}`.

All remittance endpoints declare `Depends(_require_api_key)` plus `Depends(get_current_user)` or `require_user` (execute): verified at `backend/app/main.py:356` (`parse-intent`), `369` (`quote`), `382` (`execute`), `409` (`get_transaction`), `417` (`get_quote`), `426` (`compare`), and `backend/app/api/planning.py:87-89` (`create_plan` etc.).

### Frontend — Hydration

**Canonical provider**: `frontend/context/AuthContext.tsx:24` `export function AuthProvider`:
- `AuthContext.tsx:19-23` `API_BASE = NEXT_PUBLIC_API_BASE_URL || NEXT_PUBLIC_API_BASE || "http://localhost:8000"`.
- `AuthContext.tsx:30-41` `useEffect` hydrates `xpay_token`/`xpay_role`/`xpay_email` from `localStorage` on mount, `setLoading(false)`.
- `AuthContext.tsx:43-91` `login(email,password)` POSTs `application/x-www-form-urlencoded` to `${API_BASE}/token`, stores `access_token`/`role`/`email` in state + `localStorage` + cookie `document.cookie = xpay_token=${newToken}; path=/; max-age=604800` (7 days).
- `AuthContext.tsx:94-102` `logout()` clears state + `localStorage` + cookie `max-age=0`.
- `AuthContext.tsx:105` `isAuthenticated = !!token`; `AuthContext.tsx:108` provides `{token, role, email, isAuthenticated, login, logout, loading}`.

Alternate shim exists at `frontend/app/providers/AuthProvider.tsx:6` (decodes JWT via `atob`, exposes `{user, loading, signout, refresh}`) — not the canonical import used in `frontend/app/layout.tsx:3`.

**API callers** attach `Authorization: Bearer <token>` via `localStorage.getItem("xpay_token")` — verified at `frontend/lib/api.ts:10`, `frontend/app/planning/page.tsx:13`, `frontend/app/healthcare/page.tsx:9`, `frontend/app/insurance/page.tsx:10`.

### Middleware (cookie)

`frontend/middleware.ts:5` `protectedPaths = ["/admin"]`; `middleware.ts:10` reads `request.cookies.get("xpay_token")?.value`; `middleware.ts:15-20` redirects unauthenticated `/admin/*` to `/login`; matcher `middleware.ts:32-33` `["/admin/:path*", "/login"]`. Note: `/` is guest-readable client-side (see `middleware.ts:6` comment).

### Protected layouts (client-side gate)

All guarded segments use the same pattern (verified via `grep ProtectedLayout`):

- `frontend/app/planning/layout.tsx:1-17`: `"use client"`; `useAuth()` from `@/context/AuthContext`; `useEffect` redirects to `/auth/signin?next=<pathname>` when `!loading && !isAuthenticated`; `loading` shows spinner; `!isAuthenticated` returns `null`; otherwise renders `<TopNav/>{children}`.
- `frontend/app/healthcare/layout.tsx:1-16` — identical (returns `{children}` without TopNav).
- `frontend/app/insurance/layout.tsx:1-16` — identical.
- `frontend/app/fraud/review/layout.tsx:1-16` — identical.

Verified that `frontend/app/layout.tsx:3` is the root that provides `AuthProvider`, so all layouts can call `useAuth`.

---

## 4. Determinism Boundary

> LLM **extracts intent / drafts text**. Deterministic code **scores routes, screens compliance, decides tier/points, enforces floors, computes amounts**. DB is storage only.

```
                  ALLOWED (LLM)                      FORBIDDEN (LLM)
           ┌─────────────────────────┐       ┌──────────────────────────────┐
           │ parse free text →       │       │                              │
           │  intent fields          │       │  route EV ranking            │
           │  draft rationale words  │       │  compliance decision         │
           │  paraphrase explanation │       │  tier/points math            │
           │  propose draft %s       │       │  floor enforcement           │
           │  (always validated)     │       │  amount allocation           │
           └──────────┬──────────────┘       └──────────────┬───────────────┘
                      │                                     │
                      ▼                                     ▼
              ┌──────────────┐                    ┌──────────────────┐
              │ llm.py       │                    │ Python Decimal   │
              │ is_enabled() │                    │ quantize()       │
              │ complete_*() │                    │ largest-remainder│
              └──────────────┘                    └──────────────────┘
```

### Where LLM is allowed (bounded, schema-validated, fallback to deterministic)

| Surface | File:line | LLM role | Guardrail |
|---------|-----------|----------|-----------|
| Intent fallback when rule parser found no amount | `backend/app/agent/orchestrator.py:188-203` | `llm.complete_json(transcript, INTENT_SCHEMA)` extracts `amount/currency/recipient` | Only when `parsed["amount"] is None` and `parsed["payout_method"] is None` and `llm.is_enabled()`; result coerced via `float(response["amount"])` and logged; failure appends *"LLM fallback failed — please rephrase"* |
| Explanation paraphrase | `backend/app/agent/orchestrator.py:716` `lambda p: llm.complete_text(p)[0]` passed to `explainer.build_explanations` | Drafts EN/BN sentences from `explanation_log` | Numbers are ground-checked; `explainer` falls back to deterministic template when `llm_fn is None` |
| Planning draft proposal | `backend/app/services/planning/ai_planner.py:208-265` `llm_mod.complete_text(SYSTEM_PROMPT + user_msg)` → `json.loads` → `_coerce_pcts` → `_enforce_floors` → `allocate_amounts` | Proposes `categories[].percentage` | Percentages coerced to int (`ai_planner.py:153` rejects `30.5`), sum must be 100, len 4-7 (`ai_planner.py:222`), floors enforced (`ai_planner.py:225`), amounts recomputed server-side (`ai_planner.py:262` `allocate_amounts`), fixed amounts checked before LLM (`ai_planner.py:193-204`), hard fallback to `default_planner.baseline_draft` (`ai_planner.py:270`) |

### Where LLM is never allowed (deterministic — must not be delegated)

| Deterministic domain | File:line | What it does | Why LLM must not touch it |
|---------------------|-----------|--------------|---------------------------|
| **Route scoring** | `backend/app/services/routing_scorer.py:44-170` `score_routes()` | Loads corridor config, iterates rails, calls `calculate_true_net_receive_exact` with `govt_incentive_rate` only if `incentive_eligible`, computes `reliability_adjusted_net = true_net * success`, eligibility `missing_fee_data → incomplete`, stable sort by `reliability_adjusted_net_exact` (`routing_scorer.py:160`), deadline filter (`routing_scorer.py:152`) | Money; ranking must be reproducible byte-for-byte |
| **Compliance screening** | `backend/app/services/compliance.py:189-281` `screen_party()` + `compliance.py:284-297` `screen_transaction()` | Normalizes names, plain Jaro (not Winkler), token coverage, `THRESHOLDS` (`review_full_name 0.90`, `token_floor 0.80`), decisions `CLEAR/FUZZY_MATCH_REVIEW/BLOCKED` with rationale | Legal; threshold must be auditable |
| **Tier eligibility** | `backend/app/services/protection/tiers.py:13-28` `get_tier_by_points`/`get_next_tier` (sorted by `required_points`) + `tiers.py:30-42` `is_pathway_rail` | Derives tier from `lifetime_points` via sorted scan | Benefit; must not be prompt-injectable |
| **Points award** | `backend/app/services/protection/tiers.py:44-63` `points_for_transfer`/`points_for_savings` | `floor(amount/100)*per_100`, `is_pathway` gate with `min_send_aed_for_pathway_credit`, ledger dedup on `(transfer_id,source)` (`points_ledger.py:10`) | Financial liability |
| **Floor enforcement** | `backend/app/services/planning/ai_planner.py:24` `FLOORS={"Household Expenses":30,"Emergency Fund":5}` + `ai_planner.py:52-150` `_enforce_floors` (auto-add, bump, steal proportionally, renormalize to 100) | Guarantees Household ≥30, Emergency ≥5 even if LLM omitted them | Household safety; `default_planner.py:27` mirrors, `default_planner.py:163` asserts |
| **Amount allocation** | `backend/app/services/planning/ai_planner.py:28-39` `allocate_amounts` + `plan_manager.py:29-33` `compute_allocated_amount` | `largest-remainder` on `total_cents`, `Decimal` half-up, sums exactly to `monthly` | Money; `plan_manager.py:22-26` validates `sum==100.00` |
| **Consent FSM** | `backend/app/services/planning/consent_manager.py:17-50` `set_consent` + `53-68` `attach_recipient` (PENDING) | PENDING→ACTIVE only on recipient GRANTED; REVOKED freezes | Privacy |
| **Quote binding** | `backend/app/agent/orchestrator.py:528-566` + `backend/app/services/quotes.py` (revalidate/TTL/consume) | TTL, single-use, route+amount pinning | Settlement integrity |

---

## 5. Route-Ordering Rule + The 067eb63 Fix

### Rule: FastAPI matches top-down — literal before parameterized

FastAPI (Starlette) matches routes in declaration order. If `@router.get("/plans/{plan_id}")` is registered before `@router.post("/plans/draft")`, a request to `/api/planning/plans/draft` is captured as `plan_id="draft"` (422/404), not as the draft handler. Literal segments must precede param segments within the same prefix.

### The 067eb63 regression and fix

Commit `067eb63` message (verified via `git show 067eb63`):

> *Diagnose: /draft after /{plan_id} shadowed as UUID → 422 with `plan_id` in `loc`*  
> *Fix A — Route shadowing: move `@router.post("/plans/draft")` before `@router.get("/plans/{plan_id}")` (list, current, draft, get, put, delete).*

Diff (`git show 067eb63 -- backend/app/api/planning.py`) confirms `@router.get("/plans/{plan_id}")` was moved **below** all literal planning routes.

### Current verified order (must stay)

`backend/app/api/planning.py` declaration order:

```
 87 @router.post("/plans")                          ← create
149 @router.get("/plans")                           ← list
160 @router.get("/plans/current")                   ← literal  (verified)
209 @router.post("/plans/draft")                    ← literal  (verified)
219 @router.get("/plans/{plan_id}")                 ← param    (verified)
282 @router.put("/plans/{plan_id}/recipient")       ← param subroutes
310 @router.delete("/plans/{plan_id}/recipient")
328 @router.put("/plans/{plan_id}/allocations")
349 @router.post("/plans/{plan_id}/expenses")
396 @router.post("/plans/{plan_id}/receipts")
439 @router.get("/plans/{plan_id}/report")
448 @router.post("/plans/{plan_id}/consent")
468 @router.get("/plans/{plan_id}/notifications")
504 @router.post("/plans/{plan_id}/notifications/{notification_id}/read")
```

`"/plans/current"` at line 160 and `"/plans/draft"` at line 209 both precede `"/plans/{plan_id}"` at line 219 — so both literals are safe.

### Tests that enforce it (run in CI)

- `backend/tests/test_route_ordering.py:1` *"Route-ordering regression — literal before parameterized."*
  - `test_planning_routes_still_not_shadowed` (`test_route_ordering.py:30-35`) asserts `paths.index("/api/planning/plans/draft") < paths.index("/api/planning/plans/{plan_id}")`.
  - `test_healthcare_routes_not_shadowed` (`test_route_ordering.py:15-18`): `"/api/healthcare/providers/search"` before `"/api/healthcare/providers/{provider_id}"`.
  - `test_fraud_routes_not_shadowed` (`test_route_ordering.py:20-24`): `"/api/fraud/flags"` before `"/api/fraud/flags/{flag_id}"`.
  - `test_insurance_routes_not_shadowed` (`test_route_ordering.py:26-28`): `"/api/insurance/products"` before `"/api/insurance/policies/{policy_id}"`.

- `backend/tests/test_planning.py:280-289` duplicates the planning check with explicit `("POST"` method assertion): `draft_idx < param_idx` and `"POST" in draft_methods`.

**Regression flag**: if any literal is moved after its param sibling, `test_route_ordering.py` and `test_planning.py:280` fail, and `/draft` and `/current` return 422 with `loc: ["path","plan_id"]`.

### Why this rule matters here

Planning is the only router that has both a **collection literal** (`/plans/current`, `/plans/draft`) and a **member param** (`/plans/{plan_id}`) sharing `/api/planning/plans/`. The other routers isolate literals vs params by deeper prefix (`/providers/search` vs `/providers/{id}`), so they never collided — but the same guard is enforced for consistency (`AGENT.md:122` documents the rule).

---

## Verification Summary

| Claim | Verified at | Status |
|-------|-------------|--------|
| Root layout wraps AuthProvider | `frontend/app/layout.tsx:3,21-22` | OK |
| FastAPI mounts all routers | `backend/app/main.py:86-94` | OK |
| Services exist | `glob backend/app/services/**` | OK (all files found) |
| Orchestrator StateGraph + fallback | `backend/app/agent/orchestrator.py:113-114,873-900,906,938` | OK |
| Nodes `parse_intent, score_routes, check_compliance, execute, record_hold, explain_decision` + planning branches | `orchestrator.py:176,226,333,518,638,670,757,773,789` | OK |
| Gate `CLEAR → execute else hold` | `orchestrator.py:838-843` | OK |
| Auth JWT HS256 + OAuth2PasswordBearer | `backend/app/auth.py:27-32,65,73,118,139,149` | OK |
| `POST /token` issues JWT | `backend/app/main.py:188-212` | OK |
| AuthProvider hydrates localStorage + cookie | `frontend/context/AuthContext.tsx:30-41,87-91` | OK |
| Protected layouts gate | `frontend/app/planning/layout.tsx:6-17` (and healthcare/insurance/fraud) | OK |
| Middleware cookie gate for /admin | `frontend/middleware.ts:5,10,15` | OK |
| LLM only for intent-draft/paraphrase | `orchestrator.py:188,716` + `planning/ai_planner.py:208` | OK |
| Routing scorer deterministic | `backend/app/services/routing_scorer.py:44` | OK |
| Compliance deterministic | `backend/app/services/compliance.py:189,284` | OK |
| Tier/points deterministic | `backend/app/services/protection/tiers.py:30,44` | OK |
| Floors + allocation deterministic | `backend/app/services/planning/ai_planner.py:24,28,52` | OK |
| `/plans/current` and `/plans/draft` before `/plans/{plan_id}` | `backend/app/api/planning.py:160,209 < 219` | OK |
| Commit 067eb63 fixed shadowing | `git show 067eb63` | OK |
| Tests enforce ordering | `backend/tests/test_route_ordering.py:30` + `backend/tests/test_planning.py:280` | OK |

No invented features. If any row shows missing file or absent symbol, treat as regression against this doc.

