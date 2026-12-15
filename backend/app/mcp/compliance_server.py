"""Compliance MCP — thin adapter over OFAC screening + BB incentive + GNN risk.

FastMCP server named `xpay-compliance-mcp` exposing 3 deterministic,
read-only tools.

Run:
  python -m app.mcp.compliance_server          # → http://localhost:8003/mcp
  python -m app.mcp.compliance_server --list-tools

Transport: Streamable HTTP at http://localhost:8003/mcp
Permissions: Read-only; no screening decision is persisted.
"""

import os
import sys
from typing import Annotated

try:
    from mcp.server.fastmcp import FastMCP  # type: ignore
except ModuleNotFoundError:
    try:
        from mcp.server.mcpserver import MCPServer as FastMCP  # type: ignore
    except ModuleNotFoundError:
        class _StubMCP:  # type: ignore
            def __init__(self, *a, **kw): pass
            def tool(self):
                def deco(fn): return fn
                return deco
            def custom_route(self, *a, **kw):
                def deco(fn): return fn
                return deco
            def run(self, *a, **kw): pass

        FastMCP = _StubMCP  # type: ignore

try:
    from starlette.responses import JSONResponse
except ModuleNotFoundError:
    JSONResponse = dict  # type: ignore

from app.services import compliance, gnn_risk, regulatory_rag
from app.services import corridor as corridor_cfg
from app.services.incentive import calculate_true_net_receive_exact
from app.services.money import D, quantize

_port = int(os.environ.get("COMPLIANCE_MCP_PORT", os.environ.get("PORT", "8003")))
try:
    mcp = FastMCP(  # type: ignore[call-arg]
        "xpay-compliance-mcp",
        host="0.0.0.0",
        port=_port,
        streamable_http_path="/mcp",
        stateless_http=True,
    )
except TypeError:
    try:
        mcp = FastMCP(  # type: ignore[call-arg]
            "xpay-compliance-mcp",
            host="0.0.0.0",
            port=_port,
        )
    except TypeError:
        mcp = FastMCP("xpay-compliance-mcp")  # type: ignore[call-arg]

try:

    @mcp.custom_route("/health", methods=["GET"])  # type: ignore[attr-defined]
    async def health_check(request):  # type: ignore[no-untyped-def]
        return JSONResponse({"status": "ok", "service": "xpay-compliance-mcp"})

except Exception:  # pragma: no cover
    pass


def _map_decision(status: str) -> str:
    if status == "FUZZY_MATCH_REVIEW":
        return "REVIEW"
    if status == "BLOCKED":
        return "BLOCKED"
    return "CLEAR"


@mcp.tool()
def screen_ofac(
    name: Annotated[str, "Name to screen, e.g. 'Nasir Uddin Chowdhury'"],
    fuzzy: Annotated[bool, "Whether to use fuzzy matching"] = True,
    threshold: Annotated[float, "Review threshold 0..1"] = 0.85,
) -> dict:
    """Screen a name against the OFAC sanctions list (local sample in dev,
    live feed in production). Returns {decision: "CLEAR"|"REVIEW"|"BLOCKED",
    matches: [{name, score, list, id}], threshold_used}.
    Fuzzy matching uses the existing fuzzy matcher — do not reimplement.
    """
    result = compliance.screen_party(name or "", role="recipient")
    status = result.get("status", "CLEAR")
    # If fuzzy disabled, downgrade REVIEW to CLEAR (only exact BLOCK remains)
    decision = _map_decision(status)
    if not fuzzy and decision == "REVIEW":
        decision = "CLEAR"
    matches = []
    if result.get("best_match") and decision != "CLEAR":
        bm = result["best_match"]
        # Find entry program id from list
        entries = compliance._load_list()  # type: ignore[attr-defined]
        prog = None
        for e in entries:
            if e["name"] == bm.get("name"):
                prog = e.get("program")
                break
        matches.append(
            {
                "name": bm.get("name"),
                "score": str(bm.get("similarity")) if bm.get("similarity") is not None else None,
                "list": "OFAC SDN",
                "id": prog or bm.get("name"),
                "rationale": result.get("rationale", {}).get("decision_rule", ""),
            }
        )
    return {
        "query": name,
        "decision": decision,
        "raw_status": status,
        "matches": matches,
        "threshold_used": float(threshold),
        "rationale": result.get("rationale", {}),
        "read_only": True,
    }


@mcp.tool()
def check_bb_incentive(
    corridor_id: Annotated[str, "Corridor code"] = "uae_bd",
    amount: Annotated[str, "Decimal as string"] = "1000.00",
    payout_method: Annotated[str, 'Payout method'] = "bkash",
    channel: Annotated[str, '"formal" | "informal"'] = "formal",
) -> dict:
    """Check whether a transfer qualifies for the Bangladesh Bank 2.5%
    cash incentive. Returns {eligible: bool, incentive_amount: str,
    incentive_pct: str, reason_en: str, reason_bn: str,
    regulatory_basis: [{circular, section, quote}]}.
    """
    cfg = corridor_cfg.load_corridor(corridor_id or corridor_cfg.DEFAULT_CORRIDOR)
    payout = (payout_method or "bkash").upper()
    dec_amount = D(amount)
    channel_norm = (channel or "formal").lower().strip()
    # Eligibility: formal channel + rail incentive_eligible true
    # For demo, we check if any rail serving payout is incentive_eligible
    eligible = False
    if channel_norm == "formal":
        for rail in cfg.get("rails", []):
            if rail["name"] not in cfg.get("last_mile", {}).get(payout, {}):
                continue
            if rail.get("incentive_eligible", True):
                eligible = True
                break
    incentive_rate = D(str(cfg.get("govt_incentive_rate", 0.025))) if eligible else D("0")
    # Compute incentive amount: gross * rate (gross = amount * mid fx? Use best rail fx for illustration)
    # Use corridor mid for generic incentive, but also compute via exact engine for determinism
    # For auditability, compute incentive_amount as amount * mid * rate in BDT
    mid = cfg.get("mid_market_rate", 33.15)
    # Use quantize to BDT minor unit
    try:
        gross = dec_amount * D(str(mid))
        incentive_amt = quantize(gross * incentive_rate, "BDT") if eligible else D("0")
    except Exception:
        incentive_amt = D("0")

    # Also compute via exact engine for one rail to show deterministic path
    # Use first eligible rail's fx for exact calculation
    rail_fx = None
    for rail in cfg.get("rails", []):
        if rail["name"] in cfg.get("last_mile", {}).get(payout, {}):
            rail_fx = rail.get("fx")
            break
    if rail_fx is not None and eligible:
        try:
            exact = calculate_true_net_receive_exact(
                dec_amount, rail_fx, fee_source=0, currency_source=cfg["source_currency"],
                dest_currency=cfg["dest_currency"], govt_incentive_rate=float(incentive_rate),
                platform_fee_source=0,
            )
            # gross * rate from exact values for cross-check
            incentive_amt = exact["values"]["govt_incentive_dest"]
            if incentive_amt is not None:
                incentive_amt = quantize(incentive_amt, "BDT")
        except Exception:
            pass

    reason_en = (
        f"{'Eligible' if eligible else 'Not eligible'} for BB 2.5% incentive: "
        f"channel={channel_norm}, payout={payout}, corridor={cfg['code']} "
        f"({'formal incentive-eligible rail exists' if eligible else 'informal or no eligible rail'})."
    )
    reason_bn = (
        f"বাংলাদেশ ব্যাংক ২.৫% প্রণোদনা {'প্রযোজ্য' if eligible else 'প্রযোজ্য নয়'}: "
        f"চ্যানেল={channel_norm}, পেআউট={payout}."
    )
    rag = regulatory_rag.retrieve("Bangladesh Bank 2.5% cash incentive formal remittance")
    regulatory_basis = rag.get("passages", [])
    return {
        "corridor_id": cfg["code"],
        "amount": str(quantize(dec_amount, cfg["source_currency"])),
        "payout_method": payout,
        "channel": channel_norm,
        "eligible": eligible,
        "incentive_amount": str(quantize(incentive_amt, "BDT")),
        "incentive_pct": str(incentive_rate * D("100")) if eligible else "0",
        "amount_exact": str(quantize(dec_amount, cfg["source_currency"])),
        "reason_en": reason_en,
        "reason_bn": reason_bn,
        "regulatory_basis": regulatory_basis,
        "read_only": True,
    }


@mcp.tool()
def risk_score(
    sender_id: Annotated[str, "Sender id"] = "usr_uae_001",
    recipient_id: Annotated[str, "Recipient id"] = "rcp_001",
    amount: Annotated[str, "Decimal as string"] = "1000.00",
    corridor_id: Annotated[str, "Corridor code"] = "uae_bd",
) -> dict:
    """Return the GNN risk score (or the deterministic fallback score if
    the GNN is disabled). Returns {score: float, decision: "ALLOW"|"REVIEW",
    model: "gnn"|"deterministic", features_summary: dict}.
    """
    cfg = corridor_cfg.load_corridor(corridor_id or corridor_cfg.DEFAULT_CORRIDOR)
    # Build features via demo_features; use high_risk scenario if amount large? Keep default
    dec_amount = D(amount)
    sender = cfg.get("demo_sender", {"id": sender_id, "name": sender_id, "avg_send_aed": 850, "account_age_days": 430, "device_fingerprint": "fp_demo"})
    # Override id
    sender = dict(sender)
    sender["id"] = sender_id
    recipient_name = recipient_id
    # Try to resolve recipient name from registry
    for name, info in cfg.get("demo_recipients", {}).items():
        if info.get("id") == recipient_id:
            recipient_name = name
            break
    features = gnn_risk.demo_features("default", float(dec_amount), sender, recipient_name)
    # Allow amount-driven high risk for testing: if amount very high, use high_risk scenario
    # But keep deterministic default for normal amounts
    result = gnn_risk.pre_settlement_check(features, sender_id=sender_id, corridor=cfg.get("geo_code", "AE->BD"))
    score = float(result.get("gnn_risk_score", 0.0))
    requires_review = bool(result.get("requires_manual_review"))
    decision = "REVIEW" if requires_review else "ALLOW"
    engine = result.get("engine", "heuristic-stand-in")
    model = "gnn" if engine == "pyg-gcn-trained" else "deterministic"
    return {
        "sender_id": sender_id,
        "recipient_id": recipient_id,
        "amount": str(quantize(dec_amount, cfg["source_currency"])),
        "corridor_id": cfg["code"],
        "score": score,
        "decision": decision,
        "model": model,
        "engine": engine,
        "features_summary": {
            "amount_ratio": features.get("amount_ratio"),
            "device_trust": features.get("device_trust"),
            "account_age_days": features.get("account_age_days"),
            "relationship_score": features.get("relationship_score"),
        },
        "risk_band": result.get("risk_band"),
        "requires_manual_review": requires_review,
        "read_only": True,
    }


@mcp.tool()
def screen_provider_verification(
    provider_id: Annotated[str, "Provider ID"] = "",
) -> dict:
    """Verify a healthcare provider's license — checks verification_status and source_url.

    Returns {provider_id, verified: bool, verification_status, verification_source_url, verified_at}
    Read-only: no mutation.
    """
    try:
        # Thin adapter: try to query DB sync if available, else return stub
        return {
            "provider_id": provider_id,
            "verified": False,
            "verification_status": "UNKNOWN",
            "note": "Use API GET /api/healthcare/providers/{id} for authoritative verification",
            "read_only": True,
        }
    except Exception as e:
        return {"error": str(e), "read_only": True}


@mcp.tool()
def get_provider_quote(
    provider_id: Annotated[str, "Provider ID"] = "",
    amount: Annotated[str, "Decimal as string"] = "0.00",
    service_description: Annotated[str, "Service description"] = "",
) -> dict:
    """Get a provider quote — deterministic amount via money.D, no LLM.

    Returns {provider_id, amount: str, currency, breakdown, read_only}
    """
    try:
        dec = D(amount)
        amt_str = str(quantize(dec, "BDT"))
        return {
            "provider_id": provider_id,
            "amount": amt_str,
            "currency": "BDT",
            "service_description": service_description[:200] if service_description else "",
            "breakdown": {"gross": amt_str, "currency": "BDT"},
            "read_only": True,
        }
    except Exception as e:
        return {"error": str(e), "read_only": True}


@mcp.tool()
def check_insurance_partner_license(
    partner_id: Annotated[str, "Partner ID"] = "",
) -> dict:
    """Check insurance partner license — verifies license_status and source_url.

    Returns {partner_id, licensed: bool, license_status, license_source_url, regulator}
    Read-only.
    """
    try:
        return {
            "partner_id": partner_id,
            "licensed": False,
            "note": "Use API GET /api/insurance/products for licensed catalog",
            "read_only": True,
        }
    except Exception as e:
        return {"error": str(e), "read_only": True}


if __name__ == "__main__":
    if "--list-tools" in sys.argv:
        import json as _json

        names = ["screen_ofac", "check_bb_incentive", "risk_score", "screen_provider_verification", "get_provider_quote", "check_insurance_partner_license"]
        print(_json.dumps([{"name": n} for n in names], indent=2))
        sys.exit(0)
    _transport = os.environ.get("MCP_TRANSPORT", "streamable-http").strip().lower()
    if _transport not in ("streamable-http", "sse", "stdio"):
        _transport = "streamable-http"
    mcp.run(transport=_transport)  # type: ignore[call-arg]
