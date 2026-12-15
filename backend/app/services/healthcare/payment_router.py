"""Payment router — delegates to routing_scorer + compliance, no urgent bypass.

- pay_invoice only recipient
- already paid -> IdempotencyViolation
- delegates to routing_scorer.score_routes + compliance.screen_ofac (screen_ofac must not be bypassed, NO urgent bypass)
- simulated execute, sets paid_at/payment_ref
"""
import datetime
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.healthcare import HealthcareInvoice, HealthcareProvider
from app.models.user import User
from app.services import compliance, routing_scorer


class InvoiceNotFound(Exception):
    pass


class NotAuthorized(Exception):
    pass


class IdempotencyViolation(Exception):
    pass


class ComplianceBlocked(Exception):
    pass


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


async def pay_invoice(
    db: AsyncSession,
    invoice_id: str,
    *,
    recipient_id: int,
    payout_method: str = "BKASH",
    corridor: str = "uae_bd",
) -> HealthcareInvoice:
    """Only recipient can pay. Already-paid check before any external call.

    Must call compliance.screen_ofac (via screen_party/screen_transaction) and
    routing_scorer.score_routes — neither may be bypassed.
    """
    result = await db.execute(select(HealthcareInvoice).where(HealthcareInvoice.invoice_id == invoice_id))
    invoice = result.scalars().first()
    if not invoice:
        raise InvoiceNotFound(f"Invoice {invoice_id} not found")
    if invoice.recipient_id != recipient_id:
        raise NotAuthorized("Only the recipient can pay this invoice")
    if invoice.paid_at is not None:
        raise IdempotencyViolation("Invoice already paid")

    # Fetch provider and recipient user for compliance screening
    prov_result = await db.execute(select(HealthcareProvider).where(HealthcareProvider.provider_id == invoice.provider_id))
    provider = prov_result.scalars().first()
    provider_name = provider.name_en if provider else "Healthcare Provider"

    user_result = await db.execute(select(User).where(User.id == recipient_id))
    recipient_user = user_result.scalars().first()
    recipient_name = recipient_user.email if recipient_user else f"user:{recipient_id}"

    # --- Compliance: MUST NOT be bypassed, NO urgent bypass ---
    # Screen recipient (and provider as sender-side proxy) — compliance gate
    screened = compliance.screen_transaction(provider_name, recipient_name)
    overall = screened.get("ofac_match_status")
    if overall == "BLOCKED":
        raise ComplianceBlocked(f"Compliance BLOCKED: {screened}")
    if overall == "FUZZY_MATCH_REVIEW":
        raise ComplianceBlocked(f"Compliance requires review: {screened}")

    # --- Routing scorer: delegate for route ranking (simulated) ---
    amount_float = float(invoice.amount)
    routes = routing_scorer.score_routes(amount_float, payout_method, corridor_code=corridor)
    # We do not need to pick best for simulated payment, but the call proves delegation
    # Optionally log best route; simulated execution does not move real funds
    best_route = next((r for r in routes if r.get("is_best")), routes[0] if routes else None)

    # Simulated execute: set paid_at and payment_ref
    invoice.paid_at = _now()
    invoice.payment_ref = f"HC-PAY-{uuid.uuid4().hex[:12].upper()}"
    await db.commit()
    await db.refresh(invoice)
    return invoice
