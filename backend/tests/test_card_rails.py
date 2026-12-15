import unittest
from app.services import corridor as corridor_cfg
from app.services import routing_scorer

class TestCardRails(unittest.TestCase):
    def test_card_rails_present_in_quote(self):
        routes = routing_scorer.score_routes(5000, "BKASH", corridor_code="uae_bd")
        rails = {r["rail"] for r in routes}
        self.assertIn("visa_direct", rails)
        self.assertIn("mastercard_send", rails)

    def test_card_rails_ranked_deterministically(self):
        a = routing_scorer.score_routes(5000, "BKASH", corridor_code="uae_bd")
        b = routing_scorer.score_routes(5000, "BKASH", corridor_code="uae_bd")
        self.assertEqual([r["rail"] for r in a], [r["rail"] for r in b])
        # recipient_gets should be deterministic strings
        def gets(routes):
            return [r["breakdown"]["true_net_receive_bdt"] for r in routes]
        self.assertEqual(gets(a), gets(b))
        # also check exact strings
        for ra, rb in zip(a, b):
            self.assertEqual(ra["breakdown"]["true_net_receive_exact"], rb["breakdown"]["true_net_receive_exact"])

    def test_is_xpay_pathway_false_for_card_rails(self):
        routes = routing_scorer.score_routes(5000, "BKASH", corridor_code="uae_bd")
        visa = next(r for r in routes if r["rail"] == "visa_direct")
        mc = next(r for r in routes if r["rail"] == "mastercard_send")
        self.assertFalse(visa["is_xpay_pathway"])
        self.assertFalse(mc["is_xpay_pathway"])
        self.assertEqual(visa["protection_points_if_sent"], 100) # 5000/100*2 =100
        stellar = next(r for r in routes if r["rail"] == "Stellar Hybrid Anchor")
        self.assertTrue(stellar["is_xpay_pathway"])
        self.assertEqual(stellar["protection_points_if_sent"], 500) # 5000/100*10

if __name__ == "__main__":
    unittest.main()
