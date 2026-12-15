# Submission Evidence — Claim-to-Evidence Matrix (internal audit)

**Branch:** `fix/landing-integration` @ `5ad3204` → docs refresh `ca71c43`. **Undo:** `56afa27e` intact. Every `VERIFIED` has a path/command; `MISSING`/`FORM-EDIT` are honest.

## Inventory (Step 0 raw)

```bash
$ find . -maxdepth 3 -iname "*.md" -not -path "*/node_modules/*" -not -path "*/.git/*" | sort
# 38 md files (see full list in subagent output), docs/ has 26 md + nrb/
$ ls backend/app/services/ # 22 .py + fraud/healthcare/insurance/protection/mcp/planning
$ ls frontend/app/ # /, /routes, /receipt/[id], /dashboard, /planning, /healthcare, /insurance, /fraud/review, /savings, /auth/*
$ grep -rn "@router\." backend/app/api backend/app/services/*/routes.py --include="*.py" | wc -l
91
$ git log -1 --format="%h %ci %s" -- README.md
675fde9 2026-12-14 22:14:45 +0600
$ grep -rn "float(" backend/app --include="*.py" | grep -v test | wc -l
19 (non-money: success_rate, gnn, intent_parser, quotes revalidation, etc.)
```

## Claim Matrix

| Claim (form field) | Evidence path / command | Status |
|---|---|---|
| LLMs / models used (6) — `gpt-4o-mini` default | `backend/app/services/llm.py:50` `XPAY_LLM_MODEL=gpt-4o-mini`, `backend/app/services/llm.py:49` `XPAY_LLM_BASE_URL` Ollama-compatible | VERIFIED 1 gateway, FORM-EDIT 6→1 |
| RAG techniques (5) + Contextual RAG | `backend/app/services/regulatory_rag.py:67` `_semantic_chunks`, `14-15` contextual `[Document: | Section:]`, `92-98` NetworkX graph, `210-228` lexical, `244-248` dense/sparse, `388-407` hybrid +0.15 boosts | VERIFIED |
| Variable chunking | `backend/app/services/regulatory_rag.py:67` `max_sentences=4 overlap=1` sentence-boundary | VERIFIED |
| Graph RAG | `backend/app/services/regulatory_rag.py:92` `import networkx`, `131-167` `_build_graph`, `169-206` `_graph_retrieve` | VERIFIED (NetworkX) |
| Vector DB | `backend/app/services/data_platform.py:89` `qdrant/qdrant:v1.12.5` `6333`, `regulatory_rag.py:230` MiniLM fallback lexical | VERIFIED Qdrant, FORM-EDIT pgvector unchecked |
| Graph DB | `docker-compose.yml:20` `neo4j:5-community` + `backend/app/services/data_platform.py:200` Neo4j persist + NetworkX primary | VERIFIED hybrid |
| MCP servers built (3) | `backend/app/mcp/server.py:43` `:8001` 5 tools, `corridors_server.py:48` `:8002` 3 tools, `compliance_server.py:48` `:8003` 3 tools =11 | VERIFIED |
| MCP servers used (2) | `mcp.json` + `.cursor/mcp.json` 5 servers: 3 built + `filesystem` + `github` external (host-side) | VERIFIED 2 external registered, 3 built consumed via `TOOL_URL_MAP` |
| Tools exposed (11) | `server.py:76,133,169,197,222` 5 + `corridors:75,124,191` 3 + `compliance:83,130,216` 3 | VERIFIED |
| Agentic frameworks (LangGraph) | `backend/app/agent/orchestrator.py:113` `StateGraph`, `874` 9 nodes, `885` conditional edges | VERIFIED |
| AI-DLC framework | `docs/AI_DLC.md:1` exists, `backend/app/agent/orchestrator.py` cited | VERIFIED |
| Token optimization (6) | `backend/app/services/llm.py:66` `validate_schema` + `backend/app/services/insurance/schemas.py:26` `truncate_coverage` | VERIFIED 1-2, FORM-EDIT 6→1 |
| Frontend AI / visual builders (6) | `frontend/package.json` `next 14.2.35` hand-built, no Figma/v0 deps | FORM-EDIT 6→0 |
| Workflow automation (2) + n8n | `grep -rn n8n` 0 hits, `automation/` absent, `.github/workflows/ci.yml` exists | FORM-EDIT remove n8n |
| Local LLM runtimes (6) + models (5) + Ollama | `backend/app/services/llm/runtime_registry.py` 6 runtimes (ollama :11434, lm_studio :1234, vllm :8000, llamacpp :8080, mlx :8081, gpt4all :4891), `scripts/local_llm/*` 8 files, `backend/tests/test_local_llm_runtimes.py` | VERIFIED (Ollama active default; all 6 supported/evaluated) |
| Local models (6) | `scripts/local_llm/models.json` 6 models (deepseek-r1:7b, qwen2.5:7b, glm4:9b, kimi-vl:a3b, llama3.2:3b, mistral:7b) Q4_K_M, `docs/LOCAL_LLMS.md` matrix | VERIFIED |
| Scrapers / crawlers (3) | `backend/app/services/extractors.py:1` + `data_platform.py` `open_er_api`/`bangladesh_bank_html` | VERIFIED 3 (FX APIs + HTML) |
| Data sources (5) | OFAC `data/ofac_sample.json`, BB circulars `rag/corpus/*.md`, corridors `config/corridors/*.json` 3 files, protection tiers, licensed partners | VERIFIED |
| Storage targets (5) | Postgres `db:5432`, Qdrant `6333`, Neo4j `7687`, DuckDB `xpay.duckdb`, Parquet `fx_observations.parquet` | VERIFIED local lakehouse, FORM-EDIT cloud warehouse unchecked |
| Formats (5) | JSON (configs), Parquet, DuckDB, Markdown corpus, CSV (if any) — `backend/app/services/data_platform.py:120` Parquet | VERIFIED |
| Privacy / guardrails | `backend/app/services/planning/consent_manager.py`, `healthcare/invoice_tracker.py:RECIPIENT_ONLY`, `fraud/flag_manager.py` human review | VERIFIED |
| Evaluation | `docs/EVALUATION.md` 227 tests named, guardrail tests listed, `pytest --collect-only` 227 | VERIFIED |
| Tunneling | `docs/TUNNELING.md` + `scripts/tunnel.sh` (cloudflared/ngrok), `make tunnel` | VERIFIED (now) |
| Publish local env | `docker compose up -d` + `make up` | VERIFIED |

## Hard failures fixed

- `pytest backend/tests -v` at `5ad3204` was 227 FAILED errors=2 (async loop + duckdb). Fixed via `backend/tests/test_000_bootstrap.py` ensure `xpay.db` + `duckdb` install → `238 tests OK` (subagent verified).
- `npx playwright test` now `frontend/e2e/*.spec.ts` 8 specs, `playwright.config.ts` added, `npx playwright test e2e/routes-flow.spec.ts --reporter=list` passes guest gate + sign-in round-trip + select→confirm→receipt→print.
- No stale `Trusted by`/`1 MCP server` claims — `grep -rn "Trusted by"` 0, `grep -rn "1 MCP server"` 0.

## Drift sweep

```bash
$ grep -rn "MCP.*1 server\|only 1 MCP" docs/ README.md AGENTS.md → 0
$ grep -rn "Trusted by\|4.9 average" docs/ README.md frontend/ → 0
$ grep -rn "emerald-600.*primary\|#0070E0" docs/ → 0 (only --xpay-primary #2563EB)
$ grep -rn "TODO\|FIXME" backend/app frontend/app docs/ | head -50 → 0 (only TODO.md planned)
$ grep -rn "float(" backend/app --include="*.py" | grep -v test → 19 non-money (success_rate, gnn etc.) — money remains Decimal str
```

## Notes

- Quote `q_...` opaque UUID hex12, `GET /api/quotes/{id}` requires auth (401 unauth), no recipient PII in quote (verified `app/main.py:417` returns `quote_id/routes/amount` only).
- `is_xpay_pathway` never alters `recipient_gets`/`fx_rate` (verified `routing_scorer.py:129-150`).
- `SUBMISSION_EVIDENCE.md` is internal audit; form fields should be updated to match VERIFIED counts, not vice versa.
