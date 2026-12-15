"""Layer B — Agentic Orchestrator (LangGraph + MCP).

LangGraph state machine over deterministic Layer A tools. The agent never does
math itself: it parses intent, calls the routing scorer, the GNN RegTech and
the compliance gate, then *explains* their outputs in plain language.

Architecture B (Separate Process): The agent discovers financial intelligence
tools via a read-only MCP server (http://localhost:8001/mcp) using a custom
Python MCP client adapter. All financial math remains deterministic; the MCP
server exposes only read-only tools (no transfer/settlement). If the MCP server
is unreachable, the orchestrator falls back to direct Python imports — identical
behavior, no dependency required.

Gate rule: `execute` runs only when mode == "execute" AND decision == "CLEAR".
Held or blocked transactions flow straight to the explainer.

If LangGraph isn't installed, an equivalent sequential orchestrator runs the
same node functions — identical behavior, no dependency required.
"""

from typing import TypedDict

from app import config
from app.services import compliance, gnn_risk, intent_parser, quotes, regulatory_rag, routing_scorer, settlement_adapter, store
from app.services import corridor as corridor_cfg
from app.services import explainer, llm

# ---- MCP integration (Architecture B) ------------------------------------
# The agent discovers tools via the MCP client; all financial math stays deterministic.
# If MCP server is not running or mcp[cli] not installed, we fallback to direct imports.

try:
    from app.mcp import client as mcp_client  # type: ignore

    MCP_AVAILABLE = getattr(mcp_client, "MCP_AVAILABLE", True)
except Exception:  # pragma: no cover
    MCP_AVAILABLE = False
    mcp_client = None  # type: ignore

try:
    from langchain_core.tools import StructuredTool  # type: ignore

    LANGCHAIN_TOOLS_AVAILABLE = True
except ImportError:  # pragma: no cover
    LANGCHAIN_TOOLS_AVAILABLE = False
    StructuredTool = None  # type: ignore


def _mcp_call_or_fallback(tool_name: str, args: dict, fallback_fn):
    """Try MCP tool first (read-only, deterministic); fallback to direct service call.

    This keeps the agent functional when the MCP server is down (demo without extra process)
    while still demonstrating standardized MCP discovery when it is up.
    """
    if MCP_AVAILABLE and mcp_client is not None:
        try:
            result = mcp_client.call_tool(tool_name, args)
            # mcp_client returns {"error": ...} on failure — fallback in that case
            if isinstance(result, dict) and "error" not in result:
                return result
            # If result is a list with one dict, unwrap
            if isinstance(result, list) and len(result) == 1 and isinstance(result[0], dict) and "error" not in result[0]:
                return result[0]
        except Exception:
            pass
    return fallback_fn()


def get_mcp_langgraph_tools():
    """Discover MCP tools and convert to LangGraph-compatible (StructuredTool) list.

    Wrapper required by spec: converts MCP tool definitions into LangGraph-compatible tools.
    Returns [] if MCP or LangChain not available — the sequential fallback still works.
    """
    if not MCP_AVAILABLE or not LANGCHAIN_TOOLS_AVAILABLE or mcp_client is None:
        return []
    try:
        definitions = mcp_client.list_tools()  # sync wrapper over async discovery
        tools = []
        for defn in definitions:
            name = defn.get("name")
            desc = defn.get("description", f"MCP tool {name} (read-only)")
            input_schema = defn.get("inputSchema", {})

            # Closure to capture tool name correctly
            def _make_fn(tool_name: str):
                def _fn(**kwargs):
                    return mcp_client.call_tool(tool_name, kwargs)

                return _fn

            try:
                tool = StructuredTool.from_function(
                    func=_make_fn(name),
                    name=name,
                    description=desc,
                )
                # Attach raw schema for introspection
                tool.args_schema = input_schema  # type: ignore
                tools.append(tool)
            except Exception:
                # If tool creation fails, skip this tool but continue
                continue
        return tools
    except Exception:
        return []


# Expose discovered tools at import time for LangGraph agent to use (if available)
MCP_LANGCHAIN_TOOLS = get_mcp_langgraph_tools()

try:
    from langgraph.graph import END, StateGraph

    LANGGRAPH_AVAILABLE = True
except ImportError:  # pragma: no cover - fallback path
    LANGGRAPH_AVAILABLE = False


class AgentState(TypedDict, total=False):
    mode: str                  # "quote" | "execute"
    corridor: str              # corridor config code, e.g. "uae_bd"
    text: str | None
    llm_used: bool             # LLM fallback contributed to intent parsing
    explanation_en: str        # grounded explanation (number-guarded)
    explanation_bn: str
    explanation_meta: dict
    parsed_intent: dict | None
    amount: float | None
    payout_method: str
    recipient_name: str
    demo_scenario: str
    selected_route_name: str | None
    bound_quote_id: str | None  # caller-supplied: bind execution to this quote
    confirmed: bool | None      # explicit user confirmation of that exact quote
    quote_id: str | None        # this run's quote artifact (fresh or bound)
    quote_expires_at: str | None
    quote_binding: str | None  # "bound" | "fresh_unbound_demo" | None
    settlement_outcome: str    # "COMPLETED" (default) or injected "TIMEOUT"/"FAILED" for the demo
    deadline_hours: float | None  # arrival ceiling (h): API param or parsed from the utterance
    routes: list
    selected_route: dict | None
    risk: dict | None
    compliance: dict | None
    decision: str
    execution: dict | None
    transaction: dict | None
    explanation_log: list
    error: str | None
    # Planning / Healthcare / Insurance workflows — optional, deterministic
    planning_intent: bool | None
    planning_result: dict | None
    healthcare_intent: bool | None
    healthcare_result: dict | None
    insurance_intent: bool | None
    insurance_result: dict | None


# ---------------------------------------------------------------- node funcs
_RELATION_TITLES = {"Mother", "Father", "Wife", "Husband", "Brother", "Sister", "Son", "Daughter"}
FUZZY_DEMO_RECIPIENT = "Nasir Uddin Chowdhury"  # ≈ 'Nasir Uddin Chaudhury' on the sample SDN list


def _resolve_recipient(recipient: str | None, corr: dict | None = None) -> str:
    """Map a relation title ('Mother') or None onto the corridor payout registry."""
    registry = (corr or {}).get("demo_recipients", config.DEMO_RECIPIENTS)
    if recipient and recipient not in _RELATION_TITLES:
        return recipient
    if recipient:
        for name, info in registry.items():
            if info.get("relationship") == recipient:
                return name
    return (corr or {}).get("default_recipient", config.DEFAULT_RECIPIENT_NAME)


def parse_intent_node(state: AgentState) -> dict:
    log = list(state.get("explanation_log", []))
    parsed = None
    llm_used = False
    if state.get("text"):
        parsed = intent_parser.parse_intent(state["text"])
        amount = state.get("amount") or parsed["amount"]
        payout = state.get("payout_method") or parsed["payout_method"]
        recipient = state.get("recipient_name") or parsed["recipient"]

        # Bounded LLM fallback: only when the rule parser found no amount at all,
        # only when an API key is configured, schema-validated, never trusted.
        if parsed["amount"] is None and parsed["payout_method"] is None and llm.is_enabled():
            response, error = llm.complete_json(
                "Extract a remittance intent as strict JSON with keys corridor "
                "(string), amount (number > 0), currency (string, e.g. AED), "
                "recipient (string or null), urgency (\"normal\" or \"urgent\"). "
                f"Transcript: {state['text']}",
                llm.INTENT_SCHEMA,
            )
            if response is not None:
                amount = float(response["amount"])
                if response.get("currency"):
                    parsed["source_currency"] = str(response["currency"]).upper()
                if response.get("recipient") and not recipient:
                    recipient = response["recipient"]
                parsed["llm_fallback"] = True
                llm_used = True
                log.append("Intent parsed by schema-validated LLM fallback "
                           "(deterministic parser found no amount).")
            else:
                log.append("Could not understand the request deterministically and the "
                           "LLM fallback failed — please rephrase.")

        log.append(
            f"Intent parsed: send {amount if amount is not None else '?'} "
            f"{parsed['source_currency']} → {parsed['dest_currency']} via "
            f"{payout or 'default payout'} to '{recipient or 'unnamed recipient'}' "
            f"(confidence {parsed['confidence']:.2f})"
        )
        deadline = state.get("deadline_hours") or parsed.get("deadline_hours")
        if deadline is not None:
            log.append(f"Deadline voiced — only routes arriving within {deadline:g}h will be shown.")
        return {"parsed_intent": parsed, "amount": amount,
                "payout_method": payout, "recipient_name": recipient,
                "deadline_hours": deadline,
                "llm_used": llm_used, "explanation_log": log}
    return {"parsed_intent": None, "llm_used": False, "explanation_log": log}


def score_routes_node(state: AgentState) -> dict:
    log = list(state.get("explanation_log", []))
    amount = state.get("amount")
    if amount is None:
        amount = config.DEFAULT_AMOUNT
        log.append(f"No amount detected — applying corridor demo default: AED {amount:,.0f}")
    payout = state.get("payout_method") or config.DEFAULT_PAYOUT
    if state.get("payout_method") is None:
        log.append(f"No payout rail detected — defaulting to {payout}")

    deadline = state.get("deadline_hours")
    corridor_code = state.get("corridor", corridor_cfg.DEFAULT_CORRIDOR)

    # Via Corridors MCP (read-only, deterministic) with fallback to direct service
    # Transport: Streamable HTTP at http://localhost:8002/mcp — matches existing pattern
    # Server entry: python -m app.mcp.corridors_server
    # Fallback: direct Python import — bit-identical via thin adapter
    def _fallback_score_route():
        # Bit-identical fallback: call the same thin adapter directly
        try:
            from app.mcp.corridors_server import score_route as _direct
            return _direct(corridor_id=corridor_code, amount=str(amount), payout_method=payout, include_incentive=True)
        except Exception:
            # Ultimate fallback to routing_scorer if MCP module not importable
            return {"routes": routing_scorer.score_routes(amount, payout, corridor_code=corridor_code, deadline_hours=deadline), "read_only": True}

    # Prefer Corridors MCP score_route; fallback to legacy compare_remittance_routes for backward compat
    def _fallback_legacy():
        return routing_scorer.score_routes(amount, payout, corridor_code=corridor_code, deadline_hours=deadline)

    mcp_result = _mcp_call_or_fallback(
        "score_route",
        {"corridor_id": corridor_code, "amount": str(amount), "payout_method": payout, "include_incentive": True},
        _fallback_score_route,
    )
    # Normalize: Corridors MCP returns {"routes": [...]} with string Decimals; legacy returns {"routes":...} or list
    if isinstance(mcp_result, dict) and "routes" in mcp_result:
        routes = mcp_result["routes"]
        if deadline is not None:
            # Corridors MCP does not filter by deadline — filter here for determinism
            before = len(routes)
            routes = [r for r in routes if r.get("settlement_time_hrs", 999) <= deadline]
            if not routes:
                raise ValueError(f"No route arrives within {deadline}h for '{payout}'")
            log.append(f"Deadline filter applied (via MCP): {len(routes)}/{before} route(s) arrive within {deadline:g}h.")
    else:
        # Try legacy MCP path before direct fallback (keeps old server working when corridors server down)
        legacy = _mcp_call_or_fallback(
            "compare_remittance_routes",
            {"amount": float(amount), "payout_method": payout, "corridor": corridor_code},
            _fallback_legacy,
        )
        if isinstance(legacy, dict) and "routes" in legacy:
            routes = legacy["routes"]
            if deadline is not None:
                routes = [r for r in routes if r.get("settlement_time_hrs", 999) <= deadline]
                if not routes:
                    raise ValueError(f"No route arrives within {deadline}h for '{payout}'")
        else:
            routes = legacy if isinstance(legacy, list) else _fallback_legacy()
            if deadline is not None and routes:
                routes = [r for r in routes if r.get("settlement_time_hrs", 999) <= deadline]
                if not routes:
                    raise ValueError(f"No route arrives within {deadline}h for '{payout}'")

    best = routes[0]
    priced = [r for r in routes if r["breakdown"]["true_net_receive_bdt"] is not None]
    worst = priced[-1] if priced else best
    log.append(
        f"Scored {len(routes)} viable corridor paths ({len(routes) - len(priced)} flagged "
        f"ineligible/incomplete); best = {best['name']}: "
        f"True Net Receive {best['breakdown']['true_net_receive_bdt']:,.2f} BDT "
        f"(incl. +{best['breakdown']['govt_incentive_added_bdt']:,.2f} BDT govt incentive) — "
        f"advantage over worst priced: "
        f"{best['breakdown']['true_net_receive_bdt'] - worst['breakdown']['true_net_receive_bdt']:,.2f} BDT"
    )
    selected = best
    if state.get("selected_route_name"):
        match = next((r for r in routes if r["name"] == state["selected_route_name"]), None)
        if match is None:
            return {"routes": routes, "amount": amount, "payout_method": payout,
                    "error": f"Unknown route '{state['selected_route_name']}'",
                    "explanation_log": log}
        selected = match
        log.append(f"User selected route: {selected['name']}")

    # Persist the quote artifact: this is the object the user confirms, and the
    # object execution must later be bound to (ID + TTL + exact numbers).
    corr = corridor_cfg.load_corridor(state.get("corridor", corridor_cfg.DEFAULT_CORRIDOR))
    quote = quotes.create_quote(
        corridor=corr["code"], amount=amount, payout_method=payout, routes=routes,
        selected_route_name=selected["name"], decision=state.get("decision", "PENDING"),
        ttl_minutes=quotes.default_ttl_minutes(corr),
    )
    log.append(f"Quote {quote['quote_id']} issued — valid until {quote['expires_at']} "
               f"(TTL {quote['ttl_minutes']} min). Execution must reference this ID.")
    return {"routes": routes, "amount": amount, "payout_method": payout,
            "selected_route": selected, "quote_id": quote["quote_id"],
            "quote_expires_at": quote["expires_at"], "explanation_log": log}


def _refuse_execute(log: list, code: str, message: str) -> dict:
    log.append(message)
    return {"error": code, "execution": None, "transaction": None,
            "explanation_log": log}


def check_compliance_node(state: AgentState) -> dict:
    log = list(state.get("explanation_log", []))
    amount = state.get("amount") or config.DEFAULT_AMOUNT
    recipient = state.get("recipient_name")
    scenario = state.get("demo_scenario") or "default"
    corr = corridor_cfg.load_corridor(state.get("corridor", corridor_cfg.DEFAULT_CORRIDOR))
    sender = corr.get("demo_sender", config.DEMO_SENDER)

    if recipient and recipient not in _RELATION_TITLES:
        pass  # concrete name from the caller — screen exactly what was given
    elif scenario == "fuzzy_review":
        recipient = FUZZY_DEMO_RECIPIENT
        log.append(
            f"Demo scenario fuzzy_review: screening recipient '{recipient}' "
            f"(near-match case)."
        )
    else:
        recipient = _resolve_recipient(recipient, corr)

    # --- Compliance screening via Compliance MCP (read-only) with fallback ---
    # Transport: Streamable HTTP at http://localhost:8003/mcp — same pattern as corridors
    # Server entry: python -m app.mcp.compliance_server
    # Tool registration: @mcp.tool() decorator (FastMCP)
    # Fallback: direct imports — bit-identical via thin adapter
    def _fallback_screen_ofac():
        try:
            from app.mcp.compliance_server import screen_ofac as _direct
            return _direct(name=recipient, fuzzy=True, threshold=0.85)
        except Exception:
            return compliance.screen_party(recipient, role="recipient")

    def _fallback_screen_transaction():
        return compliance.screen_transaction(sender["name"], recipient,
                                             entries=corridor_cfg.load_sanctions(corr["code"]))

    # Prefer Compliance MCP screen_ofac; fallback to direct
    mcp_screen_ofac = _mcp_call_or_fallback(
        "screen_ofac",
        {"name": recipient, "fuzzy": True, "threshold": 0.85},
        _fallback_screen_ofac,
    )
    # Also fetch legacy screen_recipient for compatibility / deeper transaction screening
    def _fallback_legacy_screen():
        return compliance.screen_transaction(sender["name"], recipient,
                                             entries=corridor_cfg.load_sanctions(corr["code"]))

    mcp_screen_legacy = _mcp_call_or_fallback("screen_recipient", {"name": recipient}, _fallback_legacy_screen)

    # Resolve screening from Compliance MCP screen_ofac if available
    if isinstance(mcp_screen_ofac, dict) and "decision" in mcp_screen_ofac:
        # Compliance MCP returns {decision: CLEAR/REVIEW/BLOCKED, matches, threshold_used}
        dec = mcp_screen_ofac.get("decision", "CLEAR")
        status_map = {"CLEAR": "CLEAR", "REVIEW": "FUZZY_MATCH_REVIEW", "BLOCKED": "BLOCKED"}
        mapped = status_map.get(dec, "CLEAR")
        # Build transaction screening shape for downstream logic
        if mapped == "CLEAR":
            screening = {
                "ofac_match_status": "CLEAR",
                "screened_parties": [{"role": "recipient", "name": recipient, "status": "CLEAR", "best_match": None}],
            }
        else:
            # Use detailed match if available
            matches = mcp_screen_ofac.get("matches", [])
            bm = matches[0] if matches else {}
            screening = {
                "ofac_match_status": mapped,
                "screened_parties": [
                    {"role": "sender", "name": sender["name"], "status": "CLEAR", "best_match": None},
                    {
                        "role": "recipient",
                        "name": recipient,
                        "status": mapped,
                        "best_match": {"name": bm.get("name"), "similarity": float(bm.get("score") or 0) if bm.get("score") else 0},
                        "rationale": mcp_screen_ofac.get("rationale", {}),
                    },
                ],
            }
    elif isinstance(mcp_screen_ofac, dict) and "result" in mcp_screen_ofac and "status" not in mcp_screen_ofac:
        screening_wrapped = mcp_screen_ofac["result"]
        if "ofac_match_status" not in screening_wrapped:
            screening = {
                "ofac_match_status": screening_wrapped.get("status", "CLEAR"),
                "screened_parties": [screening_wrapped],
            }
        else:
            screening = screening_wrapped
    elif isinstance(mcp_screen_legacy, dict) and "ofac_match_status" in mcp_screen_legacy:
        screening = mcp_screen_legacy
    elif isinstance(mcp_screen_ofac, dict) and "ofac_match_status" in mcp_screen_ofac:
        screening = mcp_screen_ofac
    else:
        screening = _fallback_screen_transaction()

    # Compliance MCP: check BB incentive and risk score with fallback
    payout_for_compliance = state.get("payout_method") or corr.get("default_payout", "BKASH")

    def _fallback_incentive():
        try:
            from app.mcp.compliance_server import check_bb_incentive as _direct2
            return _direct2(corridor_id=corr["code"], amount=str(amount), payout_method=payout_for_compliance, channel="formal")
        except Exception:
            return {"eligible": True, "incentive_amount": "0.00", "regulatory_basis": []}

    def _fallback_risk():
        try:
            from app.mcp.compliance_server import risk_score as _direct3
            return _direct3(sender_id=sender.get("id", "demo_sender"), recipient_id=recipient, amount=str(amount), corridor_id=corr["code"])
        except Exception:
            feats = gnn_risk.demo_features(scenario, amount, sender, recipient)
            return gnn_risk.pre_settlement_check(feats, sender_id=sender.get("id", "demo_sender"), corridor=corr.get("geo_code", "AE->BD"))

    # Call Compliance MCP for incentive and risk (results used for logging/audit, not decision override)
    _incentive_mcp = _mcp_call_or_fallback(
        "check_bb_incentive",
        {"corridor_id": corr["code"], "amount": str(amount), "payout_method": payout_for_compliance, "channel": "formal"},
        _fallback_incentive,
    )
    _risk_mcp = _mcp_call_or_fallback(
        "risk_score",
        {"sender_id": sender.get("id", "demo_sender"), "recipient_id": recipient, "amount": str(amount), "corridor_id": corr["code"]},
        _fallback_risk,
    )

    features = gnn_risk.demo_features(scenario, amount, sender, recipient)
    risk = gnn_risk.pre_settlement_check(features, sender_id=sender.get("id", "demo_sender"),
                                         corridor=corr.get("geo_code", "AE->BD"))
    # If Compliance MCP risk_score returned deterministic model, prefer its score for audit trail but keep deterministic guardrail
    if isinstance(_risk_mcp, dict) and "score" in _risk_mcp:
        risk["mcp_score"] = _risk_mcp.get("score")
        risk["mcp_model"] = _risk_mcp.get("model")
        risk["mcp_decision"] = _risk_mcp.get("decision")
    log.append(
        f"Predictive RegTech: GNN risk {risk['gnn_risk_score']:.2f} ({risk['risk_band']}) — "
        f"{risk['ai_explanation']}"
    )
    if screening["ofac_match_status"] == "CLEAR":
        log.append("Compliance gate: OFAC CLEAR for all parties.")
    else:
        flagged = next(p for p in screening["screened_parties"] if p["status"] != "CLEAR")
        match = flagged["best_match"]
        # Handle case where MCP returns slightly different shape
        sim = match.get("similarity", 0) if isinstance(match, dict) else 0
        match_name = match.get("name", "unknown") if isinstance(match, dict) and match else "unknown"
        log.append(
            f"Compliance gate: {flagged['status']} on {flagged['role']} "
            f"'{flagged['name']}' — {sim:.0%} similar to list entry "
            f"'{match_name}'. Payment held for human review; no silent rejection."
        )

    if screening["ofac_match_status"] == "BLOCKED":
        decision = "BLOCKED"
    elif screening["ofac_match_status"] == "FUZZY_MATCH_REVIEW":
        decision = "FUZZY_MATCH_REVIEW"
    elif risk["requires_manual_review"]:
        decision = "HIGH_RISK_REVIEW"
    else:
        decision = "CLEAR"

    # Ground the decision in the regulatory corpus (via MCP read-only with fallback)
    if decision in ("FUZZY_MATCH_REVIEW", "BLOCKED"):
        rag_query = "OFAC sanctions screening fuzzy name matching potential match hold review"
    elif decision == "HIGH_RISK_REVIEW":
        rag_query = "sanctions screening risk-based approach transaction monitoring review"
    else:
        rag_query = ("remittance cash incentive 2.5% formal channel government payout "
                     "exchange rate application taka")

    def _fallback_rag():
        return regulatory_rag.retrieve(rag_query)["passages"]

    mcp_rag = _mcp_call_or_fallback("search_regulatory_guidance", {"query": rag_query}, _fallback_rag)
    if isinstance(mcp_rag, dict) and "passages" in mcp_rag:
        passages = mcp_rag["passages"]
    elif isinstance(mcp_rag, list):
        passages = mcp_rag
    else:
        passages = _fallback_rag()

    risk["regulatory_basis"] = passages
    risk["regulatory_disclaimer"] = regulatory_rag.KNOWLEDGE_BASE_DISCLAIMER

    return {"risk": risk, "compliance": screening, "recipient_name": recipient,
            "decision": decision, "explanation_log": log}


def execute_node(state: AgentState) -> dict:
    log = list(state.get("explanation_log", []))
    amount = state.get("amount") or config.DEFAULT_AMOUNT
    try:
        settlement = settlement_adapter.get_settlement_adapter()
    except settlement_adapter.SettlementProviderNotConfigured as exc:
        return _refuse_execute(log, "settlement_provider_not_configured", str(exc))
    except ValueError as exc:
        return _refuse_execute(log, "settlement_mode_invalid", str(exc))

    # ---- Quote binding gate (skippable only by the unbound demo path) --------
    quote_binding = "fresh_unbound_demo"
    route = state.get("selected_route") or {}
    receipt_quote_id = state.get("quote_id")  # fresh quote scored this run
    if state.get("bound_quote_id"):
        if not state.get("confirmed"):
            return _refuse_execute(
                log, "confirmation_required",
                "Execution refused: a bound quote requires explicit "
                "confirmation (confirmed=true) of the exact quoted amount and route.")
        quote, err = quotes.revalidate(
            state["bound_quote_id"], selected_route_name=state.get("selected_route_name"),
            amount=amount, payout_method=state.get("payout_method"))
        if err == "quote_expired":
            return _refuse_execute(
                log, "quote_expired",
                f"Execution refused: quote {state['bound_quote_id']} EXPIRED — "
                "stale pricing can never settle. Request a fresh quote.")
        if err:
            return _refuse_execute(
                log, err, f"Execution refused: quote revalidation failed ({err}).")
        # Bind the receipt to the exact numbers the user saw in that quote.
        bound_name = state.get("selected_route_name") or quote["selected_route_name"]
        bound_route = next((r for r in quote["routes"] if r["name"] == bound_name), None)
        if bound_route is None:
            return _refuse_execute(
                log, "route_not_in_quote",
                "Execution refused: selected route missing from the quoted set.")
        route = bound_route
        quote_binding = "bound"
        receipt_quote_id = quote["quote_id"]
        quotes.consume_quote(quote["quote_id"])
        log.append(f"Bound to confirmed quote {quote['quote_id']} "
                   f"(expires {quote['expires_at']}); receipt uses the quoted numbers verbatim.")
    else:
        log.append("No bound quote supplied — running the unbound DEMO path: numbers "
                   f"come from quote {receipt_quote_id} scored moments ago. B2B callers "
                   "must bind and confirm a quote_id; this path exists so the demo runs "
                   "without pre-quote state.")

    breakdown = route.get("breakdown", {})

    # A route with unknown fees cannot settle: refusing is the only honest move.
    if breakdown.get("true_net_receive_bdt") is None or route.get("pricing_completeness") == "incomplete":
        return _refuse_execute(
            log, "incomplete_pricing",
            f"Execution refused: route '{route.get('name')}' has incomplete pricing "
            "(missing fee data) — it can be displayed as flagged but never settled.")

    execution = settlement.execute(
        route.get("name", ""),
        amount,
        outcome=state.get("settlement_outcome", "COMPLETED"),
    )
    if execution["status"] == "COMPLETED":
        log.append(f"Execution: route {route.get('name')} settled via SIMULATED hash "
                   f"(labeled; no testnet credentials configured — see REAL_VS_SIMULATED.md).")
    else:
        log.append(f"Execution: route {route.get('name')} settlement returned "
                   f"{execution['status']} — status is UNCERTAIN. NOT reporting success; "
                   f"transaction parked for reconciliation. (Simulated outcome, labeled.)")

    corr = corridor_cfg.load_corridor(state.get("corridor", corridor_cfg.DEFAULT_CORRIDOR))
    sender = corr.get("demo_sender", config.DEMO_SENDER)
    recipient = state.get("recipient_name") or corr.get("default_recipient", config.DEFAULT_RECIPIENT_NAME)
    registry = corr.get("demo_recipients", config.DEMO_RECIPIENTS).get(recipient, {})
    import datetime as _dt
    settled = execution["status"] == "COMPLETED"
    tx = {
        "transaction_id": _dt.datetime.now(_dt.timezone.utc).strftime("tx-%Y%m%d-") + uuid4_short(),
        "sender_id": sender.get("id", "demo_sender"),
        "sender_name": sender["name"],
        "recipient_name": recipient,
        "recipient_handle": registry.get("handle", f"unsaved recipient ({state.get('payout_method', 'BKASH')})"),
        "amount_source": float(amount),
        "currency_source": corr["source_currency"],
        "fx_rate_applied": route.get("fx_rate"),
        "fee_deducted_source": breakdown.get("fee_source"),
        "govt_incentive_2_5_pct": breakdown.get("govt_incentive_added_bdt"),
        "true_net_receive_bdt": breakdown.get("true_net_receive_bdt"),
        "route_selected": route.get("name"),
        "quote_id": receipt_quote_id,
        "quote_binding": quote_binding,
        "stellar_hash": execution.get("stellar_hash"),
        "status": "COMPLETED" if settled else "RECONCILIATION_REQUIRED",
        "created_at": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "breakdown": breakdown,
    }
    # Legacy display key: only truthful when the source currency really is AED.
    if corr["source_currency"] == "AED":
        tx["fee_deducted_aed"] = breakdown.get("fee_source")
    if not settled:
        tx["reconciliation_required"] = True
        tx["execution_status"] = execution["status"]
    tx["iso_20022"] = compliance.to_pacs_008(tx)
    store.save_transaction(tx)
    if settled:
        fee_val = tx["fee_deducted_source"] or 0
        log.append(
            f"Receipt: recipient gets {tx['true_net_receive_bdt']:,.2f} BDT "
            f"(gross {tx['breakdown'].get('gross_bdt', 0):,.2f} − fees "
            f"{fee_val:,.2f} {tx['currency_source']} + incentive "
            f"{tx['govt_incentive_2_5_pct'] or 0:,.2f} BDT). Hash {tx['stellar_hash'][:16]}…")
    else:
        log.append("Receipt: no settlement confirmation — no success claim, no hash. "
                   "Reconcile the transfer before any payout is reported.")
    return {"execution": execution, "transaction": tx, "quote_binding": quote_binding,
            "explanation_log": log}


def record_hold_node(state: AgentState) -> dict:
    """Execute mode + held/blocked: persist an audit record, move no money."""
    if state.get("mode") != "execute" or state.get("decision") == "CLEAR":
        return {}
    route = state.get("selected_route") or {}
    corr = corridor_cfg.load_corridor(state.get("corridor", corridor_cfg.DEFAULT_CORRIDOR))
    recipient = state.get("recipient_name") or corr.get("default_recipient", config.DEFAULT_RECIPIENT_NAME)
    registry = corr.get("demo_recipients", config.DEMO_RECIPIENTS).get(recipient, {})
    import datetime as _dt
    tx = {
        "transaction_id": _dt.datetime.now(_dt.timezone.utc).strftime("tx-%Y%m%d-") + uuid4_short(),
        "sender_id": corr.get("demo_sender", config.DEMO_SENDER)["id"],
        "sender_name": corr.get("demo_sender", config.DEMO_SENDER)["name"],
        "recipient_name": recipient,
        "recipient_handle": registry.get("handle", f"unsaved recipient ({state.get('payout_method', 'BKASH')})"),
        "amount_source": state.get("amount") or config.DEFAULT_AMOUNT,
        "currency_source": corr["source_currency"],
        "fx_rate_applied": route.get("fx_rate"),
        "fee_deducted_source": (route.get("breakdown") or {}).get("fee_source"),
        "govt_incentive_2_5_pct": (route.get("breakdown") or {}).get("govt_incentive_added_bdt"),
        "true_net_receive_bdt": (route.get("breakdown") or {}).get("true_net_receive_bdt"),
        "route_selected": route.get("name"),
        "stellar_hash": None,
        "status": "BLOCKED" if state.get("decision") == "BLOCKED" else "COMPLIANCE_REVIEW",
        "created_at": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "breakdown": route.get("breakdown", {}),
        "hold_reason": state.get("decision"),
    }
    store.save_transaction(tx)
    return {"transaction": tx}


def explain_decision_node(state: AgentState) -> dict:
    log = list(state.get("explanation_log", []))
    # Healthcare / Insurance / Planning overrides — deterministic summaries
    if state.get("healthcare_result"):
        hr = state["healthcare_result"]
        log.append("Healthcare explanation generated deterministically — verified providers only, no diagnosis.")
        return {
            "explanation_log": log,
            "explanation_en": hr.get("summary_en", ""),
            "explanation_bn": hr.get("summary_bn", ""),
            "explanation_meta": {"grounded": True, "llm_paraphrased": False, "healthcare": True},
        }
    if state.get("insurance_result"):
        ir = state["insurance_result"]
        log.append("Insurance explanation generated deterministically — licensed catalog only, disclaimer included.")
        return {
            "explanation_log": log,
            "explanation_en": ir.get("summary_en", ""),
            "explanation_bn": ir.get("summary_bn", ""),
            "explanation_meta": {"grounded": True, "llm_paraphrased": False, "insurance": True},
        }
    if state.get("planning_result"):
        pr = state["planning_result"]
        log.append("Planning explanation generated deterministically — allocations are exact Decimal.")
        return {
            "explanation_log": log,
            "explanation_en": pr.get("summary_en", ""),
            "explanation_bn": pr.get("summary_bn", ""),
            "explanation_meta": {"grounded": True, "llm_paraphrased": False, "planning": True},
        }
    decision = state.get("decision", "CLEAR")
    if state.get("error"):
        log.append(f"Flow stopped: {state['error']}")
    elif decision == "CLEAR":
        log.append("Decision: CLEAR — all engines passed. Funds released to the selected rail.")
    elif decision == "BLOCKED":
        log.append("Decision: BLOCKED — hard sanctions match. Transaction refused and logged.")
    elif decision == "FUZZY_MATCH_REVIEW":
        log.append("Decision: payment HELD — near-match to a sanctions entry needs human sign-off.")
    elif decision == "HIGH_RISK_REVIEW":
        log.append("Decision: payment HELD — GNN risk above threshold needs human sign-off.")
    elif state.get("transaction", {}) and state["transaction"].get("status") == "RECONCILIATION_REQUIRED":
        log.append("Decision: settlement outcome UNCERTAIN — no success is reported; "
                   "the transaction waits in reconciliation with a full audit record.")

    explanations = explainer.build_explanations(
        state, llm_fn=(lambda p: llm.complete_text(p)[0]) if llm.is_enabled() else None
    )
    log.append("Explanation generated from the decision log; every number is "
               "ground-checked against the quote.")
    return {"explanation_log": log, "explanation_en": explanations["en"],
            "explanation_bn": explanations["bn"], "explanation_meta": {
                "grounded": explanations["grounded"],
                "llm_paraphrased": explanations["llm_paraphrased"],
            }}


def uuid4_short() -> str:
    import uuid as _uuid

    return _uuid.uuid4().hex[:12]


def _is_planning_intent(text: str | None) -> bool:
    if not text:
        return False
    t = text.lower()
    keywords = ["budget", "plan", "planning", "allocation", "allocate", "expense", "household", "family budget", "monthly budget", "remittance allocation", "category", "report"]
    return any(k in t for k in keywords)


def _is_healthcare_intent(text: str | None) -> bool:
    if not text:
        return False
    t = text.lower()
    keywords = ["healthcare", "clinic", "hospital", "doctor", "pharmacy", "diagnostic", "medical provider", "health quote", "treatment quote"]
    return any(k in t for k in keywords)


def _is_insurance_intent(text: str | None) -> bool:
    if not text:
        return False
    t = text.lower()
    keywords = ["insurance", "insure", "policy", "premium", "coverage", "life insurance", "travel insurance"]
    return any(k in t for k in keywords)


def healthcare_quote_node(state: AgentState) -> dict:
    """Deterministic healthcare quote intent — no diagnosis, no LLM decision."""
    log = list(state.get("explanation_log", []))
    text = state.get("text") or ""
    log.append(f"Healthcare intent detected from text: '{text[:80]}' — deterministic provider search only.")
    return {
        "healthcare_intent": True,
        "healthcare_result": {
            "summary_en": "Healthcare payment: verified providers only, 24h quote TTL, recipient-controlled consent.",
            "summary_bn": "স্বাস্থ্য পেমেন্ট: যাচাইকৃত প্রদানকারী, ২৪ ঘন্টা কোট, প্রাপকের সম্মতি নিয়ন্ত্রণ।",
            "read_only": True,
        },
        "explanation_log": log,
    }


def insurance_browse_node(state: AgentState) -> dict:
    """Deterministic insurance browse — catalog only, no coverage guarantee."""
    log = list(state.get("explanation_log", []))
    text = state.get("text") or ""
    log.append(f"Insurance browse intent detected from text: '{text[:80]}' — licensed catalog only.")
    return {
        "insurance_intent": True,
        "insurance_result": {
            "summary_en": "Insurance referral: licensed partners only, disclaimer included, policy ACTIVE only after partner confirmation.",
            "summary_bn": "বীমা রেফারেল: লাইসেন্সপ্রাপ্ত পার্টনার, পলিসি সক্রিয় শুধু পার্টনার নিশ্চিতকরণে।",
            "read_only": True,
        },
        "explanation_log": log,
    }


def planning_node(state: AgentState) -> dict:
    """Deterministic planning summarizer — uses plan_manager/report_generator shapes, no LLM math."""
    log = list(state.get("explanation_log", []))
    text = state.get("text") or ""
    # Deterministic tool call: mock allocation preview using money.py exact math for demo
    from decimal import Decimal

    from app.services.money import D, quantize

    # Example deterministic preview: 1000 BDT across 4 categories
    preview = []
    for name, pct in [("Education", Decimal("30")), ("Medical", Decimal("20")), ("Emergency Fund", Decimal("25")), ("Construction", Decimal("25"))]:
        amt = quantize(D(1000) * pct / D(100), "BDT")
        preview.append({"name": name, "pct": float(pct), "amount": float(amt), "exact": str(amt)})
    summary_en = (
        "Family planning workflow: you can co-create a household budget with joint consent, "
        "allocate expected remittances across categories using exact-Decimal math, and track "
        "planned vs actual spending from voluntarily shared expenses. Your recipient controls "
        "what is shared — no individual expense is visible to the sender without ACTIVE consent."
    )
    summary_bn = (
        "পারিবারিক পরিকল্পনা: যৌথ সম্মতিতে বাজেট তৈরি, নির্ভুল দশমিক হিসাবে বরাদ্দ, "
        "এবং স্বেচ্ছায় ভাগ করা খরচের ভিত্তিতে পরিকল্পিত বনাম প্রকৃত ব্যয় ট্র্যাক। "
        "প্রাপকের সম্মতি ACTIVE না হলে প্রেরক পৃথক খরচ দেখতে পান না।"
    )
    log.append(f"Planning intent detected from text: '{text[:80]}' → preview allocations computed deterministically (Decimal).")
    return {
        "planning_intent": True,
        "planning_result": {
            "preview_allocations": preview,
            "summary_en": summary_en,
            "summary_bn": summary_bn,
            "consent_required": True,
            "read_only": True,
        },
        "explanation_log": log,
    }


def _route_after_parse(state: AgentState) -> str:
    if _is_healthcare_intent(state.get("text")) and state.get("mode") == "quote":
        return "healthcare"
    if _is_insurance_intent(state.get("text")) and state.get("mode") == "quote":
        return "insurance"
    if _is_planning_intent(state.get("text")) and state.get("mode") == "quote":
        return "planning"
    return "score_routes"


def _should_execute(state: AgentState) -> str:
    if state.get("mode") != "execute" or state.get("error"):
        return "explain"
    if state.get("decision") == "CLEAR":
        return "execute"
    return "record_hold"


# ---------------------------------------------------------------- runners
def _run_sequential(state: AgentState) -> AgentState:
    state = {**state, **parse_intent_node(state)}
    # Healthcare / Insurance / Planning are optional branches — deterministic, no money moves
    if _is_healthcare_intent(state.get("text")) and state.get("mode") == "quote":
        state = {**state, **healthcare_quote_node(state)}
        state = {**state, **explain_decision_node(state)}
        return state
    if _is_insurance_intent(state.get("text")) and state.get("mode") == "quote":
        state = {**state, **insurance_browse_node(state)}
        state = {**state, **explain_decision_node(state)}
        return state
    if _is_planning_intent(state.get("text")) and state.get("mode") == "quote":
        state = {**state, **planning_node(state)}
        state = {**state, **explain_decision_node(state)}
        return state
    state = {**state, **score_routes_node(state)}
    state = {**state, **check_compliance_node(state)}
    branch = _should_execute(state)
    if branch == "execute":
        state = {**state, **execute_node(state)}
    elif branch == "record_hold":
        state = {**state, **record_hold_node(state)}
    state = {**state, **explain_decision_node(state)}
    return state


def _build_graph():
    workflow = StateGraph(AgentState)
    workflow.add_node("parse_intent", parse_intent_node)
    workflow.add_node("planning", planning_node)
    workflow.add_node("healthcare", healthcare_quote_node)
    workflow.add_node("insurance", insurance_browse_node)
    workflow.add_node("score_routes", score_routes_node)
    workflow.add_node("check_compliance", check_compliance_node)
    workflow.add_node("execute", execute_node)
    workflow.add_node("record_hold", record_hold_node)
    workflow.add_node("explain_decision", explain_decision_node)
    workflow.set_entry_point("parse_intent")
    workflow.add_conditional_edges(
        "parse_intent", _route_after_parse,
        {"planning": "planning", "healthcare": "healthcare", "insurance": "insurance", "score_routes": "score_routes"},
    )
    workflow.add_edge("planning", "explain_decision")
    workflow.add_edge("healthcare", "explain_decision")
    workflow.add_edge("insurance", "explain_decision")
    workflow.add_edge("score_routes", "check_compliance")
    workflow.add_conditional_edges(
        "check_compliance", _should_execute,
        {"execute": "execute", "record_hold": "record_hold", "explain": "explain_decision"},
    )
    workflow.add_edge("execute", "explain_decision")
    workflow.add_edge("record_hold", "explain_decision")
    workflow.add_edge("explain_decision", END)
    return workflow.compile()


_COMPILED = _build_graph() if LANGGRAPH_AVAILABLE else None


def run(mode: str, *, text: str | None = None, amount: float | None = None,
        payout_method: str | None = None, selected_route_name: str | None = None,
        recipient_name: str | None = None, demo_scenario: str = "default",
        corridor: str = corridor_cfg.DEFAULT_CORRIDOR,
        bound_quote_id: str | None = None, confirmed: bool | None = None,
        settlement_outcome: str = "COMPLETED",
        deadline_hours: float | None = None) -> AgentState:
    """Run the full agent. mode: 'quote' (no money moves) or 'execute'.

    Execution safety: pass `bound_quote_id` (the quote_id from a previous
    quote response) with `confirmed=True` to bind execution to the exact
    quote the user saw — expired/mismatched/unconfirmed quotes are refused.
    Without it the unbound demo path runs (fresh numbers, labeled as such).
    `deadline_hours` caps arrival time; the parser may also set it from the
    utterance (an explicit API value wins — parse_intent_node keeps the
    caller's value via `or`)."""
    state: AgentState = {
        "mode": mode, "corridor": corridor, "text": text, "amount": amount,
        "payout_method": payout_method, "recipient_name": recipient_name,
        "selected_route_name": selected_route_name, "demo_scenario": demo_scenario,
        "bound_quote_id": bound_quote_id, "confirmed": confirmed,
        "settlement_outcome": settlement_outcome,
        "deadline_hours": deadline_hours,
        "explanation_log": [], "decision": "PENDING", "error": None,
        "parsed_intent": None, "routes": [], "selected_route": None,
        "risk": None, "compliance": None, "execution": None, "transaction": None,
    }
    if _COMPILED is not None:
        try:
            return _COMPILED.invoke(state)
        except ValueError as exc:  # corridor/config errors → surfaced, not raised
            return {**state, "error": str(exc), "decision": "ERROR"}
    try:
        return _run_sequential(state)
    except ValueError as exc:
        return {**state, "error": str(exc), "decision": "ERROR"}
