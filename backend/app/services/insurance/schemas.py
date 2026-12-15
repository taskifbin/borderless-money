"""Insurance schemas & shared constants.

No underwriting — eligibility_rules are passthrough only.
Disclaimer is mandatory on every product/policy serialization.
Money uses Decimal via app.services.money.D.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, List, Optional

from pydantic import BaseModel, Field

INSURANCE_DISCLAIMER = (
    "Full terms, conditions, and exclusions are governed solely by the insurer. "
    "xPay facilitates purchase and premium payment only."
)

# Backwards-compat alias used by partner_catalog
DISCLAIMER_TEXT = INSURANCE_DISCLAIMER

COVERAGE_MAX_LEN = 200


def truncate_coverage(text: str | None) -> str | None:
    if text is None:
        return None
    if len(text) <= COVERAGE_MAX_LEN:
        return text
    return text[: COVERAGE_MAX_LEN - 3] + "..."


# --- API schemas ---


class ProductOut(BaseModel):
    product_id: str
    partner_id: str
    partner_name_en: str
    partner_name_bn: Optional[str] = None
    partner_license_status: str
    partner_license_number: Optional[str] = None
    partner_regulator: Optional[str] = None
    partner_license_source_url: Optional[str] = None
    category: str
    name_en: str
    name_bn: Optional[str] = None
    premium_amount: float
    premium_exact: str
    premium_currency: str
    coverage_summary_en: str
    coverage_summary_bn: Optional[str] = None
    exclusions_en: Optional[str] = None
    exclusions_bn: Optional[str] = None
    eligibility_rules: Optional[Any] = None
    active: bool = True
    disclaimer_text: str = Field(default=INSURANCE_DISCLAIMER)


class PolicyCreateIn(BaseModel):
    product_id: str = Field(..., description="Insurance product to purchase")
    payment_method: Optional[str] = Field(default="BANK", description="Premium payment rail hint, e.g. BKASH/BANK")


class PolicyOut(BaseModel):
    policy_id: str
    user_id: int
    product_id: str
    policy_number: Optional[str] = None
    status: str
    premium_paid_at: Optional[datetime] = None
    premium_payment_ref: Optional[str] = None
    partner_confirmed_at: Optional[datetime] = None
    created_at: datetime
    # Never claim "insured" — expose a derived boolean instead of language
    is_active_with_policy_number: bool = False
    premium_amount: Optional[float] = None
    premium_exact: Optional[str] = None
    premium_currency: Optional[str] = None
    category: Optional[str] = None
    disclaimer_text: str = Field(default=INSURANCE_DISCLAIMER)
    coverage_summary_en: Optional[str] = None
    # Human-readable status message that never says "insured" unless partner confirmed
    status_message: str


class ClaimCreateIn(BaseModel):
    description: str = Field(..., min_length=3, max_length=2000, description="Claim description to forward to partner")
    documents: Optional[List[str]] = Field(default=None, description="Optional document references/URLs")


class ClaimOut(BaseModel):
    claim_id: str
    policy_id: str
    user_id: int
    description: str
    documents: Optional[List[str]] = None
    partner_claim_id: Optional[str] = None
    status: str
    created_at: datetime
    message: str = Field(
        default="Claim referral forwarded to insurer. Adjudication is governed solely by the insurer; xPay does not approve or deny claims."
    )
    disclaimer_text: str = Field(default=INSURANCE_DISCLAIMER)
