"""make recipient optional for solo planning

Revision ID: 004
Revises: 003
Create Date: 2026-12-14

Allow family member email to be optional (solo budget mode) and keep
interactive graph working even before invite is accepted.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("financial_plans", sa.Column("recipient_email", sa.String(length=255), nullable=True))
    op.alter_column("financial_plans", "recipient_id", existing_type=sa.Integer(), nullable=True)


def downgrade() -> None:
    op.drop_column("financial_plans", "recipient_email")
    # restore NOT NULL (will fail if null rows exist — acceptable for rollback)
    op.alter_column("financial_plans", "recipient_id", existing_type=sa.Integer(), nullable=False)
