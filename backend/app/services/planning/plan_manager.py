"""Plan CRUD + allocation engine — exact Decimal, half-up rounding (mirrors money.py).

Validate sum==100.00, compute allocated_amount = monthly_expected_amount * pct/100.
If expense exceeds category remaining, flag CATEGORY_OVERRUN but do not block.
"""
from decimal import Decimal, ROUND_HALF_UP
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.planning import BudgetCategory, ExpenseRecord, FinancialPlan
from app.services.money import D, quantize


def _quantize_money(v: Decimal, currency: str = "BDT") -> Decimal:
    return quantize(D(v), currency)


def validate_allocations(allocations: List[dict]) -> None:
    if not allocations:
        raise ValueError("At least one category required")
    total = sum(D(a["allocated_percentage"]) for a in allocations)
    # Must be exactly 100.00 with 2dp tolerance
    total_q = total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if total_q != Decimal("100.00"):
        raise ValueError(f"Allocated percentages must sum to 100.00, got {total_q}")


def compute_allocated_amount(monthly: Decimal, pct: Decimal, currency: str = "BDT") -> Decimal:
    monthly_d = D(monthly)
    pct_d = D(pct)
    raw = monthly_d * pct_d / D(100)
    return quantize(raw, currency)


async def create_plan(
    db: AsyncSession,
    *,
    corridor_id: str,
    sender_id: int,
    recipient_id: int | None,
    recipient_email: str | None = None,
    monthly_expected_amount,
    currency: str,
    categories: List[dict],
) -> FinancialPlan:
    monthly_d = D(monthly_expected_amount)
    if monthly_d <= 0:
        raise ValueError("monthly_expected_amount must be positive")
    validate_allocations(categories)

    # If no recipient, solo-budget mode → auto ACTIVE (no joint consent needed)
    consent = "PENDING" if recipient_id is not None or recipient_email else "ACTIVE"
    plan = FinancialPlan(
        corridor_id=corridor_id,
        sender_id=sender_id,
        recipient_id=recipient_id,
        recipient_email=recipient_email.lower().strip() if recipient_email else None,
        monthly_expected_amount=_quantize_money(monthly_d, currency),
        currency=currency.upper(),
        consent_status=consent,
    )
    db.add(plan)
    await db.flush()  # get plan_id

    for cat in categories:
        pct = D(cat["allocated_percentage"])
        amt = compute_allocated_amount(monthly_d, pct, currency)
        bc = BudgetCategory(
            plan_id=plan.plan_id,
            name=cat["name"].strip(),
            allocated_percentage=pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            allocated_amount=amt,
        )
        db.add(bc)
    await db.commit()
    await db.refresh(plan)
    return plan


async def update_allocations(
    db: AsyncSession,
    plan: FinancialPlan,
    allocations: List[dict],
) -> list[BudgetCategory]:
    if plan.consent_status == "REVOKED":
        raise ValueError("Plan is revoked — allocations are frozen")
    validate_allocations(allocations)

    # Remove existing categories and recreate (simpler, preserves deterministic recompute)
    result = await db.execute(select(BudgetCategory).where(BudgetCategory.plan_id == plan.plan_id))
    for c in result.scalars().all():
        await db.delete(c)
    await db.flush()

    monthly_d = D(plan.monthly_expected_amount)
    new_cats: list[BudgetCategory] = []
    for cat in allocations:
        pct = D(cat["allocated_percentage"])
        amt = compute_allocated_amount(monthly_d, pct, plan.currency)
        bc = BudgetCategory(
            plan_id=plan.plan_id,
            name=cat["name"].strip(),
            allocated_percentage=pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            allocated_amount=amt,
        )
        db.add(bc)
        new_cats.append(bc)
    await db.commit()
    for c in new_cats:
        await db.refresh(c)
    return new_cats


async def get_categories(db: AsyncSession, plan_id: str) -> list[BudgetCategory]:
    result = await db.execute(select(BudgetCategory).where(BudgetCategory.plan_id == plan_id))
    return list(result.scalars().all())


async def check_overrun(db: AsyncSession, plan_id: str, category_id: str, new_expense_amount) -> dict | None:
    """Return CATEGORY_OVERRUN warning if remaining < 0, else None."""
    result = await db.execute(select(BudgetCategory).where(BudgetCategory.category_id == category_id))
    cat = result.scalars().first()
    if not cat:
        return None
    # sum expenses for category
    from sqlalchemy import func
    q = await db.execute(select(func.coalesce(func.sum(ExpenseRecord.amount), 0)).where(ExpenseRecord.category_id == category_id))
    spent = D(q.scalar() or 0)
    new_amt = D(new_expense_amount)
    remaining = D(cat.allocated_amount) - spent - new_amt
    if remaining < 0:
        return {
            "code": "CATEGORY_OVERRUN",
            "category": cat.name,
            "remaining_before": str(quantize(D(cat.allocated_amount) - spent, cat.plan.currency if hasattr(cat, "plan") else "BDT")),
            "overrun_by": str(quantize(abs(remaining), "BDT")),
            "message": f"Expense exceeds remaining budget for {cat.name} by {quantize(abs(remaining), 'BDT')}",
        }
    return None
