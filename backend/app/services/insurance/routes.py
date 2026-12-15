"""Insurance referral API — APIRouter prefix /api/insurance.

Routes:
  GET  /products
  POST /policies
  GET  /policies/{policy_id}
  POST /policies/{policy_id}/claims

Every response includes disclaimer_text.
A policy is never described as "insured" until Active + policy_number.

Literal paths (/products) are registered before parameterized paths
(/policies/{policy_id}) to satisfy literal-before-parameterized ordering.
All DB access via AsyncSession.
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import inspect, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.db.database import get_db
from app.models.insurance import ClaimReferral, InsurancePartner, InsurancePolicy, InsuranceProduct
from app.models.user import User
from app.services.insurance import partner_catalog, policy_tracker
from app.services.insurance.schemas import DISCLAIMER_TEXT

router = APIRouter(prefix="/api/insurance", tags=["insurance"])

_CHECKED_BINDS: set[int] = set()


async def _ensure_insurance_schema(db: AsyncSession) -> None:
    """Create insurance tables on SQLite dev DB without Alembic."""
    bind_key = id(db.bind) if db.bind is not None else 0
    if bind_key in _CHECKED_BINDS:
        return
    conn = await db.connection()

    def _sync_check(sync_conn):
        insp = inspect(sync_conn)
        missing_tables = []
        for tbl in (InsurancePartner, InsuranceProduct, InsurancePolicy, ClaimReferral):
            if not insp.has_table(tbl.__tablename__):
                tbl.__table__.create(sync_conn, checkfirst=True)
                missing_tables.append(tbl.__tablename__)
        return missing_tables

    await conn.run_sync(_sync_check)
    _CHECKED_BINDS.add(bind_key)


# ---------- Schemas (request) ----------

class PurchaseIn(BaseModel):
    product_id: str = Field(..., description="Insurance product_id to purchase")
    payment_method: Optional[str] = Field(default="BANK", description="Premium rail hint, e.g. BKASH/BANK")


class ClaimIn(BaseModel):
    description: str = Field(..., min_length=3, max_length=2000)
    documents: Optional[List[str]] = None


# ---------- Literal routes first ----------

@router.get("/products")
async def list_products_endpoint(
    category: Optional[str] = None,
    user_region: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """List partner products — only LICENSED active partners are surfaced."""
    await _ensure_insurance_schema(db)
    products = await partner_catalog.list_products(db, category=category, user_region=user_region)
    return {"products": products, "disclaimer_text": DISCLAIMER_TEXT, "count": len(products)}


@router.post("/policies", status_code=201)
async def purchase_policy_endpoint(
    payload: PurchaseIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Purchase an insurance product — two-step facilitator flow.

    Creates PENDING_PAYMENT, routes premium, then (mock) confirms with partner.
    Only when partner confirms does the policy become ACTIVE with a policy_number.
    """
    await _ensure_insurance_schema(db)
    try:
        policy = await policy_tracker.purchase_policy(
            db,
            user_id=current_user.id,
            product_id=payload.product_id,
            payment_method=payload.payment_method,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return policy


# ---------- Parameterized routes after literals ----------

@router.get("/policies/{policy_id}")
async def get_policy_endpoint(
    policy_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_insurance_schema(db)
    try:
        policy = await policy_tracker.get_policy_status(db, policy_id=policy_id, user_id=current_user.id)
    except ValueError as exc:
        msg = str(exc)
        if "not found" in msg.lower():
            raise HTTPException(status_code=404, detail=msg)
        if "not authorized" in msg.lower():
            raise HTTPException(status_code=403, detail=msg)
        raise HTTPException(status_code=400, detail=msg)
    return policy


@router.post("/policies/{policy_id}/claims", status_code=201)
async def claim_endpoint(
    policy_id: str,
    payload: ClaimIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Refer a claim to the insurer — xPay does not adjudicate."""
    await _ensure_insurance_schema(db)
    try:
        referral = await policy_tracker.report_claim(
            db,
            policy_id=policy_id,
            user_id=current_user.id,
            description=payload.description,
            documents=payload.documents,
        )
    except ValueError as exc:
        msg = str(exc)
        if "not found" in msg.lower():
            raise HTTPException(status_code=404, detail=msg)
        if "not authorized" in msg.lower():
            raise HTTPException(status_code=403, detail=msg)
        raise HTTPException(status_code=400, detail=msg)
    # Guard: never return approved/denied — ensure status is REFERRED
    if referral.get("status") in ("APPROVED", "DENIED", "REJECTED"):
        referral["status"] = "REFERRED"
    return referral
