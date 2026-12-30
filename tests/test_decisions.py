import unittest

from playbook import adtest, choose, landed


class AdTest(unittest.TestCase):
    def test_more_orders_is_better_news(self):
        ps = [adtest.posterior(60, k, 20, 38)["p_profitable"] for k in range(8)]
        self.assertEqual(ps, sorted(ps))

    def test_zero_orders_after_big_spend_kills(self):
        self.assertEqual(adtest.decide(100, 0, 20, 38)["decision"], "kill")

    def test_one_lucky_order_is_not_a_winner(self):
        self.assertNotEqual(adtest.decide(10, 1, 20, 38)["decision"], "scale")

    def test_large_counts_do_not_underflow(self):
        self.assertGreater(adtest.posterior(20000, 2000, 20, 38)["p_profitable"], 0.999)

    def test_no_margin_is_refused(self):
        with self.assertRaises(ValueError):
            adtest.posterior(10, 1, -1, 30)

    def test_ab_sample_known_value(self):
        # 1.5% base, +20% lift, 80% power: about 28,300 a side
        self.assertAlmostEqual(adtest.ab_sample(0.015, 0.2), 28300, delta=100)


class Choose(unittest.TestCase):
    def setUp(self):
        self.i = choose.load_intake(choose.ROOT / "data" / "intake.example.toml")

    def test_company_route_needs_capital(self):
        r = choose.choose({**self.i, "capital_usd": 500})
        self.assertIn("eg-us-llc-wyoming", [d["route"] for d in r["rejected_routes"]])
        self.assertTrue(all(o["route"] != "eg-us-llc-wyoming" for o in r["options"]))

    def test_never_recommends_what_loses(self):
        for cap in (100, 500, 1000, 5000, 50000):
            for home in ("EG", "TR", "SA", "AE", "DE"):
                r = choose.choose({**self.i, "capital_usd": cap, "monthly_loss_limit_usd": cap * 0.3, "residence": home}, top=50)
                for o in r["options"]:
                    self.assertLessEqual(choose.ORDER[o["verdict"]], 2)
                    self.assertLessEqual(o["first_test"]["stop_loss_usd"], 0.35 * cap + 0.01)

    def test_no_ads_removes_simulated_paths(self):
        r = choose.choose({**self.i, "ad_money": False}, top=50)
        self.assertTrue(all(o["evidence"] == "unit" for o in r["options"]))


class Landed(unittest.TestCase):
    def test_hand_worked(self):
        r = landed.Route("x", unit_price=10, qty=100, kg=1, freight_per_kg=2, freight_fixed=100, duty_pct=0.1, defect_rate=0, last_mile=3)
        self.assertAlmostEqual(landed.landed(r)["delivered_per_order"], 10 + 2 + 1 + 1 + 3)

    def test_switch_quantity(self):
        a = landed.Route("parcel", 3, 1, 0.4, freight_per_kg=14, defect_rate=0)
        b = landed.Route("bulk", 2, 1, 0.4, freight_per_kg=3, freight_fixed=300, defect_rate=0, last_mile=1)
        q = landed.switch_quantity(a, b)
        self.assertEqual(q, 69)     # 8.6 against 4.2 + 300/q, so q must exceed 68.2

class ListingTest(unittest.TestCase):
    def test_visits(self):
        from playbook.listings import visits_to_judge
        self.assertEqual(visits_to_judge(0.015), 199)       # ln(0.05) / ln(0.985) = 198.2

    def test_etsy_unit_hand_worked(self):
        from playbook.listings import etsy_unit
        u = etsy_unit(40, 16.24, "EG")                      # 6.5 + 6.5 + 2.5 = 15.5% of 40 = 6.20, plus 0.50
        self.assertEqual((u["fees"], u["contribution"]), (6.70, 17.06))


if __name__ == "__main__":
    unittest.main()
