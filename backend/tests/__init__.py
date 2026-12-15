"""Test package bootstrap — ensures SQLite DB is migrated + seeded before any test runs.

Also imported when tests are run as `tests.test_*` (e.g. single-file runs). The
discover-safe guarantee is in `test_000_bootstrap.py` which is loaded first
alphabetically; this __init__ covers direct `import tests` cases.
"""
import asyncio
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

try:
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

    async def _ensure_db():
        abs_db = str(_BACKEND / "xpay.db")
        sync_url_abs = f"sqlite:///{abs_db}"
        sync_engine = _sync_create(sync_url_abs, future=True)
        try:
            Base.metadata.create_all(sync_engine)
        finally:
            sync_engine.dispose()
        try:
            async with AsyncSessionLocal() as db:
                for u in _DEMO:
                    email = u["email"].lower().strip()
                    result = await db.execute(select(User).where(User.email == email))
                    if result.scalars().first() is None:
                        db.add(User(email=email, hashed_password=_pwd.hash(u["password"]), role=u["role"]))
                await db.commit()
        except Exception:
            pass

    try:
        asyncio.run(_ensure_db())
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(_ensure_db())
        finally:
            loop.close()
except Exception:
    pass
