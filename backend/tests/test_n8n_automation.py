from __future__ import annotations

import asyncio
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


class TestN8nAutomationEndpoint(unittest.TestCase):
    def _request(self, headers: dict | None = None):
        from fastapi import FastAPI
        from httpx import ASGITransport, AsyncClient
        from app.api.automation import router

        application = FastAPI()
        application.include_router(router)

        async def run():
            async with AsyncClient(
                transport=ASGITransport(app=application),
                base_url="http://test",
            ) as client:
                return await client.post(
                    "/api/automation/fx-ingestion",
                    headers=headers or {},
                )

        return asyncio.run(run())

    def test_fails_closed_when_token_is_not_configured(self):
        with patch.dict(os.environ, {}, clear=True):
            response = self._request()
        self.assertEqual(response.status_code, 503)

    def test_rejects_missing_or_invalid_token(self):
        with patch.dict(os.environ, {"XPAY_N8N_TOKEN": "test-secret"}, clear=False):
            missing = self._request()
            invalid = self._request({"X-XPay-Automation-Token": "wrong"})
        self.assertEqual(missing.status_code, 401)
        self.assertEqual(invalid.status_code, 401)

    def test_valid_token_triggers_existing_ingestion_pipeline(self):
        from app.api import automation

        result = {
            "corridors_attempted": 2,
            "primary_rates_succeeded": 2,
            "observations": 4,
            "source_errors": [],
            "stores": {
                "duckdb_parquet": {"status": "ok", "records": 4},
                "neo4j": {"status": "ok", "records": 4},
            },
        }
        with patch.dict(os.environ, {"XPAY_N8N_TOKEN": "test-secret"}, clear=False):
            with patch.object(
                automation.data_platform,
                "ingest_fx_once",
                new=AsyncMock(return_value=result),
            ) as ingest:
                response = self._request(
                    {"X-XPay-Automation-Token": "test-secret"}
                )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["status"], "completed")
        self.assertEqual(body["pipeline"], "multi_source_fx_ingestion")
        self.assertEqual(body["observations_collected"], 4)
        ingest.assert_awaited_once()

    def test_reports_partial_connector_failures_as_warnings(self):
        from app.api import automation

        result = {
            "corridors_attempted": 1,
            "primary_rates_succeeded": 1,
            "observations": 1,
            "source_errors": [{"source": "exchange_rate_api", "error": "offline"}],
            "stores": {
                "duckdb_parquet": {"status": "ok", "records": 1},
                "neo4j": {"status": "error", "error": "not configured"},
            },
        }
        with patch.dict(os.environ, {"XPAY_N8N_TOKEN": "test-secret"}, clear=False):
            with patch.object(
                automation.data_platform,
                "ingest_fx_once",
                new=AsyncMock(return_value=result),
            ):
                response = self._request(
                    {"X-XPay-Automation-Token": "test-secret"}
                )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["status"], "completed_with_warnings")
        self.assertEqual(body["store_errors"], ["neo4j"])


if __name__ == "__main__":
    unittest.main()
