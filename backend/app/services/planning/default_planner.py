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

BASELINE = [
    ("Household Expenses", "গৃহস্থালি খরচ", 35, "Food, rent, utilities", "খাবার, ভাড়া, ইউটিলিটি"),
    ("Education", "শিক্ষা", 20, "School costs", "স্কুল খরচ"),
    ("Medical", "চিকিৎসা", 15, "Health costs", "চিকিৎসা খরচ"),
    ("Emergency Fund", "জরুরি তহবিল", 15, "Emergency buffer", "জরুরি বাফার"),
    ("Long-term Savings", "দীর্ঘমেয়াদী সঞ্চয়", 15, "Savings", "সঞ্চয়"),
    ("Construction", "নির্মাণ", 0, "Building project", "নির্মাণ প্রকল্প"),
    ("Debt Repayment", "ঋণ পরিশোধ", 0, "Debt", "ঋণ"),
]

FLOORS = {"Household Expenses": 30, "Emergency Fund": 5}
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
    has_construction = any(k in p for k in ["construction", "building", "বাড়ি", "নির্মাণ", "ghor", "house project", "ঘর তৈরি"])
    has_debt = any(k in p for k in ["debt", "loan", "ঋণ", "ধার", "rinn"])

    cats = [(n, bn, pct, ra_en, ra_bn) for n, bn, pct, ra_en, ra_bn in BASELINE]

    # Apply cue-triggered additions by stealing from largest non-floored donor
    additions: list[tuple[str, int]] = []
    if has_construction:
        additions.append(("Construction", 10))
    if has_debt:
        additions.append(("Debt Repayment", 10))

    for name, amt in additions:
        # Find the category to raise
        idx = next((i for i, (n, *_rest) in enumerate(cats) if n == name), None)
        if idx is None:
            continue
        # Find largest donor not in FLOORS
        donors = [(i, pct) for i, (n, _bn, pct, _a, _b) in enumerate(cats) if n not in FLOORS and pct > 5]
        if not donors:
            donors = [(i, pct) for i, (n, _bn, pct, _a, _b) in enumerate(cats) if n not in FLOORS]
        if not donors:
            continue
        donor_idx = max(donors, key=lambda x: x[1])[0]
        donor_n, donor_bn, donor_pct, donor_en, donor_bn2 = cats[donor_idx]
        # Can't starve donor below 5%
        if donor_pct - amt < 5:
            amt = max(0, donor_pct - 5)
        n, bn, pct, ra_en, ra_bn = cats[idx]
        ra_en_new = "Active building project" if name == "Construction" else "Debt repayment"
        ra_bn_new = "সক্রিয় নির্মাণ" if name == "Construction" else "ঋণ পরিশোধ"
        cats[idx] = (n, bn, pct + amt, ra_en_new, ra_bn_new)
        cats[donor_idx] = (donor_n, donor_bn, donor_pct - amt, donor_en, donor_bn2)

    # Fold 0% categories out
    cats = [(n, bn, pct, ra_en, ra_bn) for n, bn, pct, ra_en, ra_bn in cats if pct > 0]

    total = sum(pct for _, _, pct, _, _ in cats)
    if total != 100:
        for i, (n, bn, pct, ra_en, ra_bn) in enumerate(cats):
            if n == "Household Expenses":
                cats[i] = (n, bn, pct + (100 - total), ra_en, ra_bn)
                break
    assert sum(pct for _, _, pct, _, _ in cats) == 100
    assert any(n == "Household Expenses" and pct >= 30 for n, _, pct, _, _ in cats)
    assert any(n == "Emergency Fund" for n, _, _, _, _ in cats)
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
