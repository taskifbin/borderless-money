"""anomaly_rules — pure, deterministic per-transaction checks.

Every rule is a pure function: (txn, history) -> dict|None.
  txn: dict with at minimum {transaction_id, amount, created_at, recipient_id/recipient_name,
         sender_id, recipient_wallet/bank fields optional, geo optional}
  history: list[dict] prior transactions for same sender (already filtered)

Returned flag (when triggered):
  {reason, rule_id, severity, evidence_type, evidence_json}

Thresholds are config-driven from backend/config/fraud_rules.json when present,
else compile-time defaults (disclosed inline). No DB, no LLM, no side effects.

Reuse money.D for all monetary comparisons. Deterministic.
"""

from __future__ import annotations

import json
import statistics
from datetime import datetime, timezone
from pathlib import Path

from app.services.money import D

_CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "fraud_rules.json"

_DEFAULTS = {
    "velocity_spike": {
        "rule_id": "velocity_spike_v1",
        "window_hr_threshold": 5,   # >5 in last hour => flag
        "window_24h_threshold": 20,  # >20 in last 24h => flag
        "severity": {
            "low_min": 6,
            "low_max": 10,
            "medium_min": 11,
            "medium_max": 20,
            # >20 => HIGH (from 24h path) or also hr count >20 -> HIGH
        },
    },
    "amount_anomaly": {
        "rule_id": "amount_anomaly_v1",
        "multiplier": 5,
        "min_amount": 500,
        "min_prior": 10,
    },
    "new_recipient_large": {
        "rule_id": "new_recipient_large_v1",
        "prior_threshold": 3,  # <3 prior to same recipient
        "amount_threshold": 2000,
    },
    "recipient_detail_change": {
        "rule_id": "recipient_detail_change_v1",
        "window_hours": 24,
    },
}


def _load_config() -> dict:
    try:
        if _CONFIG_PATH.exists():
            with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                user = json.load(f)
            # shallow merge per-rule so partial files work
            cfg = {k: dict(v) for k, v in _DEFAULTS.items()}
            for k, v in user.items():
                if k in cfg and isinstance(v, dict):
                    cfg[k] = {**cfg[k], **v}
                    # nested severity merge
                    if "severity" in v and isinstance(v["severity"], dict):
                        cfg[k]["severity"] = {**_DEFAULTS[k].get("severity", {}), **v["severity"]}
                else:
                    cfg[k] = v
            return cfg
    except Exception:
        pass
    return _DEFAULTS


CONFIG = _load_config()


def _parse_dt(value) -> datetime | None:
    if isinstance(value, datetime):
        dt = value
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    if isinstance(value, str):
        try:
            # handle Z suffix
            s = value.replace("Z", "+00:00")
            dt = datetime.fromisoformat(s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except Exception:
            return None
    return None


def _severity_for_velocity(count_1h: int, count_24h: int) -> str:
    # Highest applicable severity wins.
    # Spec: LOW 6-10, MEDIUM 11-20, HIGH >20
    sev_cfg = CONFIG["velocity_spike"]["severity"]
    low_min = int(sev_cfg.get("low_min", 6))
    low_max = int(sev_cfg.get("low_max", 10))
    med_min = int(sev_cfg.get("medium_min", 11))
    med_max = int(sev_cfg.get("medium_max", 20))
    # counts beyond window thresholds
    max_count = max(count_1h, count_24h)
    if max_count > med_max:
        return "HIGH"
    if med_min <= max_count <= med_max:
        return "MEDIUM"
    if low_min <= max_count <= low_max:
        return "LOW"
    # flagged due to >5/hr but count 6-10 -> LOW handled; if we are flagged at all then 6+
    # defensive: if count is 5? spec says >5 triggers, so min flagged count is 6 -> LOW
    return "LOW"


# ---------------------------------------------------------------------------
# Pure rule functions
# ---------------------------------------------------------------------------

def rule_velocity_spike(txn: dict, history: list[dict]) -> dict | None:
    """Flag if >5 tx in last hour OR >20 in last 24h.

    history should contain prior txns for same sender, each with created_at.
    txn must have created_at.
    """
    cfg = CONFIG["velocity_spike"]
    hr_threshold = int(cfg.get("window_hr_threshold", 5))
    d_threshold = int(cfg.get("window_24h_threshold", 20))

    txn_dt = _parse_dt(txn.get("created_at")) or datetime.now(timezone.utc)

    count_1h = 0
    count_24h = 0
    for h in history:
        h_dt = _parse_dt(h.get("created_at"))
        if h_dt is None:
            continue
        delta_s = (txn_dt - h_dt).total_seconds()
        if 0 <= delta_s <= 3600:
            count_1h += 1
        if 0 <= delta_s <= 86400:
            count_24h += 1

    flagged = count_1h > hr_threshold or count_24h > d_threshold
    if not flagged:
        return None

    severity = _severity_for_velocity(count_1h, count_24h)

    # Include counts in evidence, never raw PII (amount not needed here)
    evidence = {
        "count_1h": count_1h,
        "count_24h": count_24h,
        "threshold_1h": hr_threshold,
        "threshold_24h": d_threshold,
        "transaction_id": str(txn.get("transaction_id", "")),
        "sender_id": str(txn.get("sender_id", ""))[:16] + "***" if txn.get("sender_id") else None,
    }
    return {
        "reason": "VELOCITY_SPIKE",
        "rule_id": cfg.get("rule_id", "velocity_spike_v1"),
        "severity": severity,
        "evidence_type": "velocity_counts",
        "evidence_json": evidence,
        "count_1h": count_1h,
        "count_24h": count_24h,
    }


def rule_amount_anomaly(txn: dict, history: list[dict]) -> dict | None:
    """Flag if amount > 5*median(last30) AND > 500. Requires >=10 prior.

    history is expected to contain last 30 days already, but we also filter to 30d.
    """
    cfg = CONFIG["amount_anomaly"]
    multiplier = D(cfg.get("multiplier", 5))
    min_amount = D(cfg.get("min_amount", 500))
    min_prior = int(cfg.get("min_prior", 10))

    txn_dt = _parse_dt(txn.get("created_at")) or datetime.now(timezone.utc)
    # Filter to last 30 days of history for median
    recent = []
    for h in history:
        h_dt = _parse_dt(h.get("created_at"))
        if h_dt is None:
            # if no timestamp, include — conservative
            recent.append(h)
            continue
        delta_days = (txn_dt - h_dt).total_seconds() / 86400
        if 0 <= delta_days <= 30:
            recent.append(h)

    if len(recent) < min_prior:
        return None

    # Need numeric amounts
    amounts = []
    for h in recent:
        amt = h.get("amount") if "amount" in h else h.get("amount_source")
        if amt is None:
            continue
        try:
            amounts.append(D(amt))
        except Exception:
            continue

    if len(amounts) < min_prior:
        return None

    sorted_amts = sorted(amounts)
    mid = len(sorted_amts) // 2
    if len(sorted_amts) % 2 == 1:
        median = sorted_amts[mid]
    else:
        median = (sorted_amts[mid - 1] + sorted_amts[mid]) / D(2)

    # Guard against zero / tiny median (use D comparison)
    if median <= D(0):
        return None

    try:
        txn_amt = D(txn.get("amount") if "amount" in txn else txn.get("amount_source") or 0)
    except Exception:
        return None

    threshold_amt = median * multiplier
    # Spec: >5*median AND >500
    if txn_amt > threshold_amt and txn_amt > min_amount:
        # Severity: amount relative to median threshold
        # LOW 5-10x? Not defined beyond default; we keep HIGH for extreme >10x or large absolute.
        # Deterministic simple: >10*median => HIGH, else MEDIUM (since flagged already implies at least MEDIUM)
        severity = "HIGH" if txn_amt > median * D(10) else "MEDIUM"
        evidence = {
            "median_last30": str(median),
            "multiplier": str(multiplier),
            "threshold_amount": str(threshold_amt),
            "transaction_amount": str(txn_amt),
            "min_amount": str(min_amount),
            "prior_count": len(amounts),
        }
        return {
            "reason": "AMOUNT_ANOMALY",
            "rule_id": cfg.get("rule_id", "amount_anomaly_v1"),
            "severity": severity,
            "evidence_type": "amount_vs_median",
            "evidence_json": evidence,
            "median": median,
            "threshold": threshold_amt,
        }
    return None


def rule_new_recipient_large(txn: dict, history: list[dict]) -> dict | None:
    """Flag if recipient is new (<3 prior) AND amount > 2000."""
    cfg = CONFIG["new_recipient_large"]
    prior_threshold = int(cfg.get("prior_threshold", 3))  # < this => new
    amount_threshold = D(cfg.get("amount_threshold", 2000))

    try:
        txn_amt = D(txn.get("amount") if "amount" in txn else txn.get("amount_source") or 0)
    except Exception:
        return None

    if txn_amt <= amount_threshold:
        return None

    # recipient identity: prefer recipient_id, fall back to recipient_name lower normalized
    txn_recip = txn.get("recipient_id") or txn.get("recipient_name") or txn.get("recipient_account")
    if txn_recip is None:
        # cannot determine new-recipient without identifier -> no flag
        return None
    txn_recip_norm = str(txn_recip).strip().lower()

    count_same_recip = 0
    for h in history:
        h_recip = h.get("recipient_id") or h.get("recipient_name") or h.get("recipient_account")
        if h_recip is None:
            continue
        if str(h_recip).strip().lower() == txn_recip_norm:
            count_same_recip += 1

    if count_same_recip < prior_threshold:
        severity = "HIGH" if txn_amt > amount_threshold * D(2) else "MEDIUM"
        evidence = {
            "recipient_key": txn_recip_norm[:4] + "***" if len(txn_recip_norm) > 4 else "***",
            "prior_count_same_recipient": count_same_recip,
            "threshold_prior": prior_threshold,
            "transaction_amount": str(txn_amt),
            "amount_threshold": str(amount_threshold),
        }
        return {
            "reason": "NEW_RECIPIENT_LARGE",
            "rule_id": cfg.get("rule_id", "new_recipient_large_v1"),
            "severity": severity,
            "evidence_type": "new_recipient_large",
            "evidence_json": evidence,
            "prior_count": count_same_recip,
        }
    return None


def rule_recipient_detail_change(txn: dict, history: list[dict]) -> dict | None:
    """Flag if bank/wallet changed within 24h for same recipient.

    Compares recipient bank/wallet identifier fields between txn and most recent
    prior transaction to same recipient within 24h. Bounded keys: bank_code,
    wallet_id, recipient_bank, recipient_wallet, payout_method etc.
    No PII blobs — only hashed or truncated hints in evidence.
    """
    cfg = CONFIG["recipient_detail_change"]
    window_hours = float(cfg.get("window_hours", 24))

    txn_dt = _parse_dt(txn.get("created_at")) or datetime.now(timezone.utc)
    txn_recip = txn.get("recipient_id") or txn.get("recipient_name")
    if txn_recip is None:
        return None
    txn_recip_norm = str(txn_recip).strip().lower()

    # Extract recipient payout detail field deterministically
    def _detail(h: dict) -> str | None:
        for key in ("recipient_wallet", "recipient_bank", "recipient_account", "wallet_id", "bank_account", "payout_handle"):
            v = h.get(key)
            if v:
                return str(v).strip()
        return None

    txn_detail = _detail(txn)
    if not txn_detail:
        return None

    # Find most recent prior to same recipient within window
    for h in sorted(history, key=lambda x: _parse_dt(x.get("created_at")) or datetime.min.replace(tzinfo=timezone.utc), reverse=True):
        h_recip = h.get("recipient_id") or h.get("recipient_name")
        if h_recip is None:
            continue
        if str(h_recip).strip().lower() != txn_recip_norm:
            continue
        h_dt = _parse_dt(h.get("created_at"))
        if h_dt is None:
            continue
        delta_h = (txn_dt - h_dt).total_seconds() / 3600
        if delta_h < 0 or delta_h > window_hours:
            # history sorted descending so once we exceed window we can continue but not break
            # since there may be closer entries; but we already ordered recent first
            if delta_h > window_hours:
                # older than window, but we want only the most recent within window: already checked newest
                # so if newest beyond window, no flag
                break
            continue
        h_detail = _detail(h)
        if h_detail is None:
            continue
        if h_detail != txn_detail:
            evidence = {
                "window_hours": window_hours,
                "hours_since_last_detail": round(delta_h, 2),
                "prior_detail_hash": str(hash(h_detail) & 0xFFFFFF),  # short hash, not reversible
                "new_detail_hash": str(hash(txn_detail) & 0xFFFFFF),
            }
            return {
                "reason": "RECIPIENT_DETAIL_CHANGE",
                "rule_id": cfg.get("rule_id", "recipient_detail_change_v1"),
                "severity": "MEDIUM",
                "evidence_type": "detail_change_24h",
                "evidence_json": evidence,
            }
        else:
            # same detail as most recent -> no change
            return None
    return None


def run_all_anomaly_rules(txn: dict, history: list[dict]) -> list[dict]:
    """Run all pure anomaly rules; returns list of flag dicts (0..n)."""
    results: list[dict] = []
    for fn in (rule_velocity_spike, rule_amount_anomaly, rule_new_recipient_large, rule_recipient_detail_change):
        flag = fn(txn, history)
        if flag is not None:
            results.append(flag)
    return results
