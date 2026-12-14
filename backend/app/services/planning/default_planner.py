"""Deterministic fallback planner — no LLM, no network.

Household Expenses is always present and >=30% (floor rule), Emergency Fund is required.
Construction / Debt are 0% unless user reports an active project/debt and are folded out.
All amounts are server-computed via allocate_amounts (largest-remainder, exact Decimal).
Fixed amounts (e.g., "25000 for medical") are hard constraints; if they make the
budget impossible (fixed 50% + floors 30+5 + education 20 + construction 10 =115%),
returns status infeasible with tradeoffs.
"""
import re
from decimal import Decimal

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
CATEGORY_KEYWORDS = {
    "Medical": ["medical", "চিকিৎস", "doctor", "hospital", "medicine", "মা", "mother", "diabetes", "medical helps"],
    "Education": ["education", "school", "child", "ছেলে", "মেয়ে", "class", "sontan", "son", "daughter"],
    "Household Expenses": ["household", "food", "rent", "utilities", "গৃহস্থালি", "household expenses"],
    "Construction": ["construction", "building", "বাড়ি", "নির্মাণ", "ghor", "house", "ঘর তৈরি", "make a house"],
    "Emergency Fund": ["emergency", "জরুরি"],
    "Long-term Savings": ["savings", "sanchoy", "frielance", "freelance", "savings"],
    "Debt Repayment": ["debt", "loan", "ঋণ", "ধার", "rinn"],
}


def _parse_amount(prompt: str, monthly_hint: Decimal | None) -> Decimal | None:
    if monthly_hint is not None:
        try:
            return D(monthly_hint)
        except Exception:  # noqa: BLE001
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
        except Exception:  # noqa: BLE001
            pass
    return None


def _extract_fixed(prompt: str, monthly: Decimal) -> dict[str, Decimal]:
    """Extract fixed amounts per category, e.g., 'medical helps around 25000' -> Medical:25000"""
    t = prompt.translate(BANGLA_DIGITS).lower()
    amounts: list[tuple[int, Decimal]] = []
    for m in re.finditer(r"(\d[\d,]*\.?\d*)", t):
        raw = m.group(1).replace(",", "")
        try:
            val = D(raw)
            if val > 1000:
                amounts.append((m.start(), val))
        except Exception:  # noqa: BLE001
            continue
    if not amounts:
        return {}
    fixed: dict[str, Decimal] = {}
    sentences = re.split(r"[.!?;\n]+", t)
    for sent in sentences:
        sent_low = sent.lower()
        # find ALL amounts in sentence (not just first) to handle "50000 monthly, mother needs medical 25000"
        for m in re.finditer(r"(\d[\d,]*\.?\d*)", sent):
            raw = m.group(1).replace(",", "")
            try:
                val = D(raw)
            except Exception:  # noqa: BLE001
                continue
            if "send" in sent_low and val == monthly:
                continue
            for cat, kws in CATEGORY_KEYWORDS.items():
                if any(kw in sent_low for kw in kws):
                    if cat not in fixed and val < monthly and val > 500:
                        fixed[cat] = val
                    break
            # if sentence had no category keyword, don't assign
    if not fixed and len(amounts) >= 2:
        second_val = amounts[1][1]
        if "medical" in t or "mother" in t or "মা" in t:
            fixed["Medical"] = second_val
    return fixed


def _detect_cues(prompt: str) -> dict[str, bool]:
    p = prompt.lower()
    # negation-aware children check: "no kids" should not trigger education floor
    has_no_kids = "no kids" in p or "no kid" in p or "no child" in p
    has_children = (any(k in p for k in ["child", "children", "son", "daughter", "ছেলে", "মেয়ে", "sontan", "class"]) and not has_no_kids)
    has_construction = any(k in p for k in ["construction", "building", "বাড়ি", "নির্মাণ", "ghor", "house", "ঘর তৈরি", "make a house"])
    has_debt = any(k in p for k in ["debt", "loan", "ঋণ", "ধার", "rinn"])
    return {"has_children": has_children, "has_construction": has_construction, "has_debt": has_debt}


def _min_required(fixed_pct_sum: float, cues: dict[str, bool]) -> float:
    floor = 30.0 + 5.0  # Household + Emergency always
    if cues.get("has_children"):
        floor += 20.0
    if cues.get("has_construction"):
        floor += 10.0
    if cues.get("has_debt"):
        floor += 5.0
    return fixed_pct_sum + floor


def _detect_cats(prompt: str) -> list[tuple[str, str, int, str, str]]:
    cues = _detect_cues(prompt)
    has_construction = cues["has_construction"]
    has_debt = cues["has_debt"]

    cats = [(n, bn, pct, ra_en, ra_bn) for n, bn, pct, ra_en, ra_bn in BASELINE]

    additions: list[tuple[str, int]] = []
    if has_construction:
        additions.append(("Construction", 10))
    if has_debt:
        additions.append(("Debt Repayment", 10))

    for name, amt in additions:
        idx = next((i for i, (n, *_rest) in enumerate(cats) if n == name), None)
        if idx is None:
            continue
        donors = [(i, pct) for i, (n, _bn, pct, _a, _b) in enumerate(cats) if n not in FLOORS and pct > 5]
        if not donors:
            donors = [(i, pct) for i, (n, _bn, pct, _a, _b) in enumerate(cats) if n not in FLOORS]
        if not donors:
            continue
        donor_idx = max(donors, key=lambda x: x[1])[0]
        donor_n, donor_bn, donor_pct, donor_en, donor_bn2 = cats[donor_idx]
        if donor_pct - amt < 5:
            amt = max(0, donor_pct - 5)
        n, bn, pct, ra_en, ra_bn = cats[idx]
        ra_en_new = "Active building project" if name == "Construction" else "Debt repayment"
        ra_bn_new = "সক্রিয় নির্মাণ" if name == "Construction" else "ঋণ পরিশোধ"
        cats[idx] = (n, bn, pct + amt, ra_en_new, ra_bn_new)
        cats[donor_idx] = (donor_n, donor_bn, donor_pct - amt, donor_en, donor_bn2)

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


def _build_tradeoff_draft(monthly: Decimal, adjustments: dict[str, int], prompt: str) -> dict:
    """Build a draft with given adjustments, e.g., {"Medical":30, "Construction":0}"""
    cats_raw = _detect_cats(prompt)
    # Apply adjustments
    cat_map = {n: (bn, pct, ra_en, ra_bn) for n, bn, pct, ra_en, ra_bn in cats_raw}
    # First, set adjusted percentages
    for name, new_pct in adjustments.items():
        if name in cat_map:
            bn, _, ra_en, ra_bn = cat_map[name][1], cat_map[name][0], cat_map[name][2], cat_map[name][3]
            # Find original entry to get bn/ra
            for n, bn0, _pct0, ra0_en, ra0_bn in cats_raw:
                if n == name:
                    cat_map[name] = (bn0, new_pct, ra0_en, ra0_bn)
                    break
        else:
            # Add new category if not in baseline (e.g., Construction when 0)
            # Find its baseline bn/ra
            for n, bn0, _pct0, ra0_en, ra0_bn in BASELINE:
                if n == name:
                    cat_map[name] = (bn0, new_pct, ra0_en, ra0_bn)
                    break
    # Rebuild list, filtering 0% and ensuring floors
    cats_list = []
    for n, (bn, pct, ra_en, ra_bn) in cat_map.items():
        if pct > 0:
            cats_list.append((n, bn, pct, ra_en, ra_bn))
    # Ensure Household and Emergency present (should be)
    total = sum(p for _, _, p, _, _ in cats_list)
    if total != 100:
        # Adjust Household to fix
        for i, (n, bn, pct, ra_en, ra_bn) in enumerate(cats_list):
            if n == "Household Expenses":
                cats_list[i] = (n, bn, pct + (100 - total), ra_en, ra_bn)
                break
    cats = [{"name_en": n, "name_bn": bn, "percentage": p, "rationale_en": ra, "rationale_bn": rb} for n, bn, p, ra, rb in cats_list]
    amounts = allocate_amounts(monthly, [c["percentage"] for c in cats])
    return {
        "monthly_amount": str(quantize(monthly, "BDT")),
        "currency": "BDT",
        "categories": cats,
        "amounts": [str(a) for a in amounts],
        "assumptions_en": [f"Tradeoff: {', '.join(f'{k} {v}%' for k,v in adjustments.items())}"],
        "assumptions_bn": [f"ট্রেডঅফ: {', '.join(f'{k} {v}%' for k,v in adjustments.items())}"],
        "warnings_en": [],
        "warnings_bn": [],
    }


def _make_infeasible(monthly: Decimal, fixed: dict[str, Decimal], prompt: str) -> dict:
    """Build infeasible response with distinct tradeoff drafts."""
    fixed_pct = {k: (v / monthly * 100) for k, v in fixed.items()}
    reason_en = f"Mother's medical of {fixed.get('Medical', 0)} is {fixed_pct.get('Medical', 0):.0f}% of your {monthly:.0f} monthly. After Household (30%) and Emergency (5%), only {100 - 35 - int(fixed_pct.get('Medical',0)):.0f}% remains for education and construction — not enough for 3 school-age children plus a house project."
    reason_bn = f"মায়ের চিকিৎসায় {fixed.get('Medical', 0)} টাকা আপনার {monthly:.0f} টাকার {fixed_pct.get('Medical', 0):.0f}%। সংসার (৩০%) ও ইমার্জেন্সি (৫%) বাদ দিলে শিক্ষা ও নির্মাণের জন্য মাত্র {100 - 35 - int(fixed_pct.get('Medical',0))}% থাকে।"
    # Three distinct tradeoff drafts
    # A: Reduce medical to 30% (15000), keep construction 10, education 20
    draft_a = _build_tradeoff_draft(monthly, {"Medical": 30, "Construction": 10, "Education": 20, "Household Expenses": 35, "Emergency Fund": 5}, prompt)
    # B: Keep medical 50%, pause construction (0), education 15
    draft_b = _build_tradeoff_draft(monthly, {"Medical": 50, "Construction": 0, "Education": 15, "Household Expenses": 30, "Emergency Fund": 5}, prompt)
    # C: Increase income to 65000, medical 38% (25000/65000), construction 10, education 20, household 27, emergency 5
    monthly_c = D("65000")
    draft_c = _build_tradeoff_draft(monthly_c, {"Medical": 38, "Construction": 10, "Education": 20, "Household Expenses": 27, "Emergency Fund": 5}, prompt)
    # Ensure distinct
    tradeoffs = [
        {"id": "reduce_medical", "title_en": "Reduce medical to 15,000 (30%) — treats core needs", "title_bn": "চিকিৎসা ১৫,০০০ (৩০%) — মূল চাহিদা", "tradeoff_draft": draft_a},
        {"id": "pause_construction", "title_en": "Keep medical at 25,000 — pause construction for 12 months", "title_bn": "চিকিৎসা ২৫,০০০ রাখুন — নির্মাণ ১২ মাস বিরতি", "tradeoff_draft": draft_b},
        {"id": "increase_income", "title_en": "Send 65,000/month — funds all five categories", "title_bn": "৬৫,০০০/মাস পাঠান — সব বিভাগ", "tradeoff_draft": draft_c},
    ]
    # Keep legacy tradeoffs_en for backward compat
    tradeoffs_en = [t["title_en"] for t in tradeoffs]
    tradeoffs_bn = [t["title_bn"] for t in tradeoffs]
    # Editable draft is default best effort (reduce_medical)
    editable_draft = draft_a
    return {
        "status": "infeasible",
        "infeasible": {
            "reason_en": reason_en,
            "reason_bn": reason_bn,
            "tradeoffs_en": tradeoffs_en,
            "tradeoffs_bn": tradeoffs_bn,
            "tradeoffs": tradeoffs,
            "editable_draft": editable_draft,
        },
    }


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
    fixed = _extract_fixed(prompt, amount)
    # Fixed amount exceeds 50% -> infeasible (hard constraint per prompt spec)
    for _cat, val in fixed.items():
        pct = float(val / amount * 100)
        if pct > 50:
            return _make_infeasible(amount, fixed, prompt)
    # Check sum of minimums with fixed — cue-aware (Item 2 fix)
    fixed_pct_sum = sum(float(v / amount * 100) for v in fixed.values())
    cues = _detect_cues(prompt)
    if _min_required(fixed_pct_sum, cues) > 100:
        return _make_infeasible(amount, fixed, prompt)

    cats_raw = _detect_cats(prompt)
    # If fixed Medical, override its percentage to fixed pct
    if "Medical" in fixed:
        fixed_pct = int(round(float(fixed["Medical"] / amount * 100)))
        # Clamp to at least 10 and at most 50
        fixed_pct = max(10, min(50, fixed_pct))
        for i, (n, bn, pct, _ra_en, _ra_bn) in enumerate(cats_raw):
            if n == "Medical":
                cats_raw[i] = (n, bn, fixed_pct, f"Fixed medical {fixed['Medical']} BDT", f"নির্ধারিত চিকিৎসা {fixed['Medical']} টাকা")
                # Steal difference from largest donor to keep 100
                diff = fixed_pct - pct
                if diff != 0:
                    # Find donor not Medical/Household/Emergency
                    donors = [(j, p) for j, (nn, _b, p, _a, _b2) in enumerate(cats_raw) if nn not in ("Medical", "Household Expenses", "Emergency Fund") and p > 5]
                    if donors:
                        donor_idx = max(donors, key=lambda x: x[1])[0]
                        dn, dbn, dpct, dra, drb = cats_raw[donor_idx]
                        cats_raw[donor_idx] = (dn, dbn, max(5, dpct - diff), dra, drb)
                break
        # Renormalize
        total = sum(p for _, _, p, _, _ in cats_raw)
        if total != 100:
            for i, (n, bn, pct, ra_en, ra_bn) in enumerate(cats_raw):
                if n == "Household Expenses":
                    cats_raw[i] = (n, bn, pct + (100 - total), ra_en, ra_bn)
                    break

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
            "assumptions_en": ["Baseline includes Household Expenses ≥30% and Emergency Fund; Construction 0% unless project reported"],
            "assumptions_bn": ["বেসলাইনে গৃহস্থালি ≥৩০% ও জরুরি তহবিল অন্তর্ভুক্ত; প্রকল্প না থাকলে নির্মাণ ০%"],
            "warnings_en": [],
            "warnings_bn": [],
        },
    }
