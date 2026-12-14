"""family financial planning & remittance allocation (consent-driven)

Revision ID: 003
Revises: 002
Create Date: 2026-12-14

Tables: financial_plans, budget_categories, expense_records,
        plan_consents, plan_notifications, recurring_expenses.
All money Numeric(12,2) with Decimal; UUID PKs String(36).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "financial_plans",
        sa.Column("plan_id", sa.String(length=36), nullable=False),
        sa.Column("corridor_id", sa.String(length=64), nullable=False),
        sa.Column("sender_id", sa.Integer(), nullable=False),
        sa.Column("recipient_id", sa.Integer(), nullable=False),
        sa.Column("monthly_expected_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("consent_status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["recipient_id"], ["users.id"], ),
        sa.ForeignKeyConstraint(["sender_id"], ["users.id"], ),
        sa.PrimaryKeyConstraint("plan_id"),
    )
    op.create_table(
        "budget_categories",
        sa.Column("category_id", sa.String(length=36), nullable=False),
        sa.Column("plan_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("allocated_percentage", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("allocated_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.ForeignKeyConstraint(["plan_id"], ["financial_plans.plan_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("category_id"),
    )
    op.create_index(op.f("ix_budget_categories_plan_id"), "budget_categories", ["plan_id"], unique=False)
    op.create_table(
        "expense_records",
        sa.Column("expense_id", sa.String(length=36), nullable=False),
        sa.Column("plan_id", sa.String(length=36), nullable=False),
        sa.Column("category_id", sa.String(length=36), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("receipt_url", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Integer(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["category_id"], ["budget_categories.category_id"], ),
        sa.ForeignKeyConstraint(["plan_id"], ["financial_plans.plan_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["recorded_by"], ["users.id"], ),
        sa.PrimaryKeyConstraint("expense_id"),
    )
    op.create_index(op.f("ix_expense_records_category_id"), "expense_records", ["category_id"], unique=False)
    op.create_index(op.f("ix_expense_records_plan_id"), "expense_records", ["plan_id"], unique=False)
    op.create_table(
        "plan_consents",
        sa.Column("consent_id", sa.String(length=36), nullable=False),
        sa.Column("plan_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["plan_id"], ["financial_plans.plan_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ),
        sa.PrimaryKeyConstraint("consent_id"),
    )
    op.create_index(op.f("ix_plan_consents_plan_id"), "plan_consents", ["plan_id"], unique=False)
    op.create_table(
        "plan_notifications",
        sa.Column("notification_id", sa.String(length=36), nullable=False),
        sa.Column("plan_id", sa.String(length=36), nullable=False),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["plan_id"], ["financial_plans.plan_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("notification_id"),
    )
    op.create_index(op.f("ix_plan_notifications_plan_id"), "plan_notifications", ["plan_id"], unique=False)
    op.create_table(
        "recurring_expenses",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("plan_id", sa.String(length=36), nullable=False),
        sa.Column("category_id", sa.String(length=36), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("due_day", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["category_id"], ["budget_categories.category_id"], ),
        sa.ForeignKeyConstraint(["plan_id"], ["financial_plans.plan_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_recurring_expenses_plan_id"), "recurring_expenses", ["plan_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_recurring_expenses_plan_id"), table_name="recurring_expenses")
    op.drop_table("recurring_expenses")
    op.drop_index(op.f("ix_plan_notifications_plan_id"), table_name="plan_notifications")
    op.drop_table("plan_notifications")
    op.drop_index(op.f("ix_plan_consents_plan_id"), table_name="plan_consents")
    op.drop_table("plan_consents")
    op.drop_index(op.f("ix_expense_records_plan_id"), table_name="expense_records")
    op.drop_index(op.f("ix_expense_records_category_id"), table_name="expense_records")
    op.drop_table("expense_records")
    op.drop_index(op.f("ix_budget_categories_plan_id"), table_name="budget_categories")
    op.drop_table("budget_categories")
    op.drop_table("financial_plans")
