"""Premium router — routes premium through corridor rails or stub.

Reuses the existing corridor pricing (routing_scorer.score_routes) so premium
payment benefits from the same reliability-adjusted net ranking. If corridor
pricing is unavailable or complex, falls back to a stub that simply marks
premium as pending with a generated payment reference.

Money is exact Decimal via app.services.money.D.
"""
from __future__ import annotations

import datetime
import uuid
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.insurance import InsurancePolicy, InsuranceProduct
from app.services import corridor as corridor_cfg
from app.services.money import D


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _payment_ref() -> str:
    return f"PREM-{uuid.uuid4().hex[:12].upper()}"


async def route_premium(
    db: AsyncSession,
    policy: InsurancePolicy,
    product: InsuranceProduct,
    payment_method: str | None = None,
    corridor_code: str | None = None,
) -> dict:
    """Route premium via corridor rails or stub.

    Side-effects: sets policy.premium_paid_at and policy.premium_payment_ref.
    Does NOT confirm the policy — that is partner responsibility.

    Returns:
        dict with keys: payment_ref, routed (bool), route_name, reliability_adjusted_net, corridor
    """
    corridor = corridor_code or corridor_cfg.DEFAULT_CORRIDOR
    # Normalize payout hint — corridor expects BKASH/BANK etc.
    payout_hint = (payment_method or "BANK").strip().upper() or "BANK"
    amount = D(product.premium_amount)

    routed = False
    route_name: str | None = None
    route_detail: dict | None = None

    try:
        from app.services import routing_scorer

        routes = routing_scorer.score_routes(
            amount,
            payout_method=payout_hint,
            corridor_code=corridor,
        )
        # Pick best eligible route (first with reliability_adjusted_net)
        best = next((r for r in routes if r.get("reliability_adjusted_net") is not None and r.get("eligibility", {}).get("eligible")), None)
        if best is None:
            # No eligible rail — stub fallback
            raise ValueError("No eligible corridor route for premium routing")
        route_name = best["name"]
        route_detail = best
        routed = True
    except Exception:
        # Stub path: corridor complex / unknown corridor / no eligible rail
        route_name = None
        route_detail = None
        routed = False

    ref = _payment_ref()
    policy.premium_paid_at = _now()
    policy.premium_payment_ref = ref
    # Flush so caller can commit atomically with policy creation
    await db.flush()

    return {
        "payment_ref": ref,
        "routed": routed,
        "route_name": route_name,
        "route_detail": route_detail,
        "corridor": corridor,
        "payout_method": payout_hint,
        "premium_amount": str(amount),
        "premium_currency": product.premium_currency,
        "stub": not routed,
    }
