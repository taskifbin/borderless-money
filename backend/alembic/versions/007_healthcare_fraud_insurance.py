"""Healthcare, Fraud, Insurance tables

Revision ID: 007
Revises: 006
Create Date: 2026-12-15

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "007"
down_revision: Union[str, None] = "006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Healthcare
    op.create_table(
        "healthcare_providers",
        sa.Column("provider_id", sa.String(length=36), primary_key=True),
        sa.Column("name_en", sa.String(length=255), nullable=False),
        sa.Column("name_bn", sa.String(length=255), nullable=True),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("verification_status", sa.String(length=20), nullable=False),
        sa.Column("verification_source_url", sa.Text(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("geo_lat", sa.Float(), nullable=True),
        sa.Column("geo_lng", sa.Float(), nullable=True),
        sa.Column("payment_methods", sa.JSON(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "healthcare_quotes",
        sa.Column("quote_id", sa.String(length=36), primary_key=True),
        sa.Column("provider_id", sa.String(length=36), sa.ForeignKey("healthcare_providers.provider_id"), nullable=False),
        sa.Column("recipient_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("service_description", sa.String(length=200), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=True, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_healthcare_quotes_provider_id", "healthcare_quotes", ["provider_id"])
    op.create_index("ix_healthcare_quotes_recipient_id", "healthcare_quotes", ["recipient_id"])
    op.create_index("ix_healthcare_quotes_idempotency_key", "healthcare_quotes", ["idempotency_key"], unique=True)
    op.create_table(
        "healthcare_invoices",
        sa.Column("invoice_id", sa.String(length=36), primary_key=True),
        sa.Column("quote_id", sa.String(length=36), sa.ForeignKey("healthcare_quotes.quote_id"), nullable=True),
        sa.Column("provider_id", sa.String(length=36), sa.ForeignKey("healthcare_providers.provider_id"), nullable=False),
        sa.Column("recipient_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("document_url", sa.Text(), nullable=True),
        sa.Column("consent_scope", sa.String(length=20), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("payment_ref", sa.String(length=64), nullable=True, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_healthcare_invoices_provider_id", "healthcare_invoices", ["provider_id"])
    op.create_index("ix_healthcare_invoices_recipient_id", "healthcare_invoices", ["recipient_id"])
    op.create_table(
        "healthcare_emergency_opt_ins",
        sa.Column("opt_in_id", sa.String(length=36), primary_key=True),
        sa.Column("recipient_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("sender_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("opt_in_recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_healthcare_emergency_opt_ins_recipient_id", "healthcare_emergency_opt_ins", ["recipient_id"])
    op.create_table(
        "healthcare_emergency_alerts",
        sa.Column("alert_id", sa.String(length=36), primary_key=True),
        sa.Column("invoice_id", sa.String(length=36), sa.ForeignKey("healthcare_invoices.invoice_id"), nullable=False),
        sa.Column("recipient_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("sender_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("opt_in_recorded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("channel", sa.String(length=32), nullable=True),
        sa.Column("message_en", sa.Text(), nullable=True),
        sa.Column("message_bn", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_healthcare_emergency_alerts_invoice_id", "healthcare_emergency_alerts", ["invoice_id"])
    op.create_table(
        "healthcare_consent_audit",
        sa.Column("audit_id", sa.String(length=36), primary_key=True),
        sa.Column("invoice_id", sa.String(length=36), sa.ForeignKey("healthcare_invoices.invoice_id"), nullable=False),
        sa.Column("changed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("from_scope", sa.String(length=20), nullable=False),
        sa.Column("to_scope", sa.String(length=20), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ip", sa.String(length=64), nullable=True),
    )
    op.create_index("ix_healthcare_consent_audit_invoice_id", "healthcare_consent_audit", ["invoice_id"])
    # Fraud
    op.create_table(
        "fraud_flags",
        sa.Column("flag_id", sa.String(length=36), primary_key=True),
        sa.Column("transaction_id", sa.String(length=64), nullable=False),
        sa.Column("reason", sa.String(length=32), nullable=False),
        sa.Column("rule_id", sa.String(length=64), nullable=True),
        sa.Column("model_version", sa.String(length=64), nullable=True),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("assigned_reviewer", sa.String(length=36), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("hold_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_fraud_flags_transaction_id", "fraud_flags", ["transaction_id"])
    op.create_index("ix_fraud_flags_status", "fraud_flags", ["status"])
    op.create_index("ix_fraud_flags_transaction_status", "fraud_flags", ["transaction_id", "status"])
    op.create_table(
        "flag_evidence",
        sa.Column("evidence_id", sa.String(length=36), primary_key=True),
        sa.Column("flag_id", sa.String(length=36), sa.ForeignKey("fraud_flags.flag_id", ondelete="CASCADE"), nullable=False),
        sa.Column("evidence_type", sa.String(length=48), nullable=False),
        sa.Column("evidence_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_flag_evidence_flag_id", "flag_evidence", ["flag_id"])
    op.create_table(
        "review_actions",
        sa.Column("action_id", sa.String(length=36), primary_key=True),
        sa.Column("flag_id", sa.String(length=36), sa.ForeignKey("fraud_flags.flag_id", ondelete="CASCADE"), nullable=False),
        sa.Column("reviewer_id", sa.String(length=36), nullable=False),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("rationale_text", sa.Text(), nullable=False),
        sa.Column("hold_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_review_actions_flag_id", "review_actions", ["flag_id"])
    op.create_table(
        "flag_cosigns",
        sa.Column("cosign_id", sa.String(length=36), primary_key=True),
        sa.Column("flag_id", sa.String(length=36), sa.ForeignKey("fraud_flags.flag_id", ondelete="CASCADE"), nullable=False),
        sa.Column("requester_id", sa.String(length=36), nullable=False),
        sa.Column("cosigner_id", sa.String(length=36), nullable=True),
        sa.Column("rationale_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cosigned_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_flag_cosigns_flag_id", "flag_cosigns", ["flag_id"])
    op.create_table(
        "appeals",
        sa.Column("appeal_id", sa.String(length=36), primary_key=True),
        sa.Column("flag_id", sa.String(length=36), sa.ForeignKey("fraud_flags.flag_id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("user_statement", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("filed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_text", sa.Text(), nullable=True),
        sa.Column("sla_deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("flag_status_snapshot", sa.String(length=24), nullable=True),
    )
    op.create_index("ix_appeals_flag_id", "appeals", ["flag_id"])
    op.create_index("ix_appeals_user_id", "appeals", ["user_id"])
    op.create_table(
        "provider_reports",
        sa.Column("report_id", sa.String(length=36), primary_key=True),
        sa.Column("partner_id", sa.String(length=64), nullable=True),
        sa.Column("provider_id", sa.String(length=64), nullable=True),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("summary_json", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("generated_by", sa.String(length=64), nullable=False),
        sa.Column("reviewed_by", sa.String(length=64), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_provider_reports_partner_id", "provider_reports", ["partner_id"])
    op.create_table(
        "report_audits",
        sa.Column("audit_id", sa.String(length=36), primary_key=True),
        sa.Column("report_id", sa.String(length=36), sa.ForeignKey("provider_reports.report_id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(length=24), nullable=False),
        sa.Column("actor_id", sa.String(length=64), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_report_audits_report_id", "report_audits", ["report_id"])
    # Insurance
    op.create_table(
        "insurance_partners",
        sa.Column("partner_id", sa.String(length=36), primary_key=True),
        sa.Column("name_en", sa.String(length=200), nullable=False),
        sa.Column("name_bn", sa.String(length=200), nullable=True),
        sa.Column("license_status", sa.String(length=20), nullable=False),
        sa.Column("license_number", sa.String(length=64), nullable=True),
        sa.Column("regulator", sa.String(length=120), nullable=True),
        sa.Column("license_source_url", sa.String(length=512), nullable=True),
        sa.Column("api_endpoint", sa.String(length=512), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("(license_status != 'LICENSED') OR (license_source_url IS NOT NULL)", name="ck_partner_licensed_url"),
    )
    op.create_table(
        "insurance_products",
        sa.Column("product_id", sa.String(length=36), primary_key=True),
        sa.Column("partner_id", sa.String(length=36), sa.ForeignKey("insurance_partners.partner_id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("name_en", sa.String(length=200), nullable=False),
        sa.Column("name_bn", sa.String(length=200), nullable=True),
        sa.Column("premium_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("premium_currency", sa.String(length=3), nullable=False),
        sa.Column("coverage_summary_en", sa.String(length=200), nullable=False),
        sa.Column("coverage_summary_bn", sa.String(length=200), nullable=True),
        sa.Column("exclusions_en", sa.Text(), nullable=True),
        sa.Column("exclusions_bn", sa.Text(), nullable=True),
        sa.Column("eligibility_rules", sa.JSON(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_insurance_products_partner_id", "insurance_products", ["partner_id"])
    op.create_table(
        "insurance_policies",
        sa.Column("policy_id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.String(length=36), sa.ForeignKey("insurance_products.product_id"), nullable=False),
        sa.Column("policy_number", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("premium_paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("premium_payment_ref", sa.String(length=64), nullable=True),
        sa.Column("partner_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_insurance_policies_user_id", "insurance_policies", ["user_id"])
    op.create_index("ix_insurance_policies_product_id", "insurance_policies", ["product_id"])
    op.create_table(
        "claim_referrals",
        sa.Column("claim_id", sa.String(length=36), primary_key=True),
        sa.Column("policy_id", sa.String(length=36), sa.ForeignKey("insurance_policies.policy_id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("documents", sa.JSON(), nullable=True),
        sa.Column("partner_claim_id", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_claim_referrals_policy_id", "claim_referrals", ["policy_id"])
    op.create_index("ix_claim_referrals_user_id", "claim_referrals", ["user_id"])


def downgrade() -> None:
    op.drop_table("claim_referrals")
    op.drop_table("insurance_policies")
    op.drop_table("insurance_products")
    op.drop_table("insurance_partners")
    op.drop_table("report_audits")
    op.drop_table("provider_reports")
    op.drop_table("appeals")
    op.drop_table("flag_cosigns")
    op.drop_table("review_actions")
    op.drop_table("flag_evidence")
    op.drop_table("fraud_flags")
    op.drop_table("healthcare_consent_audit")
    op.drop_table("healthcare_emergency_alerts")
    op.drop_table("healthcare_emergency_opt_ins")
    op.drop_table("healthcare_invoices")
    op.drop_table("healthcare_quotes")
    op.drop_table("healthcare_providers")
