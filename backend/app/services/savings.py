"""Monthly Remittance Savings & DPS Opening / Recommendation engine.

All calculations use exact `Decimal` arithmetic (`app.services.money`).
DPS interest rates are illustrative market benchmarks for educational
planning, and partner DPS account opening is simulated until live bank/MFS
onboarding APIs are connected.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from app.services import compliance
from app.services import corridor as corridor_cfg
from app.services.money import D, quantize, to_number

SAVINGS_DISCLAIMER = (
    "Illustrative DPS rates only — projected returns use benchmark annual rates "
    "for planning purposes, and DPS account opening in this demo is simulated "
    "(no live bank/MFS deposit account is created). Actual profit rates, "
    "tax/excise deductions, and eligibility depend on the issuing Bangladesh "
    "bank or MFS partner."
)

DPS_TIERS = [
    {
        "id": "mfs_digital_dps",
        "name": "MFS Digital DPS (bKash / Partner Bank)",
        "partner_institution": "bKash / BRAC Bank Digital DPS (Demo Partner)",
        "annual_rate": Decimal("0.070"),
        "min_monthly_bdt": Decimal("500"),
        "min_tenure_months": 12,
        "payout_channel": "BKASH",
        "description": "Flexible monthly auto-save directly inside mobile wallet.",
    },
    {
        "id": "bank_formal_dps",
        "name": "Commercial Bank Formal DPS",
        "partner_institution": "Sonali / Islami Bank Formal Remittance DPS (Demo Partner)",
        "annual_rate": Decimal("0.0775"),
        "min_monthly_bdt": Decimal("1000"),
        "min_tenure_months": 12,
        "payout_channel": "BANK",
        "description": "Scheduled bank DPS linked to formal remittance inflows.",
    },
    {
        "id": "remittance_high_yield_dps",
        "name": "Wage Earner Long-Term Savings Tier",
        "partner_institution": "Agrani / Wage Earners' Welfare DPS (Demo Partner)",
        "annual_rate": Decimal("0.085"),
        "min_monthly_bdt": Decimal("2000"),
        "min_tenure_months": 36,
        "payout_channel": "BANK",
        "description": "Higher-yield 3-to-5 year plan for regular formal remitters.",
    },
]


def _compound_monthly_dps(
    monthly_deposit_bdt: Decimal,
    annual_rate: Decimal,
    tenure_months: int,
) -> tuple[Decimal, Decimal, Decimal]:
    """Return (total_principal, estimated_profit, projected_maturity) in BDT."""
    monthly_rate = annual_rate / Decimal("12")
    balance = Decimal("0")
    for _ in range(tenure_months):
        balance = (balance + monthly_deposit_bdt) * (Decimal("1") + monthly_rate)
    total_principal = quantize(monthly_deposit_bdt * Decimal(tenure_months), "BDT")
    maturity = quantize(balance, "BDT")
    profit = quantize(maturity - total_principal, "BDT")
    return total_principal, profit, maturity


def recommend_dps(
    *,
    monthly_remittance_source: float | str | Decimal = 1000,
    corridor_code: str = corridor_cfg.DEFAULT_CORRIDOR,
    savings_ratio: float | str | Decimal = 0.15,
    monthly_dps_bdt: Optional[float | str | Decimal] = None,
    tenure_months: int = 24,
) -> dict:
    """Compute deterministic DPS recommendations from remittance & savings inputs."""
    remit_src = D(monthly_remittance_source)
    if remit_src <= 0:
        raise ValueError("monthly_remittance_source must be positive")
    if tenure_months < 6 or tenure_months > 120:
        raise ValueError("tenure_months must be between 6 and 120")

    ratio = D(savings_ratio)
    if ratio <= 0 or ratio > Decimal("0.90"):
        raise ValueError("savings_ratio must be in (0, 0.90]")

    cfg = corridor_cfg.load_corridor(corridor_code)
    src_ccy = cfg["source_currency"]
    dest_ccy = cfg["dest_currency"]
    eligible_fx = [D(r["fx"]) for r in cfg["rails"] if r.get("incentive_eligible", True)]
    planning_fx = max(eligible_fx) if eligible_fx else D(cfg["mid_market_rate"])
    incentive_rate = D(cfg["govt_incentive_rate"])

    monthly_gross_bdt = quantize(remit_src * planning_fx, dest_ccy)
    monthly_incentive_bdt = quantize(monthly_gross_bdt * incentive_rate, dest_ccy)

    if monthly_dps_bdt is not None:
        monthly_save = quantize(D(monthly_dps_bdt), dest_ccy)
        if monthly_save <= 0:
            raise ValueError("monthly_dps_bdt must be positive")
    else:
        raw_target = quantize(monthly_gross_bdt * ratio, dest_ccy)
        hundreds = (raw_target / Decimal("100")).quantize(Decimal("1"))
        monthly_save = max(Decimal("500.00"), quantize(hundreds * Decimal("100"), dest_ccy))

    incentive_total_over_tenure = quantize(monthly_incentive_bdt * Decimal(tenure_months), dest_ccy)

    options: list[dict] = []
    eligible_options: list[dict] = []
    for tier in DPS_TIERS:
        meets_min_amt = monthly_save >= tier["min_monthly_bdt"]
        meets_tenure = tenure_months >= tier["min_tenure_months"]
        is_eligible = meets_min_amt and meets_tenure

        principal, profit, maturity = _compound_monthly_dps(
            monthly_save, tier["annual_rate"], tenure_months
        )
        pct_funded_by_incentive = (
            quantize((monthly_incentive_bdt / monthly_save) * Decimal("100"), dest_ccy)
            if monthly_save > 0
            else Decimal("0.00")
        )
        pct_funded_capped = min(Decimal("100.00"), pct_funded_by_incentive)

        reasons = []
        if not meets_min_amt:
            reasons.append(f"Minimum deposit {tier['min_monthly_bdt']} BDT/mo")
        if not meets_tenure:
            reasons.append(f"Minimum tenure {tier['min_tenure_months']} months")

        entry = {
            "id": tier["id"],
            "name": tier["name"],
            "partner_institution": tier["partner_institution"],
            "description": tier["description"],
            "payout_channel": tier["payout_channel"],
            "annual_rate_pct": to_number(quantize(tier["annual_rate"] * Decimal("100"), dest_ccy)),
            "eligible": is_eligible,
            "ineligible_reason": "; ".join(reasons) if reasons else None,
            "monthly_deposit_bdt": to_number(monthly_save),
            "monthly_deposit_exact": str(monthly_save),
            "tenure_months": tenure_months,
            "total_principal_bdt": to_number(principal),
            "total_principal_exact": str(principal),
            "estimated_profit_bdt": to_number(profit),
            "estimated_profit_exact": str(profit),
            "projected_maturity_bdt": to_number(maturity),
            "projected_maturity_exact": str(maturity),
            "incentive_share_of_deposit_pct": to_number(pct_funded_capped),
            "recommended": False,
        }
        options.append(entry)
        if is_eligible:
            eligible_options.append(entry)

    best = (
        max(eligible_options, key=lambda o: D(o["projected_maturity_exact"]))
        if eligible_options
        else options[0]
    )
    best["recommended"] = True

    return {
        "corridor": corridor_code,
        "source_currency": src_ccy,
        "dest_currency": dest_ccy,
        "monthly_remittance_source": to_number(quantize(remit_src, src_ccy)),
        "monthly_remittance_exact": str(quantize(remit_src, src_ccy)),
        "planning_fx_rate": to_number(planning_fx),
        "monthly_gross_bdt": to_number(monthly_gross_bdt),
        "monthly_govt_incentive_bdt": to_number(monthly_incentive_bdt),
        "monthly_govt_incentive_exact": str(monthly_incentive_bdt),
        "incentive_boost_over_tenure_bdt": to_number(incentive_total_over_tenure),
        "incentive_boost_over_tenure_exact": str(incentive_total_over_tenure),
        "recommended_monthly_dps_bdt": to_number(monthly_save),
        "recommended_monthly_dps_exact": str(monthly_save),
        "tenure_months": tenure_months,
        "recommended_tier": best["name"],
        "recommended_tier_id": best["id"],
        "projected_maturity_bdt": best["projected_maturity_bdt"],
        "projected_maturity_exact": best["projected_maturity_exact"],
        "options": options,
        "illustrative_benchmark": True,
        "disclaimer": SAVINGS_DISCLAIMER,
    }


def prepare_dps_opening(
    *,
    monthly_remittance_source: float | str | Decimal,
    corridor_code: str = corridor_cfg.DEFAULT_CORRIDOR,
    savings_ratio: float | str | Decimal = 0.15,
    monthly_dps_bdt: Optional[float | str | Decimal] = None,
    tenure_months: int = 24,
    tier_id: str = "bank_formal_dps",
    account_holder_name: str,
    nominee_name: str,
    nominee_relation: str = "Family",
    payout_account: str,
    auto_fund_from_remittance: bool = True,
) -> dict:
    """Validate eligibility, screen parties, and prepare a DPS account opening.

    All financial numbers are deterministic `Decimal`. Compliance screening runs
    via `app.services.compliance.screen_party`:
      - CLEAR -> status="OPENED", issues a simulated DPS account reference
      - FUZZY_MATCH_REVIEW -> status="REVIEW_PENDING", held for human review
      - BLOCKED -> status="BLOCKED", refused with no account reference
    """
    holder = account_holder_name.strip()
    nominee = nominee_name.strip()
    account = payout_account.strip()
    if len(holder) < 2:
        raise ValueError("account_holder_name must be at least 2 characters")
    if len(nominee) < 2:
        raise ValueError("nominee_name must be at least 2 characters")
    if len(account) < 4:
        raise ValueError("payout_account (bKash/bank account) must be at least 4 characters")

    rec = recommend_dps(
        monthly_remittance_source=monthly_remittance_source,
        corridor_code=corridor_code,
        savings_ratio=savings_ratio,
        monthly_dps_bdt=monthly_dps_bdt,
        tenure_months=tenure_months,
    )
    chosen = next((o for o in rec["options"] if o["id"] == tier_id), None)
    if chosen is None:
        raise ValueError(f"Unknown DPS tier '{tier_id}'")
    if not chosen["eligible"]:
        raise ValueError(
            f"Selected DPS tier '{chosen['name']}' is not eligible: {chosen['ineligible_reason']}"
        )

    sanctions_entries = corridor_cfg.load_sanctions(corridor_code)
    holder_screen = compliance.screen_party(holder, "account_holder", entries=sanctions_entries)
    nominee_screen = compliance.screen_party(nominee, "nominee", entries=sanctions_entries)
    statuses = {holder_screen["status"], nominee_screen["status"]}

    if "BLOCKED" in statuses:
        compliance_status = "BLOCKED"
        account_status = "BLOCKED"
        account_ref = None
        opened_at = None
        next_due = None
    elif "FUZZY_MATCH_REVIEW" in statuses:
        compliance_status = "FUZZY_MATCH_REVIEW"
        account_status = "REVIEW_PENDING"
        account_ref = None
        opened_at = None
        next_due = None
    else:
        compliance_status = "CLEAR"
        account_status = "OPENED"
        now = datetime.now(timezone.utc)
        account_ref = f"DPS-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}"
        opened_at = now
        next_due = (now + timedelta(days=30)).strftime("%Y-%m-%d")

    return {
        "recommendation": rec,
        "chosen_option": chosen,
        "account_ref": account_ref,
        "status": account_status,
        "compliance_status": compliance_status,
        "screened_parties": [holder_screen, nominee_screen],
        "account_holder_name": holder,
        "nominee_name": nominee,
        "nominee_relation": nominee_relation.strip() or "Family",
        "payout_account": account,
        "auto_fund_from_remittance": bool(auto_fund_from_remittance),
        "opened_at": opened_at,
        "next_installment_date": next_due,
        "simulated": True,
        "disclaimer": SAVINGS_DISCLAIMER,
    }
