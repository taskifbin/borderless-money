from __future__ import annotations

import asyncio
import sys
import json
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.services import data_platform, extractors, fx  # noqa: E402


class _Response:
    def __init__(self, body: str):
        self._buffer = io.BytesIO(body.encode("utf-8"))

    def read(self):
        return self._buffer.read()

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class TestAdvancedExtractors(unittest.TestCase):
    def test_extracts_rate_from_json_api_payload(self):
        from decimal import Decimal

        self.assertEqual(
            extractors.extract_json_rate({"rates": {"BDT": 34.01}}, "AED", "BDT"),
            Decimal("34.01"),
        )

    def test_extracts_official_usd_bdt_html_table(self):
        from decimal import Decimal

        html = """
        <table>
          <tr><th>USD</th><td>124.7500</td><td>124.7500</td></tr>
          <tr><th>EUR</th><td>134.5054</td></tr>
        </table>
        """
        self.assertEqual(
            extractors.extract_bangladesh_bank_usd_bdt(html),
            Decimal("124.7500"),
        )

    def test_rejects_missing_or_invalid_rates(self):
        with self.assertRaises(ValueError):
            extractors.extract_json_rate({"rates": {}}, "AED", "BDT")
        with self.assertRaises(ValueError):
            extractors.extract_bangladesh_bank_usd_bdt("<table><tr><td>EUR</td></tr></table>")

    def test_secondary_json_source_fetch(self):
        response = _Response(json.dumps({"rates": {"BDT": 34.01}, "date": "2026-12-14"}))
        result = fx.fetch_secondary_public_fx(
            "AED",
            "BDT",
            opener=lambda _request, timeout: response,
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["source"], "exchange_rate_api")
        self.assertEqual(result["rate_exact"], "34.01")

    def test_bangladesh_bank_html_source_fetch(self):
        response = _Response(
            "<table><tr><th>USD</th><td>124.7500</td></tr></table>"
        )
        result = fx.fetch_bangladesh_bank_reference(
            opener=lambda _request, timeout: response,
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["source"], "bangladesh_bank_html")
        self.assertEqual(result["rate_exact"], "124.75")


class TestDataPlatform(unittest.TestCase):
    def test_writes_fx_observations_to_duckdb_and_parquet(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            records = [
                {
                    "id": "fx-1",
                    "corridor": "uae_bd",
                    "pair": "AED/BDT",
                    "source": "open_er_api",
                    "rate_exact": "33.78000000",
                    "fetched_at": "2026-12-14T00:00:00Z",
                    "source_url": "https://example.test/rates",
                }
            ]
            with (
                patch.object(data_platform, "_DUCKDB_PATH", root / "warehouse.duckdb"),
                patch.object(data_platform, "_PARQUET_PATH", root / "lake" / "fx.parquet"),
            ):
                self.assertEqual(data_platform._write_fx_records(records), 1)
                self.assertTrue((root / "lake" / "fx.parquet").exists())
                history = data_platform.fx_history("uae_bd", source="open_er_api")

        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["rate"], 33.78)
        self.assertEqual(history[0]["pair"], "AED/BDT")

    def test_mad_anomaly_detection_flags_a_rate_spike(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            base_records = []
            rates = ["33.70", "33.71", "33.72", "33.70", "33.71", "35.00"]
            for index, rate in enumerate(rates):
                record = {
                    "id": f"fx-{index}",
                    "corridor": "uae_bd",
                    "pair": "AED/BDT",
                    "source": "open_er_api",
                    "rate_exact": rate,
                    "fetched_at": f"2026-12-{index + 1:02d}T00:00:00Z",
                    "source_url": "https://example.test/rates",
                }
                base_records.append(record)
            with (
                patch.object(data_platform, "_DUCKDB_PATH", root / "warehouse.duckdb"),
                patch.object(data_platform, "_PARQUET_PATH", root / "lake" / "fx.parquet"),
            ):
                data_platform._write_fx_records(base_records)
                result = data_platform.fx_anomaly_summary("uae_bd")

        self.assertEqual(result["method"], "median absolute deviation (MAD)")
        self.assertEqual(result["status"], "anomaly")
        self.assertGreater(result["robust_z_score"], result["threshold"])

    def test_fx_cycle_cross_checks_json_and_html_sources(self):
        primary = {
            "ok": True,
            "pair": "AED/BDT",
            "rate_exact": "33.78",
            "fetched_at": "2026-12-14T00:00:00Z",
            "source_url": "https://open.er-api.com/v6/latest/AED",
        }
        secondary = {**primary, "source_url": "https://api.exchangerate-api.com/v4/latest/AED"}
        bank = {
            "ok": True,
            "pair": "USD/BDT",
            "rate_exact": "124.75",
            "fetched_at": "2026-12-14T00:00:00Z",
            "source_url": "https://www.bb.org.bd/en/index.php/econdata/exchangerate",
        }
        with (
            patch("app.services.data_platform.fx.fetch_secondary_public_fx", return_value=secondary),
            patch("app.services.data_platform.fx.fetch_bangladesh_bank_reference", return_value=bank),
            patch.object(data_platform, "persist_observations", return_value={"duckdb_parquet": {"status": "ok"}}) as persist,
        ):
            result = data_platform.ingest_fx_cycle({"uae_bd": primary})

        self.assertEqual(result["observations"], 3)
        saved = persist.call_args.args[0]
        self.assertEqual(
            {item["source"] for item in saved},
            {"open_er_api", "exchange_rate_api", "bangladesh_bank_html"},
        )

    def test_regulatory_ingestion_persists_to_neo4j(self):
        docs = (
            {
                "id": "doc:0:0",
                "title": "Remittance rules",
                "section": "Formal channels",
                "source": "Bangladesh Bank (www.bb.org.bd)",
                "domain": "bb.org.bd",
                "text": "Formal channels support the remittance incentive in Bangladesh.",
                "contextual_text": "[Document: Remittance rules] Formal channels.",
            },
        )
        with (
            patch.object(data_platform, "_NEO4J_URL", "http://neo4j.test/db/neo4j/tx/commit"),
            patch.object(data_platform, "_QDRANT_URL", ""),
            patch("app.services.data_platform.regulatory_rag._corpus", return_value=docs),
            patch("app.services.data_platform.regulatory_rag._extract_entities", return_value=[("Bangladesh", "CORRIDOR"), ("Formal channels", "CHANNEL")]),
            patch.object(data_platform, "_neo4j_post", return_value={"results": [], "errors": []}) as post,
        ):
            result = data_platform.ingest_regulatory_corpus()

        self.assertEqual(result["neo4j_chunks"], 1)
        self.assertEqual(len(post.call_args.args[0]), 2)

    def test_regulatory_ingestion_indexes_qdrant_vectors(self):
        docs = (
            {
                "id": "doc:0:0",
                "title": "Remittance rules",
                "section": "Formal channels",
                "source": "Bangladesh Bank (www.bb.org.bd)",
                "domain": "bb.org.bd",
                "text": "Formal channels support the remittance incentive in Bangladesh.",
                "contextual_text": "[Document: Remittance rules] Formal channels.",
            },
        )
        with (
            patch.object(data_platform, "_NEO4J_URL", ""),
            patch.object(data_platform, "_QDRANT_URL", "http://qdrant.test"),
            patch("app.services.data_platform.regulatory_rag._corpus", return_value=docs),
            patch("app.services.data_platform.regulatory_rag._lexical_embed", return_value=[0.1] * 512),
            patch.object(data_platform, "_ensure_qdrant_collection"),
            patch.object(data_platform, "_qdrant_request", return_value={"status": "ok"}) as request,
        ):
            result = data_platform.ingest_regulatory_corpus()

        self.assertEqual(result["qdrant_points"], 1)
        point = request.call_args.args[2]["points"][0]
        self.assertEqual(len(point["vector"]), 512)
        self.assertEqual(point["payload"]["id"], "doc:0:0")

    def test_scheduler_retries_failed_regulatory_index_and_cancels(self):
        async def run_scheduler():
            cycles = 0
            two_cycles = asyncio.Event()

            async def refresh():
                nonlocal cycles
                cycles += 1
                if cycles >= 2:
                    two_cycles.set()
                return {"uae_bd": {"ok": True}}

            with (
                patch.object(data_platform, "ingest_regulatory_corpus", return_value={"errors": {"qdrant": "starting"}}),
                patch.object(data_platform.fx, "refresh_public_fx_once", new=refresh),
                patch.object(data_platform, "ingest_fx_cycle", return_value={"stores": {}}),
            ):
                task = asyncio.create_task(
                    data_platform.run_scheduled_ingestion(interval_seconds=0.01)
                )
                await asyncio.wait_for(two_cycles.wait(), timeout=1)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
            return cycles

        self.assertGreaterEqual(asyncio.run(run_scheduler()), 2)


if __name__ == "__main__":
    unittest.main()


class TestOneShotIngestion(unittest.TestCase):
    def test_ingest_fx_once_uses_existing_cycle(self):
        from unittest.mock import AsyncMock
        primary = {
            "uae_bd": {"ok": True, "rate_exact": "33.10000000"},
            "ksa_bd": {"ok": False, "error": "unavailable"},
        }
        expected_cycle = {
            "observations": 2,
            "source_errors": [],
            "stores": {"duckdb_parquet": {"status": "ok", "records": 2}},
        }

        async def run():
            with patch.object(
                fx, "refresh_public_fx_once", new=AsyncMock(return_value=primary)
            ) as refresh:
                with patch.object(
                    data_platform, "ingest_fx_cycle", return_value=expected_cycle
                ) as ingest:
                    result = await data_platform.ingest_fx_once()
                    refresh.assert_awaited_once()
                    ingest.assert_called_once_with(primary)
                    return result

        result = asyncio.run(run())
        self.assertEqual(result["corridors_attempted"], 2)
        self.assertEqual(result["primary_rates_succeeded"], 1)
        self.assertEqual(result["observations"], 2)
