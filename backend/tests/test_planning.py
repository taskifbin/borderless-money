"""Planning unit tests — deterministic Decimal, consent state, report aggregation."""
import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.money import D, quantize
from app.services.planning.plan_manager import compute_allocated_amount, validate_allocations


class TestPlanManagerMath(unittest.TestCase):
    def test_compute_allocated(self):
        # 50000 * 30% = 15000.00
        amt = compute_allocated_amount(Decimal("50000"), Decimal("30"), "BDT")
        self.assertEqual(amt, Decimal("15000.00"))
        # Decimal string input
        amt2 = compute_allocated_amount("50000", "25", "BDT")
        self.assertEqual(amt2, Decimal("12500.00"))

    def test_validate_sum_100(self):
        validate_allocations([{"name":"A","allocated_percentage":50},{"name":"B","allocated_percentage":50}])
        with self.assertRaises(ValueError):
            validate_allocations([{"name":"A","allocated_percentage":40},{"name":"B","allocated_percentage":40}])
        with self.assertRaises(ValueError):
            validate_allocations([{"name":"A","allocated_percentage":100.1}])

    def test_half_up_rounding(self):
        # 33333.33 * 33.33% -> ensure half-up
        amt = compute_allocated_amount(Decimal("33333.33"), Decimal("33.33"), "BDT")
        # 33333.33 *0.3333 = 11110.999... quantized
        self.assertEqual(amt, quantize(D("33333.33")*D("33.33")/D(100), "BDT"))


class TestConsentManager(unittest.TestCase):
    def test_can_sender_view_only_active(self):
        from app.services.planning.consent_manager import can_sender_view_expenses
        class FakePlan:
            consent_status = "PENDING"
        self.assertFalse(can_sender_view_expenses(FakePlan()))
        FakePlan.consent_status = "ACTIVE"
        self.assertTrue(can_sender_view_expenses(FakePlan()))
        FakePlan.consent_status = "REVOKED"
        self.assertFalse(can_sender_view_expenses(FakePlan()))

    def test_is_frozen(self):
        from app.services.planning.consent_manager import is_plan_frozen
        class FakePlan:
            consent_status = "REVOKED"
        self.assertTrue(is_plan_frozen(FakePlan()))
        FakePlan.consent_status = "ACTIVE"
        self.assertFalse(is_plan_frozen(FakePlan()))


class TestReportGenerator(unittest.TestCase):
    def test_summary_generation(self):
        from app.services.planning.report_generator import _summary_en
        rows = [
            {"name":"Education","utilization_pct":0,"remaining":15000},
            {"name":"Medical","utilization_pct":80,"remaining":2000},
        ]
        s = _summary_en(rows, Decimal("50000"), Decimal("12000"), "BDT")
        self.assertIn("Education", s)
        self.assertIn("BDT", s)

    def test_decimal_assertions(self):
        # ensure money never via float
        total = D("50000")
        pct = D("25")
        amt = quantize(total * pct / D(100), "BDT")
        self.assertEqual(str(amt), "12500.00")
        self.assertIsInstance(amt, Decimal)


class TestOrchestratorPlanning(unittest.TestCase):
    def test_planning_intent_routes_to_planning_node(self):
        from app.agent.orchestrator import _is_planning_intent, planning_node
        self.assertTrue(_is_planning_intent("Set up a monthly budget for my family"))
        self.assertTrue(_is_planning_intent("I want to allocate remittance"))
        self.assertFalse(_is_planning_intent("Send 1000 dirhams to mother"))
        state = planning_node({"text":"Set up a monthly budget for my family","explanation_log":[]})
        self.assertTrue(state["planning_intent"])
        self.assertIn("summary_en", state["planning_result"])
        self.assertEqual(state["planning_result"]["read_only"], True)

    def test_orchestrator_planning_flow(self):
        from app.agent.orchestrator import run
        state = run("quote", text="Set up a monthly budget for my family household expenses and generate a report")
        self.assertIsNotNone(state.get("planning_result"))
        self.assertIn("budget", state.get("explanation_en","").lower() + state.get("planning_result",{}).get("summary_en","").lower())

    def test_fallback_orchestrator_without_langgraph(self):
        # Ensure sequential fallback still handles planning
        from app.agent.orchestrator import _run_sequential
        state = _run_sequential({"mode":"quote","text":"monthly budget allocation for family","explanation_log":[],"decision":"PENDING","error":None,"parsed_intent":None,"routes":[],"selected_route":None,"risk":None,"compliance":None,"execution":None,"transaction":None})
        self.assertTrue(state.get("planning_intent"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
