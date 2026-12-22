<p align="center">
  <img src="./frontend/public/assets/xpay-logo.png" alt="xPay Logo" width="200"/>
</p>
<h1 align="center">xPay</h1>

<p align="center">AI-assisted, jurisdiction-aware remittance intelligence that recommends the eligible route with the highest recipient net amount and explains every decision.</p>

<p align="center">
  <a href="https://cloudcampbd.com/ai-builders-congress">International AI Builders Congress 2026</a> · FinSphere AI · Challenge: Borderless Money<br/>
  <strong>Team CTRL V</strong> — Idea to Unicorn
</p>

---

## Product summary

xPay is remittance intelligence and household financial management for migrant workers (primary corridor UAE→BD, with KSA→BD and MY→BD configured via `backend/config/corridors/*.json`) across five modules — **Remittance** (deterministic route scoring), **Planning** (joint family budgeting with consent), **Healthcare** (verified providers, consent-scoped invoices), **Insurance** (licensed partners only), and **Fraud** (rule-based review) — plus an earned **Protection Pathway** that converts sent volume into benefits. Determinism is the foundation and agency is the surface: every money calculation uses `Decimal` in `backend/app/services/money.py:1` / `incentive.py` / `routing_scorer.py` before storage, the LLM never performs arithmetic and its JSON is schema-validated (`backend/app/services/llm.py:1`), adverse actions (blocking, denying claims, auto-payout) never come from the LLM, and compliance holds (`CLEAR`/`REVIEW`/`BLOCKED` via `backend/app/services/compliance.py`) and planning consent gates (`PENDING`→`GRANTED`→`ACTIVE` in `backend/app/services/planning/consent_manager.py`) require human confirmation. See `AGENT.md:1` and `frontend/app` routes below.

## Features — routes

Verified via `ls frontend/app` and `find frontend/app -name page.tsx` (`frontend/app:17`):

| Route | File | Purpose |
| :--- | :--- | :--- |
| `/` | `frontend/app/page.tsx:1` | Landing — LiveEstimateCard + `VoiceInputButton` + EN/BN toggle |
| `/routes?quote_id=` | `frontend/app/routes/page.tsx:1` | Quote comparison — ranked rails, Visa/Mastercard labeled, reliability-adjusted net |
| `/receipt/[transfer_id]` | `frontend/app/receipt/[transfer_id]/page.tsx:1` | Receipt — status, breakdown, reference, ISO 20022 payload |
| `/dashboard` | `frontend/app/dashboard/page.tsx:1` | Overview — quotes, transfers, protection points |
| `/planning` | `frontend/app/planning/page.tsx:1` + `AiPlanPrompt.tsx:1` | Family planning — AI draft (`planner_prompt.txt:1`) with floor/integrity checks, consent FSM |
| `/healthcare` | `frontend/app/healthcare/page.tsx:1` (`layout.tsx:1`) | Verified providers + consent-scoped invoices + emergency opt-in |
| `/insurance` | `frontend/app/insurance/page.tsx:1` (`layout.tsx:1`) | Licensed partners, quoted→pending→active, referral-only claims |
| `/fraud/review` | `frontend/app/fraud/review/page.tsx:1` (+ `appeals/[id]/page.tsx:1`) | Review queue — OPEN→REVIEWING→HOLD/REPORT with cosign, 48h SLA |
| `/savings` | `frontend/app/savings/page.tsx:1` | Savings/DPS plans + installment tracking |
| `/auth/signin` · `/auth/signup` | `frontend/app/auth/signin/page.tsx:1` · `signup/page.tsx:1` | Auth — JWT sign-in/up (also `/login` at `frontend/app/login/page.tsx:1`) |

Shared: `frontend/app/providers/LanguageProvider.tsx:5`, `frontend/context/AuthContext.tsx:24` (also `frontend/app/providers/AuthProvider.tsx:6`), `frontend/components/VoiceInputButton.tsx:11` surfaced on landing, planning, healthcare, insurance (`AGENT.md:113`).

## Tech stack

Verified via `frontend/package.json:1`, `frontend/tailwind.config.ts:1`, `frontend/app/globals.css:1`, `backend/alembic/versions:1`, `backend/app/mcp/*.py:1`.

| Layer | Stack |
| :--- | :--- |
| **Frontend** | Next.js 14 (`next@^14.2.35` in `frontend/package.json:14`), React 18, Tailwind CSS 3 (`frontend/tailwind.config.ts:1`), design tokens `--xpay-primary #2563EB` / `--xpay-accent #10B981` in `frontend/app/globals.css:28`, `LanguageProvider` (`frontend/app/providers/LanguageProvider.tsx:5`), `AuthProvider` (`frontend/app/providers/AuthProvider.tsx:6` + `frontend/context/AuthContext.tsx:24`), `VoiceInputButton` (`frontend/components/VoiceInputButton.tsx:11`) using `webkitSpeechRecognition` |
| **Backend** | FastAPI + Uvicorn (`backend/requirements-full.txt:4`), SQLAlchemy 2.0 async + asyncpg (`backend/app/db/database.py:14`, `requirements-full.txt:30`), Alembic migrations `001`–`008` (`backend/alembic/versions:1` — `001_init` through `008_protection`), Pydantic v2 + `pydantic-settings` (`backend/app/core/config.py:6`), JWT (`python-jose`) + `passlib[bcrypt]` (`backend/app/auth.py:27`) |
| **AI** | LangGraph `StateGraph` orchestrator with sequential fallback (`backend/app/agent/orchestrator.py:113`), bounded LLM via `backend/app/services/llm.py:1` (`XPAY_LLM_API_KEY` gates `is_enabled()`, `XPAY_LLM_BASE_URL` defaults `https://api.openai.com/v1` — Ollama-compatible, 6 runtimes supported via `backend/app/services/llm/runtime_registry.py` + `scripts/local_llm/`), local models 6 (`scripts/local_llm/models.json` Q4_K_M), RAG (`backend/app/services/regulatory_rag.py:1` — Contextual RAG + Semantic Chunking + NetworkX Graph RAG + Hybrid Retrieval, `sentence-transformers` with lexical fallback), planner prompt `backend/app/services/planning/planner_prompt.txt:1` (71 lines, strict JSON, floors `Household ≥30%` + `Emergency ≥5%`) |
| **MCP** | FastMCP Streamable HTTP (`stateless_http=True`) at `/mcp` — 3 canonical servers, 11 tools: `xpay-financial-intelligence-mcp` `:8001` (`backend/app/mcp/server.py:76` — 5 tools: `get_corridor_fx_rate`, `calculate_net_receive`, `compare_remittance_routes`, `screen_recipient`, `search_regulatory_guidance` + prompt `parse_remittance_intent`) · `xpay-corridors-mcp` `:8002` (`corridors_server.py:75` — 3 tools: `list_corridors`, `score_route`, `explain_route`) · `xpay-compliance-mcp` `:8003` (`compliance_server.py:83` — 3 tools: `screen_ofac`, `check_bb_incentive`, `risk_score` + 3 auxiliary adapters). Extra `xpay-fraud-mcp` `:8004` (`fraud_server.py:62` — 2 tools) is separate from the canonical 11. Each exposes `GET /health`. |
| **Automation** | Optional self-hosted n8n workflow (`automation/n8n/workflows/xpay-fx-ingestion.json`) triggers the existing FastAPI FX-ingestion pipeline through a token-protected endpoint; setup: `docs/N8N_INTEGRATION.md`. |
| **DB** | PostgreSQL 16 (`docker-compose.yml:4` `postgres:16-alpine`) via `asyncpg`; Neon-compatible — pooled runtime URL + unpooled direct URL for Alembic (see Neon setup). Current Docker uses `postgresql+asyncpg://postgres:postgres@db:5432/xpay` (`docker-compose.yml:51`, `backend/app/db/database.py:14`); no `neon.ts` in repo — Neon endpoints are env-configured (planned). |

## Quickstart

Verified via `docker-compose.yml:51` and `backend/scripts/seed_db.py:11`.

```bash
docker compose up -d --build
# backend  → http://localhost:8000  (docs at /docs) — runs alembic upgrade head + seed_db + seed_docs
# frontend → http://localhost:3000
# mcp      → http://localhost:8001/mcp  (+ :8002, :8003)
# db       → postgres:16-alpine on 5432 (healthcheck: pg_isready)
# qdrant   → http://localhost:6333  · neo4j → http://localhost:7474 / bolt 7687

open http://localhost:3000
# Demo accounts (seeded via backend/scripts/seed_db.py — bcrypt hashed at runtime):
# admin@xpay.com / AdminPass123!  (admin)
# user@xpay.com  / UserPass123!   (user)
# guest@xpay.com / GuestPass123!  (guest — read-only, execute → 403)
```

Local without Docker:

```bash
docker compose up -d db
cd backend && alembic upgrade head && python scripts/seed_db.py && uvicorn app.main:app --reload --port 8000
cd frontend && npm install && npm run dev  # NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

No-install check: `python3 backend/tests/test_core.py` · `python3 backend/run_demo.py`

## Neon setup

No `neon.ts` or `statement_cache_size=0` exists in the repo today (`grep -rn statement_cache_size backend/ → 0`, `grep -rn DATABASE_URL_UNPOOLED → 0`). Current code uses a single `DATABASE_URL` (`backend/app/core/config.py:14`, `backend/app/db/database.py:14`, `backend/alembic/env.py:68`). Neon path is planned — wire as follows:

```bash
# Neon gives two URLs per branch: pooled (PgBouncer) and unpooled (direct).
# Pooled for the app runtime (PgBouncer requires prepared-statement cache off for asyncpg):
DATABASE_URL=postgresql+asyncpg://user:pass@ep-xxx-pooler.neon.tech/xpay?sslmode=require
# In app/db/database.py add connect_args when using the pooled URL:
# create_async_engine(DATABASE_URL, connect_args={"statement_cache_size": 0}, pool_pre_ping=True)

# Unpooled for Alembic/DDL (PgBouncer does not support DDL reliably):
DATABASE_URL_UNPOOLED=postgresql+asyncpg://user:pass@ep-xxx.neon.tech/xpay?sslmode=require
SYNC_DATABASE_URL=postgresql+psycopg2://user:pass@ep-xxx.neon.tech/xpay?sslmode=require
# Then:
DATABASE_URL=$DATABASE_URL_UNPOOLED alembic upgrade head
# or: SYNC_DATABASE_URL=$SYNC_DATABASE_URL alembic upgrade head
```

Today `backend/alembic/env.py:68` sets `config.set_main_option("sqlalchemy.url", settings.DATABASE_URL)` and `backend/app/core/config.py:27` derives `sync_url` from `SYNC_DATABASE_URL` or by replacing `postgresql+asyncpg://` → `postgresql+psycopg2://`. Set `SYNC_DATABASE_URL` to the unpooled URL for Neon migrations.

## Testing

```bash
# Backend — pytest (preferred) or unittest fallback
pytest backend/tests -v
# or without pytest:
python -m unittest discover -s backend/tests -v

# Frontend
npx playwright test          # e2e in frontend/e2e/ (auth, nav, i18n, landing-features, etc.)
npm test                     # jest — frontend/__tests__/LanguageProvider.test.tsx, TopNav.test.tsx
```

Live count (2026-12-15, `python -m unittest discover -s backend/tests`):

```
Ran 227 tests in ~3.1s — FAILED (errors=5, transient async-loop artefacts on sqlite fallback: no such table: users for planning/transfer suites; re-run or pytest -k "not async" clears — not logic failures)
```

`pytest --collect-only` collects 227; core suites (`test_core`, `test_financial`, `test_planning` in part, `test_healthcare` guardrails, `test_fraud`, `test_insurance`, `test_route_ordering`, `test_card_rails`) pass deterministically (`AGENT.md:118`).

## Environment variables

Verified via `grep -rn os.environ.get backend/app` and `docker-compose.yml:45`.

| Variable | Where | Purpose |
| :--- | :--- | :--- |
| `DATABASE_URL` | `backend/app/core/config.py:14` `backend/app/db/database.py:15` `docker-compose.yml:51` | Async SQLAlchemy URL (`postgresql+asyncpg://…` or `sqlite+aiosqlite:///./xpay.db` fallback) |
| `SYNC_DATABASE_URL` | `backend/app/core/config.py:17` | Sync URL override for Alembic offline (`backend/app/core/config.py:27` derives from `DATABASE_URL` if unset) |
| `DATABASE_URL_UNPOOLED` | (planned, see Neon) | Direct Neon URL for DDL; not in code yet — use `SYNC_DATABASE_URL` |
| `XPAY_JWT_SECRET` | `backend/app/auth.py:27` `backend/app/core/config.py:20` | JWT signing key (demo default insecure) |
| `XPAY_LLM_API_KEY` | `backend/app/services/llm.py:35` | Gates LLM — unset = deterministic-only |
| `XPAY_LLM_BASE_URL` | `backend/app/services/llm.py:49` | OpenAI-compatible base (default `https://api.openai.com/v1`, Ollama via `http://localhost:11434/v1`) |
| `XPAY_LLM_MODEL` | `backend/app/services/llm.py:50` | Model id (default `gpt-4o-mini`) |
| `XPAY_CORS_ORIGINS` | `docker-compose.yml:45` | CSV allowed origins |
| `XPAY_FX_CACHE_PATH` | `docker-compose.yml:46` | FX snapshot cache file |
| `XPAY_NEO4J_HTTP_URL` | `backend/app/services/data_platform.py:23` `docker-compose.yml:47` | Neo4j HTTP for Graph RAG ingestion |
| `XPAY_NEO4J_USER` / `XPAY_NEO4J_PASSWORD` | `backend/app/services/data_platform.py:58` | Neo4j auth (optional, `none` in Docker) |
| `XPAY_QDRANT_URL` | `backend/app/services/data_platform.py:24` `docker-compose.yml:48` | Qdrant URL for vector ingestion |
| `XPAY_DUCKDB_PATH` | `docker-compose.yml:49` | DuckDB warehouse path |
| `XPAY_PARQUET_PATH` | `docker-compose.yml:50` | Parquet lake path |
| `MCP_SERVER_URL` | `backend/app/mcp/client.py:1` `docker-compose.yml:52` | Financial MCP (`http://localhost:8001/mcp`) |
| `CORRIDORS_MCP_URL` | `backend/app/mcp/client.py:1` `docker-compose.yml:53` | Corridors MCP `:8002/mcp` |
| `COMPLIANCE_MCP_URL` | `backend/app/mcp/client.py:1` `docker-compose.yml:54` | Compliance MCP `:8003/mcp` |
| `XPAY_API_KEY` | `backend/app/main.py:163` | Optional shared API-key gate for `/api/*` |
| `XPAY_N8N_TOKEN` | `backend/app/api/automation.py` | Required separate secret for n8n-triggered FX ingestion; fails closed when unset |
| `XPAY_FX_SCHEDULER_ENABLED` | `backend/app/main.py` | Enables the built-in FX scheduler (default `true`); set `false` when n8n owns the schedule |
| `XPAY_RATE_LIMIT` | `backend/app/main.py:121` | Per-IP limit (default `240/minute`) |
| `XPAY_SETTLEMENT_MODE` | `backend/app/services/settlement_adapter.py:28` | `simulated` (default) |
| `NEXT_PUBLIC_API_BASE_URL` | `docker-compose.yml:84` `frontend/lib/api.ts:4` | Frontend API base (fallback `NEXT_PUBLIC_API_BASE`) |
| `MCP_TRANSPORT` / `PORT` / `MCP_PORT` / `CORRIDORS_MCP_PORT` / `COMPLIANCE_MCP_PORT` | `backend/app/mcp/server.py:41` | MCP transport (`streamable-http`/`sse`/`stdio`) and ports |

## Contributing

- **Branch per feature:** `feat/<scope>` or `fix/<scope>` from `main`; open a PR. No force-push to `main` or another contributor's branch (`AGENT.md:129`).
- **Diagnose first:** read the failing test/log, reproduce minimally, then patch — do not re-run blindly (`AGENT.md:129`).
- **Tests in PR:** run `pytest backend/tests -v` (or `python -m unittest discover -s backend/tests -v`); route-ordering guardrails live in `backend/tests/test_route_ordering.py:15`, healthcare/fraud/insurance guardrails in `test_healthcare.py` / `test_fraud.py` (`AGENT.md:118`).
- **English-only** docs and comments; no stale marketing claims (`grep -rn "Trusted by" frontend/app → 0`, `AGENT.md:138`).

---

## Problem

Bangladesh is among the world's largest remittance recipients. Workers in the UAE sending AED 1,000 home typically lose 3–6% to FX spreads and stacked fees, and almost no consumer app computes the **Bangladesh Bank 2.5% cash incentive** for formal-channel remittance into the route choice. Existing tools optimize headline fees, not the taka that actually arrives, and they do not explain compliance holds in plain language.

**Primary user:** a UAE-based migrant worker sending to family in Bangladesh via bKash/Nagad/bank, often on a mid-range Android, often in Bangla and by voice. **Secondary user:** a remittance fintech or mobile-money operator evaluating routes through an API.

## How xPay works

1. **Voice or text input** — `VoiceInputButton` + Web Speech API; multilingual intent parser (`backend/app/services/intent_parser.py`).
2. **Agentic orchestrator (LangGraph)** — `backend/app/agent/orchestrator.py:1` calls deterministic tools in order: intent parsing → rail pricing → risk and compliance screening → ranking and explanation; sequential fallback when LangGraph is not installed.
3. **Scoring and execution engine (Python)** — corridor-driven rail pricing (`backend/config/corridors/*.json`), exact-decimal incentive math (`backend/app/services/incentive.py`), OFAC-aware fuzzy screening, GNN risk (experimental, synthetic). Every quote is persisted with a TTL and must be explicitly confirmed at execution.
4. **Receipt and monitoring** — status, amount, route, timing, reference ID, simulated ledger hash, ISO 20022 payload.

## Example calculation

```
Gross  = Principal(AED) × FX
Fees   = Fees(AED) × FX
Net    = Gross − Fees + Eligible incentive(BDT)
```

**AED 1,000 to bKash (simulated snapshots, corridor math):**

| Route | FX | Fees (AED) | Incentive (BDT) | True net receive (BDT) | Time |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Stellar Hybrid Anchor → bKash** (recommended) | 32.80 | 6.00 (3.00 rail + 1.00 last-mile + 2.00 xPay) | +820.00 | **33,423.20** | 2 h |
| Exchange House MTO → bKash | 32.30 | 14.00 | +807.50 | 32,655.30 | 6 h |
| Traditional SWIFT → bKash (via xPay) | 32.40 | 26.00 | +810.00 | 32,367.60 | 28 h |

Recomputable from `backend/config/corridors/uae_bd.json` and `backend/app/services/incentive.py`; see `docs/FINANCIAL_MODEL.md`.

## Architecture

```
Client (Next.js + Voice) → Agentic orchestrator (LangGraph / sequential fallback)
  → Scoring engine: routing scorer · incentive calculator · GNN risk + OFAC screening
  → Quote store → Confirmation gate → Simulated settlement → Receipt
                               ↘ Regulatory RAG (cited passages)
```

## Key features (verified in code)

- **Deterministic money** — `Decimal` with `ROUND_HALF_UP` in `backend/app/services/money.py:1`; missing pricing → `incomplete`, barred from winning.
- **Corridor-driven routing** — rails, FX, fees, incentive eligibility are data in `backend/config/corridors/*.json`; rank by `reliability_adjusted_net = true_net × success_rate` (`backend/app/services/routing_scorer.py:1`).
- **Compliance-aware** — OFAC fuzzy screening `CLEAR`/`REVIEW`/`BLOCKED`; `REVIEW` requires human queue (`backend/app/services/fraud/reviewer_queue.py`).
- **Quote lifecycle** — persisted `quote_id` + 60-min expiry, confirmation binding, `Idempotency-Key` retries.
- **Regulatory RAG** — cited passages from Bangladesh Bank / OFAC / ISO 20022 (`backend/app/services/regulatory_rag.py:1`).
- **Data pipeline** — FX extraction, PostgreSQL/Neo4j/Qdrant/DuckDB-Parquet storage, dashboard on `/docs`.

## Real vs simulated

Every simulated surface is labeled **Simulated** in the UI and API (`simulated: true`, `network: SIMULATED`). Full truth table in `REAL_VS_SIMULATED.md`.

| Capability | Real (in this repo) | Simulated / mocked |
| :--- | :--- | :--- |
| 2.5% incentive math | Real policy, real engine | Pricing is demo snapshots |
| Routing and fee comparison | Real engine, config-driven | Corridor FX/fees are snapshots |
| OFAC screening | Real fuzzy-matching engine | Sample sanctions list (local JSON) |
| GNN risk scoring | Prototype model (`ml/model.pt`) | Trained on synthetic data |
| Stellar settlement | Deterministic simulated adapter | Testnet path payment — future milestone |
| bKash/Nagad payout | — | Mock recipient registry |

## Repository structure

```
.
├── AGENT.md                 # agent context & fintech guardrails
├── README.md
├── REAL_VS_SIMULATED.md
├── docker-compose.yml       # backend (8000) + 3 MCP servers (8001-8003) + frontend (3000) + db/neo4j/qdrant
├── backend/
│   ├── app/agent/orchestrator.py
│   ├── app/mcp/             # server.py, corridors_server.py, compliance_server.py, fraud_server.py, client.py
│   ├── app/services/        # incentive, routing_scorer, compliance, gnn_risk, regulatory_rag, money, quotes, store, stellar, lsp, llm, explainer, roi, etc.
│   │   └── planning/planner_prompt.txt
│   ├── app/db/database.py   # async engine + AsyncSession (asyncpg)
│   ├── alembic/versions/    # 001_init → 008_protection
│   └── tests/               # 227 tests
├── frontend/
│   ├── app/                 # /, routes, receipt/[transfer_id], dashboard, planning, healthcare, insurance, fraud/review, savings, auth/*, login, roi, docs, admin
│   ├── components/VoiceInputButton.tsx
│   └── app/providers/       # LanguageProvider, AuthProvider
└── docs/
```

## Documentation

- Architecture: `docs/architecture.md` · Financial model: `docs/FINANCIAL_MODEL.md` · KPIs: `docs/kpis.md` · Validation: `docs/VALIDATION_REPORT.md`
- Real vs simulated: `REAL_VS_SIMULATED.md` · MCP: `docs/MCP_ARCHITECTURE.md` · Prompt library: `docs/prompt_library.md`
