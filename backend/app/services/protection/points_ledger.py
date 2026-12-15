from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.protection import ProtectionPointsLedger
import uuid
from datetime import datetime, timezone

async def append_points(db: AsyncSession, user_id: int, source: str, points: int, transfer_id: str | None = None, amount_basis: str | None = None):
    # Idempotency: unique constraint on (transfer_id, source) will prevent double
    # Check existing to avoid duplicate
    if transfer_id:
        result = await db.execute(select(ProtectionPointsLedger).where(ProtectionPointsLedger.transfer_id == transfer_id, ProtectionPointsLedger.source == source))
        if result.scalars().first():
            return None
    entry = ProtectionPointsLedger(
        ledger_id=str(uuid.uuid4()),
        user_id=user_id,
        source=source,
        transfer_id=transfer_id,
        amount_basis=amount_basis,
        points=points,
        created_at=datetime.now(timezone.utc),
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return entry

async def get_lifetime_points(db: AsyncSession, user_id: int) -> int:
    result = await db.execute(select(ProtectionPointsLedger).where(ProtectionPointsLedger.user_id == user_id))
    rows = result.scalars().all()
    return sum(r.points for r in rows)
