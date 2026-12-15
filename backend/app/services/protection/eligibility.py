from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.protection import UserProtectionStatus, ProtectionPointsLedger
from app.services.protection.tiers import get_tier_by_points, get_next_tier
from datetime import datetime, timezone
import uuid

async def get_or_create_status(db: AsyncSession, user_id: int):
    result = await db.execute(select(UserProtectionStatus).where(UserProtectionStatus.user_id == user_id))
    status = result.scalars().first()
    if not status:
        status = UserProtectionStatus(user_id=user_id, lifetime_points=0, current_tier=None, tier_unlocked_at=None, updated_at=datetime.now(timezone.utc))
        db.add(status)
        await db.commit()
        await db.refresh(status)
    return status

async def update_points_and_tier(db: AsyncSession, user_id: int, new_points: int):
    status = await get_or_create_status(db, user_id)
    status.lifetime_points = new_points
    tier = get_tier_by_points(new_points)
    tier_id = tier.get("id") if tier else None
    tier_changed = tier_id != status.current_tier
    if tier_changed and tier_id:
        status.current_tier = tier_id
        status.tier_unlocked_at = datetime.now(timezone.utc)
    status.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(status)
    return status, tier_changed
