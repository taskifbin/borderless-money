"""risk_report_generator — aggregates-only partner/provider risk reports.

Reports are strictly aggregates: counts by reason/severity, resolution_rate,
appeal_overturn_rate. No PII, no transaction_id lists, no raw evidence.

Lifecycle enforced:
  GENERATE -> DRAFT (reviewed_by NULL)
  REVIEW   -> REVIEWED (reviewed_by + reviewed_at set, NOT NULL thereafter)
  DELIVER  -> DELIVERED (requires reviewed_by, content_hash logged in report_audits)

Every state change appends a ReportAudit row with content_hash.

Deterministic. Reuses money style — no LLM.
"""

from __future__ import annotations

import datetime
import hashlib
import json

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fraud import Appeal, FraudFlag, ProviderReport, ReportAudit

# Columns allowed to appear in summary_json — enforcement for aggregates-only
_ALLOWED_SUMMARY_KEYS = {
    "period_start",
    "period_end",
    "generated_at",
    "partner_id",
    "provider_id",
    "total_flags",
    "by_reason",
    "by_severity",
    "by_status",
    "resolution_rate",
    "appeal_overturn_rate",
    "appeal_total",
    "appeal_overturned",
    "appeal_upheld",
    "appeal_pending",
    "note",
}


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _aware(dt: datetime.datetime | None) -> datetime.datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=datetime.timezone.utc)
    return dt


def _compute_hash(payload: dict) -> str:
    s = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _assert_aggregates_only(summary: dict) -> None:
    # Reject disallowed keys; ensure no transaction_id-like arrays
    extra = set(summary.keys()) - _ALLOWED_SUMMARY_KEYS
    if extra:
        raise ValueError(f"Summary contains non-aggregate keys: {extra}")
    # No PII: forbid any value that looks like a transaction list
    for k, v in summary.items():
        if isinstance(v, list) and v and isinstance(v[0], dict) and "transaction_id" in v[0]:
            raise ValueError("Aggregates-only: transaction_id lists are forbidden in provider reports")


async def generate_partner_report(
    db: AsyncSession,
    *,
    partner_id: str | None = None,
    provider_id: str | None = None,
    period_start: datetime.datetime,
    period_end: datetime.datetime,
    generated_by: str,
) -> ProviderReport:
    """Create a DRAFT aggregates-only report for the period."""
    if not generated_by or not str(generated_by).strip():
        raise ValueError("generated_by required")
    if period_end <= period_start:
        raise ValueError("period_end must be after period_start")
    if period_end.tzinfo is None:
        period_end = period_end.replace(tzinfo=datetime.timezone.utc)
    if period_start.tzinfo is None:
        period_start = period_start.replace(tzinfo=datetime.timezone.utc)

    # Aggregate counts in period (by created_at) — python-filtered for naive/aware SQLite safety
    flags_q = await db.execute(select(FraudFlag))
    all_flags = list(flags_q.scalars().all())
    flags = [f for f in all_flags if _aware(f.created_at) is not None and _aware(f.created_at) >= period_start and _aware(f.created_at) <= period_end]

    total = len(flags)
    by_reason: dict[str, int] = {}
    by_severity: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for f in flags:
        by_reason[f.reason] = by_reason.get(f.reason, 0) + 1
        by_severity[f.severity] = by_severity.get(f.severity, 0) + 1
        by_status[f.status] = by_status.get(f.status, 0) + 1

    # Resolution rate: (CLEARED + CONFIRMED_SUSPICIOUS + APPEAL_UPHELD + APPEAL_OVERTURNED) / total
    resolved = sum(by_status.get(s, 0) for s in ("CLEARED", "CONFIRMED_SUSPICIOUS", "APPEAL_UPHELD", "APPEAL_OVERTURNED"))
    resolution_rate = round(resolved / total, 4) if total else 0.0

    # Appeal overturn rate (in-period appeals — filed_at in window, python-filtered)
    appeals_q = await db.execute(select(Appeal))
    all_appeals = list(appeals_q.scalars().all())
    appeals = [a for a in all_appeals if _aware(a.filed_at) is not None and _aware(a.filed_at) >= period_start and _aware(a.filed_at) <= period_end]
    appeal_total = len(appeals)
    appeal_overturned = sum(1 for a in appeals if a.status == "OVERTURNED")
    appeal_upheld = sum(1 for a in appeals if a.status == "UPHELD")
    appeal_pending = sum(1 for a in appeals if a.status == "FILED")
    resolved_appeals = appeal_total - appeal_pending
    appeal_overturn_rate = round(appeal_overturned / resolved_appeals, 4) if resolved_appeals > 0 else 0.0

    summary = {
        "period_start": period_start.isoformat(),
        "period_end": period_end.isoformat(),
        "generated_at": _now().isoformat(),
        "partner_id": partner_id,
        "provider_id": provider_id,
        "total_flags": total,
        "by_reason": by_reason,
        "by_severity": by_severity,
        "by_status": by_status,
        "resolution_rate": resolution_rate,
        "appeal_overturn_rate": appeal_overturn_rate,
        "appeal_total": appeal_total,
        "appeal_overturned": appeal_overturned,
        "appeal_upheld": appeal_upheld,
        "appeal_pending": appeal_pending,
        "note": "Aggregates only — no PII, no transaction identifiers.",
    }
    _assert_aggregates_only(summary)

    payload_hash = _compute_hash(summary)
    summary_json = json.dumps(summary, ensure_ascii=False, sort_keys=True)

    report = ProviderReport(
        partner_id=partner_id,
        provider_id=provider_id,
        period_start=period_start,
        period_end=period_end,
        summary_json=summary_json,
        content_hash=payload_hash,
        status="DRAFT",
        generated_by=str(generated_by).strip(),
        reviewed_by=None,
        reviewed_at=None,
    )
    db.add(report)
    await db.flush()

    # Audit: GENERATED
    audit = ReportAudit(
        report_id=report.report_id,
        action="GENERATED",
        actor_id=str(generated_by).strip(),
        content_hash=payload_hash,
    )
    db.add(audit)
    await db.commit()
    await db.refresh(report)
    return report


async def review_report(db: AsyncSession, report_id: str, reviewed_by: str) -> ProviderReport:
    """Transition DRAFT -> REVIEWED. Sets reviewed_by NOT NULL."""
    result = await db.execute(select(ProviderReport).where(ProviderReport.report_id == report_id))
    report = result.scalars().first()
    if not report:
        raise ValueError(f"Report {report_id} not found")
    if report.status != "DRAFT":
        raise ValueError(f"Only DRAFT reports can be reviewed, currently {report.status}")
    if not reviewed_by or not str(reviewed_by).strip():
        raise ValueError("reviewed_by required (NOT NULL constraint)")

    report.reviewed_by = str(reviewed_by).strip()
    report.reviewed_at = _now()
    report.status = "REVIEWED"

    audit = ReportAudit(
        report_id=report.report_id,
        action="REVIEWED",
        actor_id=str(reviewed_by).strip(),
        content_hash=report.content_hash,
    )
    db.add(audit)
    await db.commit()
    await db.refresh(report)
    return report


async def deliver_report(db: AsyncSession, report_id: str, actor_id: str | None = None) -> ProviderReport:
    """Transition REVIEWED -> DELIVERED. Requires reviewed_by already set."""
    result = await db.execute(select(ProviderReport).where(ProviderReport.report_id == report_id))
    report = result.scalars().first()
    if not report:
        raise ValueError(f"Report {report_id} not found")
    if report.status != "REVIEWED":
        raise ValueError(f"Only REVIEWED reports can be delivered, currently {report.status}")
    if not report.reviewed_by:
        raise ValueError("Cannot deliver report without reviewed_by (NOT NULL guard)")
    if not report.content_hash:
        raise ValueError("Missing content_hash — cannot deliver")

    summary = json.loads(report.summary_json)
    _assert_aggregates_only(summary)

    actor = (actor_id or report.reviewed_by or "").strip()
    if not actor:
        raise ValueError("actor_id required for delivery audit")

    report.status = "DELIVERED"
    report.delivered_at = _now()

    audit = ReportAudit(
        report_id=report.report_id,
        action="DELIVERED",
        actor_id=actor,
        content_hash=report.content_hash,
    )
    db.add(audit)
    await db.commit()
    await db.refresh(report)
    return report


async def get_report(db: AsyncSession, report_id: str) -> ProviderReport | None:
    result = await db.execute(select(ProviderReport).where(ProviderReport.report_id == report_id))
    return result.scalars().first()


async def list_reports(
    db: AsyncSession,
    *,
    partner_id: str | None = None,
    provider_id: str | None = None,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[ProviderReport]:
    q = select(ProviderReport).order_by(ProviderReport.created_at.desc())
    if partner_id:
        q = q.where(ProviderReport.partner_id == partner_id)
    if provider_id:
        q = q.where(ProviderReport.provider_id == provider_id)
    if status:
        q = q.where(ProviderReport.status == status)
    if limit:
        q = q.limit(min(limit, 100))
    if offset:
        q = q.offset(max(offset, 0))
    result = await db.execute(q)
    return list(result.scalars().all())


async def get_report_audits(db: AsyncSession, report_id: str) -> list[ReportAudit]:
    result = await db.execute(select(ReportAudit).where(ReportAudit.report_id == report_id).order_by(ReportAudit.created_at))
    return list(result.scalars().all())
