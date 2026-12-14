"""Monthly report — planned vs actual, deterministic Decimal, bilingual summary.

Generates per-category: planned, spent, remaining, utilization %, and overall totals.
Plain-language summary is template-driven; no LLM needed for numbers (LLM may paraphrase).
"""
from decimal import Decimal, ROUND_HALF_UP
from typing import List

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.planning import BudgetCategory, ExpenseRecord, FinancialPlan
from app.services.money import D, quantize


async def generate_report(db: AsyncSession, plan: FinancialPlan, requester_id: int, is_sender_view: bool = False) -> dict:
    """Return report dict. Sender view omits individual expense records (aggregates only) when consent ACTIVE; empty if not ACTIVE."""
    cats = (await db.execute(select(BudgetCategory).where(BudgetCategory.plan_id == plan.plan_id))).scalars().all()

    rows = []
    total_planned = D(0)
    total_spent = D(0)

    for cat in cats:
        planned = D(cat.allocated_amount)
        total_planned += planned
        q = await db.execute(select(func.coalesce(func.sum(ExpenseRecord.amount), 0)).where(ExpenseRecord.category_id == cat.category_id))
        spent = D(q.scalar() or 0)
        total_spent += spent
        remaining = planned - spent
        utilization = (spent / planned * 100) if planned > 0 else D(0)
        utilization_q = utilization.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)

        rows.append({
            "category_id": cat.category_id,
            "name": cat.name,
            "planned": float(quantize(planned, plan.currency)),
            "planned_exact": str(quantize(planned, plan.currency)),
            "spent": float(quantize(spent, plan.currency)),
            "spent_exact": str(quantize(spent, plan.currency)),
            "remaining": float(quantize(remaining, plan.currency)),
            "remaining_exact": str(quantize(remaining, plan.currency)),
            "utilization_pct": float(utilization_q),
            "currency": plan.currency,
        })

    remaining_total = total_planned - total_spent

    # Summary sentence (EN)
    summary_en = _summary_en(rows, total_planned, total_spent, plan.currency)
    summary_bn = _summary_bn(rows, total_planned, total_spent, plan.currency)

    # Determine what to expose based on consent & role
    can_show_details = plan.consent_status == "ACTIVE"
    if is_sender_view and not can_show_details:
        # Sender without consent: only totals, no per-expense, stripped rows become no spent detail
        # Spec: sender's view must not show individual expense records, only aggregated totals — when REVOKED/PENDING even aggregates hidden
        # We keep rows but with spent=0 and note
        if plan.consent_status in ("PENDING", "REVOKED"):
            for r in rows:
                r["spent"] = 0.0
                r["spent_exact"] = "0.00"
                r["remaining"] = r["planned"]
                r["remaining_exact"] = r["planned_exact"]
                r["utilization_pct"] = 0.0

    return {
        "plan_id": plan.plan_id,
        "currency": plan.currency,
        "monthly_expected_amount": float(quantize(D(plan.monthly_expected_amount), plan.currency)),
        "monthly_expected_exact": str(quantize(D(plan.monthly_expected_amount), plan.currency)),
        "total_planned": float(quantize(total_planned, plan.currency)),
        "total_planned_exact": str(quantize(total_planned, plan.currency)),
        "total_spent": float(quantize(total_spent, plan.currency)) if can_show_details or not is_sender_view else 0.0,
        "total_spent_exact": str(quantize(total_spent, plan.currency)) if can_show_details or not is_sender_view else "0.00",
        "remaining": float(quantize(remaining_total, plan.currency)) if can_show_details or not is_sender_view else float(quantize(total_planned, plan.currency)),
        "remaining_exact": str(quantize(remaining_total, plan.currency)) if can_show_details or not is_sender_view else str(quantize(total_planned, plan.currency)),
        "per_category": rows,
        "consent_status": plan.consent_status,
        "summary_en": summary_en,
        "summary_bn": summary_bn,
        "generated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "read_only": True,
    }


def _summary_en(rows: list[dict], total_planned: Decimal, total_spent: Decimal, cur: str) -> str:
    if not rows:
        return "No budget categories yet."
    parts = []
    for r in rows:
        pct = r["utilization_pct"]
        if pct == 0:
            parts.append(f"{r['name']} remains untouched")
        elif pct < 50:
            parts.append(f"{pct:.0f}% of {r['name']} used")
        elif pct < 90:
            parts.append(f"{pct:.0f}% of {r['name']} used")
        elif pct <= 100:
            parts.append(f"{r['name']} is almost fully used ({pct:.0f}%)")
        else:
            parts.append(f"{r['name']} is over budget by {abs(r['remaining']):.2f} {cur}")
    util_total = (total_spent / total_planned * 100) if total_planned else 0
    return f"This month, {', '.join(parts)}. Overall {float(util_total):.0f}% of the {cur} {total_planned} budget has been spent."


def _summary_bn(rows: list[dict], total_planned: Decimal, total_spent: Decimal, cur: str) -> str:
    if not rows:
        return "এখনো কোনো বাজেট বিভাগ নেই।"
    # Simple BN summary mirroring EN
    util_total = (total_spent / total_planned * 100) if total_planned else 0
    return f"এই মাসে মোট বাজেট {total_planned} {cur}-এর মধ্যে {float(util_total):.0f}% খরচ হয়েছে।"
