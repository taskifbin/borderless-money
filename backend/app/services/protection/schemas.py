from pydantic import BaseModel
from typing import Optional, List

class ProtectionStatusOut(BaseModel):
    lifetime_points: int
    current_tier: Optional[str] = None
    current_tier_name_en: Optional[str] = None
    current_tier_name_bn: Optional[str] = None
    next_tier: Optional[str] = None
    points_to_next: Optional[int] = None
    active_benefits: List[dict] = []
    pathway_routes_available: bool = True

class BenefitOut(BaseModel):
    voucher_id: Optional[str] = None
    policy_number: Optional[str] = None
    tier_id: str
    status: str
    coverage_summary_en: Optional[str] = None
    coverage_summary_bn: Optional[str] = None
    amount_bdt: Optional[str] = None
    code: Optional[str] = None
