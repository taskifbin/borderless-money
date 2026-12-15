"""Insurance Referral models — PostgreSQL / SQLite via Async SQLAlchemy 2.0.

xPay is a facilitator only — it never underwrites, never adjudicates claims.
Licensing is verified at read time (LICENSED + active + license_source_url).
A policy is not "insured" until the partner returns a policy_number.

Tables:
  insurance_partners  — licensed insurer/broker partners
  insurance_products  — product catalogue per partner/category
  insurance_policies  — per-user purchase records (PENDING_PAYMENT -> ACTIVE)
  claim_referrals     — claim intent forwarded to partner (never adjudicated)
"""
import datetime
import uuid
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


# Enumerations as string constants (DB stores String, app validates via code)
class InsuranceCategory:
    TRAVEL = "TRAVEL"
    ACCIDENT = "ACCIDENT"
    EMERGENCY_MEDICAL = "EMERGENCY_MEDICAL"
    REMITTANCE_DELIVERY = "REMITTANCE_DELIVERY"
    TERM_LIFE = "TERM_LIFE"
    ALL = [TRAVEL, ACCIDENT, EMERGENCY_MEDICAL, REMITTANCE_DELIVERY, TERM_LIFE]


class PartnerLicenseStatus:
    LICENSED = "LICENSED"
    PENDING = "PENDING"
    REVOKED = "REVOKED"
    ALL = [LICENSED, PENDING, REVOKED]


class PolicyStatus:
    QUOTED = "QUOTED"
    PENDING_PAYMENT = "PENDING_PAYMENT"
    ACTIVE = "ACTIVE"
    LAPSED = "LAPSED"
    CANCELLED = "CANCELLED"
    CLAIMED = "CLAIMED"
    ALL = [QUOTED, PENDING_PAYMENT, ACTIVE, LAPSED, CANCELLED, CLAIMED]


class ClaimReferralStatus:
    REFERRED = "REFERRED"
    PARTNER_RECEIVED = "PARTNER_RECEIVED"
    ALL = [REFERRED, PARTNER_RECEIVED]


class InsurancePartner(Base):
    __tablename__ = "insurance_partners"
    __table_args__ = (
        CheckConstraint(
            "(license_status != 'LICENSED') OR (license_source_url IS NOT NULL)",
            name="ck_partner_licensed_url",
        ),
    )

    partner_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name_en: Mapped[str] = mapped_column(String(200), nullable=False)
    name_bn: Mapped[str | None] = mapped_column(String(200), nullable=True)
    license_status: Mapped[str] = mapped_column(String(20), nullable=False, default=PartnerLicenseStatus.LICENSED)
    license_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    regulator: Mapped[str | None] = mapped_column(String(120), nullable=True)
    license_source_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    api_endpoint: Mapped[str | None] = mapped_column(String(512), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        nullable=False,
    )

    products: Mapped[list["InsuranceProduct"]] = relationship(back_populates="partner", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<InsurancePartner {self.partner_id} {self.name_en} {self.license_status}>"


class InsuranceProduct(Base):
    __tablename__ = "insurance_products"

    product_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    partner_id: Mapped[str] = mapped_column(String(36), ForeignKey("insurance_partners.partner_id", ondelete="CASCADE"), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    name_en: Mapped[str] = mapped_column(String(200), nullable=False)
    name_bn: Mapped[str | None] = mapped_column(String(200), nullable=True)
    premium_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    premium_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="BDT")
    coverage_summary_en: Mapped[str] = mapped_column(String(200), nullable=False)
    coverage_summary_bn: Mapped[str | None] = mapped_column(String(200), nullable=True)
    exclusions_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    exclusions_bn: Mapped[str | None] = mapped_column(Text, nullable=True)
    eligibility_rules: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        nullable=False,
    )

    partner: Mapped["InsurancePartner"] = relationship(back_populates="products")

    def __repr__(self) -> str:
        return f"<InsuranceProduct {self.product_id} {self.category} {self.premium_amount}>"


class InsurancePolicy(Base):
    __tablename__ = "insurance_policies"

    policy_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[str] = mapped_column(String(36), ForeignKey("insurance_products.product_id"), nullable=False, index=True)
    policy_number: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=PolicyStatus.PENDING_PAYMENT)
    premium_paid_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    premium_payment_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    partner_confirmed_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        onupdate=lambda: datetime.datetime.now(datetime.timezone.utc),
        nullable=False,
    )

    product: Mapped["InsuranceProduct"] = relationship()
    # user relationship omitted to avoid circular import

    def __repr__(self) -> str:
        return f"<InsurancePolicy {self.policy_id} {self.status}>"


class ClaimReferral(Base):
    __tablename__ = "claim_referrals"

    claim_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    policy_id: Mapped[str] = mapped_column(String(36), ForeignKey("insurance_policies.policy_id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    documents: Mapped[list | None] = mapped_column(JSON, nullable=True)
    partner_claim_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=ClaimReferralStatus.REFERRED)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        nullable=False,
    )

    policy: Mapped["InsurancePolicy"] = relationship()

    def __repr__(self) -> str:
        return f"<ClaimReferral {self.claim_id} {self.status}>"
