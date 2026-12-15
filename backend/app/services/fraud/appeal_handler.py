"""appeal_handler — user appeals of confirmed suspicious flags.

SLA: APPEAL_SLA_HOURS = 48. Filed_at + 48h = sla_deadline.
Auto-escalate note: get_appeal_status reports sla_breached + escalated_due_to_sla
when now > sla_deadline and status still FILED. The flag itself is escalated to
ESCALATED via escalate_expired_appeals helper (called by scheduler or on read).

Constraints:
  - user_statement min 20 chars
  - status transitions: FILED -> UPHELD | OVERTURNED only
  - resolution_text min 20 required
  - get_appeal_status never leaks reviewer identity (only counts / status)
  - overturn_rate tracked via get_appeal_stats
"""

from __future__ import annotations

import datetime
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fraud import Appeal, FraudFlag

APPEAL_SLA_HOURS = 48


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _aware(dt: datetime.datetime | None) -> datetime.datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=datetime.timezone.utc)
    return dt


async def file_appeal(
    db: AsyncSession,
    *,
    flag_id: str,
    user_id: str,
    user_statement: str,
) -> Appeal:
    if not user_statement or len(user_statement.strip()) < 20:
        raise ValueError("user_statement must be at least 20 characters")
    # Verify flag exists and is in an appealable state
    result = await db.execute(select(FraudFlag).where(FraudFlag.flag_id == flag_id))
    flag = result.scalars().first()
    if not flag:
        raise ValueError(f"Flag {flag_id} not found")
    if flag.status not in ("CONFIRMED_SUSPICIOUS", "ESCALATED"):
        raise ValueError(f"Flag status {flag.status} is not appealable — must be CONFIRMED_SUSPICIOUS or ESCALATED")
    # Prevent duplicate open appeal
    existing = await db.execute(select(Appeal).where(Appeal.flag_id == flag_id, Appeal.status == "FILED"))
    if existing.scalars().first():
        raise ValueError("An appeal is already FILED for this flag")

    filed_at = _now()
    sla_deadline = filed_at + datetime.timedelta(hours=APPEAL_SLA_HOURS)

    appeal = Appeal(
        flag_id=flag_id,
        user_id=str(user_id).strip(),
        user_statement=user_statement.strip(),
        status="FILED",
        filed_at=filed_at,
        sla_deadline=sla_deadline,
        flag_status_snapshot=flag.status,
    )
    db.add(appeal)

    # Move flag to APPEALED so reviewer queue sees it
    flag.status = "APPEALED"
    await db.commit()
    await db.refresh(appeal)
    await db.refresh(flag)
    return appeal


async def resolve_appeal(
    db: AsyncSession,
    *,
    appeal_id: str,
    reviewer_id: str,
    decision: str,  # UPHELD or OVERTURNED
    resolution_text: str,
) -> tuple[Appeal, FraudFlag]:
    if decision not in ("UPHELD", "OVERTURNED"):
        raise ValueError("decision must be UPHELD or OVERTURNED")
    if not resolution_text or len(resolution_text.strip()) < 20:
        raise ValueError("resolution_text must be at least 20 characters")
    if not reviewer_id or not str(reviewer_id).strip():
        raise ValueError("reviewer_id required to resolve appeal")

    result = await db.execute(select(Appeal).where(Appeal.appeal_id == appeal_id))
    appeal = result.scalars().first()
    if not appeal:
        raise ValueError(f"Appeal {appeal_id} not found")
    if appeal.status != "FILED":
        raise ValueError(f"Appeal already resolved: {appeal.status}")

    # Fetch flag
    result2 = await db.execute(select(FraudFlag).where(FraudFlag.flag_id == appeal.flag_id))
    flag = result2.scalars().first()
    if not flag:
        raise ValueError("Flag for appeal not found")

    appeal.status = decision
    appeal.resolved_at = _now()
    appeal.resolution_text = resolution_text.strip()

    # Flag status follows appeal outcome
    if decision == "UPHELD":
        flag.status = "APPEAL_UPHELD"
        # keep resolved_at as-is (flag remains confirmed)
    else:  # OVERTURNED
        flag.status = "APPEAL_OVERTURNED"
        flag.resolved_at = _now()

    await db.commit()
    await db.refresh(appeal)
    await db.refresh(flag)
    return appeal, flag


async def get_appeal(db: AsyncSession, appeal_id: str) -> Appeal | None:
    result = await db.execute(select(Appeal).where(Appeal.appeal_id == appeal_id))
    return result.scalars().first()


async def get_appeal_status(db: AsyncSession, appeal_id: str) -> dict:
    """Public status — never leaks reviewer identity or raw statement."""
    appeal = await get_appeal(db, appeal_id)
    if not appeal:
        raise ValueError(f"Appeal {appeal_id} not found")
    now = _now()
    deadline = _aware(appeal.sla_deadline)
    sla_breached = (deadline is not None and now > deadline and appeal.status == "FILED")
    escalated_due_to_sla = False
    if sla_breached:
        # Auto-escalate: mark flag as ESCALATED if still APPEALED and breached
        result = await db.execute(select(FraudFlag).where(FraudFlag.flag_id == appeal.flag_id))
        flag = result.scalars().first()
        if flag and flag.status == "APPEALED":
            flag.status = "ESCALATED"
            await db.commit()
            escalated_due_to_sla = True
    return {
        "appeal_id": appeal.appeal_id,
        "flag_id": appeal.flag_id,
        "status": appeal.status,
        "filed_at": appeal.filed_at,
        "sla_deadline": appeal.sla_deadline,
        "sla_breached": sla_breached,
        "escalated_due_to_sla": escalated_due_to_sla,
        "resolved_at": appeal.resolved_at,
    }


async def list_appeals_for_flag(db: AsyncSession, flag_id: str) -> list[Appeal]:
    result = await db.execute(select(Appeal).where(Appeal.flag_id == flag_id).order_by(Appeal.filed_at))
    return list(result.scalars().all())


async def get_appeal_stats(db: AsyncSession) -> dict:
    """Aggregates for partner reports / dashboards — no PII."""
    total_q = await db.execute(select(func.count(Appeal.appeal_id)))
    total = int(total_q.scalar() or 0)
    if total == 0:
        return {"total_appeals": 0, "overturned": 0, "upheld": 0, "overturn_rate": 0.0, "pending": 0}
    overturned_q = await db.execute(select(func.count(Appeal.appeal_id)).where(Appeal.status == "OVERTURNED"))
    upheld_q = await db.execute(select(func.count(Appeal.appeal_id)).where(Appeal.status == "UPHELD"))
    pending_q = await db.execute(select(func.count(Appeal.appeal_id)).where(Appeal.status == "FILED"))
    overturned = int(overturned_q.scalar() or 0)
    upheld = int(upheld_q.scalar() or 0)
    pending = int(pending_q.scalar() or 0)
    resolved = total - pending
    overturn_rate = round(overturned / resolved, 4) if resolved > 0 else 0.0
    return {
        "total_appeals": total,
        "overturned": overturned,
        "upheld": upheld,
        "pending": pending,
        "overturn_rate": overturn_rate,
    }


async def escalate_expired_appeals(db: AsyncSession) -> int:
    """Batch job: escalate all FILED appeals past SLA deadline. Returns count."""
    now = _now()
    # SQLite stores naive datetimes; fetch all FILED and compare in Python with tz-aware normalization
    result = await db.execute(select(Appeal).where(Appeal.status == "FILED"))
    candidates = list(result.scalars().all())
    count = 0
    for appeal in candidates:
        deadline = _aware(appeal.sla_deadline)
        if deadline is None or deadline >= now:
            continue
        flag_result = await db.execute(select(FraudFlag).where(FraudFlag.flag_id == appeal.flag_id))
        flag = flag_result.scalars().first()
        if flag and flag.status == "APPEALED":
            flag.status = "ESCALATED"
            count += 1
    if count:
        await db.commit()
    return count
