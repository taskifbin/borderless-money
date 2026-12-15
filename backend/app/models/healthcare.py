"""Healthcare Payment & Emergency Support models — PostgreSQL via Async SQLAlchemy 2.0.

Deterministic Decimal for money fields, UUID PKs, FKs to users.
No business logic here — DB is storage only.
"""
import datetime
import uuid
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class HealthcareProvider(Base):
    __tablename__ = "healthcare_providers"

    provider_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name_en: Mapped[str] = mapped_column(String(255), nullable=False)
    name_bn: Mapped[str | None] = mapped_column(String(255), nullable=True)
    type: Mapped[str] = mapped_column(String(32), nullable=False)  # ProviderType
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")
    verification_source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    geo_lat: Mapped[float | None] = mapped_column(nullable=True)  # simple geo
    geo_lng: Mapped[float | None] = mapped_column(nullable=True)
    payment_methods: Mapped[list | None] = mapped_column(JSON, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc))

    def __repr__(self) -> str:
        return f"<HealthcareProvider {self.provider_id} {self.name_en} {self.verification_status}>"


class HealthcareQuote(Base):
    __tablename__ = "healthcare_quotes"

    quote_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    provider_id: Mapped[str] = mapped_column(String(36), ForeignKey("healthcare_providers.provider_id"), nullable=False, index=True)
    recipient_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    service_description: Mapped[str] = mapped_column(String(200), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="BDT")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ISSUED")
    issued_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc))
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(255), unique=True, index=True, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc))


class HealthcareInvoice(Base):
    __tablename__ = "healthcare_invoices"

    invoice_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    quote_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("healthcare_quotes.quote_id"), nullable=True, index=True)
    provider_id: Mapped[str] = mapped_column(String(36), ForeignKey("healthcare_providers.provider_id"), nullable=False, index=True)
    recipient_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="BDT")
    document_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    consent_scope: Mapped[str] = mapped_column(String(20), nullable=False, default="RECIPIENT_ONLY")
    paid_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payment_ref: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc))


class HealthcareEmergencyOptIn(Base):
    """Opt-in record: recipient opts in to allow sender emergency notifications."""
    __tablename__ = "healthcare_emergency_opt_ins"

    opt_in_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    recipient_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    sender_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    opt_in_recorded_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc))


class HealthcareEmergencyAlert(Base):
    __tablename__ = "healthcare_emergency_alerts"

    alert_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("healthcare_invoices.invoice_id"), nullable=False, index=True)
    recipient_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    sender_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    opt_in_recorded_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notified_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    channel: Mapped[str | None] = mapped_column(String(32), nullable=True)
    message_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    message_bn: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc))


class HealthcareConsentAudit(Base):
    __tablename__ = "healthcare_consent_audit"

    audit_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("healthcare_invoices.invoice_id"), nullable=False, index=True)
    changed_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    from_scope: Mapped[str] = mapped_column(String(20), nullable=False)
    to_scope: Mapped[str] = mapped_column(String(20), nullable=False)
    timestamp: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc))
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
