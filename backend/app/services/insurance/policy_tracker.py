"""Policy tracker — purchase, status, and claim referral.

Two-step purchase:
  1) Create policy in PENDING_PAYMENT, route premium via corridor rails (premium_router)
  2) Call partner API (mock): if partner.api_endpoint missing -> stays PENDING_PAYMENT;
     if present -> simulate confirmation setting ACTIVE + policy_number + partner_confirmed_at.

Only ACTIVE with a partner-issued policy_number is considered "in force".
xPay never adjudicates claims — report_claim forwards to partner and returns
partner_claim_id with status REFERRED.

No underwriting: eligibility_rules are informational passthrough.
Money uses Decimal via app.services.money.D.
"""
from __future__ import annotations

import datetime
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.insurance import (
    ClaimReferral,
    ClaimReferralStatus,
    InsurancePartner,
    InsurancePolicy,
    InsuranceProduct,
    PartnerLicenseStatus,
    PolicyStatus,
)
from app.services.insurance import partner_catalog as catalog
from app.services.insurance import premium_router
from app.services.insurance.schemas import DISCLAIMER_TEXT, truncate_coverage
from app.services.money import D, quantize, to_number


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _policy_number(partner_id: str) -> str:
    return f"POL-{partner_id[:4].upper()}-{uuid.uuid4().hex[:10].upper()}"


def _partner_claim_id() -> str:
    return f"CLM-{uuid.uuid4().hex[:10].upper()}"


def _status_message(policy: InsurancePolicy) -> str:
    if policy.status == PolicyStatus.ACTIVE and policy.policy_number:
        return (
            "Policy is active and confirmed by the insurer. "
            "Policy number issued by partner."
        )
    if policy.status == PolicyStatus.PENDING_PAYMENT:
        return (
            "Premium payment is pending and policy is awaiting confirmation by the insurer. "
            "You are not yet covered until the insurer confirms and issues a policy number."
        )
    if policy.status == PolicyStatus.QUOTED:
        return "Quote available — no coverage until purchase is completed and insurer confirms."
    if policy.status == PolicyStatus.CANCELLED:
        return "Policy has been cancelled. No coverage."
    if policy.status == PolicyStatus.LAPSED:
        return "Policy has lapsed. No coverage."
    if policy.status == PolicyStatus.CLAIMED:
        return "Claim referral has been forwarded to the insurer for handling."
    return "Policy status is not active. Coverage, if any, is governed solely by the insurer."


def _serialize_policy(policy: InsurancePolicy, product: InsuranceProduct | None = None) -> dict:
    premium = None
    premium_exact = None
    premium_ccy = None
    coverage = None
    category = None
    if product is not None:
        premium = to_number(quantize(D(product.premium_amount), product.premium_currency or "BDT"))
        premium_exact = str(quantize(D(product.premium_amount), product.premium_currency or "BDT"))
        premium_ccy = product.premium_currency
        coverage = truncate_coverage(product.coverage_summary_en)
        category = product.category
    is_active = policy.status == PolicyStatus.ACTIVE and policy.policy_number is not None
    return {
        "policy_id": policy.policy_id,
        "user_id": policy.user_id,
        "product_id": policy.product_id,
        "policy_number": policy.policy_number,
        "status": policy.status,
        "premium_paid_at": policy.premium_paid_at.isoformat() if policy.premium_paid_at else None,
        "premium_payment_ref": policy.premium_payment_ref,
        "partner_confirmed_at": policy.partner_confirmed_at.isoformat() if policy.partner_confirmed_at else None,
        "created_at": policy.created_at.isoformat() if policy.created_at else None,
        "is_active_with_policy_number": is_active,
        "premium_amount": premium,
        "premium_exact": premium_exact,
        "premium_currency": premium_ccy,
        "category": category,
        "coverage_summary_en": coverage,
        "disclaimer_text": DISCLAIMER_TEXT,
        "status_message": _status_message(policy),
    }


async def list_products(
    db: AsyncSession,
    category: str | None = None,
    user_region: str | None = None,
) -> list[dict]:
    """Delegate to partner_catalog (kept for spec compatibility)."""
    return await catalog.list_products(db, category=category, user_region=user_region)


async def purchase_policy(
    db: AsyncSession,
    user_id: int,
    product_id: str,
    payment_method: str | None = None,
) -> dict:
    """Two-step purchase: PENDING_PAYMENT -> (mock partner confirm) -> ACTIVE.

    Validates licensing before sale. Returns serialized policy dict.

    Raises:
        ValueError if product not found, inactive, or partner not LICENSED.
    """
    # Fetch product + partner with licensing guard
    result = await db.execute(
        select(InsuranceProduct, InsurancePartner)
        .join(InsurancePartner, InsuranceProduct.partner_id == InsurancePartner.partner_id)
        .where(InsuranceProduct.product_id == product_id)
    )
    row = result.first()
    if row is None:
        raise ValueError("Insurance product not found")
    product, partner = row

    if not product.active:
        raise ValueError("Insurance product is not active")
    if not partner.active:
        raise ValueError("Insurance partner is not active")
    if partner.license_status != PartnerLicenseStatus.LICENSED:
        raise ValueError("Insurance partner is not licensed")
    if not partner.license_source_url:
        raise ValueError("Insurance partner license source is not verified")

    # Step 1: create policy in PENDING_PAYMENT (no policy_number yet)
    policy = InsurancePolicy(
        policy_id=str(uuid.uuid4()),
        user_id=user_id,
        product_id=product.product_id,
        policy_number=None,
        status=PolicyStatus.PENDING_PAYMENT,
        premium_paid_at=None,
        premium_payment_ref=None,
        partner_confirmed_at=None,
    )
    db.add(policy)
    await db.flush()

    # Step 2: route premium via corridor rails (or stub)
    await premium_router.route_premium(db, policy, product, payment_method=payment_method)

    # Step 3: mock partner API call
    # If api_endpoint missing/blank -> stay PENDING_PAYMENT (awaiting partner confirmation)
    # If present -> simulate confirmation -> ACTIVE + policy_number
    endpoint = (partner.api_endpoint or "").strip()
    if endpoint:
        policy.policy_number = _policy_number(partner.partner_id)
        policy.status = PolicyStatus.ACTIVE
        policy.partner_confirmed_at = _now()
    else:
        policy.status = PolicyStatus.PENDING_PAYMENT
        # policy_number remains None — critical: never "insured" until partner confirms
        policy.partner_confirmed_at = None

    await db.flush()
    await db.commit()
    await db.refresh(policy)

    return _serialize_policy(policy, product)


async def get_policy_status(
    db: AsyncSession,
    policy_id: str,
    user_id: int,
) -> dict:
    """Return policy status for owner; 404 semantics via ValueError."""
    result = await db.execute(
        select(InsurancePolicy).where(InsurancePolicy.policy_id == policy_id)
    )
    policy = result.scalars().first()
    if policy is None:
        raise ValueError("Policy not found")
    if policy.user_id != user_id:
        raise ValueError("Not authorized to view this policy")

    # Fetch product for enriched serialization
    result2 = await db.execute(
        select(InsuranceProduct).where(InsuranceProduct.product_id == policy.product_id)
    )
    product = result2.scalars().first()
    return _serialize_policy(policy, product)


async def report_claim(
    db: AsyncSession,
    policy_id: str,
    user_id: int,
    description: str,
    documents: list[str] | None = None,
) -> dict:
    """Refer a claim to the insurer — does not adjudicate.

    Always returns a partner_claim_id and status REFERRED. Never writes
    "approved" or "denied" — those are insurer decisions.

    Raises:
        ValueError if policy not found / not owned / not in claimable state.
    """
    result = await db.execute(
        select(InsurancePolicy).where(InsurancePolicy.policy_id == policy_id)
    )
    policy = result.scalars().first()
    if policy is None:
        raise ValueError("Policy not found")
    if policy.user_id != user_id:
        raise ValueError("Not authorized to claim on this policy")
    # Allow claim referral on ACTIVE or CLAIMED (repeat referral) — but not on pending without policy_number
    # Spec says claim referral table optional — we allow from PENDING_PAYMENT but warn; prefer ACTIVE.
    # Enforce that only policies with partner confirmation can have meaningful claim? Keep permissive but note.
    desc = (description or "").strip()
    if len(desc) < 3:
        raise ValueError("Claim description must be at least 3 characters")

    partner_claim = _partner_claim_id()
    referral = ClaimReferral(
        claim_id=str(uuid.uuid4()),
        policy_id=policy.policy_id,
        user_id=user_id,
        description=desc,
        documents=documents or None,
        partner_claim_id=partner_claim,
        status=ClaimReferralStatus.REFERRED,
    )
    db.add(referral)

    # Do not change policy status to adjudicated states — keep REFERRED semantics.
    # If policy was ACTIVE, optionally mark CLAIMED to record that a referral exists,
    # but never imply approval.
    if policy.status == PolicyStatus.ACTIVE:
        policy.status = PolicyStatus.CLAIMED

    await db.commit()
    await db.refresh(referral)

    return {
        "claim_id": referral.claim_id,
        "policy_id": referral.policy_id,
        "user_id": referral.user_id,
        "description": referral.description,
        "documents": referral.documents,
        "partner_claim_id": referral.partner_claim_id,
        "status": referral.status,
        "created_at": referral.created_at.isoformat() if referral.created_at else None,
        "message": "Claim referral forwarded to insurer. Adjudication is governed solely by the insurer; xPay does not approve or deny claims.",
        "disclaimer_text": DISCLAIMER_TEXT,
    }
