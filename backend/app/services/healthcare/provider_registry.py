"""Provider registry — verified providers only.

No LLM, no medical diagnosis strings.
"""
import datetime
import hashlib

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.healthcare import HealthcareProvider
from app.services.healthcare.schemas import ProviderType, VerificationStatus


class ProviderNotFound(Exception):
    pass


class ProviderNotVerified(Exception):
    pass


class VerificationSourceRequired(Exception):
    pass


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


async def list_verified_providers(
    db: AsyncSession,
    *,
    provider_type: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[HealthcareProvider]:
    """Return only VERIFIED and active providers."""
    q = select(HealthcareProvider).where(
        HealthcareProvider.verification_status == VerificationStatus.VERIFIED.value,
        HealthcareProvider.active.is_(True),
    )
    if provider_type:
        # validate enum
        try:
            ProviderType(provider_type)
        except ValueError as e:
            raise ValueError(f"Invalid provider_type: {provider_type}") from e
        q = q.where(HealthcareProvider.type == provider_type)
    q = q.order_by(HealthcareProvider.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(q)
    return list(result.scalars().all())


async def get_provider(db: AsyncSession, provider_id: str) -> HealthcareProvider:
    """Fetch provider; raises ProviderNotVerified if not VERIFIED."""
    result = await db.execute(select(HealthcareProvider).where(HealthcareProvider.provider_id == provider_id))
    provider = result.scalars().first()
    if not provider:
        raise ProviderNotFound(f"Provider {provider_id} not found")
    if provider.verification_status != VerificationStatus.VERIFIED.value:
        raise ProviderNotVerified(f"Provider {provider_id} is not VERIFIED (status={provider.verification_status})")
    return provider


async def get_provider_any_status(db: AsyncSession, provider_id: str) -> HealthcareProvider:
    """Fetch provider regardless of verification status (internal / admin)."""
    result = await db.execute(select(HealthcareProvider).where(HealthcareProvider.provider_id == provider_id))
    provider = result.scalars().first()
    if not provider:
        raise ProviderNotFound(f"Provider {provider_id} not found")
    return provider


async def verify_provider_admin(
    db: AsyncSession,
    provider_id: str,
    *,
    verification_source_url: str | None,
    verified_by: int | None = None,
    status: str = VerificationStatus.VERIFIED.value,
) -> HealthcareProvider:
    """Admin verification: requires source_url when setting VERIFIED."""
    if status == VerificationStatus.VERIFIED.value and not (verification_source_url or "").strip():
        raise VerificationSourceRequired("verification_source_url is required when VERIFIED")
    result = await db.execute(select(HealthcareProvider).where(HealthcareProvider.provider_id == provider_id))
    provider = result.scalars().first()
    if not provider:
        raise ProviderNotFound(f"Provider {provider_id} not found")
    provider.verification_status = status
    if status == VerificationStatus.VERIFIED.value:
        provider.verification_source_url = verification_source_url.strip()  # type: ignore
        provider.verified_at = _now()
        provider.verified_by = verified_by
    else:
        # For PENDING/REVOKED clear or keep source? keep if provided
        if verification_source_url:
            provider.verification_source_url = verification_source_url.strip()
        if status == VerificationStatus.REVOKED.value:
            # retain verified_at for audit but mark revoked
            pass
    await db.commit()
    await db.refresh(provider)
    return provider


async def create_provider(
    db: AsyncSession,
    *,
    name_en: str,
    name_bn: str | None = None,
    type: str = ProviderType.CLINIC.value,
    verification_status: str = VerificationStatus.PENDING.value,
    verification_source_url: str | None = None,
    address: str | None = None,
    phone: str | None = None,
    geo_lat: float | None = None,
    geo_lng: float | None = None,
    payment_methods: list | None = None,
    active: bool = True,
) -> HealthcareProvider:
    """Helper for seeding / admin creation. Validates enums."""
    try:
        ProviderType(type)
    except ValueError as e:
        raise ValueError(f"Invalid provider type: {type}") from e
    try:
        VerificationStatus(verification_status)
    except ValueError as e:
        raise ValueError(f"Invalid verification status: {verification_status}") from e
    if verification_status == VerificationStatus.VERIFIED.value and not (verification_source_url or "").strip():
        raise VerificationSourceRequired("verification_source_url required when VERIFIED")
    provider = HealthcareProvider(
        name_en=name_en.strip(),
        name_bn=name_bn.strip() if name_bn else None,
        type=type,
        verification_status=verification_status,
        verification_source_url=verification_source_url.strip() if verification_source_url else None,
        verified_at=_now() if verification_status == VerificationStatus.VERIFIED.value else None,
        address=address,
        phone=phone,
        geo_lat=geo_lat,
        geo_lng=geo_lng,
        payment_methods=payment_methods,
        active=active,
    )
    db.add(provider)
    await db.commit()
    await db.refresh(provider)
    return provider
