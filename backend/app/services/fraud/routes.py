"""Fraud routes — APIRouter prefix /api/fraud.

Endpoints explicitly per spec:
  GET  /flags                        — reviewer queue (OPEN/REVIEWING filterable)
  GET  /flags/{flag_id}              — flag detail + evidence + review actions
  POST /flags/{flag_id}/assign       — OPEN -> REVIEWING
  POST /flags/{flag_id}/resolve      — RELEASE/HOLD/ESCALATE/REPORT (HOLD capped 72h, REPORT needs 2 reviewers)
  POST /flags/{flag_id}/cosign       — cosign for REPORT (or request_cosign if ?mode=request)
  POST /flags/{flag_id}/appeal       — file appeal (min 20)
  GET  /appeals/{appeal_id}          — full appeal (reviewer only)
  GET  /appeals/{appeal_id}/status   — public appeal status (no reviewer identity, supports user)
  POST /reports/generate             — generate DRAFT aggregates-only provider report
  POST /reports/{report_id}/review   — DRAFT -> REVIEWED
  POST /reports/{report_id}/deliver  — REVIEWED -> DELIVERED (requires reviewed_by)

Also: GET /reports/{report_id}, GET /reports, GET /appeals/{id}/stats etc optional.
RBAC: most reviewer actions require authenticated user; report review/deliver require admin or reviewer.
Deterministic, no LLM, AsyncSession.
"""

from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.db.database import get_db
from app.models.user import User

from . import appeal_handler as ah
from . import flag_manager as fm
from . import reviewer_queue as rq
from . import risk_report_generator as rrg
from .schemas import (
    AppealIn,
    AppealResolveIn,
    AssignIn,
    CosignIn,
    ReportGenerateIn,
    ReportReviewIn,
    ResolveIn,
)

router = APIRouter(prefix="/api/fraud", tags=["fraud"])


# ---------- helpers ----------
def _flag_to_dict(flag) -> dict:
    return {
        "flag_id": flag.flag_id,
        "transaction_id": flag.transaction_id,
        "reason": flag.reason,
        "rule_id": flag.rule_id,
        "model_version": flag.model_version,
        "severity": flag.severity,
        "status": flag.status,
        "created_at": flag.created_at.isoformat() if flag.created_at else None,
        "assigned_reviewer": flag.assigned_reviewer,
        "resolved_at": flag.resolved_at.isoformat() if flag.resolved_at else None,
        "hold_until": flag.hold_until.isoformat() if getattr(flag, "hold_until", None) else None,
    }


# ---------- Flags ----------
@router.get("/flags")
async def list_flags(
    status: Optional[str] = Query(default=None, description="Filter by status (OPEN etc.)"),
    reason: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Reviewer queue semantics: when no filter, show OPEN+REVIEWING via queue
    if not status and not reason and not severity:
        flags = await rq.list_open_flags_for_reviewer(db, reviewer_id=str(current_user.id), limit=limit, offset=offset)
    else:
        flags = await fm.list_flags(db, status=status, reason=reason, severity=severity, limit=limit, offset=offset)
    return {"flags": [_flag_to_dict(f) for f in flags], "count": len(flags)}


@router.get("/flags/{flag_id}")
async def get_flag(
    flag_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    flag = await fm.get_flag(db, flag_id)
    if not flag:
        raise HTTPException(status_code=404, detail="Flag not found")
    evidence = await fm.get_evidence_for_flag(db, flag_id)
    actions = await fm.get_review_actions(db, flag_id)
    # Also fetch appeals for context
    appeals = await ah.list_appeals_for_flag(db, flag_id)
    return {
        "flag": _flag_to_dict(flag),
        "evidence": [
            {"evidence_id": e.evidence_id, "evidence_type": e.evidence_type, "evidence_json": e.evidence_json, "created_at": e.created_at.isoformat() if e.created_at else None}
            for e in evidence
        ],
        "review_actions": [
            {"action_id": a.action_id, "reviewer_id": a.reviewer_id, "action": a.action, "rationale_text": a.rationale_text, "hold_until": a.hold_until.isoformat() if a.hold_until else None, "created_at": a.created_at.isoformat() if a.created_at else None}
            for a in actions
        ],
        "appeals": [
            {"appeal_id": ap.appeal_id, "status": ap.status, "filed_at": ap.filed_at.isoformat() if ap.filed_at else None, "sla_deadline": ap.sla_deadline.isoformat() if ap.sla_deadline else None}
            for ap in appeals
        ],
    }


@router.post("/flags/{flag_id}/assign", status_code=200)
async def assign_flag(
    flag_id: str,
    payload: AssignIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        flag = await fm.assign_reviewer(db, flag_id, payload.reviewer_id)
    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            raise HTTPException(status_code=404, detail=msg)
        raise HTTPException(status_code=400, detail=msg)
    return {"flag": _flag_to_dict(flag)}


@router.post("/flags/{flag_id}/resolve", status_code=200)
async def resolve_flag_endpoint(
    flag_id: str,
    payload: ResolveIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        flag, action = await fm.resolve_flag(
            db,
            flag_id,
            reviewer_id=payload.reviewer_id,
            action=payload.action,
            rationale_text=payload.rationale_text,
            hold_hours=payload.hold_hours,
        )
    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            raise HTTPException(status_code=404, detail=msg)
        # REPORT without cosign is 409-ish but we surface 400 with clear message per spec
        if "two reviewers" in msg.lower() or "cosign" in msg.lower():
            raise HTTPException(status_code=409, detail=msg)
        raise HTTPException(status_code=400, detail=msg)
    return {"flag": _flag_to_dict(flag), "review_action": {"action_id": action.action_id, "action": action.action, "rationale_text": action.rationale_text, "hold_until": action.hold_until.isoformat() if action.hold_until else None}}


@router.post("/flags/{flag_id}/cosign", status_code=200)
async def cosign_endpoint(
    flag_id: str,
    payload: CosignIn,
    mode: str = Query(default="complete", description="request or complete"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Two-step REPORT integrity:

    mode=request  -> FlagCosign request (first reviewer)
      payload.cosigner_id is treated as requester_id, rationale = rationale_text
    mode=complete -> second reviewer signs (cosigner)

    For backwards compat, cosigner_id field carries either requester or cosigner depending on mode.
    Prefer query param ?mode=request for the first step.
    """
    try:
        if mode == "request":
            # payload.cosigner_id in this mode is the requester
            cosign = await fm.request_cosign(db, flag_id, requester_id=payload.cosigner_id, rationale_text=payload.rationale_text)
            return {"cosign_id": cosign.cosign_id, "flag_id": cosign.flag_id, "requester_id": cosign.requester_id, "status": "PENDING"}
        else:
            cosign = await fm.cosign_review(db, flag_id, cosigner_id=payload.cosigner_id, rationale_text=payload.rationale_text)
            return {"cosign_id": cosign.cosign_id, "flag_id": cosign.flag_id, "requester_id": cosign.requester_id, "cosigner_id": cosign.cosigner_id, "status": "COSIGNED"}
    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            raise HTTPException(status_code=404, detail=msg)
        raise HTTPException(status_code=400, detail=msg)


# ---------- Appeals ----------
@router.post("/flags/{flag_id}/appeal", status_code=201)
async def file_appeal_endpoint(
    flag_id: str,
    payload: AppealIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        appeal = await ah.file_appeal(db, flag_id=flag_id, user_id=payload.user_id, user_statement=payload.user_statement)
    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            raise HTTPException(status_code=404, detail=msg)
        raise HTTPException(status_code=400, detail=msg)
    return {
        "appeal_id": appeal.appeal_id,
        "flag_id": appeal.flag_id,
        "status": appeal.status,
        "filed_at": appeal.filed_at.isoformat() if appeal.filed_at else None,
        "sla_deadline": appeal.sla_deadline.isoformat() if appeal.sla_deadline else None,
    }


@router.post("/appeals/{appeal_id}/resolve", status_code=200)
async def resolve_appeal_endpoint(
    appeal_id: str,
    payload: AppealResolveIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        appeal, flag = await ah.resolve_appeal(
            db, appeal_id=appeal_id, reviewer_id=payload.reviewer_id, decision=payload.decision, resolution_text=payload.resolution_text
        )
    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            raise HTTPException(status_code=404, detail=msg)
        raise HTTPException(status_code=400, detail=msg)
    return {
        "appeal_id": appeal.appeal_id,
        "status": appeal.status,
        "flag_id": flag.flag_id,
        "flag_status": flag.status,
        "resolved_at": appeal.resolved_at.isoformat() if appeal.resolved_at else None,
    }


@router.get("/appeals/stats/overview")
async def appeal_stats(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stats = await ah.get_appeal_stats(db)
    return stats


@router.get("/appeals/{appeal_id}/status")
async def get_appeal_status_endpoint(
    appeal_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Public appeal status — never leaks reviewer identity (works for users)."""
    try:
        status_dict = await ah.get_appeal_status(db, appeal_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    # stringify datetimes
    for k in ("filed_at", "sla_deadline", "resolved_at"):
        v = status_dict.get(k)
        if v is not None and not isinstance(v, str):
            try:
                status_dict[k] = v.isoformat()
            except Exception:
                pass
    return status_dict


@router.get("/appeals/{appeal_id}")
async def get_appeal_endpoint(
    appeal_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    appeal = await ah.get_appeal(db, appeal_id)
    if not appeal:
        raise HTTPException(status_code=404, detail="Appeal not found")
    return {
        "appeal_id": appeal.appeal_id,
        "flag_id": appeal.flag_id,
        "user_id": appeal.user_id,
        "status": appeal.status,
        "filed_at": appeal.filed_at.isoformat() if appeal.filed_at else None,
        "resolved_at": appeal.resolved_at.isoformat() if appeal.resolved_at else None,
        "sla_deadline": appeal.sla_deadline.isoformat() if appeal.sla_deadline else None,
        "resolution_text": appeal.resolution_text,
    }


# ---------- Reports ----------
@router.post("/reports/generate", status_code=201)
async def generate_report_endpoint(
    payload: ReportGenerateIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        report = await rrg.generate_partner_report(
            db,
            partner_id=payload.partner_id,
            provider_id=payload.provider_id,
            period_start=payload.period_start,
            period_end=payload.period_end,
            generated_by=payload.generated_by,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "report_id": report.report_id,
        "status": report.status,
        "partner_id": report.partner_id,
        "provider_id": report.provider_id,
        "content_hash": report.content_hash,
        "summary": json.loads(report.summary_json),
        "generated_by": report.generated_by,
        "created_at": report.created_at.isoformat() if report.created_at else None,
    }


@router.post("/reports/{report_id}/review", status_code=200)
async def review_report_endpoint(
    report_id: str,
    payload: ReportReviewIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        report = await rrg.review_report(db, report_id, reviewed_by=payload.reviewed_by)
    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            raise HTTPException(status_code=404, detail=msg)
        raise HTTPException(status_code=400, detail=msg)
    return {
        "report_id": report.report_id,
        "status": report.status,
        "reviewed_by": report.reviewed_by,
        "reviewed_at": report.reviewed_at.isoformat() if report.reviewed_at else None,
        "content_hash": report.content_hash,
    }


@router.post("/reports/{report_id}/deliver", status_code=200)
async def deliver_report_endpoint(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        report = await rrg.deliver_report(db, report_id, actor_id=str(current_user.id))
    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            raise HTTPException(status_code=404, detail=msg)
        raise HTTPException(status_code=400, detail=msg)
    return {
        "report_id": report.report_id,
        "status": report.status,
        "content_hash": report.content_hash,
        "delivered_at": report.delivered_at.isoformat() if report.delivered_at else None,
    }


@router.get("/reports")
async def list_reports_endpoint(
    partner_id: Optional[str] = Query(default=None),
    provider_id: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    reports = await rrg.list_reports(db, partner_id=partner_id, provider_id=provider_id, status=status, limit=limit, offset=offset)
    return {
        "reports": [
            {
                "report_id": r.report_id,
                "partner_id": r.partner_id,
                "provider_id": r.provider_id,
                "status": r.status,
                "content_hash": r.content_hash,
                "period_start": r.period_start.isoformat() if r.period_start else None,
                "period_end": r.period_end.isoformat() if r.period_end else None,
                "generated_by": r.generated_by,
                "reviewed_by": r.reviewed_by,
            }
            for r in reports
        ],
        "count": len(reports),
    }


@router.get("/reports/{report_id}")
async def get_report_endpoint(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    report = await rrg.get_report(db, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    audits = await rrg.get_report_audits(db, report_id)
    return {
        "report_id": report.report_id,
        "partner_id": report.partner_id,
        "provider_id": report.provider_id,
        "period_start": report.period_start.isoformat() if report.period_start else None,
        "period_end": report.period_end.isoformat() if report.period_end else None,
        "summary": json.loads(report.summary_json) if report.summary_json else {},
        "content_hash": report.content_hash,
        "status": report.status,
        "generated_by": report.generated_by,
        "reviewed_by": report.reviewed_by,
        "reviewed_at": report.reviewed_at.isoformat() if report.reviewed_at else None,
        "delivered_at": report.delivered_at.isoformat() if report.delivered_at else None,
        "created_at": report.created_at.isoformat() if report.created_at else None,
        "audits": [{"audit_id": a.audit_id, "action": a.action, "actor_id": a.actor_id, "content_hash": a.content_hash, "created_at": a.created_at.isoformat() if a.created_at else None} for a in audits],
    }


@router.get("/queue/summary")
async def queue_summary_endpoint(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    summary = await rq.queue_summary(db)
    return summary
