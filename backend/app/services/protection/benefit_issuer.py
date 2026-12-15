from sqlalchemy.ext.asyncio import AsyncSession
from app.models.protection import XpayBenefitPolicy, HealthVoucher
from app.services.protection.tiers import load_config
import uuid
from datetime import datetime, timezone, timedelta

async def issue_for_tier(db: AsyncSession, user_id: int, tier: dict):
    tier_id = tier.get("id")
    benefits = tier.get("benefits", {})
    # Check if already issued for this tier and user (idempotent)
    from sqlalchemy import select
    existing = await db.execute(select(XpayBenefitPolicy).where(XpayBenefitPolicy.user_id==user_id, XpayBenefitPolicy.tier_id==tier_id, XpayBenefitPolicy.status=="ACTIVE"))
    if existing.scalars().first():
        # Already issued, return existing
        return None
    # Health voucher
    voucher_amount = benefits.get("health_voucher_bdt", "0.00")
    voucher_code = "XPV-" + uuid.uuid4().hex[:8].upper()
    voucher = HealthVoucher(
        voucher_id=str(uuid.uuid4()),
        user_id=user_id,
        tier_id=tier_id,
        amount_bdt=voucher_amount,
        code=voucher_code,
        status="ACTIVE",
        issued_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(days=90),
        redeemable_at="VERIFIED_PROVIDERS",
    )
    db.add(voucher)
    # xPay micro-policy
    policy_number = "XPY-BEN-" + uuid.uuid4().hex[:8].upper()
    policy = XpayBenefitPolicy(
        benefit_policy_id=str(uuid.uuid4()),
        user_id=user_id,
        tier_id=tier_id,
        policy_number=policy_number,
        status="ACTIVE",
        coverage_summary_en=benefits.get("insurance_coverage_summary_en",""),
        coverage_summary_bn=benefits.get("insurance_coverage_summary_bn",""),
        issued_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(days=365),
        source="EARNED_BY_XPAY",
    )
    db.add(policy)
    await db.commit()
    await db.refresh(voucher)
    await db.refresh(policy)
    return {"voucher": voucher, "policy": policy}
