import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Integer, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db.database import Base

def _uuid(): return str(uuid.uuid4())

class ProtectionPointsLedger(Base):
    __tablename__ = "protection_points_ledger"
    __table_args__ = (UniqueConstraint("transfer_id", "source", name="uq_ledger_transfer_source"),)
    ledger_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(20), nullable=False)  # TRANSFER or SAVINGS
    transfer_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    amount_basis: Mapped[str | None] = mapped_column(String(20), nullable=True)
    points: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

class UserProtectionStatus(Base):
    __tablename__ = "user_protection_status"
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), primary_key=True)
    lifetime_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_tier: Mapped[str | None] = mapped_column(String(20), nullable=True)
    tier_unlocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

class XpayBenefitPolicy(Base):
    __tablename__ = "xpay_benefit_policies"
    benefit_policy_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    tier_id: Mapped[str] = mapped_column(String(20), nullable=False)
    policy_number: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    coverage_summary_en: Mapped[str | None] = mapped_column(String(500), nullable=True)
    coverage_summary_bn: Mapped[str | None] = mapped_column(String(500), nullable=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="EARNED_BY_XPAY")

class HealthVoucher(Base):
    __tablename__ = "health_vouchers"
    voucher_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    tier_id: Mapped[str] = mapped_column(String(20), nullable=False)
    amount_bdt: Mapped[str] = mapped_column(String(20), nullable=False)
    code: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    redeemable_at: Mapped[str] = mapped_column(String(50), nullable=False, default="VERIFIED_PROVIDERS")
