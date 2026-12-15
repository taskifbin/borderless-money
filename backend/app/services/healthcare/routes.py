"""Healthcare API router — prefix /api/healthcare.

Literal paths before parameterized (critical for FastAPI ordering).
Test helper: assert_literal_routes_before_param() for ordering verification.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user, require_admin
from app.db.database import get_db
from app.models.user import User
from app.services.healthcare import emergency_notifier as en
from app.services.healthcare import invoice_tracker as it
from app.services.healthcare import payment_router as pr
from app.services.healthcare import provider_registry as preg
from app.services.healthcare import quote_manager as qm
from app.services.healthcare.schemas import ConsentScope, ProviderType, VerificationStatus

router = APIRouter(prefix="/api/healthcare", tags=["healthcare"])

_CHECKED_HEALTHCARE_BINDS: set[int] = set()


async def _ensure_healthcare_schema(db: AsyncSession) -> None:
    """Create healthcare tables if missing (resilient without models/__init__ import)."""
    bind_key = id(db.bind) if db.bind is not None else 0
    if bind_key in _CHECKED_HEALTHCARE_BINDS:
        return
    conn = await db.connection()
    from sqlalchemy import inspect as _inspect

    from app.models.healthcare import (
        HealthcareConsentAudit,
        HealthcareEmergencyAlert,
        HealthcareEmergencyOptIn,
        HealthcareInvoice,
        HealthcareProvider,
        HealthcareQuote,
    )

    def _sync_check(sync_conn):
        insp = _inspect(sync_conn)
        for tbl in (
            HealthcareProvider.__table__,
            HealthcareQuote.__table__,
            HealthcareInvoice.__table__,
            HealthcareEmergencyOptIn.__table__,
            HealthcareEmergencyAlert.__table__,
            HealthcareConsentAudit.__table__,
        ):
            if not insp.has_table(tbl.name):
                tbl.create(sync_conn, checkfirst=True)

    await conn.run_sync(_sync_check)
    _CHECKED_HEALTHCARE_BINDS.add(bind_key)


# ---------- Helpers ----------
def assert_literal_routes_before_param() -> None:
    """Test helper: ensures literal routes are registered before parameterized ones.

    Only checks literals and params that share the same resource prefix
    (e.g. /providers/search vs /providers/{id}, or /quotes vs /quotes/{id}/...).

    Call in tests: from app.services.healthcare.routes import assert_literal_routes_before_param
    """
    order = [getattr(r, "path", "") for r in router.routes]
    literals = [p for p in order if "{" not in p]
    params = [p for p in order if "{" in p]

    def is_conflicting(lit: str, par: str) -> bool:
        # param base is up to '{'
        par_base = par.split("{")[0]
        # literal conflicts if it starts with same resource base
        # e.g. lit=/api/healthcare/providers/search, par_base=/api/healthcare/providers/
        #   -> conflict because same segment 'providers'
        # e.g. lit=/api/healthcare/quotes, par_base=/api/healthcare/quotes/ -> conflict
        # but lit=/api/healthcare/quotes vs par_base=/api/healthcare/providers/ -> no conflict
        return lit.startswith(par_base) or par_base.startswith(lit + "/") or lit.rsplit("/", 1)[0] + "/" == par_base

    for lit in literals:
        for par in params:
            if is_conflicting(lit, par):
                try:
                    if order.index(lit) > order.index(par):
                        raise AssertionError(f"Literal route {lit} must be before parameterized {par}")
                except ValueError:
                    pass


# ---------- Schemas (request/response) ----------
class ProviderSearchIn(BaseModel):
    provider_type: Optional[str] = None
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class QuoteCreateIn(BaseModel):
    provider_id: str
    service_description: str = Field(..., max_length=200)
    amount: float = Field(..., gt=0)
    currency: str = Field(default="BDT", max_length=3)
    idempotency_key: Optional[str] = None


class InvoiceCreateIn(BaseModel):
    provider_id: str
    amount: float = Field(..., gt=0)
    currency: str = Field(default="BDT", max_length=3)
    quote_id: Optional[str] = None
    document_url: Optional[str] = None
    consent_scope: str = Field(default=ConsentScope.RECIPIENT_ONLY.value)


class ConsentUpdateIn(BaseModel):
    consent_scope: str


class OptInIn(BaseModel):
    recipient_id: Optional[int] = None
    sender_id: int


class EmergencyNotifyIn(BaseModel):
    sender_id: Optional[int] = None
    channel: str = Field(default="sms", max_length=32)
    recipient_id: Optional[int] = None  # for validation; if omitted derived from invoice


class VerifyProviderIn(BaseModel):
    verification_source_url: str
    status: str = Field(default=VerificationStatus.VERIFIED.value)


# ---------- Literal routes FIRST ----------
@router.post("/providers/search")
async def search_providers(
    payload: ProviderSearchIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_healthcare_schema(db)
    try:
        providers = await preg.list_verified_providers(
            db, provider_type=payload.provider_type, limit=payload.limit, offset=payload.offset
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return [
        {
            "provider_id": p.provider_id,
            "name_en": p.name_en,
            "name_bn": p.name_bn,
            "type": p.type,
            "verification_status": p.verification_status,
            "verification_source_url": p.verification_source_url,
            "verified_at": p.verified_at.isoformat() if p.verified_at else None,
            "address": p.address,
            "phone": p.phone,
            "payment_methods": p.payment_methods,
            "active": p.active,
        }
        for p in providers
    ]


@router.post("/providers")
async def create_provider_endpoint(
    payload: dict,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_healthcare_schema(db)
    """Admin-only provider creation (helper for seeding)."""
    try:
        provider = await preg.create_provider(
            db,
            name_en=payload.get("name_en"),
            name_bn=payload.get("name_bn"),
            type=payload.get("type", ProviderType.CLINIC.value),
            verification_status=payload.get("verification_status", VerificationStatus.PENDING.value),
            verification_source_url=payload.get("verification_source_url"),
            address=payload.get("address"),
            phone=payload.get("phone"),
            geo_lat=payload.get("geo_lat"),
            geo_lng=payload.get("geo_lng"),
            payment_methods=payload.get("payment_methods"),
            active=payload.get("active", True),
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except preg.VerificationSourceRequired as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"provider_id": provider.provider_id, "verification_status": provider.verification_status}


@router.post("/providers/{provider_id}/verify")
async def verify_provider(
    provider_id: str,
    payload: VerifyProviderIn,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_healthcare_schema(db)
    try:
        provider = await preg.verify_provider_admin(
            db, provider_id, verification_source_url=payload.verification_source_url, verified_by=current_user.id, status=payload.status
        )
    except preg.ProviderNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    except preg.VerificationSourceRequired as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"provider_id": provider.provider_id, "verification_status": provider.verification_status, "verification_source_url": provider.verification_source_url}


@router.post("/quotes")
async def create_quote(
    payload: QuoteCreateIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_healthcare_schema(db)
    try:
        quote = await qm.issue_quote(
            db,
            provider_id=payload.provider_id,
            recipient_id=current_user.id,
            service_description=payload.service_description,
            amount=payload.amount,
            currency=payload.currency,
            idempotency_key=payload.idempotency_key,
        )
    except preg.ProviderNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    except preg.ProviderNotVerified as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "quote_id": quote.quote_id,
        "provider_id": quote.provider_id,
        "recipient_id": quote.recipient_id,
        "service_description": quote.service_description,
        "amount": float(quote.amount),
        "amount_exact": str(quote.amount),
        "currency": quote.currency,
        "status": quote.status,
        "issued_at": quote.issued_at.isoformat() if quote.issued_at else None,
        "expires_at": quote.expires_at.isoformat() if quote.expires_at else None,
        "idempotency_key": quote.idempotency_key,
    }


@router.post("/invoices")
async def create_invoice(
    payload: InvoiceCreateIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_healthcare_schema(db)
    try:
        invoice = await it.create_invoice(
            db,
            provider_id=payload.provider_id,
            recipient_id=current_user.id,
            amount=payload.amount,
            currency=payload.currency,
            quote_id=payload.quote_id,
            document_url=payload.document_url,
            consent_scope=payload.consent_scope,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "invoice_id": invoice.invoice_id,
        "quote_id": invoice.quote_id,
        "provider_id": invoice.provider_id,
        "recipient_id": invoice.recipient_id,
        "amount": float(invoice.amount),
        "amount_exact": str(invoice.amount),
        "currency": invoice.currency,
        "document_url": invoice.document_url,
        "consent_scope": invoice.consent_scope,
        "paid_at": invoice.paid_at.isoformat() if invoice.paid_at else None,
        "payment_ref": invoice.payment_ref,
        "created_at": invoice.created_at.isoformat() if invoice.created_at else None,
    }


@router.get("/invoices")
async def list_invoices(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_healthcare_schema(db)
    from sqlalchemy import select
    from app.models.healthcare import HealthcareInvoice
    result = await db.execute(select(HealthcareInvoice).where(HealthcareInvoice.recipient_id == current_user.id).order_by(HealthcareInvoice.created_at.desc()))
    invoices = result.scalars().all()
    return [
        {
            "invoice_id": inv.invoice_id,
            "quote_id": inv.quote_id,
            "provider_id": inv.provider_id,
            "recipient_id": inv.recipient_id,
            "amount": float(inv.amount),
            "amount_exact": str(inv.amount),
            "currency": inv.currency,
            "consent_scope": inv.consent_scope,
            "paid_at": inv.paid_at.isoformat() if inv.paid_at else None,
            "payment_ref": inv.payment_ref,
            "created_at": inv.created_at.isoformat() if inv.created_at else None,
        }
        for inv in invoices
    ]


@router.post("/emergency-alerts/opt-in")
async def emergency_opt_in(
    payload: OptInIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_healthcare_schema(db)
    # Recipient is current_user unless overridden (admin case); recipient_id defaults to current_user
    recipient_id = payload.recipient_id or current_user.id
    # Only recipient can opt-in for themselves unless admin
    if recipient_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only the recipient can register opt-in for themselves")
    try:
        opt_in = await en.register_emergency_opt_in(db, recipient_id=recipient_id, sender_id=payload.sender_id)
    except en.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    return {"opt_in_id": opt_in.opt_in_id, "recipient_id": opt_in.recipient_id, "sender_id": opt_in.sender_id, "opt_in_recorded_at": opt_in.opt_in_recorded_at.isoformat()}


# ---------- Parameterized routes AFTER literals ----------
@router.get("/providers/{provider_id}")
async def get_provider_endpoint(
    provider_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_healthcare_schema(db)
    try:
        provider = await preg.get_provider(db, provider_id)
    except preg.ProviderNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    except preg.ProviderNotVerified as e:
        raise HTTPException(status_code=403, detail=str(e))
    return {
        "provider_id": provider.provider_id,
        "name_en": provider.name_en,
        "name_bn": provider.name_bn,
        "type": provider.type,
        "verification_status": provider.verification_status,
        "verification_source_url": provider.verification_source_url,
        "address": provider.address,
        "phone": provider.phone,
        "payment_methods": provider.payment_methods,
        "active": provider.active,
    }


@router.post("/quotes/{quote_id}/accept")
async def accept_quote_endpoint(
    quote_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_healthcare_schema(db)
    try:
        quote = await qm.accept_quote(db, quote_id, recipient_id=current_user.id)
    except qm.QuoteNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    except qm.NotAuthorized as e:
        raise HTTPException(status_code=403, detail=str(e))
    except qm.QuoteExpired as e:
        raise HTTPException(status_code=400, detail=str(e))
    except qm.QuoteInvalidStatus as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"quote_id": quote.quote_id, "status": quote.status}


@router.post("/quotes/{quote_id}/pay")
async def pay_quote_invoice(
    quote_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_healthcare_schema(db)
    """Pay via quote: creates/finds invoice for quote then pays. Uses quote_id/pay path per spec."""
    try:
        quote = await qm.get_quote(db, quote_id)
    except qm.QuoteNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    if quote.recipient_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the recipient can pay this quote")
    if quote.status not in (qm.QuoteStatus.ACCEPTED.value,):
        raise HTTPException(status_code=400, detail=f"Quote must be ACCEPTED to pay, got {quote.status}")
    # Find or create invoice for this quote
    from sqlalchemy import select as _select
    from app.models.healthcare import HealthcareInvoice as _HI

    result = await db.execute(_select(_HI).where(_HI.quote_id == quote.quote_id))
    invoice = result.scalars().first()
    if not invoice:
        invoice = await it.create_invoice(
            db,
            provider_id=quote.provider_id,
            recipient_id=quote.recipient_id,
            amount=quote.amount,
            currency=quote.currency,
            quote_id=quote.quote_id,
        )
    try:
        paid = await pr.pay_invoice(db, invoice.invoice_id, recipient_id=current_user.id)
    except pr.IdempotencyViolation as e:
        raise HTTPException(status_code=409, detail=str(e))
    except pr.ComplianceBlocked as e:
        raise HTTPException(status_code=403, detail=str(e))
    except pr.NotAuthorized as e:
        raise HTTPException(status_code=403, detail=str(e))
    return {"invoice_id": paid.invoice_id, "quote_id": paid.quote_id, "paid_at": paid.paid_at.isoformat() if paid.paid_at else None, "payment_ref": paid.payment_ref}


@router.post("/invoices/{invoice_id}/pay")
async def pay_invoice_endpoint(
    invoice_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_healthcare_schema(db)
    try:
        paid = await pr.pay_invoice(db, invoice_id, recipient_id=current_user.id)
    except pr.InvoiceNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    except pr.NotAuthorized as e:
        raise HTTPException(status_code=403, detail=str(e))
    except pr.IdempotencyViolation as e:
        raise HTTPException(status_code=409, detail=str(e))
    except pr.ComplianceBlocked as e:
        raise HTTPException(status_code=403, detail=str(e))
    return {"invoice_id": paid.invoice_id, "paid_at": paid.paid_at.isoformat() if paid.paid_at else None, "payment_ref": paid.payment_ref}


@router.put("/invoices/{invoice_id}/consent")
async def update_consent(
    invoice_id: str,
    payload: ConsentUpdateIn,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_healthcare_schema(db)
    try:
        invoice = await it.update_consent_scope(
            db, invoice_id, recipient_id=current_user.id, new_scope=payload.consent_scope, ip=request.client.host if request.client else None
        )
    except it.InvoiceNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    except it.NotAuthorized as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"invoice_id": invoice.invoice_id, "consent_scope": invoice.consent_scope}


@router.get("/invoices/{invoice_id}")
async def get_invoice_endpoint(
    invoice_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_healthcare_schema(db)
    # Try recipient view first; if not recipient, try sender view with consent
    try:
        invoice = await it.get_invoice(db, invoice_id)
    except it.InvoiceNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))

    if invoice.recipient_id == current_user.id:
        return await it.recipient_view(db, invoice_id, recipient_id=current_user.id)

    # Sender view — enforce consent (if requester is not recipient, treat as sender)
    view = await it.sender_view(db, invoice_id, sender_id=current_user.id)
    if not view.get("visible"):
        raise HTTPException(status_code=403, detail="Sender view not allowed under current consent_scope")
    return view


@router.post("/invoices/{invoice_id}/emergency-notify")
async def emergency_notify(
    invoice_id: str,
    payload: EmergencyNotifyIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_healthcare_schema(db)
    # Determine recipient_id from invoice unless explicitly provided (must match invoice)
    try:
        invoice = await it.get_invoice(db, invoice_id)
    except it.InvoiceNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    if invoice.recipient_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the recipient can trigger emergency notification")
    sender_id = payload.sender_id
    if not sender_id:
        raise HTTPException(status_code=400, detail="sender_id is required")
    try:
        alert = await en.notify_emergency(db, invoice_id=invoice_id, recipient_id=current_user.id, sender_id=sender_id, channel=payload.channel)
    except en.OptInRequired as e:
        raise HTTPException(status_code=403, detail=str(e))
    except en.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    except en.NotAuthorized as e:
        raise HTTPException(status_code=403, detail=str(e))
    return {
        "alert_id": alert.alert_id,
        "invoice_id": alert.invoice_id,
        "recipient_id": alert.recipient_id,
        "sender_id": alert.sender_id,
        "channel": alert.channel,
        "notified_at": alert.notified_at.isoformat() if alert.notified_at else None,
        "message_en": alert.message_en,
        "message_bn": alert.message_bn,
    }
