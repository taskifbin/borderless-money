"""Notification engine — low-balance & upcoming-expense alerts, deterministic.

No background job required; alerts are generated on-demand from DB state and
persisted to plan_notifications for the UI bell.
"""
import datetime
from decimal import Decimal

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.planning import BudgetCategory, ExpenseRecord, PlanNotification, RecurringExpense
from app.services.money import D, quantize


LOW_BALANCE_THRESHOLD_PCT = Decimal("0.20")  # 20% of allocated amount


async def check_low_balance(
    db: AsyncSession,
    plan_id: str,
    currency: str = "BDT",
    threshold_pct: Decimal = LOW_BALANCE_THRESHOLD_PCT,
) -> list[PlanNotification]:
    cats = (await db.execute(select(BudgetCategory).where(BudgetCategory.plan_id == plan_id))).scalars().all()
    alerts: list[PlanNotification] = []
    for cat in cats:
        q = await db.execute(select(func.coalesce(func.sum(ExpenseRecord.amount), 0)).where(ExpenseRecord.category_id == cat.category_id))
        spent = D(q.scalar() or 0)
        remaining = D(cat.allocated_amount) - spent
        threshold = D(cat.allocated_amount) * D(threshold_pct)
        if remaining <= threshold and remaining >= 0:
            msg = f"Low balance in {cat.name}: {quantize(remaining, currency)} {currency} remaining ({quantize(remaining/D(cat.allocated_amount)*100, currency) if cat.allocated_amount else 0}% left)"
            n = PlanNotification(plan_id=plan_id, type="LOW_BALANCE", message=msg)
            db.add(n)
            alerts.append(n)
        elif remaining < 0:
            msg = f"Over budget in {cat.name}: exceeded by {quantize(abs(remaining), currency)} {currency}"
            n = PlanNotification(plan_id=plan_id, type="LOW_BALANCE", message=msg)
            db.add(n)
            alerts.append(n)
    if alerts:
        await db.commit()
        for a in alerts:
            await db.refresh(a)
    return alerts


async def check_upcoming_expenses(db: AsyncSession, plan_id: str, today: datetime.date | None = None) -> list[PlanNotification]:
    if today is None:
        today = datetime.datetime.now(datetime.timezone.utc).date()
    recs = (await db.execute(select(RecurringExpense).where(RecurringExpense.plan_id == plan_id))).scalars().all()
    alerts: list[PlanNotification] = []
    for r in recs:
        # If due_day within 5 days of today
        days_until = (r.due_day - today.day) % 30
        if 0 <= days_until <= 5:
            msg = f"Upcoming: {r.description or r.category_id} — {r.amount} due on day {r.due_day}"
            n = PlanNotification(plan_id=plan_id, type="UPCOMING_EXPENSE", message=msg)
            db.add(n)
            alerts.append(n)
    if alerts:
        await db.commit()
        for a in alerts:
            await db.refresh(a)
    return alerts


async def get_unread(db: AsyncSession, plan_id: str) -> list[PlanNotification]:
    result = await db.execute(select(PlanNotification).where(PlanNotification.plan_id == plan_id, PlanNotification.is_read == False).order_by(PlanNotification.created_at.desc()))  # noqa: E712
    return list(result.scalars().all())


async def mark_read(db: AsyncSession, notification_id: str) -> PlanNotification | None:
    result = await db.execute(select(PlanNotification).where(PlanNotification.notification_id == notification_id))
    n = result.scalars().first()
    if not n:
        return None
    n.is_read = True
    await db.commit()
    await db.refresh(n)
    return n
