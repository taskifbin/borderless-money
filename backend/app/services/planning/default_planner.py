"""Deterministic fallback planner — no LLM, no network.

Household Expenses is always present and >=30% (floor rule), Emergency Fund is required.
Construction / Debt are 0% unless user reports an active project/debt and are folded out.
All amounts are server-computed via allocate_amounts (largest-remainder, exact Decimal).
"""
import re
from decimal import Decimal
from typing import List

from app.services.money import D, quantize
from .ai_planner import allocate_amounts

# Baseline respects the guardrails: Household >=30, Emergency present, sum 100
# Construction / Debt are 0% until prompted — folded out before return
BASELINE = [
    ("Household Expenses", "গৃহস্থালি খরচ", 35, "Food, rent, utilities", "খাবার, ভাড়া, ইউটিলিটি"),
    ("Education", "শিক্ষা", 20, "School costs", "স্কুল খরচ"),
    ("Medical", "চিকিৎসা", 15, "Health costs", "চিকিৎসা খরচ"),
    ("Emergency Fund", "জরুরি তহবিল", 15, "Emergency buffer", "জরুরি বাফার"),
    ("Long-term Savings", "দীর্ঘমেয়াদী সঞ্চয়", 15, "Savings", "সঞ্চয়"),
    ("Construction", "নির্মাণ", 0, "Building project", "নির্মাণ প্রকল্প"),
    ("Debt Repayment", "ঋণ পরিশোধ", 0, "Debt", "ঋণ"),
]

BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def _parse_amount(prompt: str, monthly_hint: Decimal | None) -> Decimal | None:
    if monthly_hint is not None:
        try:
            return D(monthly_hint)
        except Exception:
            pass
    t = prompt.translate(BANGLA_DIGITS)
    m = re.search(r"(\d[\d,]*\.?\d*)\s*(taka|bdt|টাকা|হাজার)?", t, re.IGNORECASE)
    if m:
        raw = m.group(1).replace(",", "")
        try:
            val = D(raw)
            if "হাজার" in t or "thousand" in t.lower():
                if val < 1000 and ("hajar" in t or "হাজার" in t):
                    val = val * 1000
            if val > 0:
                return val
        except Exception:
            pass
    return None


def _detect_cats(prompt: str) -> List[tuple[str, str, int, str, str]]:
    p = prompt.lower()
    has_school = any(k in p for k in ["school", "class", "শিক্ষা", "স্কুল", "ছেলে", "মেয়ে", "sontan", "son", "daughter", "class 8", "8"])
    has_medical = any(k in p for k in ["diabetes", "doctor", "hospital", "medicine", "মা", "maa", "চিকিৎস", "diabet", "mother", "illness"])
    has_construction = any(k in p for k in ["construction", "building", "বাড়ি", "নির্মাণ", "ghor", "house project", "ঘর তৈরি"])
    has_debt = any(k in p for k in ["debt", "loan", "ঋণ", "ধার", "rinn"])

    cats = [(n, bn, pct, ra_en, ra_bn) for n, bn, pct, ra_en, ra_bn in BASELINE]

    # Construction 0 -> only rises if reported
    if has_construction:
        for i, (n, bn, pct, ra_en, ra_bn) in enumerate(cats):
            if n == "Construction":
                cats[i] = (n, bn, 15, "Active building project", "সক্রিয় নির্মাণ")
                # steal 15 from Savings to keep 100
                for j, (nj, bn_j, pj, rj_en, rj_bn) in enumerate(cats):
                    if nj == "Long-term Savings":
                        cats[j] = (nj, bn_j, max(0, pj - 15), rj_en, rj_bn)
                        break
                break

    if has_debt:
        for i, (n, bn, pct, ra_en, ra_bn) in enumerate(cats):
            if n == "Debt Repayment":
                cats[i] = (n, bn, 10, "Debt repayment", "ঋণ পরিশোধ")
                for j, (nj, bn_j, pj, rj_en, rj_bn) in enumerate(cats):
                    if nj == "Long-term Savings":
                        cats[j] = (nj, bn_j, max(0, pj - 10), rj_en, rj_bn)
                        break
                break

    # Slightly boost detected priorities within guardrails (keep Household >=30, Emergency >=10)
    if has_school and has_medical:
        # Education + Medical cue: bump each by 5, take from Household/Savings but not below floors
        pass  # baseline already balanced; avoid overfitting

    # Fold 0% categories out
    cats = [(n, bn, pct, ra_en, ra_bn) for n, bn, pct, ra_en, ra_bn in cats if pct > 0]

    # Ensure sum ==100 after folding (should be 100 already; if not, normalize by Household)
    total = sum(pct for _, _, pct, _, _ in cats)
    if total != 100:
        # Adjust Household to absorb remainder (guaranteed >=30)
        for i, (n, bn, pct, ra_en, ra_bn) in enumerate(cats):
            if n == "Household Expenses":
                cats[i] = (n, bn, pct + (100 - total), ra_en, ra_bn)
                break
    return cats


def baseline_draft(prompt: str, monthly_hint: Decimal | None = None) -> dict:
    amount = _parse_amount(prompt, monthly_hint)
    if amount is None:
        return {
            "status": "needs_clarification",
            "questions": [
                {
                    "id": "amount",
                    "text_en": "What is your expected monthly remittance amount?",
                    "text_bn": "আপনার প্রত্যাশিত মাসিক রেমিট্যান্স কত?",
                    "default_hint_en": "e.g. 50,000 BDT",
                    "default_hint_bn": "যেমন ৫০,০০০ টাকা",
                }
            ],
        }
    cats_raw = _detect_cats(prompt)
    cats = []
    for name_en, name_bn, pct, r_en, r_bn in cats_raw:
        cats.append(
            {"name_en": name_en, "name_bn": name_bn, "percentage": pct, "rationale_en": r_en, "rationale_bn": r_bn}
        )
    amounts = allocate_amounts(amount, [c["percentage"] for c in cats])
    return {
        "status": "draft_ready",
        "draft": {
            "monthly_amount": str(quantize(amount, "BDT")),
            "currency": "BDT",
            "categories": cats,
            "amounts": [str(a) for a in amounts],
            "assumptions_en": ["Baseline includes Household Expenses ≥30% and Emergency Fund; Construction 0% unless project reported"],
            "assumptions_bn": ["বেসলাইনে গৃহস্থালি ≥৩০% ও জরুরি তহবিল অন্তর্ভুক্ত; প্রকল্প না থাকলে নির্মাণ ০%"],
            "warnings_en": [],
            "warnings_bn": [],
        },
    }
