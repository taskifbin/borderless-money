"""sanctions_adapter — deterministic OFAC screen via Compliance MCP or direct fallback.

Never re-implements Jaro-Winkler. Calls the canonical compliance module.

Contract:
  screen_transaction_parties(txn: dict) -> list[flag_dict]

Returns up to 3 flags (cap). Flags are for parties that screen as REVIEW or BLOCKED.
CLEAR produces no flag.
Each flag carries reason=SANCTIONS_MATCH, rule_id=sanctions_screen_v1 or model_version,
severity=HIGH for BLOCKED, MEDIUM for REVIEW, and bounded evidence (no raw names
beyond truncated match previews).

MCP: tries Compliance MCP screen_ofac via app.mcp.client when available,
otherwise falls back to app.services.compliance.screen_party (same deterministic matcher).
"""

from __future__ import annotations

import logging

logger = logging.getLogger("xpay.fraud.sanctions")

_MAX_FLAGS = 3
_RULE_ID = "sanctions_screen_v1"


def _screen_one(name: str, role: str) -> dict:
    """Screen one name string using MCP if available else direct compliance."""
    # Try Compliance MCP screen_ofac first (mirrors orchestrator pattern)
    try:
        from app.mcp import client as mcp_client  # type: ignore

        if getattr(mcp_client, "MCP_AVAILABLE", False) and mcp_client is not None:
            try:
                result = mcp_client.call_tool("screen_ofac", {"name": name, "fuzzy": True, "threshold": 0.85})
                if isinstance(result, dict) and "error" not in result:
                    # MCP returns {decision: CLEAR/REVIEW/BLOCKED, matches: [{name, score}]}
                    decision = result.get("decision", "CLEAR")
                    matches = result.get("matches", []) or []
                    # Map to compliance statuses
                    if decision == "CLEAR":
                        status = "CLEAR"
                    elif decision == "BLOCKED":
                        status = "BLOCKED"
                    else:
                        status = "FUZZY_MATCH_REVIEW"
                    best = matches[0] if matches else {}
                    rationale = result.get("rationale", {})
                    return {
                        "role": role,
                        "name": name,
                        "status": status,
                        "best_match": {"name": best.get("name"), "similarity": float(best.get("score", 0) or 0)} if best.get("name") else None,
                        "rationale": rationale,
                    }
                if isinstance(result, dict) and "result" in result:
                    inner = result["result"]
                    if isinstance(inner, dict) and "status" in inner:
                        return inner
            except Exception:
                pass
    except Exception:
        pass

    # Direct fallback — canonical, never reimplemented
    from app.services import compliance

    return compliance.screen_party(name, role=role)


def screen_transaction_parties(txn: dict) -> list[dict]:
    """Screen sender/recipient (+ provider/agent if present) and emit flags.

    txn expected keys: sender_name, recipient_name, provider_name/provider_id optional,
                       recipient_id etc. Falls back to *_id or generic name fields.
    Returns list of flag dicts (0..3).
    """
    parties: list[tuple[str, str]] = []

    sender_name = txn.get("sender_name") or txn.get("sender_id") or txn.get("sender")
    recipient_name = txn.get("recipient_name") or txn.get("recipient_id") or txn.get("recipient")
    provider_name = txn.get("provider_name") or txn.get("provider_id") or txn.get("agent_name")

    if sender_name and str(sender_name).strip():
        parties.append((str(sender_name).strip(), "sender"))
    if recipient_name and str(recipient_name).strip():
        parties.append((str(recipient_name).strip(), "recipient"))
    if provider_name and str(provider_name).strip():
        parties.append((str(provider_name).strip(), "provider"))

    flags: list[dict] = []
    for name, role in parties:
        if len(flags) >= _MAX_FLAGS:
            break
        result = _screen_one(name, role)
        status = result.get("status", "CLEAR")
        if status == "CLEAR":
            continue
        # REVIEW (FUZZY_MATCH_REVIEW) -> MEDIUM, BLOCKED -> HIGH
        severity = "HIGH" if status == "BLOCKED" else "MEDIUM"
        bm = result.get("best_match") or {}
        # Bounded evidence: no full PII name dump beyond 12-char truncated match
        match_preview = None
        if bm.get("name"):
            n = str(bm["name"])
            match_preview = n[:12] + "***" if len(n) > 12 else n
        evidence = {
            "role": role,
            "status": status,
            "similarity": round(float(bm.get("similarity", 0) or 0), 4) if bm else 0,
            "matched_preview": match_preview,
            # truncated queried preview as well (never log full name verbatim beyond 12)
            "queried_preview": name[:8] + "***" if len(name) > 8 else name,
            "rationale_score": result.get("rationale", {}).get("score") if isinstance(result.get("rationale"), dict) else None,
        }
        flags.append(
            {
                "reason": "SANCTIONS_MATCH",
                "rule_id": _RULE_ID,
                "severity": severity,
                "evidence_type": "sanctions_screen",
                "evidence_json": evidence,
                "role": role,
                "status": status,
                "raw_screen": result,  # kept for flag_manager evidence attachment (trimmed there)
            }
        )
        logger.info("sanctions screen role=%s decision=%s similarity=%s", role, status, evidence.get("similarity"))

    return flags[:_MAX_FLAGS]
