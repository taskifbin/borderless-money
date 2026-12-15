"""Quote manager — 24h TTL, Decimal HALF_UP, no LLM.

- issue_quote checks provider VERIFIED
- amount > 0 Decimal, quantized BDT
- expires_at now+24h
- idempotency_key derive
- accept_quote only recipient, status ISSUED and not expired, does NOT trigger payment
"""
import datetime
import hashlib
import uuid
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.healthcare import HealthcareQuote
from app.services.healthcare.provider_registry import get_provider
from app.services.healthcare.schemas import QUOTE_TTL_HOURS, QuoteStatus, SERVICE_DESCRIPTION_MAX_LEN
from app.services.money import D, quantize


class QuoteNotFound(Exception):
    pass


class QuoteExpired(Exception):
    pass


class QuoteInvalidStatus(Exception):
    pass


class NotAuthorized(Exception):
    pass


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _derive_idempotency_key(provider_id: str, recipient_id: int, amount_str: str, service_description: str) -> str:
    raw = f"{provider_id}:{recipient_id}:{amount_str}:{service_description[:SERVICE_DESCRIPTION_MAX_LEN]}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


async def issue_quote(
    db: AsyncSession,
    *,
    provider_id: str,
    recipient_id: int,
    service_description: str,
    amount,
    currency: str = "BDT",
    idempotency_key: str | None = None,
) -> HealthcareQuote:
    # Validate provider VERIFIED
    provider = await get_provider(db, provider_id)

    # Validate amount Decimal HALF_UP, >0
    amt = D(amount)
    if amt <= 0:
        raise ValueError("amount must be > 0")
    amt_q = quantize(amt, "BDT")

    # service_description capped 200
    desc = (service_description or "").strip()
    if not desc:
        raise ValueError("service_description is required")
    if len(desc) > SERVICE_DESCRIPTION_MAX_LEN:
        desc = desc[:SERVICE_DESCRIPTION_MAX_LEN]

    currency = (currency or "BDT").upper()
    if currency != "BDT":
        raise ValueError("currency must be BDT")

    now = _now()
    expires_at = now + datetime.timedelta(hours=QUOTE_TTL_HOURS)

    # idempotency_key derive if not provided
    if not idempotency_key:
        idempotency_key = _derive_idempotency_key(provider_id, recipient_id, str(amt_q), desc)
    else:
        idempotency_key = idempotency_key.strip()[:255]

    # Check existing with same idempotency_key
    result = await db.execute(select(HealthcareQuote).where(HealthcareQuote.idempotency_key == idempotency_key))
    existing = result.scalars().first()
    if existing:
        return existing

    quote = HealthcareQuote(
        provider_id=provider.provider_id,
        recipient_id=recipient_id,
        service_description=desc,
        amount=amt_q,
        currency=currency,
        status=QuoteStatus.ISSUED.value,
        issued_at=now,
        expires_at=expires_at,
        idempotency_key=idempotency_key,
    )
    db.add(quote)
    await db.commit()
    await db.refresh(quote)
    return quote


async def get_quote(db: AsyncSession, quote_id: str) -> HealthcareQuote:
    result = await db.execute(select(HealthcareQuote).where(HealthcareQuote.quote_id == quote_id))
    q = result.scalars().first()
    if not q:
        raise QuoteNotFound(f"Quote {quote_id} not found")
    return q


async def accept_quote(
    db: AsyncSession,
    quote_id: str,
    *,
    recipient_id: int,
) -> HealthcareQuote:
    """Only recipient can accept, status must be ISSUED and not expired. Does NOT trigger payment."""
    quote = await get_quote(db, quote_id)
    if quote.recipient_id != recipient_id:
        raise NotAuthorized("Only the recipient can accept this quote")
    if quote.status != QuoteStatus.ISSUED.value:
        raise QuoteInvalidStatus(f"Quote status is {quote.status}, expected ISSUED")
    now = _now()
    # ensure timezone aware comparison
    exp = quote.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=datetime.timezone.utc)
    if now >= exp:
        # mark expired
        quote.status = QuoteStatus.EXPIRED.value
        await db.commit()
        await db.refresh(quote)
        raise QuoteExpired("Quote has expired")
    quote.status = QuoteStatus.ACCEPTED.value
    await db.commit()
    await db.refresh(quote)
    return quote


async def expire_stale_quotes(db: AsyncSession) -> int:
    """Utility: mark ISSUED quotes past expiry as EXPIRED. Returns count."""
    now = _now()
    result = await db.execute(select(HealthcareQuote).where(HealthcareQuote.status == QuoteStatus.ISSUED.value, HealthcareQuote.expires_at < now))
    stale = result.scalars().all()
    for q in stale:
        q.status = QuoteStatus.EXPIRED.value
    if stale:
        await db.commit()
    return len(stale)
