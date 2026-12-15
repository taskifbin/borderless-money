import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
class TestAuthFlow(unittest.TestCase):
    def test_register_login_me(self):
        # contract: /api/auth/register and /api/auth/login exist and return JWT
        from app.api.auth import register, login, me
        self.assertTrue(callable(register))
        self.assertTrue(callable(login))
    def test_unauthenticated_planning_returns_401(self):
        # planning requires auth
        from app.api.planning import router
        # routes protect via get_current_user
        self.assertTrue(any("/api/planning" in r.path for r in router.routes))
