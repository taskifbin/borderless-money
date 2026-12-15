"""Fraud & Suspicious-Transaction Intelligence — PostgreSQL via Async SQLAlchemy 2.0.

Tables:
  fraud_flags      — one row per deterministic rule/model hit (OPEN lifecycle)
  flag_evidence    — bounded JSON, no PII blobs (supplementary context only)
  review_actions   — every reviewer decision carries rationale >=20 chars
  flag_cosigns     — second reviewer sign-off for REPORT (required)
  appeals          — 48h SLA, overturn-rate tracked
  provider_reports — aggregates-only, DRAFT until reviewed_by set
  report_audits    — immutable content_hash trail for every deliver
"""

import datetime
import hashlib
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


# -- Enums stored as String to keep SQLite compatible; app validates membership.
# FlagReason: VELOCITY_SPIKE, AMOUNT_ANOMALY, NEW_RECIPIENT_LARGE,
#             RECIPIENT_DETAIL_CHANGE, SANCTIONS_MATCH, PROVIDER_AGENT_REPORTED, GEO_MISMATCH
# FlagStatus: OPEN, REVIEWING, CLEARED, ESCALATED, CONFIRMED_SUSPICIOUS,
#             APPEALED, APPEAL_UPHELD, APPEAL_OVERTURNED
# ReviewAction: RELEASE, HOLD (max 72h), ESCALATE, REPORT (requires 2 reviewers)
# Severity: LOW / MEDIUM / HIGH


class FraudFlag(Base):
    __tablename__ = "fraud_flags"

    flag_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    transaction_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(String(32), nullable=False)  # FlagReason enum
    rule_id: Mapped[str | None] = mapped_column(String(64), nullable=True)  # rule_id or model_version — one must be set (app-enforced)
    model_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)  # LOW / MEDIUM / HIGH
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN", index=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    assigned_reviewer: Mapped[str | None] = mapped_column(String(36), nullable=True)  # UUID string or user id string
    resolved_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    hold_until: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    evidences: Mapped[list["FlagEvidence"]] = relationship(back_populates="flag", cascade="all, delete-orphan")
    review_actions: Mapped[list["ReviewAction"]] = relationship(back_populates="flag", cascade="all, delete-orphan")
    appeals: Mapped[list["Appeal"]] = relationship(back_populates="flag", cascade="all, delete-orphan")
    cosigns: Mapped[list["FlagCosign"]] = relationship(back_populates="flag", cascade="all, delete-orphan")


class FlagEvidence(Base):
    __tablename__ = "flag_evidence"

    evidence_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    flag_id: Mapped[str] = mapped_column(String(36), ForeignKey("fraud_flags.flag_id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_type: Mapped[str] = mapped_column(String(48), nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, nullable=False)  # JSON string, bounded 4k
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )

    flag: Mapped["FraudFlag"] = relationship(back_populates="evidences")


class ReviewAction(Base):
    __tablename__ = "review_actions"

    action_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    flag_id: Mapped[str] = mapped_column(String(36), ForeignKey("fraud_flags.flag_id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_id: Mapped[str] = mapped_column(String(36), nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)  # RELEASE / HOLD / ESCALATE / REPORT
    rationale_text: Mapped[str] = mapped_column(Text, nullable=False)  # min 20 chars enforced in app
    hold_until: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )

    flag: Mapped["FraudFlag"] = relationship(back_populates="review_actions")


class FlagCosign(Base):
    """Second reviewer sign-off for REPORT. One row per cosign request."""
    __tablename__ = "flag_cosigns"

    cosign_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    flag_id: Mapped[str] = mapped_column(String(36), ForeignKey("fraud_flags.flag_id", ondelete="CASCADE"), nullable=False, index=True)
    requester_id: Mapped[str] = mapped_column(String(36), nullable=False)
    cosigner_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    rationale_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    cosigned_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    flag: Mapped["FraudFlag"] = relationship(back_populates="cosigns")


class Appeal(Base):
    __tablename__ = "appeals"

    appeal_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    flag_id: Mapped[str] = mapped_column(String(36), ForeignKey("fraud_flags.flag_id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    user_statement: Mapped[str] = mapped_column(Text, nullable=False)  # min 20 enforced
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="FILED")  # FILED / UPHELD / OVERTURNED
    filed_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    resolved_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    sla_deadline: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # denormalized flag snapshot for audit convenience
    flag_status_snapshot: Mapped[str | None] = mapped_column(String(24), nullable=True)

    flag: Mapped["FraudFlag"] = relationship(back_populates="appeals")


class ProviderReport(Base):
    """Aggregates-only partner/provider report. DRAFT until reviewed_by set."""

    __tablename__ = "provider_reports"

    report_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    # Either partner_id or provider_id at least one may be present (normalized to partner_id here)
    partner_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    provider_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    period_start: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    summary_json: Mapped[str] = mapped_column(Text, nullable=False)  # JSON string, aggregates only
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)  # sha256
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="DRAFT")  # DRAFT / REVIEWED / DELIVERED
    generated_by: Mapped[str] = mapped_column(String(64), nullable=False)
    reviewed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reviewed_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )


class ReportAudit(Base):
    """Immutable audit trail for every report state change (content_hash logged)."""

    __tablename__ = "report_audits"

    audit_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    report_id: Mapped[str] = mapped_column(String(36), ForeignKey("provider_reports.report_id", ondelete="CASCADE"), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(24), nullable=False)  # GENERATED / REVIEWED / DELIVERED
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )


# For convenience in tests/migrations: ensure indexes
Index("ix_fraud_flags_transaction_status", FraudFlag.transaction_id, FraudFlag.status)
