"""Family Financial Planning — consent-driven allocation & reporting.

All money uses Decimal quantize (BDT/AED). Sender sees only aggregates when consent ACTIVE;
expense detail is recipient-only. Deterministic services do math; DB is storage only.
"""
import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.db.database import get_db
from app.models.planning import BudgetCategory, ExpenseRecord, FinancialPlan, PlanNotification
from app.models.user import User
from app.services.planning import consent_manager as cm
from app.services.planning import expense_tracker as et
from app.services.planning import plan_manager as pm
from app.services.planning import report_generator as rg
from app.services.planning import notification_engine as ne

router = APIRouter(prefix="/api/planning", tags=["planning"])


# ---------- Schemas ----------
class AllocationIn(BaseModel):
    name: str = Field(..., max_length=120)
    allocated_percentage: float = Field(..., ge=0, le=100)


class CreatePlanIn(BaseModel):
    corridor_id: str = Field(default="uae_bd", max_length=64)
    recipient_email: Optional[str] = Field(default=None, description="Recipient user email (optional — leave blank for personal/solo budget)")
    monthly_expected_amount: float = Field(..., gt=0)
    currency: str = Field(default="BDT", max_length=3)
    categories: List[AllocationIn]


class ConsentIn(BaseModel):
    action: str = Field(..., description="GRANTED or REVOKED")
    role: str = Field(..., description="SENDER or RECIPIENT")


class ExpenseIn(BaseModel):
    category_id: str
    amount: float = Field(..., gt=0)
    description: str = Field(default="", max_length=500)


class AttachRecipientIn(BaseModel):
    email: str = Field(..., description="Recipient email to share plan with")


# ---------- Helpers ----------
async def _get_plan_or_404(plan_id: str, db: AsyncSession) -> FinancialPlan:
    result = await db.execute(select(FinancialPlan).where(FinancialPlan.plan_id == plan_id))
    plan = result.scalars().first()
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    return plan


def _ensure_participant(plan: FinancialPlan, user: User) -> str:
    """Return role SENDER/RECIPIENT or raise 403 if not participant.
    Solo-budget (recipient_id is None) → sender is owner; invite email can claim via matching email.
    """
    if user.id == plan.sender_id:
        return "SENDER"
    if plan.recipient_id is not None and user.id == plan.recipient_id:
        return "RECIPIENT"
    # Invite-by-email: if plan has recipient_email and current user email matches, allow as RECIPIENT
    if plan.recipient_email and user.email.lower() == plan.recipient_email.lower():
        return "RECIPIENT"
    if plan.recipient_id is None and plan.recipient_email is None:
        # Solo plan — only sender is participant; but allow any authenticated user to view if they are sender logic above already
        # For solo, sender is already returned; otherwise deny
        pass
    raise HTTPException(status_code=403, detail="Not a participant of this plan")


# ---------- Routes ----------
@router.post("/plans", status_code=201)
async def create_plan(
    payload: CreatePlanIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Recipient is optional — solo budget mode when blank
    recipient_email_raw = (payload.recipient_email or "").strip()
    recipient = None
    recipient_id = None
    invite_email = None
    if recipient_email_raw:
        # normalize
        lower = recipient_email_raw.lower()
        if lower == current_user.email.lower():
            raise HTTPException(status_code=400, detail="Sender and recipient must be different users")
        result = await db.execute(select(User).where(User.email == lower))
        recipient = result.scalars().first()
        if recipient:
            recipient_id = recipient.id
            invite_email = lower
        else:
            # Invite by email — user not yet registered, store invite email and keep recipient_id null (PENDING invite)
            invite_email = lower
            # Not an error anymore — plan can be created without existing user

    cats = [{"name": c.name, "allocated_percentage": c.allocated_percentage} for c in payload.categories]
    plan = await pm.create_plan(
        db,
        corridor_id=payload.corridor_id,
        sender_id=current_user.id,
        recipient_id=recipient_id,
        recipient_email=invite_email,
        monthly_expected_amount=payload.monthly_expected_amount,
        currency=payload.currency,
        categories=cats,
    )
    # Log initial consent: sender GRANTED implied? But spec says PENDING until recipient accepts.
    # We create a plan_consents row for sender init
    from app.models.planning import PlanConsent
    db.add(PlanConsent(plan_id=plan.plan_id, user_id=current_user.id, role="SENDER", action="GRANTED"))
    await db.commit()
    cats_out = await pm.get_categories(db, plan.plan_id)
    return {
        "plan_id": plan.plan_id,
        "corridor_id": plan.corridor_id,
        "sender_id": plan.sender_id,
        "recipient_id": plan.recipient_id,
        "monthly_expected_amount": float(plan.monthly_expected_amount),
        "monthly_expected_exact": str(plan.monthly_expected_amount),
        "currency": plan.currency,
        "consent_status": plan.consent_status,
        "categories": [{"category_id": c.category_id, "name": c.name, "allocated_percentage": float(c.allocated_percentage), "allocated_amount": float(c.allocated_amount), "allocated_exact": str(c.allocated_amount)} for c in cats_out],
        "created_at": plan.created_at.isoformat(),
    }


class DraftRequest(BaseModel):
    prompt: str = Field(..., min_length=3, description="Free-text household description in EN or BN")
    locale: str = Field(default="en", description="en or bn")
    monthly_hint: Optional[float] = Field(default=None, gt=0)


@router.get("/plans")
async def list_plans(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    from sqlalchemy import or_
    result = await db.execute(select(FinancialPlan).where(or_(FinancialPlan.sender_id == current_user.id, FinancialPlan.recipient_id == current_user.id, FinancialPlan.recipient_email == current_user.email.lower())).order_by(FinancialPlan.created_at.desc()))
    plans = result.scalars().all()
    # Return plain list for backward compat (frontend expects array); wrapper also accepted by new clients that check .plans
    payload = [{"plan_id": p.plan_id, "corridor_id": p.corridor_id, "currency": p.currency, "monthly_expected_amount": float(p.monthly_expected_amount), "consent_status": p.consent_status, "sender_id": p.sender_id, "recipient_id": p.recipient_id, "recipient_email": p.recipient_email, "created_at": p.created_at.isoformat()} for p in plans]
    # Support both shapes: if client expects {plans: []}, they can unwrap; we return list directly for existing page
    return payload


@router.get("/plans/current")
async def current_plan(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Return most recent plan for user — 200 {"plan": null} when none (not 404). Kills the toast."""
    from sqlalchemy import or_
    result = await db.execute(select(FinancialPlan).where(or_(FinancialPlan.sender_id == current_user.id, FinancialPlan.recipient_id == current_user.id, FinancialPlan.recipient_email == current_user.email.lower())).order_by(FinancialPlan.created_at.desc()).limit(1))
    plan = result.scalars().first()
    if not plan:
        return {"plan": None}
    role = _ensure_participant(plan, current_user)
    is_solo = plan.recipient_id is None and not plan.recipient_email
    # Guard: sender sees public_summary only until ACTIVE (shared)
    if role == "SENDER" and plan.consent_status != "ACTIVE" and not is_solo:
        return {"plan": {
            "plan_id": plan.plan_id,
            "consent_status": plan.consent_status,
            "role": role,
            "sender_id": plan.sender_id,
            "recipient_id": plan.recipient_id,
            "recipient_email": plan.recipient_email,
            "created_at": plan.created_at.isoformat(),
            "updated_at": plan.updated_at.isoformat(),
        }}
    cats = await pm.get_categories(db, plan.plan_id)
    include_expenses = False
    expenses_out = None
    if role == "RECIPIENT" or (is_solo and role == "SENDER"):
        r2 = await db.execute(select(ExpenseRecord).where(ExpenseRecord.plan_id == plan.plan_id).order_by(ExpenseRecord.recorded_at.desc()))
        exps = r2.scalars().all()
        include_expenses = True
        expenses_out = [{"expense_id": e.expense_id, "category_id": e.category_id, "amount": float(e.amount), "amount_exact": str(e.amount), "description": e.description, "receipt_url": e.receipt_url, "recorded_by": e.recorded_by, "recorded_at": e.recorded_at.isoformat()} for e in exps]
    return {"plan": {
        "plan_id": plan.plan_id,
        "corridor_id": plan.corridor_id,
        "sender_id": plan.sender_id,
        "recipient_id": plan.recipient_id,
        "recipient_email": plan.recipient_email,
        "monthly_expected_amount": float(plan.monthly_expected_amount),
        "monthly_expected_exact": str(plan.monthly_expected_amount),
        "currency": plan.currency,
        "consent_status": plan.consent_status,
        "role": role,
        "categories": [{"category_id": c.category_id, "name": c.name, "allocated_percentage": float(c.allocated_percentage), "allocated_amount": float(c.allocated_amount), "allocated_exact": str(c.allocated_amount)} for c in cats],
        "expenses": expenses_out,
        "expenses_visible": include_expenses,
        "created_at": plan.created_at.isoformat(),
        "updated_at": plan.updated_at.isoformat(),
    }}


@router.post("/plans/draft")
async def draft_plan(body: DraftRequest, current_user: User = Depends(get_current_user)):
    """Stateless AI draft — validated, amounts computed deterministically. Nothing is persisted."""
    from decimal import Decimal
    from app.services.planning.ai_planner import draft as ai_draft
    hint = Decimal(str(body.monthly_hint)) if body.monthly_hint is not None else None
    result = ai_draft(body.prompt, locale=body.locale, monthly_hint=hint)
    return result


@router.get("/plans/{plan_id}")
async def get_plan(plan_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    plan = await _get_plan_or_404(plan_id, db)
    role = _ensure_participant(plan, current_user)
    is_solo = plan.recipient_id is None and not plan.recipient_email
    # Surveillance guardrail: sender sees public_summary only until ACTIVE (shared)
    if role == "SENDER" and plan.consent_status != "ACTIVE" and not is_solo:
        return {
            "plan_id": plan.plan_id,
            "consent_status": plan.consent_status,
            "role": role,
            "sender_id": plan.sender_id,
            "recipient_id": plan.recipient_id,
            "recipient_email": plan.recipient_email,
            "created_at": plan.created_at.isoformat(),
            "updated_at": plan.updated_at.isoformat(),
            # no categories, no expenses
        }
    cats = await pm.get_categories(db, plan.plan_id)

    # Expense visibility: recipient full, sender only aggregates when ACTIVE, solo sender sees own expenses
    include_expenses = False
    expenses_out = []
    if role == "RECIPIENT":
        result = await db.execute(select(ExpenseRecord).where(ExpenseRecord.plan_id == plan_id).order_by(ExpenseRecord.recorded_at.desc()))
        exps = result.scalars().all()
        include_expenses = True
        expenses_out = [{"expense_id": e.expense_id, "category_id": e.category_id, "amount": float(e.amount), "amount_exact": str(e.amount), "description": e.description, "receipt_url": e.receipt_url, "recorded_by": e.recorded_by, "recorded_at": e.recorded_at.isoformat()} for e in exps]
    elif is_solo and role == "SENDER":
        # Solo budget — sender owns expenses
        result = await db.execute(select(ExpenseRecord).where(ExpenseRecord.plan_id == plan_id).order_by(ExpenseRecord.recorded_at.desc()))
        exps = result.scalars().all()
        include_expenses = True
        expenses_out = [{"expense_id": e.expense_id, "category_id": e.category_id, "amount": float(e.amount), "amount_exact": str(e.amount), "description": e.description, "receipt_url": e.receipt_url, "recorded_by": e.recorded_by, "recorded_at": e.recorded_at.isoformat()} for e in exps]
    elif role == "SENDER" and plan.consent_status == "ACTIVE":
        include_expenses = False
    else:
        include_expenses = False

    # Low-balance alerts generated on read for freshness
    try:
        await ne.check_low_balance(db, plan.plan_id, currency=plan.currency)
    except Exception:  # noqa: BLE001
        pass

    return {
        "plan_id": plan.plan_id,
        "corridor_id": plan.corridor_id,
        "sender_id": plan.sender_id,
        "recipient_id": plan.recipient_id,
        "monthly_expected_amount": float(plan.monthly_expected_amount),
        "monthly_expected_exact": str(plan.monthly_expected_amount),
        "currency": plan.currency,
        "consent_status": plan.consent_status,
        "role": role,
        "categories": [{"category_id": c.category_id, "name": c.name, "allocated_percentage": float(c.allocated_percentage), "allocated_amount": float(c.allocated_amount), "allocated_exact": str(c.allocated_amount)} for c in cats],
        "expenses": expenses_out if include_expenses else None,
        "expenses_visible": include_expenses,
        "created_at": plan.created_at.isoformat(),
        "updated_at": plan.updated_at.isoformat(),
    }


@router.put("/plans/{plan_id}/recipient")
async def attach_recipient_endpoint(
    plan_id: str,
    payload: AttachRecipientIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Personal -> shared: sender invites recipient; consent resets to PENDING."""
    plan = await _get_plan_or_404(plan_id, db)
    role = _ensure_participant(plan, current_user)
    if role != "SENDER":
        raise HTTPException(status_code=403, detail="Only sender can invite recipient")
    email = payload.email.lower().strip()
    if "@" not in email or "." not in email:
        raise HTTPException(status_code=400, detail="Invalid email")
    if email == current_user.email.lower():
        raise HTTPException(status_code=400, detail="Cannot invite yourself")
    # Lookup recipient
    result = await db.execute(select(User).where(User.email == email))
    recipient = result.scalars().first()
    recipient_id = recipient.id if recipient else None
    try:
        plan = await cm.attach_recipient(db, plan, recipient_id, email)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"plan_id": plan.plan_id, "consent_status": plan.consent_status, "recipient_id": plan.recipient_id, "recipient_email": plan.recipient_email}


@router.delete("/plans/{plan_id}/recipient")
async def cancel_invite_endpoint(
    plan_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Cancel pending invite — only while PENDING, preserves ACTIVE guardrail."""
    plan = await _get_plan_or_404(plan_id, db)
    role = _ensure_participant(plan, current_user)
    if role != "SENDER":
        raise HTTPException(status_code=403, detail="Only sender can cancel")
    try:
        plan = await cm.detach_recipient(db, plan)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"plan_id": plan.plan_id, "consent_status": plan.consent_status}


@router.put("/plans/{plan_id}/allocations")
async def update_allocations(
    plan_id: str,
    allocations: List[AllocationIn],
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    plan = await _get_plan_or_404(plan_id, db)
    role = _ensure_participant(plan, current_user)
    # Guard: requires ACTIVE consent for allocation changes (joint consent token concept)
    if plan.consent_status != "ACTIVE":
        raise HTTPException(status_code=403, detail="Allocations can only be updated when consent is ACTIVE (joint consent required)")
    # Only sender or recipient who is participant can update — but need both? We enforce ACTIVE, which implies both consented.
    cats_in = [{"name": a.name, "allocated_percentage": a.allocated_percentage} for a in allocations]
    try:
        new_cats = await pm.update_allocations(db, plan, cats_in)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"plan_id": plan.plan_id, "categories": [{"category_id": c.category_id, "name": c.name, "allocated_percentage": float(c.allocated_percentage), "allocated_amount": float(c.allocated_amount)} for c in new_cats]}


@router.post("/plans/{plan_id}/expenses", status_code=201)
async def create_expense(
    plan_id: str,
    payload: ExpenseIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    plan = await _get_plan_or_404(plan_id, db)
    _ensure_participant(plan, current_user)
    if plan.consent_status == "REVOKED":
        raise HTTPException(status_code=403, detail="Plan is revoked — expenses are frozen")
    # Only recipient can log — solo plan allows sender
    is_solo = plan.recipient_id is None and not plan.recipient_email
    if is_solo:
        if current_user.id != plan.sender_id:
            raise HTTPException(status_code=403, detail="Only the owner can log expenses for a solo plan")
    else:
        if current_user.id != plan.recipient_id and not (plan.recipient_email and current_user.email.lower() == plan.recipient_email.lower()):
            raise HTTPException(status_code=403, detail="Only the recipient can log expenses")
    # Validate category belongs to plan
    result = await db.execute(select(BudgetCategory).where(BudgetCategory.category_id == payload.category_id, BudgetCategory.plan_id == plan_id))
    cat = result.scalars().first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found for this plan")
    # Check overrun BEFORE logging to avoid double-count (warning is non-blocking)
    warning = await pm.check_overrun(db, plan_id, payload.category_id, payload.amount)
    try:
        rec = await et.log_expense(db, plan=plan, category_id=payload.category_id, amount=payload.amount, description=payload.description, recorded_by=current_user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Trigger low-balance check
    try:
        await ne.check_low_balance(db, plan_id, currency=plan.currency)
    except Exception:
        pass

    return {
        "expense_id": rec.expense_id,
        "amount": float(rec.amount),
        "amount_exact": str(rec.amount),
        "category_id": rec.category_id,
        "description": rec.description,
        "warning": warning,
    }


@router.post("/plans/{plan_id}/receipts", status_code=201)
async def upload_receipt(
    plan_id: str,
    file: UploadFile = File(...),
    expense_id: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    plan = await _get_plan_or_404(plan_id, db)
    _ensure_participant(plan, current_user)
    is_solo = plan.recipient_id is None and not plan.recipient_email
    if is_solo:
        if current_user.id != plan.sender_id:
            raise HTTPException(status_code=403, detail="Only owner can upload receipts for solo plan")
    else:
        if current_user.id != plan.recipient_id and not (plan.recipient_email and current_user.email.lower() == plan.recipient_email.lower()):
            raise HTTPException(status_code=403, detail="Only recipient can upload receipts")
    if plan.consent_status == "REVOKED":
        raise HTTPException(status_code=403, detail="Plan is revoked")

    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large (max 5MB)")
    # Validate mime
    ct = (file.content_type or "").lower()
    if ct not in ("image/jpeg", "image/png", "image/webp", "application/pdf", "image/jpg"):
        # Allow generic image/pdf; otherwise reject
        if not (ct.startswith("image/") or ct == "application/pdf"):
            raise HTTPException(status_code=400, detail=f"Unsupported file type: {ct}")
    url = et.save_receipt_file(content, file.filename or "receipt", plan_id)

    if expense_id:
        result = await db.execute(select(ExpenseRecord).where(ExpenseRecord.expense_id == expense_id, ExpenseRecord.plan_id == plan_id))
        rec = result.scalars().first()
        if not rec:
            raise HTTPException(status_code=404, detail="Expense not found")
        rec.receipt_url = url
        await db.commit()
        await db.refresh(rec)
        return {"receipt_url": url, "expense_id": rec.expense_id}
    return {"receipt_url": url}


@router.get("/plans/{plan_id}/report")
async def get_report(plan_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    plan = await _get_plan_or_404(plan_id, db)
    role = _ensure_participant(plan, current_user)
    is_sender = role == "SENDER"
    report = await rg.generate_report(db, plan, requester_id=current_user.id, is_sender_view=is_sender)
    return report


@router.post("/plans/{plan_id}/consent")
async def set_consent(
    plan_id: str,
    payload: ConsentIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    plan = await _get_plan_or_404(plan_id, db)
    role = _ensure_participant(plan, current_user)
    # Ensure payload role matches actual role or is self-declared consistently
    requested_role = payload.role.upper()
    if requested_role != role:
        raise HTTPException(status_code=403, detail=f"Your role is {role}, cannot act as {requested_role}")
    try:
        plan = await cm.set_consent(db, plan, user_id=current_user.id, role=payload.role, action=payload.action)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"plan_id": plan.plan_id, "consent_status": plan.consent_status, "action": payload.action.upper(), "role": role}


@router.get("/plans/{plan_id}/notifications")
async def get_notifications(plan_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    plan = await _get_plan_or_404(plan_id, db)
    _ensure_participant(plan, current_user)
    # Refresh alerts
    try:
        await ne.check_low_balance(db, plan_id, currency=plan.currency)
        await ne.check_upcoming_expenses(db, plan_id)
    except Exception:
        pass
    result = await db.execute(select(PlanNotification).where(PlanNotification.plan_id == plan_id).order_by(PlanNotification.created_at.desc()).limit(20))
    notifs = result.scalars().all()
    return [{"notification_id": n.notification_id, "type": n.type, "message": n.message, "is_read": n.is_read, "created_at": n.created_at.isoformat()} for n in notifs]


@router.get("/receipts/{plan_id}/{filename}")
async def get_receipt(plan_id: str, filename: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    plan = await _get_plan_or_404(plan_id, db)
    _ensure_participant(plan, current_user)
    if plan.consent_status != "ACTIVE" and current_user.id == plan.sender_id:
        raise HTTPException(status_code=403, detail="Receipts hidden until consent ACTIVE")
    safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in filename)[-120:]
    path = Path(__file__).resolve().parents[2] / "data" / "receipts" / plan_id / safe
    if not path.exists():
        # Try glob for stored prefixed file
        dir_path = Path(__file__).resolve().parents[2] / "data" / "receipts" / plan_id
        if dir_path.exists():
            for p in dir_path.iterdir():
                if p.name.endswith(safe):
                    path = p
                    break
    if not path.exists():
        raise HTTPException(status_code=404, detail="Receipt not found")
    return FileResponse(path)


@router.post("/plans/{plan_id}/notifications/{notification_id}/read")
async def mark_notification_read(plan_id: str, notification_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    plan = await _get_plan_or_404(plan_id, db)
    _ensure_participant(plan, current_user)
    n = await ne.mark_read(db, notification_id)
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"notification_id": n.notification_id, "is_read": n.is_read}
