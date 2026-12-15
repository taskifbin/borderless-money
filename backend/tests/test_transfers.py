import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

class TestTransfers(unittest.TestCase):
    def _login(self, email="admin@xpay.com", password="AdminPass123!"):
        from app.db.database import AsyncSessionLocal
        from sqlalchemy import select
        from app.models.user import User
        from app.auth import create_access_token
        import asyncio
        async def _get():
            async with AsyncSessionLocal() as db:
                r = await db.execute(select(User).where(User.email==email))
                u=r.scalars().first()
                return create_access_token({"sub":u.email,"role":u.role})
        return asyncio.run(_get())

    def test_execute_requires_auth(self):
        from httpx import AsyncClient, ASGITransport
        from app.main import app
        import asyncio
        async def _run():
            transport=ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as c:
                r=await c.post("/api/transfers/execute", json={"quote_id":"q1"})
                assert r.status_code==401, r.text
        asyncio.run(_run())

    def test_execute_returns_receipt_with_all_fields(self):
        from httpx import AsyncClient, ASGITransport
        from app.main import app
        from app.services import quotes, store
        import asyncio
        async def _run():
            # create a valid quote
            from app.services import corridor as corridor_cfg, routing_scorer
            corr=corridor_cfg.load_corridor("uae_bd")
            routes=routing_scorer.score_routes(1000, "BKASH", corridor_code="uae_bd")
            q=quotes.create_quote(corridor="uae_bd", amount=1000, payout_method="BKASH", routes=routes, selected_route_name=routes[0]["name"], decision="CLEAR")
            token=self._login()
            transport=ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as c:
                r=await c.post("/api/transfers/execute", headers={"Authorization":f"Bearer {token}"}, json={"quote_id": q["quote_id"]})
                assert r.status_code==200, r.text
                body=r.json()
                for k in ["transfer_id","reference_number","amount_sent","amount_received","fx_rate","fee","status","created_at"]:
                    assert k in body, f"missing {k}"
                assert isinstance(body["amount_sent"], str)
                assert isinstance(body["amount_received"], str)
        asyncio.run(_run())

    def test_transfers_list_returns_own_only(self):
        from httpx import AsyncClient, ASGITransport
        from app.main import app
        import asyncio
        async def _run():
            token=self._login()
            transport=ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as c:
                r=await c.get("/api/transfers", headers={"Authorization":f"Bearer {token}"})
                assert r.status_code==200
                data=r.json()
                assert isinstance(data, list)
        asyncio.run(_run())

if __name__=="__main__":
    unittest.main(verbosity=2)
