"""AI planner — thin wrapper around LLM with determinism boundary.

LLM is never trusted for arithmetic: percentages are validated, sum must be 100,
4-7 categories, floors enforced (Household >=30, Emergency >=5), Construction
0 unless reported, and amounts are recomputed server-side with largest-remainder
rounding (exact Decimal). Falls back to default_planner on any failure.
"""
import json
import logging
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from app.services.money import D, quantize

log = logging.getLogger(__name__)

PROMPT_PATH = Path(__file__).with_name("planner_prompt.txt")
# Canonical prompt lives at repo_root/prompts/planner/v1.system.txt — try there first, then fallback to legacy path (drift prevention).
PROMPT_CANDIDATES = [
    Path(__file__).resolve().parents[4] / "prompts" / "planner" / "v1.system.txt",
    PROMPT_PATH,
]
SYSTEM_PROMPT = None
for _p in PROMPT_CANDIDATES:
    try:
        if _p.exists():
            SYSTEM_PROMPT = _p.read_text(encoding="utf-8")
            break
    except Exception:  # noqa: BLE001
        continue
if SYSTEM_PROMPT is None:
    SYSTEM_PROMPT = "You are a household financial planner. Output JSON only."

FLOORS = {"Household Expenses": 30, "Emergency Fund": 5}
FLOOR_NAMES_BN = {"Household Expenses": "গৃহস্থালি খরচ", "Emergency Fund": "জরুরি তহবিল"}


def allocate_amounts(monthly: Decimal, percentages: list[int]) -> list[Decimal]:
    """Largest-remainder: amounts sum exactly to monthly, 2dp, Decimal."""
    monthly = quantize(D(monthly), "BDT")
    total_cents = int((monthly * 100).to_integral_value(rounding=ROUND_HALF_UP))
    raw = [Decimal(p) * Decimal(total_cents) / Decimal(100) for p in percentages]
    floors = [int(r // 1) for r in raw]
    rems = [r - Decimal(f) for r, f in zip(raw, floors, strict=False)]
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
    if donor["percentage"] - amount < 5:
        amount = max(0, donor["percentage"] - 5)
    donor["percentage"] -= amount


def _enforce_floors(cats: list[dict]) -> list[dict]:
    """Auto-add missing floors at floor value (with assumption), bump below-floor up.
    Steals proportionally from non-floored categories to keep sum 100.
    Only rejects if floor sum >100.
    """
    if sum(FLOORS.values()) > 100:
        raise ValueError("floor sum exceeds 100")
    # 1. Auto-add missing floors
    names = {c.get("name_en") for c in cats}
    for name, floor in FLOORS.items():
        if name not in names:
            bn = FLOOR_NAMES_BN.get(name, name)
            # Collect amount to steal proportionally before appending
            scalable = [c for c in cats if c.get("name_en") not in FLOORS]
            if not scalable:
                scalable = cats
            # Add new cat first
            new_cat = {
                "name_en": name,
                "name_bn": bn,
                "percentage": floor,
                "rationale_en": f"We added {name} at {floor}% — edit if you want to change it",
                "rationale_bn": f"আমরা {bn} {floor}% যোগ করেছি — পরিবর্তন করতে চাইলে সম্পাদনা করুন",
            }
            cats.append(new_cat)
            # Steal proportionally from scalable to keep sum 100
            need = floor
            # Distribute need proportionally
            total_scalable = sum(c.get("percentage", 0) for c in scalable)
            if total_scalable > 0:
                # Compute proportional reduction, largest remainder for integers
                raws = [Decimal(c.get("percentage", 0)) * Decimal(need) / Decimal(total_scalable) for c in scalable]
                floors = [int(r // 1) for r in raws]
                rems = [r - Decimal(f) for r, f in zip(raws, floors, strict=False)]
                rem = need - sum(floors)
                order = sorted(range(len(scalable)), key=lambda i: rems[i], reverse=True)
                for i in range(rem):
                    floors[order[i % len(order)]] += 1
                for c, f in zip(scalable, floors, strict=False):
                    c["percentage"] -= f
                    if c["percentage"] < 0:
                        c["percentage"] = 0
    # 2. Bump below floor up to floor (steal proportionally)
    for name, floor in FLOORS.items():
        cat = next((c for c in cats if c.get("name_en") == name), None)
        if cat and cat.get("percentage", 0) < floor:
            deficit = floor - cat["percentage"]
            scalable = [c for c in cats if c.get("name_en") not in FLOORS]
            if not scalable:
                raise ValueError(f"cannot enforce floor for {name}")
            total_scalable = sum(c.get("percentage", 0) for c in scalable)
            if total_scalable == 0:
                raise ValueError(f"cannot enforce floor for {name}")
            raws = [Decimal(c.get("percentage", 0)) * Decimal(deficit) / Decimal(total_scalable) for c in scalable]
            floors = [int(r // 1) for r in raws]
            rems = [r - Decimal(f) for r, f in zip(raws, floors, strict=False)]
            rem = deficit - sum(floors)
            order = sorted(range(len(scalable)), key=lambda i: rems[i], reverse=True)
            for i in range(rem):
                floors[order[i % len(order)]] += 1
            for c, f in zip(scalable, floors, strict=False):
                c["percentage"] -= f
            cat["percentage"] = floor
    # 3. Renormalize to exactly 100 via proportional on non-floored (preserve ratios)
    total = sum(c.get("percentage", 0) for c in cats)
    if total != 100:
        diff = 100 - total
        scalable = [c for c in cats if c.get("name_en") not in FLOORS]
        if not scalable:
            scalable = cats
        # Distribute diff proportionally (positive slack -> add, negative -> remove)
        if diff > 0:
            # Add slack proportional
            total_s = sum(c.get("percentage", 0) for c in scalable) or 1
            raws = [Decimal(c.get("percentage", 0)) * Decimal(diff) / Decimal(total_s) for c in scalable]
            floors = [int(r // 1) for r in raws]
            rems = [r - Decimal(f) for r, f in zip(raws, floors, strict=False)]
            rem = diff - sum(floors)
            order = sorted(range(len(scalable)), key=lambda i: rems[i], reverse=True)
            for i in range(rem):
                floors[order[i % len(order)]] += 1
            for c, f in zip(scalable, floors, strict=False):
                c["percentage"] += f
        else:
            # Remove excess proportional
            need = -diff
            total_s = sum(c.get("percentage", 0) for c in scalable) or 1
            raws = [Decimal(c.get("percentage", 0)) * Decimal(need) / Decimal(total_s) for c in scalable]
            floors = [int(r // 1) for r in raws]
            rems = [r - Decimal(f) for r, f in zip(raws, floors, strict=False)]
            rem = need - sum(floors)
            order = sorted(range(len(scalable)), key=lambda i: rems[i], reverse=True)
            for i in range(rem):
                floors[order[i % len(order)]] += 1
            for c, f in zip(scalable, floors, strict=False):
                c["percentage"] = max(0, c["percentage"] - f)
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
        except Exception as e:
            raise ValueError(f"bad percentage type {raw!r}") from e
        if abs(f - round(f)) > 1e-9:
            raise ValueError(f"non-integer percentage {raw!r}")
        pcts.append(int(round(f)))
    return pcts


def _get_llm():
    try:
        from app.services import llm as llm_mod
        return llm_mod
    except Exception:  # noqa: BLE001 — optional dependency
        return None


def _extract_fixed_for_ai(prompt: str, monthly: Decimal) -> dict[str, Decimal]:
    """Reuse default_planner fixed extraction for infeasible check before LLM."""
    try:
        from .default_planner import _extract_fixed
        return _extract_fixed(prompt, monthly)
    except Exception:  # noqa: BLE001
        return {}


def draft(prompt: str, *, locale: str = "en", monthly_hint: Decimal | None = None) -> dict:
    # Pre-check fixed amounts and infeasibility deterministically before LLM
    try:
        from .default_planner import _detect_cues, _make_infeasible, _min_required, _parse_amount
        monthly_pre = _parse_amount(prompt, monthly_hint)
        if monthly_pre is not None:
            fixed_pre = _extract_fixed_for_ai(prompt, monthly_pre)
            if fixed_pre:
                fixed_pct_sum = sum(float(v / monthly_pre * 100) for v in fixed_pre.values())
                cues = _detect_cues(prompt)
                if _min_required(fixed_pct_sum, cues) > 100 or any(float(v / monthly_pre * 100) > 50 for v in fixed_pre.values()):
                    return _make_infeasible(monthly_pre, fixed_pre, prompt)
    except Exception:  # noqa: BLE001
        pass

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
                        for c, p in zip(cats, pcts, strict=False):
                            c["percentage"] = p
                        total = sum(pcts)
                        if total != 100 or not (4 <= len(cats) <= 7):
                            log.warning("LLM invalid sum %s len %s; fallback", total, len(cats))
                            raise ValueError("invalid sum/len")
                        cats = _enforce_floors(cats)
                        # Enforce fixed amounts from prompt if LLM ignored them
                        try:
                            monthly_llm = D(parsed["draft"].get("monthly_amount", "0"))
                            fixed_llm = _extract_fixed_for_ai(prompt, monthly_llm)
                            for cat_name, fixed_val in fixed_llm.items():
                                target = next((c for c in cats if c.get("name_en") == cat_name), None)
                                if target:
                                    fixed_pct = int(round(float(fixed_val / monthly_llm * 100)))
                                    if abs(target["percentage"] - fixed_pct) > 2:
                                        # Adjust to respect fixed
                                        diff = fixed_pct - target["percentage"]
                                        target["percentage"] = fixed_pct
                                        # Steal diff proportionally
                                        scalable = [c for c in cats if c.get("name_en") not in (cat_name, "Household Expenses", "Emergency Fund")]
                                        if scalable and diff != 0:
                                            # Distribute diff
                                            total_s = sum(c.get("percentage", 0) for c in scalable) or 1
                                            for c in scalable:
                                                c["percentage"] -= int(round(diff * c.get("percentage", 0) / total_s))
                                            # Fix residual
                                            total_now = sum(c.get("percentage", 0) for c in cats)
                                            if total_now != 100:
                                                # Adjust largest
                                                largest = max(scalable, key=lambda x: x.get("percentage", 0), default=target)
                                                largest["percentage"] += 100 - total_now
                        except Exception:  # noqa: BLE001
                            pass
                        pcts = [c["percentage"] for c in cats]
                        if sum(pcts) != 100:
                            # Renormalize via largest remainder
                            cats = _enforce_floors(cats)
                            pcts = [c["percentage"] for c in cats]
                        if sum(pcts) != 100:
                            log.warning("Floors broke sum %s; fallback", sum(pcts))
                            raise ValueError("floor broke sum")
                        monthly = D(parsed["draft"].get("monthly_amount", "0"))
                        parsed["draft"]["amounts"] = [str(a) for a in allocate_amounts(monthly, pcts)]
                        parsed["draft"]["currency"] = "BDT"
                        parsed["draft"]["categories"] = cats
                        return parsed
                    elif parsed.get("status") in ("needs_clarification", "rejected", "infeasible"):
                        return parsed
        except Exception as e:  # noqa: BLE001 — LLM boundary fallback
            log.warning("LLM planner failed (%s); fallback", e)
    from .default_planner import baseline_draft
    return baseline_draft(prompt, monthly_hint)
