"""Invoice tracker — consent-scoped visibility, audit.

- create_invoice defaults RECIPIENT_ONLY
- update_consent_scope only recipient can change
- sender_view enforces consent (RECIPIENT_ONLY -> visible False, SENDER_SUMMARY -> amount+provider_name+paid_at only, SENDER_FULL -> full), logs to consent_audit
"""
import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.healthcare import HealthcareConsentAudit, HealthcareInvoice, HealthcareProvider
from app.models.user import User
from app.services.healthcare.schemas import ConsentScope
from app.services.money import D, quantize


class InvoiceNotFound(Exception):
    pass


class NotAuthorized(Exception):
    pass


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


async def create_invoice(
    db: AsyncSession,
    *,
    provider_id: str,
    recipient_id: int,
    amount,
    currency: str = "BDT",
    quote_id: str | None = None,
    document_url: str | None = None,
    consent_scope: str = ConsentScope.RECIPIENT_ONLY.value,
) -> HealthcareInvoice:
    # validate consent_scope
    try:
        ConsentScope(consent_scope)
    except ValueError as e:
        raise ValueError(f"Invalid consent_scope: {consent_scope}") from e

    amt = D(amount)
    if amt <= 0:
        raise ValueError("amount must be > 0")
    amt_q = quantize(amt, "BDT")
    currency = (currency or "BDT").upper()
    if currency != "BDT":
        raise ValueError("currency must be BDT")

    # verify provider exists (any status? but must be valid)
    result = await db.execute(select(HealthcareProvider).where(HealthcareProvider.provider_id == provider_id))
    provider = result.scalars().first()
    if not provider:
        raise ValueError(f"Provider {provider_id} not found")

    invoice = HealthcareInvoice(
        quote_id=quote_id,
        provider_id=provider_id,
        recipient_id=recipient_id,
        amount=amt_q,
        currency=currency,
        document_url=document_url,
        consent_scope=consent_scope,
    )
    db.add(invoice)
    await db.commit()
    await db.refresh(invoice)
    return invoice


async def get_invoice(db: AsyncSession, invoice_id: str) -> HealthcareInvoice:
    result = await db.execute(select(HealthcareInvoice).where(HealthcareInvoice.invoice_id == invoice_id))
    inv = result.scalars().first()
    if not inv:
        raise InvoiceNotFound(f"Invoice {invoice_id} not found")
    return inv


async def update_consent_scope(
    db: AsyncSession,
    invoice_id: str,
    *,
    recipient_id: int,
    new_scope: str,
    ip: str | None = None,
) -> HealthcareInvoice:
    """Only recipient can change consent scope. Logs to consent_audit."""
    try:
        ConsentScope(new_scope)
    except ValueError as e:
        raise ValueError(f"Invalid consent_scope: {new_scope}") from e

    invoice = await get_invoice(db, invoice_id)
    if invoice.recipient_id != recipient_id:
        raise NotAuthorized("Only the recipient can change consent scope")

    from_scope = invoice.consent_scope
    if from_scope == new_scope:
        return invoice

    invoice.consent_scope = new_scope
    audit = HealthcareConsentAudit(
        invoice_id=invoice.invoice_id,
        changed_by=recipient_id,
        from_scope=from_scope,
        to_scope=new_scope,
        timestamp=_now(),
        ip=ip,
    )
    db.add(audit)
    await db.commit()
    await db.refresh(invoice)
    return invoice


async def sender_view(
    db: AsyncSession,
    invoice_id: str,
    *,
    sender_id: int,
) -> dict:
    """Enforces consent for sender view.

    RECIPIENT_ONLY -> visible False
    SENDER_SUMMARY -> amount+provider_name+paid_at only
    SENDER_FULL -> full
    """
    invoice = await get_invoice(db, invoice_id)
    scope = invoice.consent_scope

    # Fetch provider name
    prov_result = await db.execute(select(HealthcareProvider).where(HealthcareProvider.provider_id == invoice.provider_id))
    provider = prov_result.scalars().first()
    provider_name = provider.name_en if provider else invoice.provider_id

    if scope == ConsentScope.RECIPIENT_ONLY.value:
        return {"visible": False, "consent_scope": scope, "invoice_id": invoice.invoice_id}

    if scope == ConsentScope.SENDER_SUMMARY.value:
        return {
            "visible": True,
            "consent_scope": scope,
            "invoice_id": invoice.invoice_id,
            "provider_name": provider_name,
            "amount": float(invoice.amount),
            "amount_exact": str(invoice.amount),
            "currency": invoice.currency,
            "paid_at": invoice.paid_at.isoformat() if invoice.paid_at else None,
            "payment_ref": invoice.payment_ref,
        }

    # SENDER_FULL
    return {
        "visible": True,
        "consent_scope": scope,
        "invoice_id": invoice.invoice_id,
        "quote_id": invoice.quote_id,
        "provider_id": invoice.provider_id,
        "provider_name": provider_name,
        "recipient_id": invoice.recipient_id,
        "amount": float(invoice.amount),
        "amount_exact": str(invoice.amount),
        "currency": invoice.currency,
        "document_url": invoice.document_url,
        "paid_at": invoice.paid_at.isoformat() if invoice.paid_at else None,
        "payment_ref": invoice.payment_ref,
        "created_at": invoice.created_at.isoformat() if invoice.created_at else None,
    }


async def recipient_view(db: AsyncSession, invoice_id: str, *, recipient_id: int) -> dict:
    """Recipient always sees full invoice."""
    invoice = await get_invoice(db, invoice_id)
    if invoice.recipient_id != recipient_id:
        raise NotAuthorized("Not the recipient of this invoice")
    prov_result = await db.execute(select(HealthcareProvider).where(HealthcareProvider.provider_id == invoice.provider_id))
    provider = prov_result.scalars().first()
    provider_name = provider.name_en if provider else invoice.provider_id
    return {
        "visible": True,
        "invoice_id": invoice.invoice_id,
        "quote_id": invoice.quote_id,
        "provider_id": invoice.provider_id,
        "provider_name": provider_name,
        "recipient_id": invoice.recipient_id,
        "amount": float(invoice.amount),
        "amount_exact": str(invoice.amount),
        "currency": invoice.currency,
        "document_url": invoice.document_url,
        "consent_scope": invoice.consent_scope,
        "paid_at": invoice.paid_at.isoformat() if invoice.paid_at else None,
        "payment_ref": invoice.payment_ref,
        "created_at": invoice.created_at.isoformat() if invoice.created_at else None,
    }
