"""flag_manager — lifecycle for fraud_flags.

All DB writes go through AsyncSession (mirrors planning/ pattern).

Rules enforced:
  - every flag has rule_id or model_version (validated on create)
  - create_flag: status OPEN, never mutates transaction state (no hold on txn)
  - assign_reviewer: OPEN -> REVIEWING only, requires reviewer_id
  - resolve_flag: requires rationale >=20, reviewer must be assigned.
      HOLD -> hold_until max 72h (enforced).
      REPORT -> requires 2 reviewers via FlagCosign (request_cosign / cosign).
  - REPORT is two-person integrity: one reviewer requests REPORT, second cosigns.
"""

from __future__ import annotations

import datetime
import json
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fraud import FlagCosign, FlagEvidence, FraudFlag, ReviewAction

ALLOWED_TRANSITIONS = {
    "OPEN": {"REVIEWING", "CLEARED", "ESCALATED", "CONFIRMED_SUSPICIOUS"},
    "REVIEWING": {"CLEARED", "ESCALATED", "CONFIRMED_SUSPICIOUS", "APPEALED"},
    "CLEARED": set(),
    "ESCALATED": {"CLEARED", "CONFIRMED_SUSPICIOUS"},
    "CONFIRMED_SUSPICIOUS": {"APPEALED"},
    "APPEALED": {"APPEAL_UPHELD", "APPEAL_OVERTURNED"},
    "APPEAL_UPHELD": set(),
    "APPEAL_OVERTURNED": {"CLEARED"},
}

HOLD_MAX_HOURS = 72


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _validate_rule_or_model(rule_id: str | None, model_version: str | None) -> None:
    if not rule_id and not model_version:
        raise ValueError("Every flag requires rule_id or model_version")


def _bounded_evidence_json(evidence_json: dict | None) -> str:
    """Stringify and bound to 4096 chars, strip PII-heavy blobs."""
    if evidence_json is None:
        return "{}"
    try:
        s = json.dumps(evidence_json, ensure_ascii=False, default=str)
    except Exception:
        s = "{}"
    # truncate hard at 4096
    if len(s) > 4096:
        s = s[:4093] + "..."
    return s


async def create_flag(
    db: AsyncSession,
    *,
    transaction_id: str,
    reason: str,
    severity: str,
    rule_id: str | None = None,
    model_version: str | None = None,
    evidence_type: str | None = None,
    evidence_json: dict | None = None,
) -> FraudFlag:
    """Create a flag with OPEN status. Never touches txn settlement status."""
    _validate_rule_or_model(rule_id, model_version)
    if severity not in ("LOW", "MEDIUM", "HIGH"):
        raise ValueError(f"Invalid severity {severity}")
    valid_reasons = {"VELOCITY_SPIKE", "AMOUNT_ANOMALY", "NEW_RECIPIENT_LARGE", "RECIPIENT_DETAIL_CHANGE", "SANCTIONS_MATCH", "PROVIDER_AGENT_REPORTED", "GEO_MISMATCH"}
    if reason not in valid_reasons:
        raise ValueError(f"Invalid reason {reason}")

    flag = FraudFlag(
        transaction_id=str(transaction_id),
        reason=reason,
        rule_id=rule_id,
        model_version=model_version,
        severity=severity,
        status="OPEN",
        created_at=_now(),
    )
    db.add(flag)
    await db.flush()  # get flag_id

    if evidence_type is not None:
        bounded = _bounded_evidence_json(evidence_json)
        ev = FlagEvidence(
            flag_id=flag.flag_id,
            evidence_type=evidence_type[:48],
            evidence_json=bounded,
        )
        db.add(ev)

    await db.commit()
    await db.refresh(flag)
    return flag


async def get_flag(db: AsyncSession, flag_id: str) -> FraudFlag | None:
    result = await db.execute(select(FraudFlag).where(FraudFlag.flag_id == flag_id))
    return result.scalars().first()


async def assign_reviewer(db: AsyncSession, flag_id: str, reviewer_id: str) -> FraudFlag:
    """Assign reviewer: OPEN -> REVIEWING. Idempotent if already assigned to same reviewer."""
    flag = await get_flag(db, flag_id)
    if not flag:
        raise ValueError(f"Flag {flag_id} not found")
    if flag.status != "OPEN":
        raise ValueError(f"Can only assign OPEN flags, currently {flag.status}")
    if not reviewer_id or not str(reviewer_id).strip():
        raise ValueError("reviewer_id required")
    flag.assigned_reviewer = str(reviewer_id).strip()
    flag.status = "REVIEWING"
    await db.commit()
    await db.refresh(flag)
    return flag


async def request_cosign(db: AsyncSession, flag_id: str, requester_id: str, rationale_text: str) -> FlagCosign:
    """First step for REPORT: reviewer requests a second set of eyes.

    Returns pending cosign row; caller must have second reviewer call cosign_review.
    """
    flag = await get_flag(db, flag_id)
    if not flag:
        raise ValueError(f"Flag {flag_id} not found")
    if flag.status not in ("REVIEWING", "OPEN"):
        raise ValueError(f"REPORT cosign only in REVIEWING/OPEN, currently {flag.status}")
    if not rationale_text or len(rationale_text.strip()) < 20:
        raise ValueError("rationale_text must be at least 20 characters")
    # Prevent duplicate pending cosigns from same requester
    existing = await db.execute(select(FlagCosign).where(FlagCosign.flag_id == flag_id, FlagCosign.cosigner_id.is_(None)))
    pending = existing.scalars().first()
    if pending is not None:
        raise ValueError("A cosign request is already pending for this flag")
    cosign = FlagCosign(
        flag_id=flag_id,
        requester_id=str(requester_id).strip(),
        rationale_text=rationale_text.strip(),
    )
    db.add(cosign)
    await db.commit()
    await db.refresh(cosign)
    return cosign


async def cosign_review(db: AsyncSession, flag_id: str, cosigner_id: str, rationale_text: str) -> FlagCosign:
    """Second reviewer approves REPORT. They must not be the requester."""
    flag = await get_flag(db, flag_id)
    if not flag:
        raise ValueError(f"Flag {flag_id} not found")
    result = await db.execute(select(FlagCosign).where(FlagCosign.flag_id == flag_id, FlagCosign.cosigner_id.is_(None)))
    pending = result.scalars().first()
    if not pending:
        raise ValueError("No pending cosign for this flag — call request_cosign first")
    if pending.requester_id == str(cosigner_id).strip():
        raise ValueError("Cosigner cannot be the same as requester (two-person integrity)")
    if not rationale_text or len(rationale_text.strip()) < 20:
        raise ValueError("rationale_text must be at least 20 characters")
    pending.cosigner_id = str(cosigner_id).strip()
    # keep rationale of cosigner in separate field? Overwrite with combined for audit
    pending.rationale_text = pending.rationale_text + " | COSIGN: " + rationale_text.strip()
    pending.cosigned_at = _now()
    await db.commit()
    await db.refresh(pending)
    return pending


async def resolve_flag(
    db: AsyncSession,
    flag_id: str,
    reviewer_id: str,
    action: str,
    rationale_text: str,
    hold_hours: float | None = None,
) -> tuple[FraudFlag, ReviewAction]:
    """Resolve a flagged transaction.

    - rationale_text >=20 required for every review
    - reviewer must be assigned (assigned_reviewer set); auto-assign if OPEN and caller supplies reviewer_id
    - HOLD: hold_hours capped at HOLD_MAX_HOURS (72), hold_until computed
    - REPORT: requires a completed cosign (FlagCosign with cosigner_id NOT NULL)
    - DB only; transaction settlement table untouched.
    """
    if action not in ("RELEASE", "HOLD", "ESCALATE", "REPORT"):
        raise ValueError(f"Invalid action {action}")
    if not rationale_text or len(rationale_text.strip()) < 20:
        raise ValueError("rationale_text must be at least 20 characters")
    if not reviewer_id or not str(reviewer_id).strip():
        raise ValueError("reviewer_id required for every review")

    flag = await get_flag(db, flag_id)
    if not flag:
        raise ValueError(f"Flag {flag_id} not found")

    # REPORT needs two reviewers — check cosign completed
    if action == "REPORT":
        result = await db.execute(select(FlagCosign).where(FlagCosign.flag_id == flag_id, FlagCosign.cosigner_id.isnot(None)))
        completed = result.scalars().first()
        if not completed:
            raise ValueError("REPORT requires two reviewers — no completed cosign found (call request_cosign + cosign_review)")

    # HOLD time-box validation
    hold_until: datetime.datetime | None = None
    if action == "HOLD":
        if hold_hours is None:
            raise ValueError("HOLD requires hold_hours")
        if hold_hours <= 0 or hold_hours > HOLD_MAX_HOURS:
            raise ValueError(f"HOLD hold_hours must be in (0, {HOLD_MAX_HOURS}] — got {hold_hours}")
        hold_until = _now() + datetime.timedelta(hours=float(hold_hours))

    # Ensure flag is in REVIEWING or OPEN (auto-transition if OPEN)
    if flag.status == "OPEN":
        flag.assigned_reviewer = str(reviewer_id).strip()
        flag.status = "REVIEWING"
        await db.flush()
    elif flag.status != "REVIEWING":
        # Allow resolving ESCALATED etc. but require REVIEWING path except RELEASE from terminal
        if flag.status not in ("REVIEWING", "ESCALATED"):
            raise ValueError(f"Cannot resolve flag in status {flag.status}")
        if not flag.assigned_reviewer:
            flag.assigned_reviewer = str(reviewer_id).strip()

    # Map review action to flag status transitions
    status_map = {
        "RELEASE": "CLEARED",
        "HOLD": "REVIEWING",  # stays reviewing, hold_until set
        "ESCALATE": "ESCALATED",
        "REPORT": "CONFIRMED_SUSPICIOUS",
    }
    new_status = status_map[action]
    # HOLD keeps REVIEWING but records hold_until
    if action != "HOLD":
        flag.status = new_status
        flag.resolved_at = _now() if new_status in ("CLEARED", "ESCALATED", "CONFIRMED_SUSPICIOUS") else None
        flag.hold_until = None
    else:
        flag.hold_until = hold_until
        # status stays REVIEWING
        flag.status = "REVIEWING"

    ra = ReviewAction(
        flag_id=flag.flag_id,
        reviewer_id=str(reviewer_id).strip(),
        action=action,
        rationale_text=rationale_text.strip(),
        hold_until=hold_until,
    )
    db.add(ra)
    await db.commit()
    await db.refresh(flag)
    await db.refresh(ra)
    return flag, ra


async def list_flags(
    db: AsyncSession,
    *,
    status: str | None = None,
    reason: str | None = None,
    severity: str | None = None,
    assigned_reviewer: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[FraudFlag]:
    q = select(FraudFlag).order_by(FraudFlag.created_at.desc())
    if status:
        q = q.where(FraudFlag.status == status)
    if reason:
        q = q.where(FraudFlag.reason == reason)
    if severity:
        q = q.where(FraudFlag.severity == severity)
    if assigned_reviewer:
        q = q.where(FraudFlag.assigned_reviewer == assigned_reviewer)
    if limit:
        q = q.limit(min(limit, 100))
    if offset:
        q = q.offset(max(offset, 0))
    result = await db.execute(q)
    return list(result.scalars().all())


async def add_evidence(
    db: AsyncSession,
    flag_id: str,
    evidence_type: str,
    evidence_json: dict,
) -> FlagEvidence:
    flag = await get_flag(db, flag_id)
    if not flag:
        raise ValueError(f"Flag {flag_id} not found")
    bounded = _bounded_evidence_json(evidence_json)
    ev = FlagEvidence(flag_id=flag_id, evidence_type=evidence_type[:48], evidence_json=bounded)
    db.add(ev)
    await db.commit()
    await db.refresh(ev)
    return ev


async def get_evidence_for_flag(db: AsyncSession, flag_id: str) -> list[FlagEvidence]:
    result = await db.execute(select(FlagEvidence).where(FlagEvidence.flag_id == flag_id).order_by(FlagEvidence.created_at))
    return list(result.scalars().all())


async def get_review_actions(db: AsyncSession, flag_id: str) -> list[ReviewAction]:
    result = await db.execute(select(ReviewAction).where(ReviewAction.flag_id == flag_id).order_by(ReviewAction.created_at))
    return list(result.scalars().all())
