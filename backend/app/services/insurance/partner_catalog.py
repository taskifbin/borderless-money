"""Partner catalogue — licensed-only product listing.

Licensing is verified before listing: only LICENSED + active partners with a
non-null license_source_url are surfaced. Every product carries the
facilitator disclaimer and coverage_summary is capped at 200 chars.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.insurance import InsurancePartner, InsuranceProduct, PartnerLicenseStatus
from app.services.insurance.schemas import DISCLAIMER_TEXT, truncate_coverage
from app.services.money import D, quantize, to_number


async def list_products(
    db: AsyncSession,
    category: str | None = None,
    user_region: str | None = None,
) -> list[dict]:
    """Return active products from LICENSED active partners.

    Args:
        db: AsyncSession
        category: optional InsuranceCategory filter (TRAVEL etc.)
        user_region: optional region hint — currently passthrough; future
                     eligibility_rules filtering would be applied here without
                     underwriting.

    Returns:
        List of serialized product dicts each with disclaimer_text.
    """
    # Base join: product -> partner with licensing guard
    stmt = (
        select(InsuranceProduct, InsurancePartner)
        .join(InsurancePartner, InsuranceProduct.partner_id == InsurancePartner.partner_id)
        .where(InsurancePartner.license_status == PartnerLicenseStatus.LICENSED)
        .where(InsurancePartner.active.is_(True))
        .where(InsurancePartner.license_source_url.is_not(None))
        .where(InsuranceProduct.active.is_(True))
        .order_by(InsuranceProduct.created_at.desc())
    )
    if category is not None:
        cat = category.strip().upper()
        if cat:
            stmt = stmt.where(InsuranceProduct.category == cat)

    # user_region: if eligibility_rules contains region allowlist, filter soft
    # without underwriting — purely informational passthrough.
    # For now we fetch then optionally filter in Python to keep query simple.
    result = await db.execute(stmt)
    rows = result.all()

    products: list[dict] = []
    for product, partner in rows:
        # Light region-aware filtering if eligibility_rules specifies regions
        if user_region and product.eligibility_rules:
            allowed = product.eligibility_rules.get("regions") if isinstance(product.eligibility_rules, dict) else None
            if isinstance(allowed, list) and allowed:
                # case-insensitive check; if region not in allowlist skip
                if user_region.strip().lower() not in [str(r).lower() for r in allowed]:
                    continue

        cov_en = truncate_coverage(product.coverage_summary_en)
        cov_bn = truncate_coverage(product.coverage_summary_bn)

        premium = quantize(D(product.premium_amount), product.premium_currency or "BDT")
        products.append(
            {
                "product_id": product.product_id,
                "partner_id": partner.partner_id,
                "partner_name_en": partner.name_en,
                "partner_name_bn": partner.name_bn,
                "partner_license_status": partner.license_status,
                "partner_license_number": partner.license_number,
                "partner_regulator": partner.regulator,
                "partner_license_source_url": partner.license_source_url,
                "partner_active": partner.active,
                "category": product.category,
                "name_en": product.name_en,
                "name_bn": product.name_bn,
                "premium_amount": to_number(premium),
                "premium_exact": str(premium),
                "premium_currency": product.premium_currency,
                "coverage_summary_en": cov_en,
                "coverage_summary_bn": cov_bn,
                "exclusions_en": product.exclusions_en,
                "exclusions_bn": product.exclusions_bn,
                "eligibility_rules": product.eligibility_rules,
                "active": product.active,
                "disclaimer_text": DISCLAIMER_TEXT,
            }
        )
    return products
