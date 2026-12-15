"""Emergency notifier — opt-in, minimal one-way message.

- register_emergency_opt_in (recipient opts in, sender must be valid)
- notify_emergency checks opt_in, minimal message amount+provider name, one-way.
"""
import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.healthcare import HealthcareEmergencyAlert, HealthcareEmergencyOptIn, HealthcareInvoice, HealthcareProvider
from app.models.user import User


class OptInRequired(Exception):
    pass


class NotFound(Exception):
    pass


class NotAuthorized(Exception):
    pass


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


async def register_emergency_opt_in(
    db: AsyncSession,
    *,
    recipient_id: int,
    sender_id: int,
) -> HealthcareEmergencyOptIn:
    """Recipient opts in to allow sender to receive emergency notifications.

    Sender must be a valid user.
    """
    # Validate users exist
    r_result = await db.execute(select(User).where(User.id == recipient_id))
    if not r_result.scalars().first():
        raise NotFound(f"Recipient user {recipient_id} not found")
    s_result = await db.execute(select(User).where(User.id == sender_id))
    if not s_result.scalars().first():
        raise NotFound(f"Sender user {sender_id} not found")

    # Check existing opt-in
    existing = await db.execute(
        select(HealthcareEmergencyOptIn).where(
            HealthcareEmergencyOptIn.recipient_id == recipient_id,
            HealthcareEmergencyOptIn.sender_id == sender_id,
        )
    )
    opt_in = existing.scalars().first()
    if opt_in:
        # refresh timestamp
        opt_in.opt_in_recorded_at = _now()
        await db.commit()
        await db.refresh(opt_in)
        return opt_in

    opt_in = HealthcareEmergencyOptIn(
        recipient_id=recipient_id,
        sender_id=sender_id,
        opt_in_recorded_at=_now(),
    )
    db.add(opt_in)
    await db.commit()
    await db.refresh(opt_in)
    return opt_in


async def _has_opt_in(db: AsyncSession, recipient_id: int, sender_id: int) -> HealthcareEmergencyOptIn | None:
    result = await db.execute(
        select(HealthcareEmergencyOptIn).where(
            HealthcareEmergencyOptIn.recipient_id == recipient_id,
            HealthcareEmergencyOptIn.sender_id == sender_id,
        )
    )
    return result.scalars().first()


async def notify_emergency(
    db: AsyncSession,
    *,
    invoice_id: str,
    recipient_id: int,
    sender_id: int,
    channel: str = "sms",
) -> HealthcareEmergencyAlert:
    """Notify sender of emergency payment need.

    Checks opt_in; minimal message (amount + provider name); one-way (sender cannot trigger further messages via this path).
    """
    # Must have opt-in
    opt_in = await _has_opt_in(db, recipient_id, sender_id)
    if not opt_in:
        raise OptInRequired("Emergency opt-in required before notification")

    # Validate invoice belongs to recipient
    inv_result = await db.execute(select(HealthcareInvoice).where(HealthcareInvoice.invoice_id == invoice_id))
    invoice = inv_result.scalars().first()
    if not invoice:
        raise NotFound(f"Invoice {invoice_id} not found")
    if invoice.recipient_id != recipient_id:
        raise NotAuthorized("Invoice does not belong to recipient")

    # Fetch provider name for minimal message
    prov_result = await db.execute(select(HealthcareProvider).where(HealthcareProvider.provider_id == invoice.provider_id))
    provider = prov_result.scalars().first()
    provider_name = provider.name_en if provider else "Healthcare Provider"

    amount_str = str(invoice.amount)
    message_en = f"Emergency healthcare payment: {amount_str} BDT for {provider_name}."
    message_bn = f"জরুরি স্বাস্থ্য পেমেন্ট: {provider_name} এর জন্য {amount_str} BDT।"

    alert = HealthcareEmergencyAlert(
        invoice_id=invoice.invoice_id,
        recipient_id=recipient_id,
        sender_id=sender_id,
        opt_in_recorded_at=opt_in.opt_in_recorded_at,
        notified_at=_now(),
        channel=channel,
        message_en=message_en,
        message_bn=message_bn,
    )
    db.add(alert)
    await db.commit()
    await db.refresh(alert)
    return alert
