"""Consent-driven sharing — deterministic state machine.

Sender initiates (PENDING). Recipient GRANTED → ACTIVE, or REVOKED → REVOKED.
Recipient can revoke at any time → hides expense_records from sender and freezes plan.
All transitions are logged to plan_consents. Deterministic, no LLM.
"""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.planning import FinancialPlan, PlanConsent

CONSENT_PENDING = "PENDING"
CONSENT_ACTIVE = "ACTIVE"
CONSENT_REVOKED = "REVOKED"


async def set_consent(
    db: AsyncSession,
    plan: FinancialPlan,
    user_id: int,
    role: str,
    action: str,
) -> FinancialPlan:
    """Apply GRANTED/REVOKED and update plan.consent_status deterministically.

    Rules:
    - Only recipient can GRANT (activate). Sender grant is no-op.
    - Either party can REVOKE → REVOKED.
    - REVOKED is terminal until recipient re-grants.
    """
    role = role.upper()
    action = action.upper()
    if action not in ("GRANTED", "REVOKED"):
        raise ValueError("action must be GRANTED or REVOKED")
    if role not in ("SENDER", "RECIPIENT"):
        raise ValueError("role must be SENDER or RECIPIENT")

    # Only recipient GRANTED promotes to ACTIVE
    if action == "GRANTED":
        if role != "RECIPIENT":
            raise ValueError("Only recipient can grant consent")
        plan.consent_status = CONSENT_ACTIVE
    else:  # REVOKED
        plan.consent_status = CONSENT_REVOKED

    consent = PlanConsent(plan_id=plan.plan_id, user_id=user_id, role=role, action=action)
    db.add(consent)
    await db.commit()
    await db.refresh(plan)
    return plan


async def attach_recipient(db: AsyncSession, plan: FinancialPlan, recipient_user_id: int | None, recipient_email: str) -> FinancialPlan:
    """Personal → shared transition. ALWAYS resets consent to PENDING."""
    if plan.recipient_id is not None:
        raise ValueError("Plan already has a recipient — not a personal plan")
    if plan.consent_status != CONSENT_ACTIVE:
        raise ValueError("Only ACTIVE personal plans can be shared")
    # Solo -> shared
    plan.recipient_id = recipient_user_id  # may be None for invite-email
    plan.recipient_email = recipient_email.lower().strip()
    plan.consent_status = CONSENT_PENDING  # load-bearing: sender loses categories until grant
    log_user = recipient_user_id if recipient_user_id is not None else plan.sender_id
    consent = PlanConsent(plan_id=plan.plan_id, user_id=log_user, role="RECIPIENT", action="INVITED")
    db.add(consent)
    await db.commit()
    await db.refresh(plan)
    return plan


async def detach_recipient(db: AsyncSession, plan: FinancialPlan) -> FinancialPlan:
    """Cancel pending invite — only while PENDING, preserves consent when ACTIVE."""
    if plan.consent_status != CONSENT_PENDING:
        raise ValueError("Can only cancel while pending — consent already exchanged")
    # Preserve that sender was owner: clear recipient
    plan.recipient_id = None
    plan.recipient_email = None
    plan.consent_status = CONSENT_ACTIVE
    consent = PlanConsent(plan_id=plan.plan_id, user_id=plan.sender_id, role="SENDER", action="CANCELLED")
    db.add(consent)
    await db.commit()
    await db.refresh(plan)
    return plan


async def get_consent_history(db: AsyncSession, plan_id: str) -> list[PlanConsent]:
    result = await db.execute(select(PlanConsent).where(PlanConsent.plan_id == plan_id).order_by(PlanConsent.timestamp))
    return list(result.scalars().all())


def can_sender_view_expenses(plan: FinancialPlan) -> bool:
    return plan.consent_status == CONSENT_ACTIVE


def is_plan_frozen(plan: FinancialPlan) -> bool:
    return plan.consent_status == CONSENT_REVOKED
