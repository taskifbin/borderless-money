# xPay MCP Architecture — Architecture B (Separate Process)

**Status:** Implemented (Dec 2026) — FastAPI on `8000`, 3 MCP servers on `8001`/`8002`/`8003` via Streamable HTTP

---

## 1. Overview — Architecture B

xPay uses **Architecture B (Separate Process)** for Model Context Protocol integration:

- **FastAPI app** (`backend/app/main.py`) — port `8000` — remittance API, quote lifecycle, compliance gate, simulated settlement
- **MCP server 1** (`backend/app/mcp/server.py`) — port `8001` — `xpay-financial-intelligence-mcp` via **Streamable HTTP** at `http://localhost:8001/mcp` — 5 tools + 1 prompt
- **MCP server 2** (`backend/app/mcp/corridors_server.py`) — port `8002` — `xpay-corridors-mcp` via **Streamable HTTP** at `http://localhost:8002/mcp` — 3 tools (list_corridors, score_route, explain_route)
- **MCP server 3** (`backend/app/mcp/compliance_server.py`) — port `8003` — `xpay-compliance-mcp` via **Streamable HTTP** at `http://localhost:8003/mcp` — 3 tools (screen_ofac, check_bb_incentive, risk_score)
- **MCP client** (`backend/app/mcp/client.py`) — custom Python adapter using `mcp.ClientSession` + `streamablehttp_client` with multi-server routing via `TOOL_URL_MAP`
- **Host:** LangGraph agent (`backend/app/agent/orchestrator.py`) discovers MCP tools dynamically and prefers MCP with direct-import fallback (`_mcp_call_or_fallback`)

```
User → Frontend (3000) → FastAPI (8000) → LangGraph Orchestrator
                                      ↕ (Streamable HTTP, read-only)
                                   MCP Server (8001)
                                   ├─ deterministic services
                                   └─ prompt: parse_remittance_intent
```

Docker Compose runs services side-by-side (`backend` + `mcp-server` + `corridors-mcp` + `compliance-mcp` + `frontend`). Each MCP server is stateless; the FastAPI app remains the system of record.

Transport: **Streamable HTTP** (1 selected — matches existing server). Server entry: `python -m app.mcp.<name>` with `if __name__ == "__main__": mcp.run(transport="streamable-http")`. Tool registration: `@mcp.tool()` decorator (FastMCP). Fallback: `try: mcp_client.call_tool(...) except: direct_import(...)` verbatim from previous round.

---

## 2. Server — `xpay-financial-intelligence-mcp`

**Framework:** `mcp[cli]` — `FastMCP("xpay-financial-intelligence-mcp", host="0.0.0.0", port=8001, stateless_http=True)`  
**Transport:** **Streamable HTTP** (`transport="streamable-http", path="/mcp"`)  
**Started via:** `python -m app.mcp.server` (or `mcp run backend/app/mcp/server.py --transport streamable-http --port 8001`)

### Read-only tools (5)

All tools wrap existing deterministic services in `backend/app/services/` — now backed by PostgreSQL via `AsyncSession` (replaces `users.json`/`data/*.json` snapshots). The services themselves remain deterministic (exact Decimal math before DB persistence) — MCP tools are thin read-only wrappers, no DB mutation, no transfer execution.

| # | MCP tool | Wraps | Args | Read-only guarantee |
|---|----------|-------|------|---------------------|
| 1 | `get_corridor_fx_rate` | `services/corridor.py` (`load_corridor`, `available_corridors`) | `send_currency: str, receive_currency: str` | Returns corridor `mid_market_rate`, `fx_source`, `sourced_at`, per-rail `fx` — config JSON only |
| 2 | `calculate_net_receive` | `services/money.py` (`D`, `quantize`) + `services/incentive.py` (`calculate_true_net_receive`) | `amount: float, corridor: str = "uae_bd"` | Exact-Decimal (`ROUND_HALF_UP`), quantized display + `*_exact` strings — no store write |
| 3 | `compare_remittance_routes` | `services/routing_scorer.py` (`score_routes`, `naive_baseline`) | `amount: float, payout_method: str = "BKASH", corridor: str = "uae_bd"` | Ranks by `reliability_adjusted_net`; includes baseline — scoring only |
| 4 | `screen_recipient` | `services/compliance.py` (`screen_party`) | `name: str` | Normalized Jaro-Winkler + token coverage → `CLEAR`/`FUZZY_MATCH_REVIEW`/`BLOCKED` with rationale — screening only |
| 5 | `search_regulatory_guidance` | `services/regulatory_rag.py` (`retrieve`) | `query: str` | Lexical/MiniLM retrieval over `backend/rag/corpus/*.md` — corpus read only |

**Permissions:** `Read-only; no transfer or settlement permissions.` The MCP server imports no `store` or `stellar` write paths; `get_corridor_fx_rate` and `search_regulatory_guidance` are corpus/config reads, `screen_recipient` is a pure function, and routing/money tools are stateless arithmetic.

### Prompt (1)

| MCP prompt | Source | Output |
|------------|--------|--------|
| `parse_remittance_intent` | `docs/prompt_library.md` §1 | Instructions for LLM to extract `send_amount`, `send_currency`, `receive_currency`, `recipient_name`, `recipient_bank` as strict JSON — no math |

The prompt is exposed via `@mcp.prompt()` and versioned in `docs/prompt_library.md`.


---

## 2b. Server — `xpay-corridors-mcp` (port 8002)

**Framework:** `FastMCP("xpay-corridors-mcp", host="0.0.0.0", port=8002, stateless_http=True)`
**Transport:** Streamable HTTP at `http://localhost:8002/mcp` — `python -m app.mcp.corridors_server`

| # | MCP tool | Wraps | Args | Guarantee |
|---|----------|-------|------|-----------|
| 6 | `list_corridors` | `services/corridor.py` (`available_corridors`, `load_corridor`) | `()` | Reads `backend/config/corridors/*.json`, returns `[{corridor_id, source_currency, dest_currency, payout_methods, enabled}]` |
| 7 | `score_route` | `services/routing_scorer.py` (`score_routes`) + `services/money.py` (`D`, `quantize`) | `corridor_id: str, amount: str (Decimal), payout_method: str, include_incentive: bool` | Thin adapter: `Decimal(amount)` → `score_routes` → serialize every Decimal as `str(...)` at wire. Ranking by `reliability_adjusted_net` |
| 8 | `explain_route` | `routing_scorer` + `regulatory_rag.retrieve` + `incentive` | `corridor_id: str, amount: str, payout_method: str` | Returns `{route, breakdown, rationale_en, rationale_bn, sources, regulatory_basis}` — breakdown Decimal strings + BB circular citations |

Rules: Reuses `money.D` for every amount, no local `Decimal` quantize drift; `score_route` is thin adapter not reimplementation; `explain_route` sources are `regulatory_rag.retrieve` passages (not fabricated).

---

## 2c. Server — `xpay-compliance-mcp` (port 8003)

**Framework:** `FastMCP("xpay-compliance-mcp", host="0.0.0.0", port=8003, stateless_http=True)`
**Transport:** Streamable HTTP at `http://localhost:8003/mcp` — `python -m app.mcp.compliance_server`

| # | MCP tool | Wraps | Args | Guarantee |
|---|----------|-------|------|-----------|
| 9 | `screen_ofac` | `services/compliance.py` (`screen_party`, Jaro-Winkler) | `name: str, fuzzy: bool= True, threshold: float=0.85` | Returns `{decision: CLEAR/REVIEW/BLOCKED, matches: [{name, score, list, id}], threshold_used}` — reproducible audit |
| 10 | `check_bb_incentive` | `services/corridor.py` + `services/incentive.py` (`calculate_true_net_receive_exact`) + `regulatory_rag` | `corridor_id: str, amount: str, payout_method: str, channel: str` | Returns `{eligible, incentive_amount: str, incentive_pct: str, reason_en, reason_bn, regulatory_basis}` — cites BB circulars |
| 11 | `risk_score` | `services/gnn_risk.py` (`demo_features`, `pre_settlement_check`) | `sender_id: str, recipient_id: str, amount: str, corridor_id: str` | Returns `{score: float, decision: ALLOW/REVIEW, model: gnn/deterministic, features_summary}` — explicit model, no silent fallback |

Rules: `threshold_used` always returned; `regulatory_basis` citations from RAG; `model` explicit (`gnn` vs `deterministic`); read-only (no screening decision persisted); stateless.

---

## 3. Client — LangGraph adapter

**File:** `backend/app/mcp/client.py`

- `initialize(mcp.ClientSession)` over `streamablehttp_client("http://localhost:8001/mcp")`
- `list_tools()` — returns `[{name, description, inputSchema}]` for discovery
- `call_tool(name, arguments)` — sync helper (async `ClientSession.call_tool` wrapped via `asyncio.run` / thread-pool fallback) returning JSON

**Orchestrator integration** (`backend/app/agent/orchestrator.py`):

```python
from app.mcp import client as mcp_client  # Architecture B

def _mcp_call_or_fallback(tool, args, fallback):
    if mcp_client.MCP_AVAILABLE:
        try: return mcp_client.call_tool(tool, args)
        except: pass
    return fallback()

def get_mcp_langgraph_tools():
    # Converts MCP definitions → LangChain StructuredTool for LangGraph
    definitions = mcp_client.list_tools()
    return [StructuredTool.from_function(func=..., name=..., description=...) for ...]
```

- `score_routes_node` → `compare_remittance_routes` via MCP, fallback to `routing_scorer.score_routes`
- `check_compliance_node` → `screen_recipient` + `search_regulatory_guidance` via MCP
- `parse_intent_node` remains deterministic parser (LLM fallback still schema-validated, off by default)
- `MCP_LANGCHAIN_TOOLS = get_mcp_langgraph_tools()` is exposed for the LangGraph graph

If the MCP server is down, the orchestrator transparently falls back to direct imports — identical behavior.

---

## 4. Determinism & Security

- **All financial math is deterministic:** `app.services.money.D()` (exact Decimal) and `incentive.calculate_true_net_receive` (exact net, no floats) are the only paths to `true_net_receive_bdt`. MCP tools are thin wrappers; the LLM never computes money.
- **Read-only:** No MCP tool calls `store.save_*`, `quotes.create_quote`, `stellar.simulate_settlement`, or `users.json` writes. Transfer execution stays in `orchestrator.execute_node`, never exposed via MCP.
- **Separation:** AI decision-making (LangGraph + MCP discovery) is isolated from financial execution (Python services). The agent can **query** intelligence, not **mutate** state.

---

## 5. Docker Compose (Architecture B)

```yaml
services:
  backend:
    build: ./backend
    ports: ["8000:8000"]
    environment: [CORRIDORS_MCP_URL, COMPLIANCE_MCP_URL]
  mcp-server:
    build: ./backend
    command: python -m app.mcp.server
    ports: ["8001:8001"]
  corridors-mcp:
    build: ./backend
    command: python -m app.mcp.corridors_server
    ports: ["8002:8002"]
  compliance-mcp:
    build: ./backend
    command: python -m app.mcp.compliance_server
    ports: ["8003:8003"]
  frontend:
    image: node:20-slim
    ports: ["3000:3000"]
    depends_on: [backend, mcp-server, corridors-mcp, compliance-mcp]
```

Run locally: `docker compose up --build` — FastAPI, MCP servers, and frontend at `:8000`, `:8001/mcp`, `:8002/mcp`, `:8003/mcp`, `:3000`.

External MCPs (host config `mcp.json`): `filesystem` (`npx @modelcontextprotocol/server-filesystem ./backend/config/corridors`) used to inspect/validate corridor JSON before restart; `github` (`npx @modelcontextprotocol/server-github`) used to fetch PR context for compliance rationale.

---

## 6. Hackathon provenance

- MCP servers built: **3** (`xpay-financial-intelligence-mcp` 5 tools, `xpay-corridors-mcp` 3 tools, `xpay-compliance-mcp` 3 tools) — 6/10
- MCP servers used: **3** (`filesystem` to inspect backend/config/corridors/*.json and `github` for PR context, plus custom servers consumed by orchestrator) — 3/5
- MCP tools exposed: **11** (5 + 3 + 3): get_corridor_fx_rate, calculate_net_receive, compare_remittance_routes, screen_recipient, search_regulatory_guidance, list_corridors, score_route, explain_route, screen_ofac, check_bb_incentive, risk_score — all Decimal-string wire serialization, read-only
- Transports used: **Streamable HTTP** (1 selected)
- Reuse notes: All 3 servers are thin adapters over existing deterministic services (corridor.py, routing_scorer.py, compliance.py, gnn_risk.py, regulatory_rag.py, money.py) — no reimplementation, no divergent Decimal logic. Orchestrator prefers MCP with direct-import fallback; deep-equality test proves MCP and direct paths identical; read-only by design (decisions recorded in API layer, stateless restart-safe). Filesystem MCP workflow: inspect corridors JSON before loader restart; GitHub MCP workflow: fetch PR context for compliance rationale.
