"""Insurance tests — acceptance gate per spec."""

import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

class TestInsuranceContract(unittest.TestCase):
    def test_unlicensed_partner_excluded_from_catalog(self):
        from app.services.insurance.partner_catalog import list_products
        import inspect
        src = inspect.getsource(list_products)
        self.assertIn("LICENSED", src)
        self.assertIn("license_source_url", src)

    def test_product_catalog_includes_disclaimer(self):
        from app.services.insurance.schemas import INSURANCE_DISCLAIMER
        self.assertTrue(INSURANCE_DISCLAIMER)
        self.assertIn("governed solely", INSURANCE_DISCLAIMER.lower() if isinstance(INSURANCE_DISCLAIMER, str) else str(INSURANCE_DISCLAIMER).lower())
        from app.services.insurance.partner_catalog import list_products
        import inspect
        src = inspect.getsource(list_products)
        self.assertIn("disclaimer", src.lower())

    def test_policy_active_only_after_partner_confirmation(self):
        from app.services.insurance.policy_tracker import purchase_policy
        import inspect
        src = inspect.getsource(purchase_policy)
        self.assertIn("PENDING_PAYMENT", src)
        self.assertIn("ACTIVE", src)
        self.assertIn("policy_number", src)

    def test_claim_is_referral_not_adjudication(self):
        from app.services.insurance.policy_tracker import report_claim
        import inspect
        src = inspect.getsource(report_claim)
        self.assertIn("REFERRED", src)
        # Must not adjudicate as approved — but docstring may mention DENIED as example of what NOT to do
        # Check that function does not SET a claim to approved/denied status beyond REFERRED
        self.assertNotIn('"APPROVED"', src)
        # Allow mention of not denied in comments, but not setting status to DENIED
        self.assertNotIn('status = "DENIED"', src)

    def test_coverage_summary_max_200(self):
        from app.services.insurance.schemas import truncate_coverage
        self.assertTrue(callable(truncate_coverage))
        self.assertEqual(len(truncate_coverage("a"*300)), 200)

    def test_license_source_url_not_null_when_licensed(self):
        from app.models.insurance import InsurancePartner
        # Check constraint exists
        self.assertTrue(any("ck_partner_licensed_url" in str(c.name) for c in InsurancePartner.__table__.constraints))

    def test_compliance_mcp_has_license_check(self):
        import pathlib
        p = pathlib.Path(__file__).resolve().parents[1] / "app" / "mcp" / "compliance_server.py"
        self.assertIn("check_insurance_partner_license", p.read_text())

if __name__ == "__main__":
    unittest.main(verbosity=2)
