"""add savings_plans table for monthly DPS recommendations and opened accounts

Revision ID: 005
Revises: 004
Create Date: 2026-12-14

Stores user monthly remittance DPS goal records and opened DPS accounts.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "005"
down_revision: Union[str, None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "savings_plans",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_email", sa.String(length=255), nullable=False),
        sa.Column("corridor", sa.String(length=32), nullable=False),
        sa.Column("source_currency", sa.String(length=8), nullable=False),
        sa.Column("monthly_remittance_source", sa.Numeric(14, 2), nullable=False),
        sa.Column("monthly_dps_bdt", sa.Numeric(14, 2), nullable=False),
        sa.Column("tenure_months", sa.Integer(), nullable=False),
        sa.Column("tier_id", sa.String(length=64), nullable=False),
        sa.Column("recommended_tier", sa.String(length=120), nullable=False),
        sa.Column("projected_maturity_bdt", sa.Numeric(14, 2), nullable=False),
        sa.Column("incentive_boost_bdt", sa.Numeric(14, 2), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("account_ref", sa.String(length=48), nullable=True),
        sa.Column("account_holder_name", sa.String(length=120), nullable=True),
        sa.Column("nominee_name", sa.String(length=120), nullable=True),
        sa.Column("nominee_relation", sa.String(length=64), nullable=True),
        sa.Column("payout_account", sa.String(length=120), nullable=True),
        sa.Column("auto_fund_from_remittance", sa.Boolean(), nullable=False),
        sa.Column("compliance_status", sa.String(length=32), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_savings_plans_user_email", "savings_plans", ["user_email"])
    op.create_index("ix_savings_plans_account_ref", "savings_plans", ["account_ref"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_savings_plans_account_ref", table_name="savings_plans")
    op.drop_index("ix_savings_plans_user_email", table_name="savings_plans")
    op.drop_table("savings_plans")
