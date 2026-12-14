"""FX & channel-fee data ingestion service.

Supports three tiered data sources (matching corridor & partner reality):
  1. Public website API call (`open.er-api.com/v6/latest/{source}`) for
     live mid-market reference rates, cached in-memory with a TTL.
  2. Partner auto-push feed (`ingest_partner_feed`) for exchange houses and
     MTOs whose rates/per-channel fees are not published on a public website.
  3. Deterministic static corridor snapshot fallback (`data/fx_rates.json` and
     `config/corridors/*.json`) when offline or external calls fail.

All monetary values are handled with exact `Decimal` via `app.services.money`.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import tempfile
import threading
import time
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Callable, Optional

from app.services import corridor as corridor_cfg
from app.services.extractors import extract_bangladesh_bank_usd_bdt, extract_json_rate
from app.services.money import D, quantize, to_number

logger = logging.getLogger(__name__)
_DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "fx_rates.json"
_LIVE_CACHE_FILE = Path(
    os.environ.get(
        "XPAY_FX_CACHE_PATH",
        str(Path(__file__).resolve().parents[2] / "data" / "fx_rates_live.json"),
    )
)
PUBLIC_FX_URL_TEMPLATE = "https://open.er-api.com/v6/latest/{source}"
SECONDARY_FX_URL_TEMPLATE = "https://api.exchangerate-api.com/v4/latest/{source}"
BANGLADESH_BANK_URL = "https://www.bb.org.bd/en/index.php/econdata/exchangerate"
CACHE_TTL_SECONDS = 900  # 15 minutes
_LIVE_CACHE_LOCK = threading.Lock()


def _load() -> dict:
    try:
        with open(_DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"mid_market": {"AED_BDT": 33.15}, "updated": "static-fallback"}


_SNAPSHOT = _load()
_PUBLIC_CACHE: dict[str, tuple[float, dict]] = {}
_PARTNER_FEEDS: dict[str, dict] = {}
_LAST_PUBLIC_RATES = {}


def _load_persisted_rates(path: Path | None = None) -> dict[str, dict]:
    cache_path = path or _LIVE_CACHE_FILE
    try:
        with cache_path.open("r", encoding="utf-8") as cache_file:
            data = json.load(cache_file)
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Unable to read persisted FX cache at %s: %s", cache_path, exc)
        return {}

    rates = data.get("rates") if isinstance(data, dict) else None
    if not isinstance(rates, dict):
        logger.warning("Persisted FX cache at %s has an invalid shape", cache_path)
        return {}

    valid_rates: dict[str, dict] = {}
    for pair_key, payload in rates.items():
        if not isinstance(pair_key, str) or not isinstance(payload, dict) or payload.get("ok") is not True:
            continue
        try:
            rate = D(payload["rate_exact"])
        except (KeyError, TypeError, ValueError, ArithmeticError):
            logger.warning("Ignoring invalid persisted FX rate for %s", pair_key)
            continue
        if rate <= 0 or not isinstance(payload.get("fetched_at"), str):
            logger.warning("Ignoring invalid persisted FX rate for %s", pair_key)
            continue
        valid_rates[pair_key] = payload
    return valid_rates


_LAST_PUBLIC_RATES.update(_load_persisted_rates())


def _persist_public_rate(pair_key: str, payload: dict, path: Path | None = None) -> None:
    cache_path = path or _LIVE_CACHE_FILE
    with _LIVE_CACHE_LOCK:
        rates = _load_persisted_rates(cache_path)
        rates[pair_key] = payload
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=cache_path.parent,
                prefix=f"{cache_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as cache_file:
                temp_path = Path(cache_file.name)
                json.dump({"rates": rates}, cache_file, separators=(",", ":"))
                cache_file.flush()
                os.fsync(cache_file.fileno())
            os.replace(temp_path, cache_path)
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)


def get_mid_market(source: str = "AED", dest: str = "BDT") -> float:
    """Mid-market rate for the corridor (demo snapshot)."""
    mid = _SNAPSHOT.get("mid_market", 33.15)
    if isinstance(mid, dict):  # defensive: keyed form {"AED_BDT": 33.15}
        mid = mid.get(f"{source}_{dest}", 33.15)
    return float(mid)


def snapshot_meta() -> dict:
    return {
        "pair": "AED/BDT",
        "mid_market": get_mid_market(),
        "updated": _SNAPSHOT.get("updated"),
        "source": _SNAPSHOT.get("source"),
    }


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_public_fx(
    source: str = "AED",
    dest: str = "BDT",
    *,
    timeout: int = 3,
    force_refresh: bool = False,
    opener: Optional[Callable] = None,
) -> dict:
    """Fetch live public mid-market rate from open.er-api.com with TTL cache.

    Never raises: returns {"ok": False, "error": ...} on network/parse error
    so callers seamlessly fall back to partner feeds or corridor snapshots.
    """
    src = source.upper().strip()
    dst = dest.upper().strip()
    pair_key = f"{src}_{dst}"
    now = time.monotonic()

    if not force_refresh and opener is None and pair_key in _PUBLIC_CACHE:
        cached_at, cached_payload = _PUBLIC_CACHE[pair_key]
        if now - cached_at < CACHE_TTL_SECONDS:
            return {**cached_payload, "cached": True}

    url = PUBLIC_FX_URL_TEMPLATE.format(source=src)
    open_fn = opener or urllib.request.urlopen
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "xPay-Remittance-Intelligence/0.2"},
        )
        with open_fn(req, timeout=timeout) as resp:
            raw = resp.read()
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            data = json.loads(raw)
        rates = data.get("rates") or {}
        if dst not in rates:
            return {
                "ok": False,
                "pair": f"{src}/{dst}",
                "error": f"currency_missing:{dst}",
                "fetched_at": _utc_now_iso(),
            }
        rate_dec = quantize(D(rates[dst]), dst)
        payload = {
            "ok": True,
            "pair": f"{src}/{dst}",
            "rate": to_number(rate_dec),
            "rate_exact": str(rate_dec),
            "source_url": url,
            "provider_updated_utc": data.get("time_last_update_utc"),
            "fetched_at": _utc_now_iso(),
            "cached": False,
        }
        if opener is None:
            _PUBLIC_CACHE[pair_key] = (now, payload)
            _LAST_PUBLIC_RATES[pair_key] = payload
            try:
                _persist_public_rate(pair_key, payload)
            except OSError:
                logger.exception("Unable to persist live FX rate for %s", pair_key)
        return payload
    except Exception as exc:  # noqa: BLE001 — graceful fallback required
        return {
            "ok": False,
            "pair": f"{src}/{dst}",
            "source_url": url,
            "error": f"{type(exc).__name__}: {exc}",
            "fetched_at": _utc_now_iso(),
        }


def fetch_secondary_public_fx(
    source: str = "AED",
    dest: str = "BDT",
    *,
    timeout: int = 3,
    opener: Optional[Callable] = None,
) -> dict:
    """Fetch an independent public JSON rate for cross-checking only."""
    src = source.upper().strip()
    dst = dest.upper().strip()
    url = SECONDARY_FX_URL_TEMPLATE.format(source=src)
    open_fn = opener or urllib.request.urlopen
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "xPay-Remittance-Intelligence/0.2"},
        )
        with open_fn(req, timeout=timeout) as resp:
            raw = resp.read()
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            data = json.loads(raw)
        rate = quantize(extract_json_rate(data, src, dst), dst)
        return {
            "ok": True,
            "pair": f"{src}/{dst}",
            "rate": to_number(rate),
            "rate_exact": str(rate),
            "source": "exchange_rate_api",
            "source_url": url,
            "provider_updated_utc": data.get("time_last_updated_utc") or data.get("date"),
            "fetched_at": _utc_now_iso(),
        }
    except (OSError, ValueError, json.JSONDecodeError, ArithmeticError) as exc:
        return {
            "ok": False,
            "pair": f"{src}/{dst}",
            "source": "exchange_rate_api",
            "source_url": url,
            "error": f"{type(exc).__name__}: {exc}",
            "fetched_at": _utc_now_iso(),
        }


def fetch_bangladesh_bank_reference(
    *,
    timeout: int = 5,
    opener: Optional[Callable] = None,
) -> dict:
    """Scrape Bangladesh Bank's published USD/BDT cross-rate table."""
    open_fn = opener or urllib.request.urlopen
    try:
        req = urllib.request.Request(
            BANGLADESH_BANK_URL,
            headers={"User-Agent": "xPay-Remittance-Intelligence/0.2"},
        )
        with open_fn(req, timeout=timeout) as resp:
            raw = resp.read()
            html = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
        rate = quantize(extract_bangladesh_bank_usd_bdt(html), "BDT")
        return {
            "ok": True,
            "pair": "USD/BDT",
            "rate": to_number(rate),
            "rate_exact": str(rate),
            "source": "bangladesh_bank_html",
            "source_url": BANGLADESH_BANK_URL,
            "fetched_at": _utc_now_iso(),
        }
    except (OSError, ValueError, ArithmeticError) as exc:
        return {
            "ok": False,
            "pair": "USD/BDT",
            "source": "bangladesh_bank_html",
            "source_url": BANGLADESH_BANK_URL,
            "error": f"{type(exc).__name__}: {exc}",
            "fetched_at": _utc_now_iso(),
        }


def ingest_partner_feed(
    *,
    corridor_code: str,
    partner_name: str,
    mid_market_rate: float | str | Decimal,
    channel_overrides: Optional[list[dict]] = None,
) -> dict:
    """Record an automated push update from an exchange house or MTO partner.

    Used for rates and per-channel fees that are not exposed via public APIs.
    """
    cfg = corridor_cfg.load_corridor(corridor_code)
    dest_ccy = cfg["dest_currency"]
    rate_dec = quantize(D(mid_market_rate), dest_ccy)
    if rate_dec <= 0:
        raise ValueError("mid_market_rate must be positive")

    normalized_channels = []
    for ch in channel_overrides or []:
        normalized_channels.append(
            {
                "channel": str(ch["channel"]).strip(),
                "payout_method": str(ch.get("payout_method", cfg["default_payout"])).upper(),
                "fx_rate": to_number(quantize(D(ch["fx_rate"]), dest_ccy)),
                "fx_rate_exact": str(quantize(D(ch["fx_rate"]), dest_ccy)),
                "fee_source": to_number(quantize(D(ch["fee_source"]), cfg["source_currency"])),
                "fee_source_exact": str(quantize(D(ch["fee_source"]), cfg["source_currency"])),
                "incentive_eligible": bool(ch.get("incentive_eligible", True)),
            }
        )

    record = {
        "corridor": corridor_code,
        "partner_name": partner_name.strip(),
        "mid_market_rate": to_number(rate_dec),
        "mid_market_exact": str(rate_dec),
        "channel_overrides": normalized_channels,
        "pushed_at": _utc_now_iso(),
    }
    _PARTNER_FEEDS[corridor_code] = record
    return record


def get_partner_feed(corridor_code: str) -> Optional[dict]:
    return _PARTNER_FEEDS.get(corridor_code)


def clear_fx_caches() -> None:
    """Test helper to reset in-memory FX caches."""
    _PUBLIC_CACHE.clear()
    _PARTNER_FEEDS.clear()
    _LAST_PUBLIC_RATES.clear()


async def refresh_public_fx_once() -> dict[str, dict]:
    """Fetch and cache the public reference rate for every configured corridor."""
    refreshed: dict[str, dict] = {}
    for corridor_code in corridor_cfg.available_corridors():
        try:
            cfg = corridor_cfg.load_corridor(corridor_code)
            result = await asyncio.to_thread(
                fetch_public_fx,
                cfg["source_currency"],
                cfg["dest_currency"],
                force_refresh=True,
            )
        except Exception:
            logger.exception("Scheduled FX refresh failed for corridor %s", corridor_code)
            continue

        refreshed[corridor_code] = result
        if result.get("ok"):
            logger.info(
                "Scheduled FX refresh succeeded: corridor=%s pair=%s rate=%s",
                corridor_code,
                result.get("pair"),
                result.get("rate_exact"),
            )
        else:
            logger.warning(
                "Scheduled FX refresh failed: corridor=%s error=%s",
                corridor_code,
                result.get("error", "unknown error"),
            )
    return refreshed


async def run_public_fx_scheduler(interval_seconds: int = CACHE_TTL_SECONDS) -> None:
    """Refresh immediately, then repeat at the configured interval until cancelled."""
    if interval_seconds <= 0:
        raise ValueError("FX refresh interval must be positive")
    while True:
        try:
            await refresh_public_fx_once()
        except Exception:
            logger.exception("Scheduled public FX refresh failed unexpectedly")
        await asyncio.sleep(interval_seconds)


def _extract_channel_fees(cfg: dict) -> list[dict]:
    """Summarize per-rail and per-payout-method charges from corridor config."""
    src_ccy = cfg["source_currency"]
    dest_ccy = cfg["dest_currency"]
    platform_fee = D(cfg.get("platform_fee_source", 0))
    channels: list[dict] = []
    for rail in cfg["rails"]:
        rail_name = rail["name"]
        rail_fee_raw = rail.get("fee_source")
        rail_fx = quantize(D(rail["fx"]), dest_ccy)
        for payout_method, lm_map in cfg.get("last_mile", {}).items():
            if rail_name not in lm_map:
                continue
            lm_fee, extra_h, _ = lm_map[rail_name]
            if rail_fee_raw is None:
                total_fee_num = None
                total_fee_exact = None
            else:
                total_fee = quantize(D(rail_fee_raw) + D(lm_fee) + platform_fee, src_ccy)
                total_fee_num = to_number(total_fee)
                total_fee_exact = str(total_fee)
            channels.append(
                {
                    "rail": rail_name,
                    "payout_method": payout_method,
                    "fx_rate": to_number(rail_fx),
                    "fx_rate_exact": str(rail_fx),
                    "rail_fee_source": to_number(D(rail_fee_raw)) if rail_fee_raw is not None else None,
                    "last_mile_fee_source": to_number(D(lm_fee)),
                    "platform_fee_source": to_number(platform_fee),
                    "total_fee_source": total_fee_num,
                    "total_fee_exact": total_fee_exact,
                    "estimated_hours": rail["hours"] + extra_h,
                    "incentive_eligible": bool(rail.get("incentive_eligible", True)),
                }
            )
    return channels


def get_fx_overview(
    corridor_code: str = corridor_cfg.DEFAULT_CORRIDOR,
    *,
    refresh: bool = False,
    try_public: bool = True,
    opener: Optional[Callable] = None,
) -> dict:
    """Return current FX rate, data-ingestion provenance, and per-channel fees."""
    cfg = corridor_cfg.load_corridor(corridor_code)
    src_ccy = cfg["source_currency"]
    dest_ccy = cfg["dest_currency"]
    snapshot_rate = quantize(D(cfg["mid_market_rate"]), dest_ccy)
    incentive_rate = D(cfg["govt_incentive_rate"])

    partner = _PARTNER_FEEDS.get(corridor_code)
    public = (
        fetch_public_fx(src_ccy, dest_ccy, force_refresh=refresh, opener=opener)
        if try_public
        else {"ok": False, "error": "public_fetch_disabled"}
    )

    if partner is not None:
        active_rate = D(partner["mid_market_exact"])
        source_mode = "partner_auto_push"
        source_label = f"Partner auto-push ({partner['partner_name']})"
        as_of = partner["pushed_at"]
    elif public.get("ok"):
        active_rate = D(public["rate_exact"])
        source_mode = "public_api_live"
        source_label = f"Public API ({public['source_url']})"
        as_of = public["fetched_at"]
    elif f"{src_ccy}_{dest_ccy}" in _LAST_PUBLIC_RATES:
        last_public = _LAST_PUBLIC_RATES[f"{src_ccy}_{dest_ccy}"]
        active_rate = D(last_public["rate_exact"])
        source_mode = "public_api_stale_cache"
        source_label = f"Last successful public API rate ({last_public['source_url']})"
        as_of = last_public["fetched_at"]
    else:
        active_rate = snapshot_rate
        source_mode = "corridor_snapshot_fallback"
        source_label = cfg.get("fx_source", "Static corridor snapshot")
        as_of = cfg.get("sourced_at")

    channel_fees = _extract_channel_fees(cfg)
    if partner and partner.get("channel_overrides"):
        channel_fees = partner["channel_overrides"]

    return {
        "corridor": corridor_code,
        "pair": f"{src_ccy}/{dest_ccy}",
        "mid_market_rate": to_number(active_rate),
        "mid_market_exact": str(active_rate),
        "snapshot_mid_market_rate": to_number(snapshot_rate),
        "snapshot_mid_market_exact": str(snapshot_rate),
        "source_mode": source_mode,
        "source_label": source_label,
        "as_of": as_of,
        "last_successful_public_feed": _LAST_PUBLIC_RATES.get(f"{src_ccy}_{dest_ccy}"),
        "bangladesh_bank_reference": {
            "incentive_rate": to_number(incentive_rate),
            "incentive_rate_exact": str(incentive_rate),
            "url": BANGLADESH_BANK_URL,
            "note": cfg.get("govt_incentive_note"),
        },
        "public_feed_status": public,
        "partner_feed_active": partner is not None,
        "channel_fees": channel_fees,
        "data_ingestion_strategy": {
            "primary_public_call": PUBLIC_FX_URL_TEMPLATE.format(source=src_ccy),
            "govt_reference": BANGLADESH_BANK_URL,
            "partner_push_endpoint": "/api/fx/partner-feed",
            "fallback": f"backend/config/corridors/{corridor_code}.json",
        },
    }
