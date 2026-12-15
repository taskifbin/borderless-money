"""Protection tiers - points ledger, status, vouchers, policies"""
from alembic import op
import sqlalchemy as sa
revision = "008"
down_revision = "007"
branch_labels = None
depends_on = None
def upgrade():
    op.create_table("protection_points_ledger",
        sa.Column("ledger_id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("transfer_id", sa.String(36), nullable=True),
        sa.Column("amount_basis", sa.String(20), nullable=True),
        sa.Column("points", sa.Integer, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("transfer_id","source", name="uq_ledger_transfer_source")
    )
    op.create_index("ix_protection_points_ledger_user_id", "protection_points_ledger", ["user_id"])
    op.create_table("user_protection_status",
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("lifetime_points", sa.Integer, nullable=False, server_default="0"),
        sa.Column("current_tier", sa.String(20), nullable=True),
        sa.Column("tier_unlocked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False)
    )
    op.create_table("xpay_benefit_policies",
        sa.Column("benefit_policy_id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("tier_id", sa.String(20), nullable=False),
        sa.Column("policy_number", sa.String(20), nullable=False, unique=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("coverage_summary_en", sa.String(500), nullable=True),
        sa.Column("coverage_summary_bn", sa.String(500), nullable=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(20), nullable=False)
    )
    op.create_index("ix_xpay_benefit_policies_user_id", "xpay_benefit_policies", ["user_id"])
    op.create_table("health_vouchers",
        sa.Column("voucher_id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("tier_id", sa.String(20), nullable=False),
        sa.Column("amount_bdt", sa.String(20), nullable=False),
        sa.Column("code", sa.String(20), nullable=False, unique=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("redeemable_at", sa.String(50), nullable=False)
    )
    op.create_index("ix_health_vouchers_user_id", "health_vouchers", ["user_id"])
def downgrade():
    op.drop_table("health_vouchers")
    op.drop_table("xpay_benefit_policies")
    op.drop_table("user_protection_status")
    op.drop_table("protection_points_ledger")
