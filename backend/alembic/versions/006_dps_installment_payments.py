"""add simulated DPS installment payment ledger

Revision ID: 006
Revises: 005
Create Date: 2026-12-14
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "006"
down_revision: Union[str, None] = "005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "dps_installment_payments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("plan_id", sa.Integer(), nullable=False),
        sa.Column("installment_number", sa.Integer(), nullable=False),
        sa.Column("amount_bdt", sa.Numeric(14, 2), nullable=False),
        sa.Column("payment_ref", sa.String(length=48), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["plan_id"], ["savings_plans.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "plan_id",
            "installment_number",
            name="uq_dps_payment_plan_installment",
        ),
        sa.UniqueConstraint("payment_ref"),
    )
    op.create_index(
        "ix_dps_installment_payments_plan_id",
        "dps_installment_payments",
        ["plan_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_dps_installment_payments_plan_id", table_name="dps_installment_payments")
    op.drop_table("dps_installment_payments")
