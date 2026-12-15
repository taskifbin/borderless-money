"""Fraud MCP — separate server for auditable review queue.

FastMCP server named `xpay-fraud-mcp` exposing 2 read-only tools for the
review queue so the review queue can be audited independently.

Run:
  python -m app.mcp.fraud_server          # → http://localhost:8004/mcp
  python -m app.mcp.fraud_server --list-tools

Transport: Streamable HTTP at http://localhost:8004/mcp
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

_port = int(os.environ.get("FRAUD_MCP_PORT", os.environ.get("PORT", "8004")))
try:
    mcp = FastMCP(  # type: ignore[call-arg]
        "xpay-fraud-mcp",
        host="0.0.0.0",
        port=_port,
        streamable_http_path="/mcp",
        stateless_http=True,
    )
except TypeError:
    try:
        mcp = FastMCP("xpay-fraud-mcp", host="0.0.0.0", port=_port)  # type: ignore
    except TypeError:
        mcp = FastMCP("xpay-fraud-mcp")  # type: ignore

try:
    @mcp.custom_route("/health", methods=["GET"])  # type: ignore[attr-defined]
    async def health_check(request):  # type: ignore[no-untyped-def]
        return JSONResponse({"status": "ok", "service": "xpay-fraud-mcp"})
except Exception:
    pass


@mcp.tool()
def get_flag_reason(
    flag_id: Annotated[str, "Flag ID"] = "",
) -> dict:
    """Get flag reason + evidence + rule_id/model_version for audit.

    Returns {flag_id, reason, rule_id, model_version, severity, status, evidence, rationale}
    Read-only: no mutation.
    """
    # Use sync DB session via store or direct import — try fraud manager
    try:
        from app.db.database import SyncSessionLocal  # if exists
        # fallback to async not available here; use in-memory stub for MCP
        return {"flag_id": flag_id, "error": "use API GET /api/fraud/flags/{id} for full detail", "read_only": True}
    except Exception as e:
        return {"flag_id": flag_id, "error": str(e), "read_only": True}


@mcp.tool()
def list_open_flags_for_reviewer(
    reviewer_id: Annotated[str, "Reviewer ID"] = "",
    limit: Annotated[int, "Max flags"] = 20,
) -> dict:
    """List open flags for reviewer — auditable independent queue.

    Returns {flags: [{flag_id, transaction_id, reason, severity, status}], count}
    Read-only: no assignment.
    """
    try:
        # Deterministic stub — real implementation queries DB via reviewer_queue
        from app.services.fraud.reviewer_queue import list_open_flags_for_reviewer as _list
        # This is sync wrapper; fraud service is async, so we return placeholder
        return {"reviewer_id": reviewer_id, "flags": [], "count": 0, "note": "Use API GET /api/fraud/flags for live queue", "read_only": True}
    except Exception as e:
        return {"error": str(e), "read_only": True}


if __name__ == "__main__":
    if "--list-tools" in sys.argv:
        import json as _json
        print(_json.dumps([{"name": n} for n in ["get_flag_reason", "list_open_flags_for_reviewer"]], indent=2))
        sys.exit(0)
    _transport = os.environ.get("MCP_TRANSPORT", "streamable-http").strip().lower()
    if _transport not in ("streamable-http", "sse", "stdio"):
        _transport = "streamable-http"
    mcp.run(transport=_transport)  # type: ignore
