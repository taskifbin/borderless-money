"""Settlement boundary; live execution stays disabled until a provider is integrated."""
from __future__ import annotations

import os
from typing import Protocol

from app.services import stellar


class SettlementProviderNotConfigured(RuntimeError):
    """Raised when live settlement is requested without a licensed provider."""


class SettlementAdapter(Protocol):
    def execute(self, route_name: str, amount_source: float, outcome: str) -> dict:
        """Submit a transfer and return its explicit settlement status."""


class SimulatedSettlementAdapter:
    def execute(self, route_name: str, amount_source: float, outcome: str) -> dict:
        return stellar.simulate_settlement(route_name, amount_source, outcome=outcome)


_SIMULATED_ADAPTER = SimulatedSettlementAdapter()


def settlement_mode() -> str:
    return os.environ.get("XPAY_SETTLEMENT_MODE", "simulated").strip().lower() or "simulated"


def get_settlement_adapter() -> SettlementAdapter:
    mode = settlement_mode()
    if mode == "simulated":
        return _SIMULATED_ADAPTER
    if mode == "provider":
        raise SettlementProviderNotConfigured(
            "Live settlement is disabled: no licensed provider adapter is configured."
        )
    raise ValueError(f"Unsupported XPAY_SETTLEMENT_MODE: {mode}")


def health_status() -> dict:
    mode = settlement_mode()
    return {
        "mode": mode,
        "provider_connected": False,
        "real_transfers_enabled": False,
    }
