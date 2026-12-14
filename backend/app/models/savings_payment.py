"""Simulated DPS installment payment records."""

import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class DpsInstallmentPayment(Base):
    __tablename__ = "dps_installment_payments"
    __table_args__ = (
        UniqueConstraint(
            "plan_id",
            "installment_number",
            name="uq_dps_payment_plan_installment",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("savings_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    installment_number: Mapped[int] = mapped_column(Integer, nullable=False)
    amount_bdt: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payment_ref: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    paid_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        nullable=False,
    )

