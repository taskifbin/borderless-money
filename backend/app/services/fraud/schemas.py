"""Pydantic schemas & enum literals for fraud module."""

from __future__ import annotations

import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

FlagReasonLiteral = Literal[
    "VELOCITY_SPIKE",
    "AMOUNT_ANOMALY",
    "NEW_RECIPIENT_LARGE",
    "RECIPIENT_DETAIL_CHANGE",
    "SANCTIONS_MATCH",
    "PROVIDER_AGENT_REPORTED",
    "GEO_MISMATCH",
]

FlagStatusLiteral = Literal[
    "OPEN",
    "REVIEWING",
    "CLEARED",
    "ESCALATED",
    "CONFIRMED_SUSPICIOUS",
    "APPEALED",
    "APPEAL_UPHELD",
    "APPEAL_OVERTURNED",
]

ReviewActionLiteral = Literal["RELEASE", "HOLD", "ESCALATE", "REPORT"]

SeverityLiteral = Literal["LOW", "MEDIUM", "HIGH"]

AppealStatusLiteral = Literal["FILED", "UPHELD", "OVERTURNED"]

ReportStatusLiteral = Literal["DRAFT", "REVIEWED", "DELIVERED"]

FLAG_REASONS = {
    "VELOCITY_SPIKE",
    "AMOUNT_ANOMALY",
    "NEW_RECIPIENT_LARGE",
    "RECIPIENT_DETAIL_CHANGE",
    "SANCTIONS_MATCH",
    "PROVIDER_AGENT_REPORTED",
    "GEO_MISMATCH",
}
FLAG_STATUSES = {
    "OPEN",
    "REVIEWING",
    "CLEARED",
    "ESCALATED",
    "CONFIRMED_SUSPICIOUS",
    "APPEALED",
    "APPEAL_UPHELD",
    "APPEAL_OVERTURNED",
}
REVIEW_ACTIONS = {"RELEASE", "HOLD", "ESCALATE", "REPORT"}
SEVERITIES = {"LOW", "MEDIUM", "HIGH"}
APPEAL_STATUSES = {"FILED", "UPHELD", "OVERTURNED"}
REPORT_STATUSES = {"DRAFT", "REVIEWED", "DELIVERED"}


class FlagCreateIn(BaseModel):
    transaction_id: str = Field(..., max_length=64)
    reason: FlagReasonLiteral
    rule_id: Optional[str] = Field(default=None, max_length=64)
    model_version: Optional[str] = Field(default=None, max_length=64)
    severity: SeverityLiteral
    evidence_type: Optional[str] = Field(default=None, max_length=48)
    evidence_json: Optional[dict] = None


class AssignIn(BaseModel):
    reviewer_id: str = Field(..., max_length=64)


class ResolveIn(BaseModel):
    reviewer_id: str = Field(..., max_length=64)
    action: ReviewActionLiteral
    rationale_text: str = Field(..., min_length=20, max_length=5000)
    hold_hours: Optional[float] = Field(default=None, ge=0, le=72, description="HOLD duration (max 72h)")


class CosignIn(BaseModel):
    cosigner_id: str = Field(..., max_length=64)
    rationale_text: str = Field(..., min_length=20, max_length=5000)


class AppealIn(BaseModel):
    user_id: str = Field(..., max_length=64)
    user_statement: str = Field(..., min_length=20, max_length=5000)


class AppealResolveIn(BaseModel):
    reviewer_id: str = Field(..., max_length=64)
    decision: Literal["UPHELD", "OVERTURNED"]
    resolution_text: str = Field(..., min_length=20, max_length=5000)


class ReportGenerateIn(BaseModel):
    partner_id: Optional[str] = Field(default=None, max_length=64)
    provider_id: Optional[str] = Field(default=None, max_length=64)
    period_start: datetime.datetime
    period_end: datetime.datetime
    generated_by: str = Field(..., max_length=64)


class ReportReviewIn(BaseModel):
    reviewed_by: str = Field(..., max_length=64)


class FlagOut(BaseModel):
    flag_id: str
    transaction_id: str
    reason: str
    rule_id: Optional[str]
    model_version: Optional[str]
    severity: str
    status: str
    created_at: datetime.datetime
    assigned_reviewer: Optional[str]
    resolved_at: Optional[datetime.datetime]
    hold_until: Optional[datetime.datetime]

    model_config = {"from_attributes": True}


class EvidenceOut(BaseModel):
    evidence_id: str
    flag_id: str
    evidence_type: str
    evidence_json: str
    created_at: datetime.datetime


class ReviewActionOut(BaseModel):
    action_id: str
    flag_id: str
    reviewer_id: str
    action: str
    rationale_text: str
    hold_until: Optional[datetime.datetime]
    created_at: datetime.datetime


class AppealOut(BaseModel):
    appeal_id: str
    flag_id: str
    user_id: str
    status: str
    filed_at: datetime.datetime
    sla_deadline: datetime.datetime
    resolved_at: Optional[datetime.datetime]
    # user_statement and resolution_text are intentionally NOT exposed in status endpoint

    model_config = {"from_attributes": True}


class AppealStatusOut(BaseModel):
    """Public appeal status — never leaks reviewer identity."""

    appeal_id: str
    flag_id: str
    status: str
    filed_at: datetime.datetime
    sla_deadline: datetime.datetime
    sla_breached: bool
    resolved_at: Optional[datetime.datetime]
    escalated_due_to_sla: bool = False


class ReportOut(BaseModel):
    report_id: str
    partner_id: Optional[str]
    provider_id: Optional[str]
    period_start: datetime.datetime
    period_end: datetime.datetime
    summary_json: str
    content_hash: str
    status: str
    generated_by: str
    reviewed_by: Optional[str]
    reviewed_at: Optional[datetime.datetime]
    delivered_at: Optional[datetime.datetime]
    created_at: datetime.datetime
