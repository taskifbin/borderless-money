"""AI planner — thin wrapper around LLM with determinism boundary.

LLM is never trusted for arithmetic: percentages are validated, sum must be 100,
4-7 categories, and amounts are recomputed server-side with largest-remainder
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
                        total = sum(int(c.get("percentage", 0)) for c in cats)
                        if total != 100 or not (4 <= len(cats) <= 7):
                            log.warning("LLM invalid sum %s len %s; fallback", total, len(cats))
                            raise ValueError("invalid sum")
                        monthly = D(parsed["draft"].get("monthly_amount", "0"))
                        parsed["draft"]["amounts"] = [str(a) for a in allocate_amounts(monthly, [int(c["percentage"]) for c in cats])]
                        parsed["draft"]["currency"] = "BDT"
                        return parsed
                    elif parsed.get("status") in ("needs_clarification", "rejected"):
                        return parsed
        except Exception as e:
            log.warning("LLM planner failed (%s); fallback", e)
    from .default_planner import baseline_draft
    return baseline_draft(prompt, monthly_hint)
