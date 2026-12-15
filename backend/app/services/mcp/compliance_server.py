"""Shim for task path backend/app/services/mcp/compliance_server.py — delegates to app.mcp.compliance_server."""
from app.mcp.compliance_server import *  # noqa: F401,F403
from app.mcp.compliance_server import mcp  # noqa: F401
if __name__ == "__main__":
    import app.mcp.compliance_server as _s
    import sys, os
    if "--list-tools" in sys.argv:
        import json
        print(json.dumps([{"name": n} for n in ["screen_ofac","check_bb_incentive","risk_score"]], indent=2))
        sys.exit(0)
    _s.mcp.run(transport=os.environ.get("MCP_TRANSPORT","streamable-http").strip().lower())  # type: ignore
