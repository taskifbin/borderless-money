"""Monthly Savings & DPS Opening API — PostgreSQL / SQLite via AsyncSession.

Provides:
  POST   /api/savings/recommend          — deterministic DPS recommendations (any role)
  POST   /api/savings/plans              — persist a planned DPS goal record (user/admin)
  POST   /api/savings/dps/open           — compliance-screen & open a DPS account (user/admin)
  POST   /api/savings/plans/{id}/open    — open a DPS from an existing saved plan (user/admin)
  POST   /api/savings/plans/{id}/installments/pay — record a simulated installment payment
  GET    /api/savings/plans              — list saved plans & opened DPS accounts
  DELETE /api/savings/plans/{id}         — delete a saved plan / close demo record (user/admin)

All financial calculations run deterministically in Python (`Decimal`) before
database persistence — DB is storage only.
"""
from __future__ import annotations

import datetime
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user, require_user
from app.db.database import get_db
from app.models.savings import SavingsPlan
from app.models.savings_payment import DpsInstallmentPayment
from app.models.user import User
from app.services import corridor as corridor_cfg
from app.services import savings as savings_svc
from app.services.money import D, quantize, to_number

router = APIRouter(prefix="/api/savings", tags=["savings"])

_CHECKED_BINDS: set[int] = set()

_MIGRATION_COLUMNS = [
    ("tier_id", "VARCHAR(64) NOT NULL DEFAULT 'bank_formal_dps'"),
    ("account_ref", "VARCHAR(48)"),
    ("account_holder_name", "VARCHAR(120)"),
    ("nominee_name", "VARCHAR(120)"),
    ("nominee_relation", "VARCHAR(64)"),
    ("payout_account", "VARCHAR(120)"),
    ("auto_fund_from_remittance", "BOOLEAN NOT NULL DEFAULT TRUE"),
    ("compliance_status", "VARCHAR(32) NOT NULL DEFAULT 'CLEAR'"),
    ("opened_at", "TIMESTAMP"),
]


async def _ensure_savings_schema(db: AsyncSession) -> None:
    """Create savings_plans or add new DPS-opening columns if upgrading an older local DB."""
    bind_key = id(db.bind) if db.bind is not None else 0
    if bind_key in _CHECKED_BINDS:
        return
    conn = await db.connection()

    def _sync_check(sync_conn):
        insp = inspect(sync_conn)
        if not insp.has_table("savings_plans"):
            SavingsPlan.__table__.create(sync_conn, checkfirst=True)
            DpsInstallmentPayment.__table__.create(sync_conn, checkfirst=True)
            return []
        existing = {c["name"] for c in insp.get_columns("savings_plans")}
        DpsInstallmentPayment.__table__.create(sync_conn, checkfirst=True)
        return [(col, ddl) for col, ddl in _MIGRATION_COLUMNS if col not in existing]

    missing = await conn.run_sync(_sync_check)
    for col, ddl in missing:
        await db.execute(text(f"ALTER TABLE savings_plans ADD COLUMN {col} {ddl}"))
    if missing:
        await db.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS ix_savings_plans_account_ref "
                "ON savings_plans (account_ref)"
            )
        )
        await db.commit()
    _CHECKED_BINDS.add(bind_key)


class SavingsRecommendIn(BaseModel):
    monthly_remittance_source: float = Field(1000.0, gt=0)
    corridor: str = Field(corridor_cfg.DEFAULT_CORRIDOR)
    savings_ratio: float = Field(0.15, gt=0, le=0.9)
    monthly_dps_bdt: Optional[float] = Field(None, gt=0)
    tenure_months: int = Field(24, ge=6, le=120)


class SavingsPlanCreateIn(BaseModel):
    monthly_remittance_source: float = Field(1000.0, gt=0)
    corridor: str = Field(corridor_cfg.DEFAULT_CORRIDOR)
    savings_ratio: float = Field(0.15, gt=0, le=0.9)
    monthly_dps_bdt: Optional[float] = Field(None, gt=0)
    tenure_months: int = Field(24, ge=6, le=120)
    selected_tier_id: Optional[str] = None


class DpsOpenIn(BaseModel):
    monthly_remittance_source: float = Field(1000.0, gt=0)
    corridor: str = Field(corridor_cfg.DEFAULT_CORRIDOR)
    savings_ratio: float = Field(0.15, gt=0, le=0.9)
    monthly_dps_bdt: Optional[float] = Field(None, gt=0)
    tenure_months: int = Field(24, ge=6, le=120)
    tier_id: str = Field("bank_formal_dps")
    account_holder_name: str = Field(..., min_length=2, max_length=120)
    nominee_name: str = Field(..., min_length=2, max_length=120)
    nominee_relation: str = Field("Family", max_length=64)
    payout_account: str = Field(..., min_length=4, max_length=120)
    auto_fund_from_remittance: bool = True


class PromotePlanOpenIn(BaseModel):
    account_holder_name: str = Field(..., min_length=2, max_length=120)
    nominee_name: str = Field(..., min_length=2, max_length=120)
    nominee_relation: str = Field("Family", max_length=64)
    payout_account: str = Field(..., min_length=4, max_length=120)
    auto_fund_from_remittance: bool = True


class SavingsPlanOut(BaseModel):
    id: int
    user_email: str
    corridor: str
    source_currency: str
    monthly_remittance_source: float
    monthly_remittance_exact: str
    monthly_dps_bdt: float
    monthly_dps_exact: str
    tenure_months: int
    tier_id: str
    recommended_tier: str
    projected_maturity_bdt: float
    projected_maturity_exact: str
    incentive_boost_bdt: float
    incentive_boost_exact: str
    status: str
    installments_paid: int = 0
    account_ref: Optional[str] = None
    account_holder_name: Optional[str] = None
    nominee_name: Optional[str] = None
    nominee_relation: Optional[str] = None
    payout_account: Optional[str] = None
    auto_fund_from_remittance: bool = True
    compliance_status: str = "CLEAR"
    opened_at: Optional[datetime.datetime] = None
    created_at: datetime.datetime
    simulated: bool = True
    disclaimer: str


class InstallmentPaymentOut(BaseModel):
    plan_id: int
    account_ref: str
    installment_number: int
    amount_bdt: float
    amount_exact: str
    payment_ref: str
    paid_at: datetime.datetime
    simulated: bool = True
    message: str = "Demo only — no money was moved."


def _serialize_plan(plan: SavingsPlan, installments_paid: int = 0) -> SavingsPlanOut:
    remit = quantize(D(plan.monthly_remittance_source), plan.source_currency)
    dps = quantize(D(plan.monthly_dps_bdt), "BDT")
    maturity = quantize(D(plan.projected_maturity_bdt), "BDT")
    boost = quantize(D(plan.incentive_boost_bdt), "BDT")
    return SavingsPlanOut(
        id=plan.id,
        user_email=plan.user_email,
        corridor=plan.corridor,
        source_currency=plan.source_currency,
        monthly_remittance_source=to_number(remit),
        monthly_remittance_exact=str(remit),
        monthly_dps_bdt=to_number(dps),
        monthly_dps_exact=str(dps),
        tenure_months=plan.tenure_months,
        tier_id=plan.tier_id,
        recommended_tier=plan.recommended_tier,
        projected_maturity_bdt=to_number(maturity),
        projected_maturity_exact=str(maturity),
        incentive_boost_bdt=to_number(boost),
        incentive_boost_exact=str(boost),
        status=plan.status,
        installments_paid=installments_paid,
        account_ref=plan.account_ref,
        account_holder_name=plan.account_holder_name,
        nominee_name=plan.nominee_name,
        nominee_relation=plan.nominee_relation,
        payout_account=plan.payout_account,
        auto_fund_from_remittance=plan.auto_fund_from_remittance,
        compliance_status=plan.compliance_status,
        opened_at=plan.opened_at,
        created_at=plan.created_at,
        simulated=True,
        disclaimer=savings_svc.SAVINGS_DISCLAIMER,
    )


@router.post("/recommend")
async def recommend_savings(
    req: SavingsRecommendIn,
    current_user: User = Depends(get_current_user),
):
    """Compute deterministic DPS recommendations without writing to DB."""
    try:
        return savings_svc.recommend_dps(
            monthly_remittance_source=req.monthly_remittance_source,
            corridor_code=req.corridor,
            savings_ratio=req.savings_ratio,
            monthly_dps_bdt=req.monthly_dps_bdt,
            tenure_months=req.tenure_months,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/plans", response_model=SavingsPlanOut)
async def create_savings_plan(
    req: SavingsPlanCreateIn,
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db),
):
    """Persist a planned monthly DPS record after deterministic Decimal math."""
    await _ensure_savings_schema(db)
    try:
        rec = savings_svc.recommend_dps(
            monthly_remittance_source=req.monthly_remittance_source,
            corridor_code=req.corridor,
            savings_ratio=req.savings_ratio,
            monthly_dps_bdt=req.monthly_dps_bdt,
            tenure_months=req.tenure_months,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if req.selected_tier_id:
        chosen_option = next(
            (o for o in rec["options"] if o["id"] == req.selected_tier_id),
            None,
        )
        if chosen_option is None:
            raise HTTPException(status_code=400, detail="Unknown selected_tier_id")
    else:
        chosen_option = next((o for o in rec["options"] if o["recommended"]), rec["options"][0])

    plan = SavingsPlan(
        user_email=current_user.email,
        corridor=rec["corridor"],
        source_currency=rec["source_currency"],
        monthly_remittance_source=D(rec["monthly_remittance_exact"]),
        monthly_dps_bdt=D(chosen_option["monthly_deposit_exact"]),
        tenure_months=rec["tenure_months"],
        tier_id=chosen_option["id"],
        recommended_tier=chosen_option["name"],
        projected_maturity_bdt=D(chosen_option["projected_maturity_exact"]),
        incentive_boost_bdt=D(rec["incentive_boost_over_tenure_exact"]),
        status="PLANNED",
    )
    db.add(plan)
    await db.commit()
    await db.refresh(plan)
    return _serialize_plan(plan)


@router.post("/dps/open")
async def open_dps_account(
    req: DpsOpenIn,
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db),
):
    """Screen holder + nominee, verify tier eligibility, and open a DPS account."""
    await _ensure_savings_schema(db)
    try:
        opening = savings_svc.prepare_dps_opening(
            monthly_remittance_source=req.monthly_remittance_source,
            corridor_code=req.corridor,
            savings_ratio=req.savings_ratio,
            monthly_dps_bdt=req.monthly_dps_bdt,
            tenure_months=req.tenure_months,
            tier_id=req.tier_id,
            account_holder_name=req.account_holder_name,
            nominee_name=req.nominee_name,
            nominee_relation=req.nominee_relation,
            payout_account=req.payout_account,
            auto_fund_from_remittance=req.auto_fund_from_remittance,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    rec = opening["recommendation"]
    chosen = opening["chosen_option"]

    if opening["status"] == "BLOCKED":
        return {
            "id": None,
            "status": "BLOCKED",
            "compliance_status": "BLOCKED",
            "account_ref": None,
            "screened_parties": opening["screened_parties"],
            "recommended_tier": chosen["name"],
            "partner_institution": chosen["partner_institution"],
            "simulated": True,
            "disclaimer": opening["disclaimer"],
        }

    plan = SavingsPlan(
        user_email=current_user.email,
        corridor=rec["corridor"],
        source_currency=rec["source_currency"],
        monthly_remittance_source=D(rec["monthly_remittance_exact"]),
        monthly_dps_bdt=D(chosen["monthly_deposit_exact"]),
        tenure_months=rec["tenure_months"],
        tier_id=chosen["id"],
        recommended_tier=chosen["name"],
        projected_maturity_bdt=D(chosen["projected_maturity_exact"]),
        incentive_boost_bdt=D(rec["incentive_boost_over_tenure_exact"]),
        status=opening["status"],
        account_ref=opening["account_ref"],
        account_holder_name=opening["account_holder_name"],
        nominee_name=opening["nominee_name"],
        nominee_relation=opening["nominee_relation"],
        payout_account=opening["payout_account"],
        auto_fund_from_remittance=opening["auto_fund_from_remittance"],
        compliance_status=opening["compliance_status"],
        opened_at=opening["opened_at"],
    )
    db.add(plan)
    await db.commit()
    await db.refresh(plan)

    serialized = _serialize_plan(plan).model_dump()
    serialized["partner_institution"] = chosen["partner_institution"]
    serialized["next_installment_date"] = opening["next_installment_date"]
    serialized["screened_parties"] = opening["screened_parties"]
    return serialized


@router.post("/plans/{plan_id}/open")
async def open_existing_plan(
    plan_id: int,
    req: PromotePlanOpenIn,
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db),
):
    """Promote an existing PLANNED savings record into an OPENED DPS account."""
    await _ensure_savings_schema(db)
    result = await db.execute(select(SavingsPlan).where(SavingsPlan.id == plan_id))
    plan = result.scalars().first()
    if not plan:
        raise HTTPException(status_code=404, detail="Savings plan not found")
    if plan.user_email != current_user.email and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to open this plan")
    if plan.status == "OPENED" and plan.account_ref:
        raise HTTPException(status_code=400, detail="DPS account is already opened")

    try:
        opening = savings_svc.prepare_dps_opening(
            monthly_remittance_source=plan.monthly_remittance_source,
            corridor_code=plan.corridor,
            monthly_dps_bdt=plan.monthly_dps_bdt,
            tenure_months=plan.tenure_months,
            tier_id=plan.tier_id,
            account_holder_name=req.account_holder_name,
            nominee_name=req.nominee_name,
            nominee_relation=req.nominee_relation,
            payout_account=req.payout_account,
            auto_fund_from_remittance=req.auto_fund_from_remittance,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    chosen = opening["chosen_option"]
    if opening["status"] == "BLOCKED":
        return {
            "id": plan.id,
            "status": "BLOCKED",
            "compliance_status": "BLOCKED",
            "account_ref": None,
            "screened_parties": opening["screened_parties"],
            "recommended_tier": chosen["name"],
            "partner_institution": chosen["partner_institution"],
            "simulated": True,
            "disclaimer": opening["disclaimer"],
        }

    plan.status = opening["status"]
    plan.account_ref = opening["account_ref"]
    plan.account_holder_name = opening["account_holder_name"]
    plan.nominee_name = opening["nominee_name"]
    plan.nominee_relation = opening["nominee_relation"]
    plan.payout_account = opening["payout_account"]
    plan.auto_fund_from_remittance = opening["auto_fund_from_remittance"]
    plan.compliance_status = opening["compliance_status"]
    plan.opened_at = opening["opened_at"]
    await db.commit()
    await db.refresh(plan)

    serialized = _serialize_plan(plan).model_dump()
    serialized["partner_institution"] = chosen["partner_institution"]
    serialized["next_installment_date"] = opening["next_installment_date"]
    serialized["screened_parties"] = opening["screened_parties"]
    return serialized


@router.post(
    "/plans/{plan_id}/installments/pay",
    response_model=InstallmentPaymentOut,
)
async def pay_dps_installment(
    plan_id: int,
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db),
):
    """Record a simulated installment payment; this does not move real funds."""
    await _ensure_savings_schema(db)
    result = await db.execute(select(SavingsPlan).where(SavingsPlan.id == plan_id))
    plan = result.scalars().first()
    if not plan:
        raise HTTPException(status_code=404, detail="Savings plan not found")
    if plan.user_email != current_user.email and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to pay this DPS installment")
    if plan.status != "OPENED" or not plan.account_ref:
        raise HTTPException(status_code=409, detail="DPS account is not open")

    paid_count = await db.scalar(
        select(func.count())
        .select_from(DpsInstallmentPayment)
        .where(DpsInstallmentPayment.plan_id == plan.id)
    )
    installment_number = int(paid_count or 0) + 1
    if installment_number > plan.tenure_months:
        raise HTTPException(status_code=409, detail="All DPS installments have been paid")

    paid_at = datetime.datetime.now(datetime.timezone.utc)
    payment = DpsInstallmentPayment(
        plan_id=plan.id,
        installment_number=installment_number,
        amount_bdt=plan.monthly_dps_bdt,
        payment_ref=f"DPS-PAY-{uuid.uuid4().hex[:16].upper()}",
        paid_at=paid_at,
    )
    db.add(payment)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="This installment was already recorded. Refresh and try again.",
        ) from exc
    await db.refresh(payment)

    amount = quantize(D(payment.amount_bdt), "BDT")
    return InstallmentPaymentOut(
        plan_id=plan.id,
        account_ref=plan.account_ref,
        installment_number=payment.installment_number,
        amount_bdt=to_number(amount),
        amount_exact=str(amount),
        payment_ref=payment.payment_ref,
        paid_at=payment.paid_at,
    )


@router.get("/plans", response_model=list[SavingsPlanOut])
async def list_savings_plans(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List saved monthly DPS records and opened DPS accounts for the user."""
    await _ensure_savings_schema(db)
    result = await db.execute(
        select(SavingsPlan)
        .where(SavingsPlan.user_email == current_user.email)
        .order_by(SavingsPlan.id.desc())
    )
    plans = result.scalars().all()
    if not plans:
        return []

    payment_counts = await db.execute(
        select(DpsInstallmentPayment.plan_id, func.count())
        .where(DpsInstallmentPayment.plan_id.in_([plan.id for plan in plans]))
        .group_by(DpsInstallmentPayment.plan_id)
    )
    paid_by_plan = dict(payment_counts.all())
    return [_serialize_plan(plan, paid_by_plan.get(plan.id, 0)) for plan in plans]


@router.delete("/plans/{plan_id}")
async def delete_savings_plan(
    plan_id: int,
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a saved monthly DPS goal record belonging to the current user."""
    await _ensure_savings_schema(db)
    result = await db.execute(select(SavingsPlan).where(SavingsPlan.id == plan_id))
    plan = result.scalars().first()
    if not plan:
        raise HTTPException(status_code=404, detail="Savings plan not found")
    if plan.user_email != current_user.email and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to delete this plan")
    await db.execute(
        text("DELETE FROM dps_installment_payments WHERE plan_id = :plan_id"),
        {"plan_id": plan.id},
    )
    await db.delete(plan)
    await db.commit()
    return {"deleted": True, "id": plan_id}
