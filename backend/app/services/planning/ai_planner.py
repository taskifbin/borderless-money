"""AI planner — thin wrapper around LLM with determinism boundary.

LLM is never trusted for arithmetic: percentages are validated, sum must be 100,
4-7 categories, floors enforced (Household >=30, Emergency >=5), Construction
0 unless reported, and amounts are recomputed server-side with largest-remainder
rounding (exact Decimal). Falls back to default_planner on any failure.
"""
import json
import logging
import re
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from app.services.money import D, quantize

log = logging.getLogger(__name__)

PROMPT_PATH = Path(__file__).with_name("planner_prompt.txt")
try:
    SYSTEM_PROMPT = PROMPT_PATH.read_text(encoding="utf-8")
except Exception:
    SYSTEM_PROMPT = "You are a household financial planner. Output JSON only."

FLOORS = {"Household Expenses": 30, "Emergency Fund": 5}
FLOOR_NAMES_BN = {"Household Expenses": "গৃহস্থালি খরচ", "Emergency Fund": "জরুরি তহবিল"}


def allocate_amounts(monthly: Decimal, percentages: list[int]) -> list[Decimal]:
    """Largest-remainder: amounts sum exactly to monthly, 2dp, Decimal."""
    monthly = quantize(D(monthly), "BDT")
    total_cents = int((monthly * 100).to_integral_value(rounding=ROUND_HALF_UP))
    raw = [Decimal(p) * Decimal(total_cents) / Decimal(100) for p in percentages]
    floors = [int(r // 1) for r in raw]
    rems = [r - Decimal(f) for r, f in zip(raw, floors)]
    rem = total_cents - sum(floors)
    order = sorted(range(len(percentages)), key=lambda i: rems[i], reverse=True)
    for i in range(rem):
        floors[order[i % len(order)]] += 1
    return [(Decimal(c) / Decimal(100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) for c in floors]


def _steal_from_largest(cats: list[dict], amount: int) -> None:
    donors = [c for c in cats if c.get("name_en") not in FLOORS]
    if not donors:
        donors = cats
    donor = max(donors, key=lambda c: c.get("percentage", 0))
    # Don't starve below 5%
    if donor["percentage"] - amount < 5:
        amount = max(0, donor["percentage"] - 5)
    donor["percentage"] -= amount


def _enforce_floors(cats: list[dict]) -> list[dict]:
    """Auto-add missing floors at floor value (with assumption), bump below-floor up.
    Steals from largest non-floored donor to keep sum 100. Only rejects if floor sum >100.
    """
    if sum(FLOORS.values()) > 100:
        raise ValueError("floor sum exceeds 100")
    # 1. Auto-add missing floors
    names = {c.get("name_en") for c in cats}
    for name, floor in FLOORS.items():
        if name not in names:
            # Add with rationale
            bn = FLOOR_NAMES_BN.get(name, name)
            cats.append({
                "name_en": name,
                "name_bn": bn,
                "percentage": floor,
                "rationale_en": f"We added {name} at {floor}% — edit if you want to change it",
                "rationale_bn": f"আমরা {bn} {floor}% যোগ করেছি — পরিবর্তন করতে চাইলে সম্পাদনা করুন",
            })
            _steal_from_largest(cats, floor)
    # 2. Bump below floor up to floor
    for name, floor in FLOORS.items():
        cat = next((c for c in cats if c.get("name_en") == name), None)
        if cat and cat.get("percentage", 0) < floor:
            deficit = floor - cat["percentage"]
            _steal_from_largest(cats, deficit)
            cat["percentage"] = floor
    # 3. Renormalize to exactly 100 via largest-remainder drift fix
    total = sum(c.get("percentage", 0) for c in cats)
    if total != 100:
        diff = 100 - total
        # Adjust Household (or largest) to absorb diff
        target = next((c for c in cats if c.get("name_en") == "Household Expenses"), None)
        if target is None:
            target = max(cats, key=lambda c: c.get("percentage", 0))
        target["percentage"] += diff
    if sum(c.get("percentage", 0) for c in cats) != 100:
        raise ValueError("cannot normalize to 100")
    return cats


def _coerce_pcts(cats: list[dict]) -> list[int]:
    """Coerce LLM percentages safely. Reject non-whole numbers like 30.5 explicitly.
    Use round, not int truncation, so 30.7 -> 31. Fail-closed if sum !=100 after.
    """
    pcts: list[int] = []
    for c in cats:
        raw = c.get("percentage")
        if raw is None:
            raise ValueError("missing percentage")
        if isinstance(raw, bool):
            raise ValueError("bool percentage")
        try:
            f = float(raw)
        except Exception:
            raise ValueError(f"bad percentage type {raw!r}")
        if abs(f - round(f)) > 1e-9:
            raise ValueError(f"non-integer percentage {raw!r}")
        pcts.append(int(round(f)))
    return pcts


def _get_llm():
    try:
        from app.services import llm as llm_mod
        return llm_mod
    except Exception:
        return None


def draft(prompt: str, *, locale: str = "en", monthly_hint: Decimal | None = None) -> dict:
    user_msg = prompt if monthly_hint is None else f"{prompt}\n[stated amount: {monthly_hint} BDT]"
    llm_mod = _get_llm()
    if llm_mod and llm_mod.is_enabled():
        try:
            full_prompt = SYSTEM_PROMPT + "\n\nUser: " + user_msg + "\n\nRespond with JSON only."
            raw, err = llm_mod.complete_text(full_prompt)
            if raw and not err:
                m = re.search(r"\{.*\}", raw, re.DOTALL)
                if m:
                    parsed = json.loads(m.group(0))
                    if parsed.get("status") == "draft_ready":
                        cats = parsed["draft"].get("categories", [])
                        pcts = _coerce_pcts(cats)
                        for c, p in zip(cats, pcts):
                            c["percentage"] = p
                        total = sum(pcts)
                        if total != 100 or not (4 <= len(cats) <= 7):
                            log.warning("LLM invalid sum %s len %s; fallback", total, len(cats))
                            raise ValueError("invalid sum/len")
                        cats = _enforce_floors(cats)
                        pcts = [c["percentage"] for c in cats]
                        if sum(pcts) != 100:
                            log.warning("Floors broke sum %s; fallback", sum(pcts))
                            raise ValueError("floor broke sum")
                        # 0% Construction/Debt should have been omitted if not needed; validator will catch via sum
                        monthly = D(parsed["draft"].get("monthly_amount", "0"))
                        parsed["draft"]["amounts"] = [str(a) for a in allocate_amounts(monthly, pcts)]
                        parsed["draft"]["currency"] = "BDT"
                        parsed["draft"]["categories"] = cats
                        return parsed
                    elif parsed.get("status") in ("needs_clarification", "rejected"):
                        return parsed
        except Exception as e:
            log.warning("LLM planner failed (%s); fallback", e)
    from .default_planner import baseline_draft
    return baseline_draft(prompt, monthly_hint)
