"""Insurance referral service package.

Exposes facilitator-only helpers: catalogue, premium routing, policy tracker,
and the FastAPI router. xPay never underwrites or adjudicates.
"""
from app.services.insurance import partner_catalog, policy_tracker, premium_router  # noqa: F401
from app.services.insurance.routes import router  # noqa: F401
from app.services.insurance.schemas import DISCLAIMER_TEXT, INSURANCE_DISCLAIMER  # noqa: F401

__all__ = ["partner_catalog", "policy_tracker", "premium_router", "router", "DISCLAIMER_TEXT", "INSURANCE_DISCLAIMER"]
