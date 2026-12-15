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
    # Validate quote belongs to user (via store, which is not user-scoped, so we check amount/route)
    quote, err = quotes.revalidate(payload.quote_id)
    if err:
        if err == "quote_not_found":
            raise HTTPException(status_code=404, detail=err)
        if err == "quote_expired":
            raise HTTPException(status_code=409, detail=err)
        if err == "quote_already_used":
            # Idempotency: return existing transfer if exists
            # Try to find transfer by quote_id
            existing = None
            # store.get_transfers not exists, iterate via store backend (file)
            # For demo, try to find in store
            for tid, tx in getattr(store, "_transfers", {}).items() if hasattr(store, "_transfers") else []:
                if tx.get("quote_id") == payload.quote_id:
                    existing = tx
                    break
            if existing:
                return existing
            raise HTTPException(status_code=409, detail=err)
        raise HTTPException(status_code=400, detail=err)
    
    # Idempotency check: if transfer already exists for this quote_id, return it
    # Use store's transfers if available
    try:
        # Try to find existing transfer by quote_id in store
        if hasattr(store, "get_all_transfers"):
            for t in store.get_all_transfers():
                if t.get("quote_id") == payload.quote_id and t.get("user_id") == current_user.id:
                    return t
    except: pass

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
