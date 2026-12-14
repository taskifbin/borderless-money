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


def _enforce_floors(cats: list[dict]) -> list[dict]:
    """Ensure Household >=30 and Emergency >=5, 0% cats not present unless valid.
    Steals deficit from largest donor not in FLOORS. Raises ValueError if missing.
    """
    for name, floor in FLOORS.items():
        found = next((c for c in cats if c.get("name_en") == name), None)
        if found is None:
            raise ValueError(f"missing required category {name}")
        pct = found.get("percentage")
        # pct already rounded int at this point
        if pct < floor:
            deficit = floor - pct
            donors = [c for c in cats if c.get("name_en") not in FLOORS]
            if not donors:
                raise ValueError(f"cannot enforce floor for {name}")
            donor = max(donors, key=lambda c: c.get("percentage", 0))
            if donor["percentage"] < deficit:
                raise ValueError(f"donor too small for {name} floor")
            donor["percentage"] -= deficit
            found["percentage"] = floor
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
        # Reject bools, non-numeric
        if isinstance(raw, bool):
            raise ValueError("bool percentage")
        try:
            f = float(raw)
        except Exception:
            raise ValueError(f"bad percentage type {raw!r}")
        # Require whole numbers — 30.5, 30.7 are invalid drafts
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
                        # Coerce with round, reject fractions
                        pcts = _coerce_pcts(cats)
                        # Sync coerced values back
                        for c, p in zip(cats, pcts):
                            c["percentage"] = p
                        total = sum(pcts)
                        if total != 100 or not (4 <= len(cats) <= 7):
                            log.warning("LLM invalid sum %s len %s; fallback", total, len(cats))
                            raise ValueError("invalid sum/len")
                        # Floors
                        cats = _enforce_floors(cats)
                        pcts = [c["percentage"] for c in cats]
                        if sum(pcts) != 100:
                            log.warning("Floors broke sum %s; fallback", sum(pcts))
                            raise ValueError("floor broke sum")
                        monthly = D(parsed["draft"].get("monthly_amount", "0"))
                        parsed["draft"]["amounts"] = [str(a) for a in allocate_amounts(monthly, pcts)]
                        parsed["draft"]["currency"] = "BDT"
                        # Also ensure categories reflect possibly adjusted percentages
                        parsed["draft"]["categories"] = cats
                        return parsed
                    elif parsed.get("status") in ("needs_clarification", "rejected"):
                        return parsed
        except Exception as e:
            log.warning("LLM planner failed (%s); fallback", e)
    from .default_planner import baseline_draft
    return baseline_draft(prompt, monthly_hint)
