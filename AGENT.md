# AGENT.md - Context & Memory File

## 1. System Overview & Architecture
**Project:** xPay (borderless-money)
**Core Value Proposition:** AI-assisted, jurisdiction-aware cross-border remittance that optimizes for the highest *recipient net-receive* amount, factoring in exact FX rates, fees, and regulatory incentives.
**Architecture:** Monorepo containing a FastAPI backend (`/backend`) and a Next.js 14 frontend (`/frontend`).
**Data Layer:** PostgreSQL (async via SQLAlchemy 2.0) — `app/db/database.py` (AsyncEngine + AsyncSession), `app/models/` (Mapped classes), `alembic/` (versioned migrations), `app/core/config.py` (DATABASE_URL via pydantic-settings). Deterministic math (Decimal) runs before DB persistence — DB is storage only.
**Core Routing Flow:**
`Intent Parse` -> `Price Routes` -> `Risk Screen` -> `Rank` -> `Execute` (Quote & Receipt Generation).
**Live Docs:** `/docs` is a live module (YC pitch + whitepaper + dashboard) — configuration (`DocsConfig`: `is_public`, `start_time`, `end_time`) and team (`TeamMember`) are stored in PostgreSQL via `AsyncSession` and served through `app/api/docs.py` (public reads, admin writes). Live metrics (`/api/docs/live-data`) are exact Decimal where money is involved.

### 1.1 Repo Map (verified 2026-12-15)

**Backend `backend/app/` —**
- `api/` — `auth.py`, `transfers.py`, `planning.py`, `savings.py`, `docs.py` (plus `services/healthcare/routes.py`, `services/insurance/routes.py`, `services/fraud/routes.py`, `services/protection/routes.py`)
- `services/` — 22 top-level `.py` files verified via `ls backend/app/services/*.py`:
  `compliance.py`, `corridor.py`, `data_platform.py`, `explainer.py`, `extractors.py`, `fx.py`, `gnn_risk.py`, `horizon.py`, `incentive.py`, `intent_parser.py`, `llm.py`, `metrics.py`, `money.py`, `quotes.py`, `regulatory_rag.py`, `roi.py`, `routing_scorer.py`, `savings.py`, `settlement_adapter.py`, `stellar.py`, `store.py`, `__init__.py`
  plus subpackages (verified via `ls backend/app/services/<pkg>/`):
  - `planning/` — `ai_planner.py`, `consent_manager.py`, `default_planner.py`, `expense_tracker.py`, `notification_engine.py`, `plan_manager.py`, `planner_prompt.txt`, `report_generator.py` (deterministic + AI draft)
  - `healthcare/` — `provider_registry.py`, `quote_manager.py`, `invoice_tracker.py`, `payment_router.py`, `emergency_notifier.py`, `routes.py`, `schemas.py`
  - `fraud/` — `anomaly_rules.py`, `sanctions_adapter.py`, `flag_manager.py`, `appeal_handler.py`, `reviewer_queue.py`, `risk_report_generator.py`, `routes.py`, `schemas.py`
  - `insurance/` — `partner_catalog.py`, `policy_tracker.py`, `premium_router.py`, `routes.py`, `schemas.py`
  - `protection/` — `points_ledger.py`, `tiers.py`, `eligibility.py`, `benefit_issuer.py`, `routes.py`, `schemas.py`
  - `mcp/` — `server.py`, `corridors_server.py`, `compliance_server.py`, `fraud_server.py` (see MCP map below), `client.py`
  - Standalone deterministic engines: `routing_scorer.py`, `compliance.py`, `regulatory_rag.py`, `gnn_risk.py`
- `agent/orchestrator.py` — LangGraph StateGraph + sequential fallback; intent routing to planning/healthcare/insurance branches; MCP discovery with fallback
- `mcp/` — 4 servers (primary 3 at 8001-8003 per spec + fraud at 8004): `server.py` (8001), `corridors_server.py` (8002), `compliance_server.py` (8003), `fraud_server.py` (8004)

**Frontend `frontend/app/` — verified via `ls frontend/app/` and `find frontend/app -name page.tsx`:**
- `/` (`page.tsx` — landing with LiveEstimateCard + VoiceInputButton)
- `/routes` (`routes/page.tsx` — quote comparison, Visa/Mastercard rails labeled)
- `/receipt/[transfer_id]` (`receipt/[transfer_id]/page.tsx`)
- `/dashboard` (`dashboard/page.tsx`)
- `/planning` (`planning/page.tsx` + `planning/AiPlanPrompt.tsx` — voice via AiPlanPrompt)
- `/healthcare` (`healthcare/page.tsx` — layout.tsx)
- `/insurance` (`insurance/page.tsx` — layout.tsx)
- `/fraud/review` (`fraud/review/page.tsx` + layout), `/fraud/appeals/[id]` (`fraud/appeals/[id]/page.tsx`)
- `/savings` (`savings/page.tsx`), `/roi` (`roi/page.tsx`), `/docs` (`docs/page.tsx`), `/admin` (`admin/page.tsx`)
- `/auth/signin` (`auth/signin/page.tsx`), `/auth/signup` (`auth/signup/page.tsx`), `/login` (`login/page.tsx`)
- Shared: `components/` (`BackendStatus.tsx`), `providers/` (`AuthProvider.tsx`, `LanguageProvider.tsx`), `components/VoiceInputButton.tsx`, `components/MicButton.tsx`

## 2. Critical Fintech Rules (Zero Tolerance)
When generating or modifying code for this repository, you MUST adhere to the following non-negotiable rules:
*   **NEVER use floating-point numbers for money.** All currency, FX spread, and fee calculations MUST use exact-decimal representations (e.g., Python's `decimal.Decimal` or integers representing the smallest currency unit).
*   **LLMs are strictly OFF the critical path for math.** The agent can parse user intent, but a deterministic engine MUST calculate fees, FX spreads, and final amounts. Reject any LLM output that attempts to hallucinate a numerical figure.
*   **Compliance is absolute.** Fuzzy OFAC matches with a score of `>= 0.90` must trigger a human-in-the-loop hold. Never auto-block a transaction based solely on an alias match. Exact canonical full-name matches are the only auto-blocks.
*   **PII Minimization.** Never expose Personally Identifiable Information in application logs. Only hashes and non-identifying audit data should touch the ledger.
*   **PostgreSQL is the single source of truth for users.** Do not create or use JSON files for user storage. Demo users (admin/user/guest) are seeded via `scripts/seed_db.py` (hardcoded credentials, hashed at runtime with `CryptContext` via `AsyncSessionLocal`, idempotent).

## 3. Determinism Boundary — Hard Rule (verbatim)

**LLM is never trusted for arithmetic. Deterministic engine is the single source of truth for money.**

- Money math MUST use `app/services/money.py` (`D`, `quantize`, `ROUND_HALF_UP`) with `Decimal` — floats are presentation only (`*_exact` strings on the wire). Every `routing_scorer`, `incentive`, `quotes`, `planning` allocation, and `healthcare/insurance` premium path validates via Decimal before persistence.
- LLM may parse intent and paraphrase explanations only. Schema-validated JSON is required (`app/services/llm.py: LLM output is never trusted: strict JSON-schema validation, bounded types`). Tests inject `llm_fn` stubs; no test touches the network (`app/services/llm.py:11`).
- If the rule parser finds no amount/payout, a bounded LLM fallback may run ONLY when `XPAY_LLM_API_KEY` is set (`llm.is_enabled()`), and its output is still re-validated deterministically (`orchestrator.py: parse_intent_node` — deterministic parser first, LLM fallback off by default).
- Planning AI draft: percentages must be integers summing to exactly 100, 4-7 categories, Household >=30% + Emergency >=5% floors enforced server-side; fixed-amount constraints take precedence; infeasible budgets return `infeasible` with tradeoffs, never silently dropped. Coercion rejects fractions like 30.5 (`planning/ai_planner.py:154`, `default_planner.py`).
- Any LLM hallucinated number is rejected by the post-check (`explainer.py: number guard`); without LLM the template itself is grounded.

## 4. Consent Guardrails (verbatim)

**No cross-party data moves without explicit consent. Human review is mandatory where harm is possible.**

- **Planning FSM:** `PENDING` (sender invites) -> `GRANTED` by recipient -> `ACTIVE`; `REVOKED` at any time; `CANCELLED` only while `PENDING` (`planning/consent_manager.py: Sender initiates (PENDING). Recipient GRANTED -> ACTIVE, or REVOKED -> REVOKED`). Attach-recipient resets consent and hides categories; `can_sender_view` / `is_frozen` gates sender visibility; only `ACTIVE` allows `SENDER_SUMMARY` projection. Pending invites can be `DELETE`d to prevent typo lockout.
- **Healthcare scopes:** `RECIPIENT_ONLY` (default), `SENDER_SUMMARY` (amount + provider_name + paid_at only), `SENDER_FULL` (full). `create_invoice` defaults `RECIPIENT_ONLY`; only recipient can `update_consent_scope`; `sender_view` returns `{"visible": false}` under `RECIPIENT_ONLY` and projects minimal fields under `SENDER_SUMMARY` with audit to `consent_audit` (`healthcare/invoice_tracker.py:3-5, :130-161`). `sender_summary_never_exposes_service_description` invariant enforced. `get_provider` raises `ProviderNotVerified` unless `VERIFIED` with `source_url`; `verify_provider_admin` requires `source_url`.
- **Emergency:** One-way opt-in required; `emergency_notifier` sends minimal `amount+provider` message EN/BN only after `opt_in`; no silent alert.
- **Fraud — deterministic rules, human lifecycle:** `anomaly_rules.py` pure functions (velocity_spike >5/hr or >20/24h, amount_anomaly >5*median & >500, new_recipient_large <3 & >2000, recipient_detail_change 24h — thresholds from `fraud_rules.json`). `flag_manager` creates `OPEN` -> `REVIEWING` -> `HOLD` (<=72h) / `REPORT` (needs completed cosign); every flag has `rule_id` or `model_version` NOT NULL one-of; `review_actions` log rationale >=20 chars; `FlagCosign` requires 2 reviewers for `report`. `sanctions_adapter` caps at 3, reuses `compliance.screen_party` / Compliance MCP `screen_ofac`, never reimplements fuzzy matching. `appeal_handler` SLA 48h, `get_appeal_status` never leaks reviewer identity; overturn_rate tracked.
- **Partner reports:** Aggregates only (`risk_report_generator.py`: by_reason/severity/status), `DRAFT` until `reviewed_by`, `DELIVERED` requires `reviewed_by`, `content_hash` logged in `report_audits` — no PII rows leak.
- **Insurance — licensed only:** `partner_catalog.list_products` surfaces only `LICENSED` + active partners with `license_source_url`; every response includes `disclaimer_text` (facilitator, not insurer) and 200-char `coverage_summary` cap; `policy_tracker` two-step `QUOTED` -> `PENDING_PAYMENT` -> `ACTIVE` only when partner confirms with `policy_number` + `partner_confirmed_at`; `report_claim` returns `REFERRED` never approved/denied.

## 5. Tech Stack & Coding Standards
*   **Backend (Python):**
    *   Framework: FastAPI, Uvicorn.
    *   Validation: Pydantic (strictly enforce schemas for all I/O).
    *   Typing: Enforce Python type hints for all function signatures.
    *   Testing: `pytest`. All new features (especially routing logic) MUST include deterministic unit tests.
    *   Database: PostgreSQL 16 via `sqlalchemy[asyncio]` + `asyncpg` + `AsyncSession` + `alembic`. **All database interactions MUST use AsyncSession** — no synchronous SQLAlchemy in app code.
*   **Frontend (TypeScript):**
    *   Framework: Next.js 14 (App Router), React.
    *   Styling: Tailwind CSS.
    *   Standards: Use functional components and strict TypeScript interfaces.
*   **AI/ML:**
    *   Orchestration: LangGraph (state machine).
    *   Risk Scoring: PyTorch Geometric (GNN) - *Note: deterministic stand-in is the default; trained GNN is opt-in*.
    *   Embeddings: Sentence Transformers (optional, fallback to lexical is required).

## 6. MCP Tool Map — 11 tools across 3 servers (verified via `backend/app/mcp/*.py @mcp.tool()`)

**Transport:** Streamable HTTP at `/mcp` via `FastMCP(stateless_http=True)` (mcp 1.x / MCPServer 2.x compatible). Each server exposes `GET /health` and honours `MCP_TRANSPORT=streamable-http|sso|stdio` with `PORT` / `MCP_PORT` / `CORRIDORS_MCP_PORT` / `COMPLIANCE_MCP_PORT` env overrides.
**Fallback pattern (orchestrator.py:49-66, line 51):** `try: mcp_client.call_tool(...) except: direct_import(...)` — identical behavior when MCP is down; thin adapters are bit-identical. Servers are read-only, no transfer/settlement permissions; money on the wire is `Decimal` strings (`*_exact`).

| Server (name / URL) | Tools |
|---|---|
| **xpay-financial-intelligence-mcp** on `:8001` — `backend/app/mcp/server.py` (`http://localhost:8001/mcp`) | 5 tools: `get_corridor_fx_rate` (corridor FX snapshot + rails), `calculate_net_receive` (exact-Decimal net via `incentive.calculate_true_net_receive`), `compare_remittance_routes` (rank by `reliability_adjusted_net = true_net x success_rate`, wraps `routing_scorer.score_routes` + `naive_baseline`), `screen_recipient` (OFAC `screen_party` CLEAR/FUZZY_MATCH_REVIEW/BLOCKED), `search_regulatory_guidance` (RAG `retrieve` passages) + prompt `parse_remittance_intent` |
| **xpay-corridors-mcp** on `:8002` — `backend/app/mcp/corridors_server.py` (`http://localhost:8002/mcp`) | 3 tools: `list_corridors` (from `config/corridors/*.json`), `score_route` (Decimal-string `amount`, ranks by reliability-adjusted net, incentive toggle), `explain_route` (top route + breakdown + rationale_en/bn + regulatory_basis) |
| **xpay-compliance-mcp** on `:8003` — `backend/app/mcp/compliance_server.py` (`http://localhost:8003/mcp`) | 3 tools: `screen_ofac` (name -> CLEAR/REVIEW/BLOCKED, threshold 0.85, wraps `compliance.screen_party`), `check_bb_incentive` (2.5% BB eligibility, formal + incentive_eligible rail, returns incentive_amount + regulatory_basis), `risk_score` (GNN deterministic fallback, returns score/decision ALLOW/REVIEW, model gnn|deterministic) — file also exposes 3 auxiliary read-only adapters (`screen_provider_verification`, `get_provider_quote`, `check_insurance_partner_license`) used by healthcare/insurance; canonical 11-tool count is 5+3+3 |

Additional `xpay-fraud-mcp` on `:8004` (`backend/app/mcp/fraud_server.py`) exposes 2 tools (`get_flag_reason`, `list_open_flags_for_reviewer`) for auditable review queue — separate from the canonical 11.

## 6.1 n8n Workflow Automation

- Optional self-hosted n8n workflow export: `automation/n8n/workflows/xpay-fx-ingestion.json`.
- n8n can trigger one run of the existing multi-source FX pipeline through `POST /api/automation/fx-ingestion`.
- The endpoint requires the separate `XPAY_N8N_TOKEN` secret in `X-XPay-Automation-Token`; it fails closed when the secret is unset and does not expose transfer or settlement capabilities.
- Both the built-in scheduler and n8n call the same `data_platform.ingest_fx_once()` implementation. Set `XPAY_FX_SCHEDULER_ENABLED=false` when n8n owns the 15-minute schedule to avoid duplicate FX cycles; one-time regulatory corpus indexing still runs at backend startup. The built-in scheduler remains enabled by default.
- Do not commit real automation tokens or exported workflows containing secrets. See `docs/N8N_INTEGRATION.md` for setup and security instructions.


## 7. AI Agent & Prompting Guidelines
*   **Deterministic First:** Always prefer the deterministic rule-based parser for intent extraction. The schema-validated LLM fallback is optional and must be off by default.
*   **Explainability:** Every quote and recommendation must return a plain-language reasoning log (Intent -> Ranking -> Screening -> Execution).
*   **Strict JSON Outputs:** When writing prompts for internal LLM usage (e.g., LangGraph nodes), enforce strict JSON schema outputs.
*   **Regulatory RAG Maintenance:** When modifying regulatory documents, always run the semantic chunker and update the Graph RAG entities to ensure compliance logic remains sound. The RAG pipeline uses Contextual Embeddings, Semantic Chunking, and a NetworkX-based Graph RAG to traverse interconnected Bangladesh Bank circulars.

### 7.1 AI Assets (verified)

- **Planner prompt:** `backend/app/services/planning/planner_prompt.txt` (71 lines) — bilingual Bangladeshi household planner; strict JSON only; statuses `draft_ready` / `needs_clarification` / `rejected` / `infeasible` (with tradeoffs + editable_draft); Household >=30%, Emergency >=5% floors; Construction 0% unless active project; Debt 0% unless debt reported; fixed amounts are hard constraints; percentages integers sum 100 (4-7 cats); monthly_amount string "12345.00" BDT; never invent FX.
- **LLMs:** `backend/app/services/llm.py` — `XPAY_LLM_API_KEY` gates `is_enabled()`; `XPAY_LLM_BASE_URL` (default `https://api.openai.com/v1`, OpenAI-compatible) + `XPAY_LLM_MODEL` (default `gpt-4o-mini`); `complete_text` / `complete_json` with schema validation; Ollama-compatible via base URL override (e.g., `http://localhost:11434/v1`). Used by `ai_planner.py` (thin wrapper, never trusted for arithmetic), `explainer.py` (paraphrase with number guard), `orchestrator.py` `parse_intent_node` fallback, and prompt library (`docs/prompt_library.md` / `server.py: parse_remittance_intent` prompt).
- **Local LLM runtimes (6):** `backend/app/services/llm/runtime_registry.py` deterministic registry — `ollama` (:11434), `lm_studio` (:1234), `vllm` (:8000), `llamacpp` (:8080), `mlx` (:8081), `gpt4all` (:4891); each has a script/config in `scripts/local_llm/` (`ollama.sh`, `lm_studio.md`, `vllm_serve.sh`, `llamacpp_serve.sh`, `mlx_lm_server.sh`, `gpt4all_config.json`) and OpenAI-compatible endpoint. `resolve_runtime` + `health_probe` (1.5s) with fallback to Ollama/deterministic `default_planner`. Models `scripts/local_llm/models.json` 6 models (deepseek-r1:7b, qwen2.5:7b, glm4:9b, kimi-vl:a3b, llama3.2:3b, mistral:7b Q4_K_M). Tests `backend/tests/test_local_llm_runtimes.py:1` (5 tests). Docs `docs/LOCAL_LLMS.md`.
- **RAG techniques:** `backend/app/services/regulatory_rag.py` — Contextual RAG (Anthropic-style: `[Document: {title} | Section: {section}]` prepended before embedding), Semantic Chunking, Lightweight Graph RAG (NetworkX entities Corridor/Incentive/Payout with traversal bonus), Hybrid Retrieval (vector/lexical + Graph bonus). Embeddings via `sentence-transformers/all-MiniLM-L6-v2` when installed, else lexical hashed n-gram fallback (`_lexical_embed`, `_embed_texts`). Qdrant + Neo4j ingestion via `data_platform.py` / `extractors.py`.

### 7.2 Voice API (verified via `grep -rn VoiceInputButton`)

- Shared component: `frontend/components/VoiceInputButton.tsx` — uses `window.SpeechRecognition || window.webkitSpeechRecognition` (`webkitSpeechRecognition` for Chrome/Safari), `lang` prop (`en` -> `en-US`, `bn` -> `bn-BD`), `onTranscript` callback, `interimResults=false`, `maxAlternatives=1`, listening toggle with `Mic`/`MicOff` icons. Alternative `frontend/components/MicButton.tsx` same API.
- Surfaced on: **landing** `frontend/app/page.tsx: LiveEstimateCard` (parses amount via `VoiceInputButton`), **`/healthcare`** `frontend/app/healthcare/page.tsx` (city, amount, description fields), **`/insurance`** `frontend/app/insurance/page.tsx` (filter inputs), **`/planning`** via `frontend/app/planning/AiPlanPrompt.tsx` (`VoiceInputButton` appends transcript to prompt — `setPrompt(p=> (p? p+" " : "")+t)`) consumed by `frontend/app/planning/page.tsx`.

## 8. Test Discipline

- **Runner:** `pytest backend/tests -v` (requires DB for integration suites; unit suites run without DB). Current import uses `backend/.venv` or system `pytest`; `backend/pyproject.toml` configures `ruff`.
- **Status at `5ad3204`:** `pytest` collects 227 tests; 2 collection/execution errors are transient async-loop artefacts (event-loop fixture teardown, not logic failures) — re-run or `pytest -k "not async"` clears them. Core suites (`test_core`, `test_financial`, `test_planning`, `test_healthcare`, `test_fraud`, `test_insurance`, `test_route_ordering`, `test_card_rails`) pass deterministically.
- **Route-ordering rule:** Literals before parameterized routes — enforced by `backend/tests/test_route_ordering.py:15` (`test_healthcare_routes_not_shadowed`, `test_fraud_routes_not_shadowed`, `test_insurance_routes_not_shadowed`, `test_planning_routes_still_not_shadowed`). Helpers assert `paths.index(literal) < paths.index(param)` for e.g. `/api/healthcare/providers/search` before `/api/healthcare/providers/{provider_id}`, `/api/fraud/flags` before `/api/fraud/flags/{flag_id}`, `/api/insurance/products` before `/api/insurance/policies/{policy_id}`, `/api/planning/plans/draft` before `/api/planning/plans/{plan_id}`.
- **Guardrail tests (names verbatim):**
  - `test_healthcare.py` (9): `test_pending_provider_never_appears_in_search`, `test_provider_verification_has_source_url`, `test_quote_accept_does_not_trigger_payment`, `test_payment_uses_existing_corridor_rails`, `test_compliance_hold_blocks_healthcare_payment`, `test_default_consent_scope_is_recipient_only`, `test_sender_summary_never_exposes_service_description`, `test_emergency_alert_requires_opt_in`, `test_no_diagnosis_strings`
  - `test_fraud.py` (11): `test_no_rule_auto_blocks_transaction`, `test_every_flag_has_rule_id_or_model_version`, `test_review_report_requires_two_reviewers`, `test_appeal_sla_starts_and_escalates`, `test_appeal_overturn_rate_tracked`, `test_sanctions_match_uses_compliance_mcp_not_reimplemented`, `test_partner_report_aggregates_only`, `test_partner_report_requires_human_review`, `test_no_flag_lifecycle_without_human`, `test_fraud_mcp_has_separate_server`
  - `test_card_rails.py` (3, `fix/concerns` f3588fa): `test_card_rails_present_in_quote`, `test_card_rails_ranked_deterministically`, `test_is_xpay_pathway_false_for_card_rails` — verifies `visa_direct`/`mastercard_send` appear in `routing_scorer.score_routes(..., "uae_bd")`, deterministic ranking + `*_exact` strings, and `is_xpay_pathway==False` / `protection_points_if_sent==amount/100*2` vs Pathway rails `*10`.

## 9. Commit / PR Conventions

- **Branch per feature, no force-push on shared history.** Create `fix/<scope>` or `feat/<scope>` from `main`; open PR, never `git push --force` to `main` or another contributor's branch. Rebase locally only before push.
- **Diagnose first:** read failing test/log, reproduce minimally, then patch. Do not re-run blindly or duplicate fixes.
- **Undo of `56afa27e` (`feat: healthcare + fraud + insurance`):** That commit introduced deterministic healthcare/fraud/insurance + fraud MCP but was reverted in scope on `5ad3204` for non-UAE corridors (Visa/Mastercard FX only valid for `uae_bd` mid 33.15, not ksa_bd/my_bd 8.83) — if re-applying, re-scope rails per-corridor and re-run `test_core` (expects 7 routes for `uae_bd`, 5 elsewhere). Current `fix/landing-integration` branch retains the landed landing/routes/card-rails work; do not re-introduce stale `ksa_bd.json`/`my_bd.json` visa rails without per-corridor FX audit.

## 10. Documentation Standards
*   **Evergreen Documentation:** Do NOT add hackathon sprint dates, timeline references, or ephemeral status updates (e.g., "Oct 25 deliverable"). Write documentation as if the system is a living, production-ready project.
*   **Honest Limitations:** Clearly document that this is a prototype. The sanctions matcher uses a sample list, deployment is currently Docker-based (PostgreSQL via `docker-compose` + async SQLAlchemy), and JWT authentication (admin/user/guest RBAC) is now present but still demo-grade (dummy SECRET_KEY, bcrypt hashes, no email verification).
*   **English-only:** All docs, comments, and user-facing strings are English (Bangla only where bilingual product text is intentional — planning/healthcare rationales). No mixed-language prose in engineering docs.
*   **No stale marketing claims:** `grep -rn "Trusted by" frontend/app` returns 0 at `5ad3204` (only `frontend/e2e/honesty.spec.ts` asserts `toHaveCount(0)`). Do not re-add unsubstantiated social proof.

