"""Tests for mentor-meeting deliverables:
  1. Remittance Knowledge Base Disclaimer (RAG + orchestrator + HTTP)
  2. Live/Public FX data fetcher + partner auto-push + snapshot fallback
  3. Monthly Savings & DPS Recommendation engine + AsyncSession DB persistence
"""
from __future__ import annotations

import asyncio
import io
import json
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.agent import orchestrator  # noqa: E402
from app.services import fx, regulatory_rag, savings  # noqa: E402


class _DummyResponse:
    def __init__(self, payload: dict):
        self._buf = io.BytesIO(json.dumps(payload).encode("utf-8"))
        self.status = 200

    def read(self):
        return self._buf.read()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestKnowledgeBaseDisclaimer(unittest.TestCase):
    def test_rag_retrieve_always_includes_disclaimer(self):
        res = regulatory_rag.retrieve("Bangladesh Bank 2.5% remittance incentive")
        self.assertIn("disclaimer", res)
        self.assertIn("Informational only", res["disclaimer"])
        self.assertTrue(len(res["passages"]) >= 1)

    def test_orchestrator_attaches_regulatory_disclaimer(self):
        state = orchestrator.run(
            "quote",
            text="Send 1,000 dirhams to my mother's bKash in Dhaka",
        )
        self.assertEqual(
            state["risk"].get("regulatory_disclaimer"),
            regulatory_rag.KNOWLEDGE_BASE_DISCLAIMER,
        )


class TestFxDataIngestion(unittest.TestCase):
    def setUp(self):
        fx.clear_fx_caches()

    def tearDown(self):
        fx.clear_fx_caches()

    def test_public_website_call_success_and_decimal_quantize(self):
        def stub_open(req, timeout=3):
            return _DummyResponse(
                {
                    "result": "success",
                    "time_last_update_utc": "Sun, 13 Dec 2026 00:00:00 +0000",
                    "rates": {"BDT": 33.7764},
                }
            )

        res = fx.fetch_public_fx("AED", "BDT", opener=stub_open)
        self.assertTrue(res["ok"])
        self.assertEqual(res["rate_exact"], "33.78")
        self.assertEqual(res["rate"], 33.78)

        overview = fx.get_fx_overview("uae_bd", opener=stub_open)
        self.assertEqual(overview["source_mode"], "public_api_live")
        self.assertEqual(overview["mid_market_exact"], "33.78")
        self.assertEqual(overview["bangladesh_bank_reference"]["incentive_rate_exact"], "0.025")
        self.assertGreater(len(overview["channel_fees"]), 0)

    def test_public_call_failure_falls_back_to_snapshot(self):
        def failing_open(req, timeout=3):
            raise OSError("network offline")

        overview = fx.get_fx_overview("uae_bd", opener=failing_open)
        self.assertEqual(overview["source_mode"], "corridor_snapshot_fallback")
        self.assertEqual(overview["mid_market_exact"], "33.15")
        self.assertFalse(overview["public_feed_status"]["ok"])

    def test_partner_auto_push_overrides_public_and_snapshot(self):
        def failing_open(req, timeout=3):
            raise OSError("network offline")

        fx.ingest_partner_feed(
            corridor_code="uae_bd",
            partner_name="Al Ansari Partner Feed",
            mid_market_rate="33.42",
            channel_overrides=[
                {
                    "channel": "Al Ansari → bKash",
                    "payout_method": "BKASH",
                    "fx_rate": "33.20",
                    "fee_source": "8.00",
                    "incentive_eligible": True,
                }
            ],
        )
        overview = fx.get_fx_overview("uae_bd", opener=failing_open)
        self.assertEqual(overview["source_mode"], "partner_auto_push")
        self.assertEqual(overview["mid_market_exact"], "33.42")
        self.assertEqual(overview["channel_fees"][0]["channel"], "Al Ansari → bKash")

    def test_persisted_public_rate_is_used_when_live_source_fails(self):
        fx._LAST_PUBLIC_RATES["AED_BDT"] = {
            "ok": True,
            "pair": "AED/BDT",
            "rate": 33.78,
            "rate_exact": "33.78",
            "source_url": "https://open.er-api.com/v6/latest/AED",
            "fetched_at": "2026-12-13T00:00:00Z",
        }

        def failing_open(req, timeout=3):
            raise OSError("network offline")

        overview = fx.get_fx_overview("uae_bd", opener=failing_open)
        self.assertEqual(overview["source_mode"], "public_api_stale_cache")
        self.assertEqual(overview["mid_market_exact"], "33.78")
        self.assertEqual(overview["as_of"], "2026-12-13T00:00:00Z")

    def test_persisted_public_rate_round_trips(self):
        payload = {
            "ok": True,
            "pair": "AED/BDT",
            "rate": 33.78,
            "rate_exact": "33.78",
            "source_url": "https://open.er-api.com/v6/latest/AED",
            "fetched_at": "2026-12-13T00:00:00Z",
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            cache_path = Path(temp_dir) / "fx_rates_live.json"
            fx._persist_public_rate("AED_BDT", payload, path=cache_path)
            self.assertEqual(fx._load_persisted_rates(cache_path), {"AED_BDT": payload})


class TestScheduledFxRefresh(unittest.TestCase):
    def test_refresh_once_fetches_every_configured_corridor(self):
        with patch.object(
            fx,
            "fetch_public_fx",
            return_value={"ok": True, "pair": "AED/BDT", "rate_exact": "33.78"},
        ) as fetch:
            results = asyncio.run(fx.refresh_public_fx_once())

        corridors = fx.corridor_cfg.available_corridors()
        self.assertEqual(set(results), set(corridors))
        self.assertEqual(fetch.call_count, len(corridors))
        self.assertTrue(all(call.kwargs["force_refresh"] for call in fetch.call_args_list))

    def test_scheduler_repeats_until_cancelled(self):
        async def run_scheduler():
            calls = 0
            two_refreshes = asyncio.Event()

            async def refresh_once():
                nonlocal calls
                calls += 1
                if calls >= 2:
                    two_refreshes.set()

            with patch.object(fx, "refresh_public_fx_once", new=refresh_once):
                task = asyncio.create_task(fx.run_public_fx_scheduler(interval_seconds=0.01))
                await asyncio.wait_for(two_refreshes.wait(), timeout=1)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
            return calls

        self.assertGreaterEqual(asyncio.run(run_scheduler()), 2)


class TestSavingsDpsEngine(unittest.TestCase):
    def test_deterministic_decimal_dps_recommendation(self):
        rec = savings.recommend_dps(
            monthly_remittance_source=1000,
            corridor_code="uae_bd",
            savings_ratio=0.15,
            tenure_months=24,
        )
        # Max eligible FX in uae_bd is 32.90 -> 32,900 BDT * 0.15 = 4935 -> 4900 BDT
        self.assertEqual(rec["recommended_monthly_dps_exact"], "4900.00")
        self.assertEqual(rec["monthly_govt_incentive_exact"], "822.50")
        self.assertEqual(rec["incentive_boost_over_tenure_exact"], "19740.00")
        self.assertEqual(rec["recommended_tier"], "Commercial Bank Formal DPS")
        self.assertTrue(rec["illustrative_benchmark"])
        self.assertIn("Illustrative DPS rates only", rec["disclaimer"])

        # 36-month tenure unlocks the 8.5% long-term tier
        rec36 = savings.recommend_dps(
            monthly_remittance_source=1000,
            corridor_code="uae_bd",
            monthly_dps_bdt=3000,
            tenure_months=36,
        )
        self.assertEqual(rec36["recommended_tier"], "Wage Earner Long-Term Savings Tier")
        self.assertGreater(Decimal(rec36["projected_maturity_exact"]), Decimal("108000.00"))

    def test_rejects_invalid_inputs(self):
        with self.assertRaises(ValueError):
            savings.recommend_dps(monthly_remittance_source=0)
        with self.assertRaises(ValueError):
            savings.recommend_dps(monthly_remittance_source=1000, tenure_months=3)

    def test_open_dps_clear_review_blocked_and_eligibility(self):
        # Clear opening
        opened = savings.prepare_dps_opening(
            monthly_remittance_source=1000,
            monthly_dps_bdt=3000,
            tenure_months=24,
            tier_id="bank_formal_dps",
            account_holder_name="Rahim Uddin",
            nominee_name="Fatema Begum",
            nominee_relation="Mother",
            payout_account="bKash 01711000000",
        )
        self.assertEqual(opened["status"], "OPENED")
        self.assertEqual(opened["compliance_status"], "CLEAR")
        self.assertTrue(opened["account_ref"].startswith("DPS-"))
        self.assertTrue(opened["simulated"])

        # Fuzzy match on nominee -> REVIEW_PENDING (no account ref issued)
        review = savings.prepare_dps_opening(
            monthly_remittance_source=1000,
            monthly_dps_bdt=3000,
            tenure_months=24,
            tier_id="bank_formal_dps",
            account_holder_name="Rahim Uddin",
            nominee_name="Nasir Uddin Chowdhury",
            payout_account="bKash 01711000000",
        )
        self.assertEqual(review["status"], "REVIEW_PENDING")
        self.assertEqual(review["compliance_status"], "FUZZY_MATCH_REVIEW")
        self.assertIsNone(review["account_ref"])

        # Exact canonical SDN match -> BLOCKED (no account ref issued)
        blocked = savings.prepare_dps_opening(
            monthly_remittance_source=1000,
            monthly_dps_bdt=3000,
            tenure_months=24,
            tier_id="bank_formal_dps",
            account_holder_name="Farhan Ahmed",
            nominee_name="Fatema Begum",
            payout_account="bKash 01711000000",
        )
        self.assertEqual(blocked["status"], "BLOCKED")
        self.assertEqual(blocked["compliance_status"], "BLOCKED")
        self.assertIsNone(blocked["account_ref"])

        # Ineligible tenure for long-term 36m tier -> ValueError
        with self.assertRaises(ValueError):
            savings.prepare_dps_opening(
                monthly_remittance_source=1000,
                monthly_dps_bdt=3000,
                tenure_months=12,
                tier_id="remittance_high_yield_dps",
                account_holder_name="Rahim Uddin",
                nominee_name="Fatema Begum",
                payout_account="bKash 01711000000",
            )


class TestSavingsAndFxHttpApi(unittest.TestCase):
    def test_http_endpoints_and_db_persistence(self):
        try:
            from fastapi.testclient import TestClient
            from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
        except ImportError as exc:
            self.skipTest(f"FastAPI/SQLAlchemy test deps missing: {exc}")

        from app import auth as auth_module
        from app.db.database import Base, get_db
        from app.main import app
        from app.models.user import User

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test_mentor.db"
            engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", future=True)
            SessionLocal = async_sessionmaker(
                bind=engine, class_=AsyncSession, expire_on_commit=False
            )

            async def _setup():
                async with engine.begin() as conn:
                    await conn.run_sync(Base.metadata.create_all)
                async with SessionLocal() as session:
                    session.add_all(
                        [
                            User(
                                email="admin@xpay.demo",
                                hashed_password=auth_module.get_password_hash("admin123"),
                                role="admin",
                            ),
                            User(
                                email="user@xpay.demo",
                                hashed_password=auth_module.get_password_hash("user123"),
                                role="user",
                            ),
                            User(
                                email="guest@xpay.demo",
                                hashed_password=auth_module.get_password_hash("guest123"),
                                role="guest",
                            ),
                        ]
                    )
                    await session.commit()

            asyncio.run(_setup())

            async def override_get_db():
                async with SessionLocal() as session:
                    yield session

            app.dependency_overrides[get_db] = override_get_db
            try:
                client = TestClient(app)

                # Login helper
                def login(email: str, pw: str) -> dict[str, str]:
                    r = client.post("/token", data={"username": email, "password": pw})
                    self.assertEqual(r.status_code, 200, r.text)
                    return {"Authorization": f"Bearer {r.json()['access_token']}"}

                user_hdr = login("user@xpay.demo", "user123")
                guest_hdr = login("guest@xpay.demo", "guest123")
                admin_hdr = login("admin@xpay.demo", "admin123")

                # 1. Knowledge Base Search + Disclaimer
                kb = client.get("/api/knowledge-base/search?q=2.5%25+incentive")
                self.assertEqual(kb.status_code, 200)
                self.assertIn("Informational only", kb.json()["disclaimer"])

                # 2. FX Rates & Admin-only Partner Feed
                fx_res = client.get("/api/fx/rates?corridor=uae_bd&live=false")
                self.assertEqual(fx_res.status_code, 200)
                self.assertEqual(fx_res.json()["source_mode"], "corridor_snapshot_fallback")

                feed_payload = {
                    "corridor": "uae_bd",
                    "partner_name": "UAE Exchange House",
                    "mid_market_rate": 33.35,
                    "channel_overrides": [],
                }
                r_forbidden = client.post("/api/fx/partner-feed", json=feed_payload, headers=user_hdr)
                self.assertEqual(r_forbidden.status_code, 403)
                r_admin = client.post("/api/fx/partner-feed", json=feed_payload, headers=admin_hdr)
                self.assertEqual(r_admin.status_code, 200)
                fx_after = client.get("/api/fx/rates?corridor=uae_bd&live=false")
                self.assertEqual(fx_after.json()["source_mode"], "partner_auto_push")
                fx.clear_fx_caches()

                # 3. Savings Recommend + DB CRUD + Guest Read-Only RBAC
                rec = client.post(
                    "/api/savings/recommend",
                    json={"monthly_remittance_source": 1000, "tenure_months": 24},
                    headers=guest_hdr,
                )
                self.assertEqual(rec.status_code, 200)
                self.assertEqual(rec.json()["recommended_monthly_dps_exact"], "4900.00")

                guest_create = client.post(
                    "/api/savings/plans",
                    json={"monthly_remittance_source": 1000, "tenure_months": 24},
                    headers=guest_hdr,
                )
                self.assertEqual(guest_create.status_code, 403)

                created = client.post(
                    "/api/savings/plans",
                    json={
                        "monthly_remittance_source": 1000,
                        "monthly_dps_bdt": 3000,
                        "tenure_months": 36,
                    },
                    headers=user_hdr,
                )
                self.assertEqual(created.status_code, 200, created.text)
                plan_id = created.json()["id"]
                self.assertEqual(created.json()["monthly_dps_exact"], "3000.00")

                listed = client.get("/api/savings/plans", headers=user_hdr)
                self.assertEqual(listed.status_code, 200)
                self.assertEqual(len(listed.json()), 1)
                self.assertEqual(listed.json()[0]["id"], plan_id)

                deleted = client.delete(f"/api/savings/plans/{plan_id}", headers=user_hdr)
                self.assertEqual(deleted.status_code, 200)
                listed_after = client.get("/api/savings/plans", headers=user_hdr)
                self.assertEqual(listed_after.json(), [])

                # 4. Direct Open DPS Account + Promote Planned -> Opened
                opened_res = client.post(
                    "/api/savings/dps/open",
                    json={
                        "monthly_remittance_source": 1000,
                        "monthly_dps_bdt": 3000,
                        "tenure_months": 36,
                        "tier_id": "remittance_high_yield_dps",
                        "account_holder_name": "Rahim Uddin",
                        "nominee_name": "Fatema Begum",
                        "nominee_relation": "Mother",
                        "payout_account": "bKash 01711000000",
                        "auto_fund_from_remittance": True,
                    },
                    headers=user_hdr,
                )
                self.assertEqual(opened_res.status_code, 200, opened_res.text)
                self.assertEqual(opened_res.json()["status"], "OPENED")
                self.assertTrue(opened_res.json()["account_ref"].startswith("DPS-"))
                opened_plan_id = opened_res.json()["id"]

                payment_one = client.post(
                    f"/api/savings/plans/{opened_plan_id}/installments/pay",
                    headers=user_hdr,
                )
                self.assertEqual(payment_one.status_code, 200, payment_one.text)
                self.assertEqual(payment_one.json()["installment_number"], 1)
                self.assertEqual(payment_one.json()["amount_exact"], "3000.00")
                self.assertTrue(payment_one.json()["simulated"])
                self.assertIn("no money was moved", payment_one.json()["message"].lower())

                payment_two = client.post(
                    f"/api/savings/plans/{opened_plan_id}/installments/pay",
                    headers=user_hdr,
                )
                self.assertEqual(payment_two.status_code, 200, payment_two.text)
                self.assertEqual(payment_two.json()["installment_number"], 2)

                opened_list = client.get("/api/savings/plans", headers=user_hdr)
                self.assertEqual(opened_list.status_code, 200)
                self.assertEqual(opened_list.json()[0]["installments_paid"], 2)

                guest_payment = client.post(
                    f"/api/savings/plans/{opened_plan_id}/installments/pay",
                    headers=guest_hdr,
                )
                self.assertEqual(guest_payment.status_code, 403)

                # Guest cannot open DPS
                guest_open = client.post(
                    "/api/savings/dps/open",
                    json={
                        "monthly_remittance_source": 1000,
                        "monthly_dps_bdt": 3000,
                        "tenure_months": 24,
                        "tier_id": "bank_formal_dps",
                        "account_holder_name": "Rahim Uddin",
                        "nominee_name": "Fatema Begum",
                        "payout_account": "bKash 01711000000",
                    },
                    headers=guest_hdr,
                )
                self.assertEqual(guest_open.status_code, 403)
            finally:
                app.dependency_overrides.clear()
                asyncio.run(engine.dispose())


if __name__ == "__main__":
    unittest.main()
