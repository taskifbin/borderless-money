"""reviewer_queue — helpers to drive reviewer worklists.

All helpers are read-only projections over fraud_flags and appeals.
Deterministic; no LLM.
"""

from __future__ import annotations

import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fraud import Appeal, FraudFlag


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


async def list_open_flags_for_reviewer(
    db: AsyncSession,
    *,
    reviewer_id: str | None = None,
    include_assigned: bool = True,
    limit: int = 50,
    offset: int = 0,
) -> list[FraudFlag]:
    """Return OPEN + REVIEWING flags. If reviewer_id given and include_assigned,
    prioritize unassigned then own assigned."""
    q = select(FraudFlag).where(FraudFlag.status.in_(["OPEN", "REVIEWING"])).order_by(FraudFlag.created_at.asc())
    if limit:
        q = q.limit(min(limit, 100))
    if offset:
        q = q.offset(max(offset, 0))
    result = await db.execute(q)
    flags = list(result.scalars().all())
    if reviewer_id and include_assigned:
        # stable sort: unassigned first, then assigned to this reviewer, then others last
        def _key(f: FraudFlag):
            if not f.assigned_reviewer:
                return (0, f.created_at)
            if f.assigned_reviewer == str(reviewer_id):
                return (1, f.created_at)
            return (2, f.created_at)

        flags.sort(key=_key)
    return flags


async def list_escalated_flags(db: AsyncSession, limit: int = 50, offset: int = 0) -> list[FraudFlag]:
    q = select(FraudFlag).where(FraudFlag.status == "ESCALATED").order_by(FraudFlag.created_at.asc())
    if limit:
        q = q.limit(min(limit, 100))
    if offset:
        q = q.offset(max(offset, 0))
    result = await db.execute(q)
    return list(result.scalars().all())


async def list_appealed_flags(db: AsyncSession, limit: int = 50, offset: int = 0) -> list[FraudFlag]:
    q = select(FraudFlag).where(FraudFlag.status == "APPEALED").order_by(FraudFlag.created_at.asc())
    if limit:
        q = q.limit(min(limit, 100))
    if offset:
        q = q.offset(max(offset, 0))
    result = await db.execute(q)
    return list(result.scalars().all())


def _aware(dt: datetime.datetime | None) -> datetime.datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=datetime.timezone.utc)
    return dt


async def list_sla_breached_appeals(db: AsyncSession) -> list[Appeal]:
    now = _now()
    result = await db.execute(select(Appeal).where(Appeal.status == "FILED").order_by(Appeal.sla_deadline.asc()))
    all_filed = list(result.scalars().all())
    breached = [a for a in all_filed if _aware(a.sla_deadline) is not None and _aware(a.sla_deadline) < now]  # type: ignore
    return breached


async def queue_summary(db: AsyncSession) -> dict:
    """Aggregate counts for dashboards — no PII."""
    counts: dict[str, int] = {}
    for status in ["OPEN", "REVIEWING", "CLEARED", "ESCALATED", "CONFIRMED_SUSPICIOUS", "APPEALED", "APPEAL_UPHELD", "APPEAL_OVERTURNED"]:
        q = await db.execute(select(func.count(FraudFlag.flag_id)).where(FraudFlag.status == status))
        counts[status] = int(q.scalar() or 0)
    # SLA breached
    breached = len(await list_sla_breached_appeals(db))
    counts["SLA_BREACHED_APPEALS"] = breached
    return counts
