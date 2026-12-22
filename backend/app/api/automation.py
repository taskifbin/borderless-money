"""Authenticated automation endpoints for external workflow runners such as n8n."""

from __future__ import annotations

import asyncio
import hmac
import logging
import os

from fastapi import APIRouter, Depends, Header, HTTPException, status

from app.services import data_platform

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/automation", tags=["automation"])
_fx_ingestion_lock = asyncio.Lock()


def require_n8n_token(
    supplied_token: str | None = Header(default=None, alias="X-XPay-Automation-Token"),
) -> None:
    """Fail closed unless the caller presents the configured automation secret."""
    expected_token = os.environ.get("XPAY_N8N_TOKEN", "")
    if not expected_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Automation endpoint is not configured",
        )
    if not supplied_token or not hmac.compare_digest(supplied_token, expected_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid automation token",
        )


@router.post(
    "/fx-ingestion",
    dependencies=[Depends(require_n8n_token)],
    summary="Run one multi-source FX ingestion cycle",
)
async def trigger_fx_ingestion() -> dict:
    """Trigger the same deterministic ingestion cycle used by xPay's scheduler.

    This endpoint fetches reference observations and persists them through the
    existing data-platform service. It does not create or execute remittances.
    """
    if _fx_ingestion_lock.locked():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An FX ingestion cycle is already running",
        )

    async with _fx_ingestion_lock:
        try:
            result = await data_platform.ingest_fx_once()
        except Exception as exc:  # keep connector details out of the public response
            logger.exception("n8n-triggered FX ingestion failed")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="FX ingestion failed; inspect the backend logs",
            ) from exc

    store_results = result.get("stores", {})
    store_errors = [
        name for name, outcome in store_results.items()
        if outcome.get("status") != "ok"
    ]
    source_errors = result.get("source_errors", [])
    completed_with_warnings = bool(source_errors or store_errors)

    return {
        "status": "completed_with_warnings" if completed_with_warnings else "completed",
        "pipeline": "multi_source_fx_ingestion",
        "trigger": "n8n",
        "corridors_attempted": result.get("corridors_attempted", 0),
        "primary_rates_succeeded": result.get("primary_rates_succeeded", 0),
        "observations_collected": result.get("observations", 0),
        "source_errors": source_errors,
        "stores": store_results,
        "store_errors": store_errors,
    }
