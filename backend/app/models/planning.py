"""Family Financial Planning models — PostgreSQL via Async SQLAlchemy 2.0.

Design: deterministic Decimal for all money fields (Numeric), UUID PKs, FKs to users.
Consent-driven: sender cannot see expense detail unless consent_status==ACTIVE.
"""
import datetime
import uuid
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class FinancialPlan(Base):
    __tablename__ = "financial_plans"

    plan_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    corridor_id: Mapped[str] = mapped_column(String(64), nullable=False, default="uae_bd")
    sender_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    recipient_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    recipient_email: Mapped[str | None] = mapped_column(String(255), nullable=True)  # invite email when user not yet registered
    monthly_expected_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="BDT")
    consent_status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")  # PENDING|ACTIVE|REVOKED
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), onupdate=lambda: datetime.datetime.now(datetime.timezone.utc))

    categories: Mapped[list["BudgetCategory"]] = relationship(back_populates="plan", cascade="all, delete-orphan")
    expenses: Mapped[list["ExpenseRecord"]] = relationship(back_populates="plan", cascade="all, delete-orphan")
    consents: Mapped[list["PlanConsent"]] = relationship(back_populates="plan", cascade="all, delete-orphan")
    notifications: Mapped[list["PlanNotification"]] = relationship(back_populates="plan", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<FinancialPlan {self.plan_id} {self.consent_status}>"


class BudgetCategory(Base):
    __tablename__ = "budget_categories"

    category_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    plan_id: Mapped[str] = mapped_column(String(36), ForeignKey("financial_plans.plan_id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    allocated_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    allocated_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    plan: Mapped["FinancialPlan"] = relationship(back_populates="categories")
    expenses: Mapped[list["ExpenseRecord"]] = relationship(back_populates="category")

    def __repr__(self) -> str:
        return f"<BudgetCategory {self.name} {self.allocated_percentage}%>"


class ExpenseRecord(Base):
    __tablename__ = "expense_records"

    expense_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    plan_id: Mapped[str] = mapped_column(String(36), ForeignKey("financial_plans.plan_id", ondelete="CASCADE"), nullable=False, index=True)
    category_id: Mapped[str] = mapped_column(String(36), ForeignKey("budget_categories.category_id"), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    receipt_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    recorded_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc))

    plan: Mapped["FinancialPlan"] = relationship(back_populates="expenses")
    category: Mapped["BudgetCategory"] = relationship(back_populates="expenses")

    def __repr__(self) -> str:
        return f"<ExpenseRecord {self.expense_id} {self.amount}>"


class PlanConsent(Base):
    __tablename__ = "plan_consents"

    consent_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    plan_id: Mapped[str] = mapped_column(String(36), ForeignKey("financial_plans.plan_id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # SENDER|RECIPIENT
    action: Mapped[str] = mapped_column(String(20), nullable=False)  # GRANTED|REVOKED
    timestamp: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc))

    plan: Mapped["FinancialPlan"] = relationship(back_populates="consents")


class PlanNotification(Base):
    __tablename__ = "plan_notifications"

    notification_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    plan_id: Mapped[str] = mapped_column(String(36), ForeignKey("financial_plans.plan_id", ondelete="CASCADE"), nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(32), nullable=False)  # LOW_BALANCE|UPCOMING_EXPENSE
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc))

    plan: Mapped["FinancialPlan"] = relationship(back_populates="notifications")


class RecurringExpense(Base):
    __tablename__ = "recurring_expenses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    plan_id: Mapped[str] = mapped_column(String(36), ForeignKey("financial_plans.plan_id", ondelete="CASCADE"), nullable=False, index=True)
    category_id: Mapped[str] = mapped_column(String(36), ForeignKey("budget_categories.category_id"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    due_day: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-28
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc))

    plan: Mapped["FinancialPlan"] = relationship()
