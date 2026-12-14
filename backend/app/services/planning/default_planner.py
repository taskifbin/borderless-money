"""Deterministic fallback planner — no LLM, no network.

Used when LLM is disabled or returns invalid JSON. Extracts monthly amount via
regex / Bangla numerals, detects household cues, and returns a validated draft
with server-computed amounts (authoritative, not LLM arithmetic).
"""
import re
from decimal import Decimal
from typing import List

from app.services.money import D, quantize
from .ai_planner import allocate_amounts  # reuse

DEFAULT_CATS = [
    ("Education", "শিক্ষা", 30),
    ("Medical", "চিকিৎসা", 20),
    ("Emergency Fund", "জরুরি তহবিল", 25),
    ("Construction", "নির্মাণ", 25),
]

BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

def _parse_amount(prompt: str, monthly_hint: Decimal | None) -> Decimal | None:
    if monthly_hint is not None:
        try:
            return D(monthly_hint)
        except Exception:
            pass
    # Normalize Bangla numerals
    t = prompt.translate(BANGLA_DIGITS)
    # Find numbers like 50,000 or 50000
    m = re.search(r"(\d[\d,]*\.?\d*)\s*(taka|bdt|টাকা|হাজার)?", t, re.IGNORECASE)
    if m:
        raw = m.group(1).replace(",", "")
        try:
            val = D(raw)
            if "হাজার" in t or "thousand" in t.lower():
                # If user said "50 hajar" and captured 50, scale
                if val < 1000 and ("hajar" in t or "হাজার" in t):
                    val = val * 1000
            if val > 0:
                return val
        except Exception:
            pass
    return None

def _detect_cats(prompt: str) -> List[tuple[str,str,int,str,str]]:
    p = prompt.lower()
    # Simple cue detection
    has_school = any(k in p for k in ["school", "class", "শিক্ষা", "স্কুল", "ছেলে", "মেয়ে", "sontan", "son", "daughter"])
    has_medical = any(k in p for k in ["diabetes", "doctor", "hospital", "medicine", "মা", "maa", "চিকিৎস", "diabet", "mother"])
    has_construction = any(k in p for k in ["construction", "house", "বাড়ি", "নির্মাণ", "ghor"])
    # Adjust baseline slightly
    if has_school and has_medical:
        return [
            ("Education", "শিক্ষা", 30, "School fees", "স্কুল ফি"),
            ("Medical", "চিকিৎসা", 25, "Medicine for mother", "মায়ের ওষুধ"),
            ("Emergency Fund", "জরুরি তহবিল", 20, "Buffer", "বাফার"),
            ("Construction", "নির্মাণ", 25, "Home", "বাড়ি"),
        ]
    if has_medical and not has_school:
        return [
            ("Medical", "চিকিৎসা", 30, "Health costs", "চিকিৎসা খরচ"),
            ("Education", "শিক্ষা", 20, "Children", "সন্তান"),
            ("Emergency Fund", "জরুরি তহবিল", 25, "Emergency", "জরুরি"),
            ("Food", "খাদ্য", 25, "Household", "সংসার"),
        ]
    return [(n,bn,pct,f"{n} allocation", f"{bn} বরাদ্দ") for n,bn,pct in DEFAULT_CATS]

def baseline_draft(prompt: str, monthly_hint: Decimal | None = None) -> dict:
    amount = _parse_amount(prompt, monthly_hint)
    if amount is None:
        return {
            "status": "needs_clarification",
            "questions": [
                {"id": "amount", "text_en": "What is your expected monthly remittance amount?", "text_bn": "আপনার প্রত্যাশিত মাসিক রেমিট্যান্স কত?", "default_hint_en": "e.g. 50,000 BDT", "default_hint_bn": "যেমন ৫০,০০০ টাকা"}
            ]
        }
    cats_raw = _detect_cats(prompt)
    cats = []
    for name_en, name_bn, pct, r_en, r_bn in cats_raw:
        cats.append({"name_en": name_en, "name_bn": name_bn, "percentage": pct, "rationale_en": r_en, "rationale_bn": r_bn})
    amounts = allocate_amounts(amount, [c["percentage"] for c in cats])
    return {
        "status": "draft_ready",
        "draft": {
            "monthly_amount": str(quantize(amount, "BDT")),
            "currency": "BDT",
            "categories": cats,
            "amounts": [str(a) for a in amounts],
            "assumptions_en": ["Auto-detected from prompt" if prompt else "Baseline 30/20/25/25"],
            "assumptions_bn": ["প্রম্পট থেকে স্বয়ংক্রিয়" if prompt else "বেসলাইন ৩০/২০/২৫/২৫"],
            "warnings_en": [],
            "warnings_bn": [],
        }
    }
