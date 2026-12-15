"""Bootstrap DB before any other test — runs first due to filename ordering.

Unittest discover loads files sorted alphabetically; this file sorts before all
others (000) so its module-level side effect ensures the SQLite file has all
tables and demo users before any test that hits the real DB.
"""
import asyncio
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

# Fail loudly if bootstrap itself fails — we want the test suite to show the error
from app.db.database import Base, AsyncSessionLocal
import app.models.user  # noqa: F401
import app.models.planning  # noqa: F401
import app.models.savings  # noqa: F401
import app.models.savings_payment  # noqa: F401
import app.models.docs  # noqa: F401
import app.models.healthcare  # noqa: F401
import app.models.insurance  # noqa: F401
import app.models.fraud  # noqa: F401
import app.models.protection  # noqa: F401

from sqlalchemy import create_engine as _sync_create, select
from app.core.config import settings as _settings
from app.models.user import User
from passlib.context import CryptContext

_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
_DEMO = [
    {"email": "admin@xpay.com", "password": "AdminPass123!", "role": "admin"},
    {"email": "user@xpay.com", "password": "UserPass123!", "role": "user"},
    {"email": "guest@xpay.com", "password": "GuestPass123!", "role": "guest"},
]

def _ensure_sync():
    # Use absolute path so cwd doesn't matter (discover vs direct)
    abs_db = str(_BACKEND / "xpay.db")
    sync_url_abs = f"sqlite:///{abs_db}"
    sync_engine = _sync_create(sync_url_abs, future=True)
    try:
        Base.metadata.create_all(sync_engine)
    finally:
        sync_engine.dispose()

async def _seed():
    async with AsyncSessionLocal() as db:
        for u in _DEMO:
            email = u["email"].lower().strip()
            result = await db.execute(select(User).where(User.email == email))
            if result.scalars().first() is None:
                db.add(User(email=email, hashed_password=_pwd.hash(u["password"]), role=u["role"]))
        await db.commit()

# Run at import time — this is the whole point
try:
    _ensure_sync()
    try:
        asyncio.run(_seed())
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(_seed())
        finally:
            loop.close()
except Exception as e:
    import traceback
    traceback.print_exc()
    raise

import unittest

class TestBootstrapSanity(unittest.TestCase):
    def test_bootstrap_created_tables_and_seeded(self):
        # Verify by sync check — if this fails, the rest of the suite will too
        from sqlalchemy import create_engine
        abs_db = str(_BACKEND / "xpay.db")
        eng = create_engine(f"sqlite:///{abs_db}", future=True)
        try:
            with eng.connect() as conn:
                result = conn.execute(select(User).limit(1))
                # Just ensure query doesn't throw "no such table"
                result.fetchall()
        finally:
            eng.dispose()
        # Also ensure duckdb is available (installed for data_platform tests)
        try:
            import duckdb
            self.assertIsNotNone(duckdb.__version__)
        except ImportError:
            self.fail("duckdb not installed — run `pip install duckdb --break-system-packages` or ensure requirements-full.txt is installed")
