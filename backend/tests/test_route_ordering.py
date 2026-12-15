"""Route-ordering regression — literal before parameterized."""

import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

class TestRouteOrdering(unittest.TestCase):
    def _assert_literal_before_param(self, router, literal_paths, param_paths):
        paths = [r.path for r in router.routes if hasattr(r, 'path')]
        for lit in literal_paths:
            for param in param_paths:
                if lit in paths and param in paths:
                    self.assertLess(paths.index(lit), paths.index(param), f"{lit} must be before {param}")

    def test_healthcare_routes_not_shadowed(self):
        from app.services.healthcare.routes import router
        self._assert_literal_before_param(router, ["/api/healthcare/providers/search", "/api/healthcare/providers"], ["/api/healthcare/providers/{provider_id}"])
        self._assert_literal_before_param(router, ["/api/healthcare/quotes"], ["/api/healthcare/quotes/{quote_id}/accept"])

    def test_fraud_routes_not_shadowed(self):
        from app.services.fraud.routes import router
        # Check within same prefix groups: flags literals before flags params, appeals literals before appeals params
        self._assert_literal_before_param(router, ["/api/fraud/flags"], ["/api/fraud/flags/{flag_id}"])
        self._assert_literal_before_param(router, ["/api/fraud/appeals/stats/overview"], ["/api/fraud/appeals/{appeal_id}"])

    def test_insurance_routes_not_shadowed(self):
        from app.services.insurance.routes import router
        self._assert_literal_before_param(router, ["/api/insurance/products", "/api/insurance/policies"], ["/api/insurance/policies/{policy_id}"])

    def test_planning_routes_still_not_shadowed(self):
        from app.api.planning import router
        paths = [r.path for r in router.routes if hasattr(r, 'path')]
        idx_draft = next((i for i, p in enumerate(paths) if p == "/api/planning/plans/draft"), 999)
        idx_param = next((i for i, p in enumerate(paths) if p == "/api/planning/plans/{plan_id}"), 999)
        self.assertLess(idx_draft, idx_param)

if __name__ == "__main__":
    unittest.main(verbosity=2)
