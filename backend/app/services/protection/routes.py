from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.models.protection import UserProtectionStatus, HealthVoucher, XpayBenefitPolicy
from app.services.protection.tiers import get_tier_by_points, get_next_tier, load_config
from app.services.protection.points_ledger import get_lifetime_points
from app.services.protection.eligibility import get_or_create_status

router = APIRouter(prefix="/api/protection", tags=["protection"])

@router.get("/status")
async def get_status(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    points = await get_lifetime_points(db, current_user.id)
    tier = get_tier_by_points(points)
    next_tier = get_next_tier(points)
    # active benefits
    result = await db.execute(select(HealthVoucher).where(HealthVoucher.user_id==current_user.id, HealthVoucher.status=="ACTIVE"))
    vouchers = result.scalars().all()
    result2 = await db.execute(select(XpayBenefitPolicy).where(XpayBenefitPolicy.user_id==current_user.id, XpayBenefitPolicy.status=="ACTIVE"))
    policies = result2.scalars().all()
    active = []
    for v in vouchers:
        active.append({"type":"voucher","code":v.code,"amount_bdt":v.amount_bdt,"tier_id":v.tier_id})
    for p in policies:
        active.append({"type":"policy","policy_number":p.policy_number,"tier_id":p.tier_id,"coverage_summary_en":p.coverage_summary_en})
    return {
        "lifetime_points": points,
        "current_tier": tier.get("id") if tier else None,
        "current_tier_name_en": tier.get("name_en") if tier else None,
        "current_tier_name_bn": tier.get("name_bn") if tier else None,
        "next_tier": next_tier.get("id") if next_tier else None,
        "points_to_next": (next_tier.get("required_points") - points) if next_tier else None,
        "active_benefits": active,
        "pathway_routes_available": True,
    }

@router.get("/benefits")
async def get_benefits(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(HealthVoucher).where(HealthVoucher.user_id==current_user.id))
    vouchers = result.scalars().all()
    result2 = await db.execute(select(XpayBenefitPolicy).where(XpayBenefitPolicy.user_id==current_user.id))
    policies = result2.scalars().all()
    return {
        "vouchers": [{"voucher_id":v.voucher_id,"code":v.code,"amount_bdt":v.amount_bdt,"tier_id":v.tier_id,"status":v.status,"issued_at":v.issued_at.isoformat() if v.issued_at else None} for v in vouchers],
        "policies": [{"benefit_policy_id":p.benefit_policy_id,"policy_number":p.policy_number,"tier_id":p.tier_id,"status":p.status,"coverage_summary_en":p.coverage_summary_en,"coverage_summary_bn":p.coverage_summary_bn,"source":p.source} for p in policies],
    }

@router.post("/vouchers/{voucher_id}/redeem")
async def redeem_voucher(voucher_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(HealthVoucher).where(HealthVoucher.voucher_id==voucher_id, HealthVoucher.user_id==current_user.id))
    v = result.scalars().first()
    if not v:
        raise HTTPException(status_code=404, detail="voucher not found")
    if v.status != "ACTIVE":
        raise HTTPException(status_code=400, detail="voucher not active")
    v.status = "REDEEMED"
    await db.commit()
    return {"voucher_id": v.voucher_id, "status": v.status, "code": v.code}
