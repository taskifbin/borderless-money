"""SavingsPlan model — async SQLAlchemy 2.0 Mapped syntax.

Persists both planned monthly DPS goal records (`status="PLANNED"`) and
opened DPS accounts (`status="OPENED"` / `"REVIEW_PENDING"`).
All financial calculations run in deterministic `Decimal` (app/services/savings.py)
before persistence — DB is storage only.
"""

import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class SavingsPlan(Base):
    __tablename__ = "savings_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    corridor: Mapped[str] = mapped_column(String(32), default="uae_bd", nullable=False)
    source_currency: Mapped[str] = mapped_column(String(8), default="AED", nullable=False)
    monthly_remittance_source: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    monthly_dps_bdt: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    tenure_months: Mapped[int] = mapped_column(Integer, nullable=False)
    tier_id: Mapped[str] = mapped_column(String(64), default="bank_formal_dps", nullable=False)
    recommended_tier: Mapped[str] = mapped_column(String(120), nullable=False)
    projected_maturity_bdt: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    incentive_boost_bdt: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PLANNED", nullable=False)
    account_ref: Mapped[str | None] = mapped_column(String(48), unique=True, index=True, nullable=True)
    account_holder_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    nominee_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    nominee_relation: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payout_account: Mapped[str | None] = mapped_column(String(120), nullable=True)
    auto_fund_from_remittance: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    compliance_status: Mapped[str] = mapped_column(String(32), default="CLEAR", nullable=False)
    opened_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<SavingsPlan id={self.id} user={self.user_email} status={self.status} ref={self.account_ref}>"
