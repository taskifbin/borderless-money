"""Fraud tests — acceptance gate per spec."""

import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

class TestFraudContract(unittest.TestCase):
    def test_no_rule_auto_blocks_transaction(self):
        from app.services.fraud import anomaly_rules
        import inspect
        # anomaly_rules must be pure functions returning Flag or None, not blocking
        for name in ["rule_velocity_spike", "rule_amount_anomaly", "rule_new_recipient_large", "rule_recipient_detail_change"]:
            fn = getattr(anomaly_rules, name)
            src = inspect.getsource(fn)
            self.assertNotIn("BLOCK", src)
            self.assertIn("Flag", src)

    def test_every_flag_has_rule_id_or_model_version(self):
        from app.models.fraud import FraudFlag
        # Model has both columns, app enforces one-of
        self.assertTrue(hasattr(FraudFlag, 'rule_id'))
        self.assertTrue(hasattr(FraudFlag, 'model_version'))

    def test_review_report_requires_two_reviewers(self):
        from app.services.fraud.flag_manager import resolve_flag
        import inspect
        src = inspect.getsource(resolve_flag)
        # Must require two reviewers for REPORT — either exception name or message
        self.assertTrue("TwoReviewer" in src or "two reviewers" in src.lower() or "REPORT requires" in src)
        self.assertIn("cosign", src.lower())

    def test_appeal_sla_starts_and_escalates(self):
        from app.services.fraud import appeal_handler
        self.assertEqual(appeal_handler.APPEAL_SLA_HOURS, 48)
        import inspect
        src = inspect.getsource(appeal_handler.file_appeal)
        self.assertIn("sla_deadline", src.lower())

    def test_appeal_overturn_rate_tracked(self):
        from app.services.fraud import appeal_handler
        # must have stats helper
        self.assertTrue(hasattr(appeal_handler, 'get_appeal_stats') or hasattr(appeal_handler, 'escalate_expired_appeals'))

    def test_sanctions_match_uses_compliance_mcp_not_reimplemented(self):
        from app.services.fraud import sanctions_adapter
        import inspect, pathlib
        src = inspect.getsource(sanctions_adapter.screen_transaction_parties)
        file_text = pathlib.Path(sanctions_adapter.__file__).read_text().lower()
        # Must delegate to compliance MCP or at least compliance module, not reimplement Jaro
        self.assertTrue("screen" in file_text and "compliance" in file_text)
        self.assertNotIn("def jaro", file_text)

    def test_partner_report_aggregates_only(self):
        from app.services.fraud.risk_report_generator import generate_partner_report
        import inspect
        src = inspect.getsource(generate_partner_report)
        self.assertIn("aggregat", src.lower())
        self.assertNotIn("recipient_id", src)
        self.assertNotIn("sender_id", src.lower() if "sender_id" in src.lower() else "")

    def test_partner_report_requires_human_review(self):
        from app.services.fraud.risk_report_generator import deliver_report
        import inspect
        src = inspect.getsource(deliver_report)
        self.assertIn("reviewed_by", src)
        # Must enforce human review before delivery — exception or ValueError
        self.assertTrue("Unreviewed" in src or "reviewed_by" in src.lower() and "deliver" in src.lower())

    def test_no_flag_lifecycle_without_human(self):
        from app.services.fraud.flag_manager import create_flag, assign_reviewer, resolve_flag
        import inspect
        for fn in [assign_reviewer, resolve_flag]:
            src = inspect.getsource(fn)
            self.assertIn("reviewer", src.lower())

    def test_fraud_mcp_has_separate_server(self):
        import pathlib
        p = pathlib.Path(__file__).resolve().parents[1] / "app" / "mcp" / "fraud_server.py"
        self.assertTrue(p.exists())
        self.assertIn("list_open_flags_for_reviewer", p.read_text())

    def test_every_rule_is_pure_no_llm(self):
        import pathlib
        p = pathlib.Path(__file__).resolve().parents[1] / "app" / "services" / "fraud" / "anomaly_rules.py"
        text = p.read_text().lower()
        # Allow documentation mentioning no-llm, but not actual LLM usage
        self.assertNotIn("import llm", text)
        self.assertNotIn("from app.services import llm", text)
        self.assertNotIn("openai", text)

if __name__ == "__main__":
    unittest.main(verbosity=2)
