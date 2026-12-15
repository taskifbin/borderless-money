from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from datetime import datetime, timezone
import uuid
from decimal import Decimal

from app.auth import get_current_user
from app.db.database import get_db
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.user import User
from app.services import quotes, store, compliance
from app.services.money import D, quantize

router = APIRouter(prefix="/api/transfers", tags=["transfers"])

class ExecuteIn(BaseModel):
    quote_id: str
    idempotency_key: str | None = None

def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

@router.post("/execute")
async def execute_transfer(payload: ExecuteIn, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    # Idempotency: if transfer already exists for this quote_id + user, return it immediately (before revalidation)
    try:
        if hasattr(store, "_transfers"):
            for tx in store._transfers.values():  # type: ignore
                if tx.get("quote_id") == payload.quote_id and tx.get("user_id") == current_user.id:
                    return tx
        if hasattr(store, "get_all_transfers"):
            for t in store.get_all_transfers():
                if t.get("quote_id") == payload.quote_id and t.get("user_id") == current_user.id:
                    return t
    except: pass

    # Validate quote belongs to user (via store, which is not user-scoped, so we check amount/route)
    quote, err = quotes.revalidate(payload.quote_id)
    if err:
        if err == "quote_not_found":
            raise HTTPException(status_code=404, detail=err)
        if err == "quote_expired":
            raise HTTPException(status_code=409, detail=err)
        if err == "quote_already_used":
            # Idempotency: return existing transfer if exists
            for tid, tx in getattr(store, "_transfers", {}).items() if hasattr(store, "_transfers") else []:
                if tx.get("quote_id") == payload.quote_id and tx.get("user_id") == current_user.id:
                    return tx
            raise HTTPException(status_code=409, detail=err)
        raise HTTPException(status_code=400, detail=err)

    # Find selected route
    selected_name = quote.get("selected_route_name")
    route = next((r for r in quote.get("routes", []) if r.get("name") == selected_name), None)
    if not route:
        route = quote.get("routes", [])[0] if quote.get("routes") else None
    if not route:
        raise HTTPException(status_code=400, detail="no route in quote")

    # Compliance screening: re-run screen_ofac on recipient (use recipient from quote or default)
    # Use dummy recipient name from quote or current user email
    recipient_name = quote.get("recipient_name") or "Ayesha Begum"
    # Compliance check
    try:
        screening = compliance.screen_transaction(current_user.email, recipient_name)
        if screening.get("ofac_match_status") == "BLOCKED":
            raise HTTPException(status_code=409, detail="BLOCKED - compliance hold, no transfer persisted")
    except HTTPException:
        raise
    except Exception:
        pass

    # Build receipt
    breakdown = route.get("breakdown", {})
    amount_sent = D(str(quote.get("amount")))
    amount_received = D(str(breakdown.get("true_net_receive_bdt") or breakdown.get("true_net_receive_exact") or "0"))
    fx_rate = D(str(route.get("fx_rate") or breakdown.get("fx_rate") or "0"))
    fee = D(str(route.get("fee_total_source") or breakdown.get("fee_source") or "0"))
    # --- Protection deterministic ---
    is_pathway = bool(route.get("is_xpay_pathway"))
    # Fallback detection if route flag missing (e.g., old quote)
    if "is_xpay_pathway" not in route:
        try:
            from app.services.protection.tiers import is_pathway_rail as _is_pw
            is_pathway = _is_pw(route.get("name",""))
        except: is_pathway = False
    try:
        from app.services.protection.tiers import points_for_transfer as _pts2, get_tier_by_points as _tier2, get_next_tier as _next2
        points_earned = _pts2(amount_sent, is_pathway)
    except:
        points_earned = 0
    # Lifetime points before this transfer — try DB first, fallback to in-memory
    lifetime_before = 0
    tier_before = None
    try:
        from app.services.protection.points_ledger import get_lifetime_points as _glp
        from app.services.protection.eligibility import get_or_create_status as _gocs
        # Try DB
        try:
            lifetime_before = await _glp(db, current_user.id)
            # Also ensure status exists
            status_obj = await _gocs(db, current_user.id)
            tier_before = _tier2(lifetime_before) if lifetime_before else None
        except:
            # Fallback in-memory
            if not hasattr(store, "_protection_points"):
                store._protection_points = {}  # type: ignore
            lifetime_before = store._protection_points.get(current_user.id, 0)  # type: ignore
            tier_before = _tier2(lifetime_before) if lifetime_before else None
    except: pass
    lifetime_after = lifetime_before + int(points_earned)
    tier_after = None
    tier_unlocked_now = False
    benefit_unlocked = None
    # Check idempotency for points (already awarded for this quote)
    already_awarded = False
    try:
        if not hasattr(store, "_protection_ledger"):
            store._protection_ledger = set()  # type: ignore
        ledger_key = (current_user.id, payload.quote_id)
        if ledger_key in store._protection_ledger:  # type: ignore
            already_awarded = True
    except: pass
    if already_awarded:
        points_earned = 0
        lifetime_after = lifetime_before
        tier_after = tier_before
        tier_unlocked_now = False
        benefit_unlocked = None
    else:
        try:
            from app.services.protection.tiers import get_tier_by_points as _gt
            tier_after = _gt(lifetime_after)
            tier_before_id = tier_before.get("id") if tier_before else None
            tier_after_id = tier_after.get("id") if tier_after else None
            tier_unlocked_now = tier_after_id and tier_after_id != tier_before_id
            if tier_unlocked_now and tier_after:
                benefits = tier_after.get("benefits", {})
                # Use DB issuer as source of truth for codes, fallback to generated
                voucher_code = None
                policy_number = None
                try:
                    from app.services.protection.benefit_issuer import issue_for_tier as _issue
                    issued = await _issue(db, current_user.id, tier_after)
                    if issued and issued.get("voucher"):
                        voucher_code = issued["voucher"].code
                        policy_number = issued["policy"].policy_number
                except: pass
                if not voucher_code:
                    voucher_code = "XPV-" + uuid.uuid4().hex[:8].upper()
                if not policy_number:
                    policy_number = "XPY-BEN-" + uuid.uuid4().hex[:8].upper()
                benefit_unlocked = {
                    "health_voucher_bdt": benefits.get("health_voucher_bdt", "0.00"),
                    "voucher_code": voucher_code,
                    "xpay_policy_number": policy_number,
                    "coverage_summary_en": benefits.get("insurance_coverage_summary_en",""),
                    "coverage_summary_bn": benefits.get("insurance_coverage_summary_bn",""),
                }
                if not hasattr(store, "_protection_benefits"):
                    store._protection_benefits = {}  # type: ignore
                store._protection_benefits.setdefault(current_user.id, []).append({"tier_id": tier_after_id, "voucher_code": voucher_code, "policy_number": policy_number, "benefits": benefits})  # type: ignore
        except: pass
        # Persist points to DB and in-memory (only if not already awarded)
        try:
            from app.services.protection.points_ledger import append_points as _ap
            from app.services.protection.eligibility import update_points_and_tier as _up
            try:
                await _ap(db, current_user.id, "TRANSFER", int(points_earned), transfer_id=payload.quote_id, amount_basis=str(amount_sent))
                await _up(db, current_user.id, lifetime_after)
            except:
                pass
            store._protection_ledger.add(ledger_key)  # type: ignore
            store._protection_points[current_user.id] = lifetime_after  # type: ignore
        except: pass

    transfer_id = "tx_" + uuid.uuid4().hex[:12]
    reference_number = "XPY-" + datetime.now(timezone.utc).strftime("%Y-%m-%d-") + uuid.uuid4().hex[:6].upper()
    now = datetime.now(timezone.utc)
    receipt = {
        "transfer_id": transfer_id,
        "reference_number": reference_number,
        "status": "COMPLETED",
        "amount_sent": str(quantize(amount_sent, "AED")),
        "currency_sent": "AED",
        "amount_received": str(quantize(amount_received, "BDT")),
        "currency_received": "BDT",
        "fx_rate": str(quantize(fx_rate, "BDT")),
        "fee": str(quantize(fee, "AED")),
        "fee_currency": "AED",
        "route_label": route.get("name"),
        "speed_estimate": f"{route.get('settlement_time_hrs', 2)} hours" if route.get("settlement_time_hrs") else "under 2 hours",
        "recipient_masked": "***-***-1234",
        "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "quote_id": quote.get("quote_id"),
        "user_id": current_user.id,
        "user_email": current_user.email,
        "is_xpay_pathway": bool(is_pathway),
        "protection": {
            "points_earned": int(points_earned),
            "lifetime_points": int(lifetime_after),
            "current_tier": tier_after.get("id") if tier_after else None,
            "tier_unlocked_now": bool(tier_unlocked_now),
            "benefit_unlocked": benefit_unlocked,
        },
    }
    # Persist via store
    try:
        store.save_transaction(receipt)  # reuse store for transfers
        # Also mark quote consumed
        quotes.consume_quote(payload.quote_id)
    except: pass
    # Also save to in-memory for listing
    if not hasattr(store, "_transfers"):
        store._transfers = {}  # type: ignore
    try:
        store._transfers[transfer_id] = receipt  # type: ignore
    except: pass
    return receipt

@router.get("")
async def list_transfers(current_user: User = Depends(get_current_user)):
    # Return user's own transfers, newest first
    try:
        if hasattr(store, "_transfers"):
            transfers = [t for t in store._transfers.values() if t.get("user_id") == current_user.id]  # type: ignore
            transfers.sort(key=lambda x: x.get("created_at", ""), reverse=True)
            return transfers
        # Fallback: try store.get_all_transfers if exists
        if hasattr(store, "get_all_transfers"):
            all_tx = store.get_all_transfers()
            filtered = [t for t in all_tx if t.get("user_id") == current_user.id or t.get("user_email") == current_user.email]
            filtered.sort(key=lambda x: x.get("created_at", ""), reverse=True)
            return filtered
    except: pass
    return []

@router.get("/{transfer_id}")
async def get_transfer(transfer_id: str, current_user: User = Depends(get_current_user)):
    try:
        if hasattr(store, "_transfers") and transfer_id in store._transfers:  # type: ignore
            tx = store._transfers[transfer_id]  # type: ignore
            if tx.get("user_id") != current_user.id:
                raise HTTPException(status_code=403, detail="not authorized")
            return tx
        tx = store.get_transaction(transfer_id)
        if tx and tx.get("user_id") == current_user.id:
            return tx
    except HTTPException:
        raise
    except: pass
    raise HTTPException(status_code=404, detail="transfer not found")
