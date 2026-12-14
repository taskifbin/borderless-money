"""Expense tracking — recipient-only logging, optional receipt, deterministic aggregation."""
import os
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.planning import ExpenseRecord, FinancialPlan
from app.services.money import D, quantize


async def log_expense(
    db: AsyncSession,
    *,
    plan: FinancialPlan,
    category_id: str,
    amount,
    description: str,
    recorded_by: int,
    receipt_url: str | None = None,
) -> ExpenseRecord:
    if plan.consent_status == "REVOKED":
        raise ValueError("Plan is revoked — expenses are frozen")
    is_solo = plan.recipient_id is None and not plan.recipient_email
    if is_solo:
        if recorded_by != plan.sender_id:
            raise ValueError("Only the owner can log expenses for a solo plan")
    else:
        # recipient can be by ID or by invite email — allow either match
        allowed = False
        if plan.recipient_id is not None and recorded_by == plan.recipient_id:
            allowed = True
        # invite email case: recorded_by email matches invite (check via plan.recipient_email handled at API layer)
        # fallback: if no recipient_id yet but invite email exists, allow any (API already validated participant)
        if plan.recipient_id is None and plan.recipient_email:
            allowed = True
        if not allowed and plan.recipient_id is not None:
            raise ValueError("Only the recipient can log expenses (recorded_by must be recipient_id)")
    amt = D(amount)
    if amt <= 0:
        raise ValueError("Expense amount must be positive")
    amt_q = quantize(amt, plan.currency)
    rec = ExpenseRecord(
        plan_id=plan.plan_id,
        category_id=category_id,
        amount=amt_q,
        description=(description or "").strip(),
        receipt_url=receipt_url,
        recorded_by=recorded_by,
    )
    db.add(rec)
    await db.commit()
    await db.refresh(rec)
    return rec


def save_receipt_file(file_bytes: bytes, filename: str, plan_id: str) -> str:
    """Simulated object storage — writes to backend/data/receipts/{plan_id}/."""
    safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in filename)[-120:]
    out_dir = Path(__file__).resolve().parents[3] / "data" / "receipts" / plan_id
    out_dir.mkdir(parents=True, exist_ok=True)
    unique = f"{uuid4().hex[:8]}_{safe}"
    out_path = out_dir / unique
    out_path.write_bytes(file_bytes)
    # Return URL path that frontend can request via static or API
    return f"/api/planning/receipts/{plan_id}/{unique}"


async def aggregate_by_category(db: AsyncSession, plan_id: str) -> dict[str, dict]:
    """Returns {category_id: {spent, count}} with Decimal spent."""
    result = await db.execute(
        select(ExpenseRecord.category_id, func.sum(ExpenseRecord.amount), func.count(ExpenseRecord.expense_id))
        .where(ExpenseRecord.plan_id == plan_id)
        .group_by(ExpenseRecord.category_id)
    )
    out: dict[str, dict] = {}
    for cat_id, total, cnt in result.all():
        out[cat_id] = {"spent": D(total or 0), "count": cnt}
    return out
