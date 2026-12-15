import json
from pathlib import Path
from decimal import Decimal
from functools import lru_cache

CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "protection_tiers.json"

@lru_cache(maxsize=1)
def load_config() -> dict:
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

def get_tier_by_points(points: int) -> dict | None:
    cfg = load_config()
    tiers = sorted(cfg.get("tiers", []), key=lambda t: t.get("required_points", 0))
    best = None
    for tier in tiers:
        if points >= tier.get("required_points", 999999):
            best = tier
    return best

def get_next_tier(points: int) -> dict | None:
    cfg = load_config()
    tiers = sorted(cfg.get("tiers", []), key=lambda t: t.get("required_points", 0))
    for tier in tiers:
        if points < tier.get("required_points", 999999):
            return tier
    return None

def is_pathway_rail(rail_name: str) -> bool:
    cfg = load_config()
    rails = cfg.get("pathway_rails", [])
    # Normalize: rail_name may be like "Stellar Hybrid Anchor → BKASH", we check if any pathway rail is substring
    name_lower = (rail_name or "").lower()
    for r in rails:
        if r.lower() in name_lower or name_lower in r.lower():
            return True
        # Also check rail part before arrow
        base = rail_name.split("→")[0].strip().lower() if "→" in rail_name else name_lower
        if r.lower() == base or r.lower().replace("_"," ") in base:
            return True
    return False

def points_for_transfer(amount_aed: Decimal, is_pathway: bool) -> int:
    cfg = load_config()
    rules = cfg.get("point_rules", {})
    min_send = Decimal(str(rules.get("min_send_aed_for_pathway_credit", "1000.00")))
    if is_pathway:
        if amount_aed < min_send:
            return 0
        per_100 = int(rules.get("per_100_aed_on_xpay_pathway", 10))
    else:
        per_100 = int(rules.get("per_100_aed_on_external_rail", 2))
    # floor(amount /100) * points
    units = int(amount_aed // Decimal("100"))
    return units * per_100

def points_for_savings(balance_bdt: Decimal) -> int:
    cfg = load_config()
    rules = cfg.get("point_rules", {})
    per_1000 = int(rules.get("savings_balance_bdt_per_1000_per_month", 5))
    units = int(balance_bdt // Decimal("1000"))
    return units * per_1000
