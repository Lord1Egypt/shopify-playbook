import unittest

from playbook import scenario, adtest, choose, landed, search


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
    def setUp(self):         # the table is enough to test the rules; one test below runs the owner's own simulation
        self.i = choose.load_intake(choose.ROOT / "data" / "intake.example.toml")
        del self.i["total_loss_limit_usd"]

    def pick(self, i, **k):
        """An owner who may lose all they put in, unless the test says otherwise."""
        return choose.choose({"total_loss_limit_usd": i["capital_usd"], **i}, **k)

    def test_company_route_needs_capital(self):
        r = self.pick({**self.i, "capital_usd": 500}, simulate=False)
        self.assertIn("opens at", r["blocked"]["eg-us-llc-wyoming"])
        self.assertTrue(all(o["route"] != "eg-us-llc-wyoming" for o in r["options"]))

    def test_never_recommends_what_loses(self):
        for cap in (100, 500, 1000, 5000, 50000):
            for home in ("EG", "TR", "SA", "AE", "DE"):
                r = self.pick({**self.i, "capital_usd": cap, "monthly_loss_limit_usd": cap * 0.3, "residence": home}, top=50, simulate=False)
                for o in r["options"]:
                    self.assertLessEqual(choose.ORDER[o["verdict"]], 2)
                    self.assertLessEqual(o["stop_this_bet_after_losing_usd"], 0.35 * cap + 0.01)

    def test_no_ads_leaves_listing_tests(self):
        r = self.pick({**self.i, "ad_money": False}, top=50, simulate=False)
        self.assertEqual(r["options"], [])
        self.assertTrue(r["listing_tests"])

    def test_home_country_is_only_the_home(self):
        r = self.pick({**self.i, "residence": "NL", "capital_usd": 50000, "monthly_loss_limit_usd": 8000}, top=50, simulate=False)
        self.assertFalse({"TR", "IN", "EG"} & {o["market"] for o in r["options"]})
        self.assertLess(max(o["money_for_this_bet_usd"] for o in r["options"]), 12501)

    def test_shown_figures_belong_to_the_shown_stop(self):
        r = self.pick({**self.i, "residence": "AE", "capital_usd": 3000, "monthly_loss_limit_usd": 500, "markets": ["AE"]}, top=2)
        for o in r["options"]:
            self.assertIn("simulated years at this money", o["figures_from"])
            self.assertGreater(o["profit_p50_1y"], -1.4 * o["stop_this_bet_after_losing_usd"])

    def test_missing_market_is_not_a_verdict(self):
        with self.assertRaisesRegex(ValueError, "unknown country code"):
            self.pick({**self.i, "markets": ["XX"]}, simulate=False)

    def test_total_loss_limit_and_currency_loss(self):
        r = self.pick({**self.i, "residence": "DE", "capital_usd": 300000, "monthly_loss_limit_usd": 100000, "total_loss_limit_usd": 40000}, top=50, simulate=False)
        self.assertEqual({o["stop_this_bet_after_losing_usd"] for o in r["options"]}, {7142.86})         # 100,000 / 4 bets / 1.4 overrun
        self.assertEqual(r["total_stop_usd"], 40000)
        a, b = (scenario.build("AE", "cod_dropship", {"common.fx_loss": x}).unit.contribution for x in (0.0, 0.04))
        self.assertGreater(a, b)

    def test_a_home_without_stripe_gets_its_own_route(self):
        for home, yes, no in (("JO", "other-local-cash", "other-supported-country-sole-trader"), ("NL", "other-supported-country-sole-trader", "other-local-cash")):
            r = self.pick({**self.i, "residence": home, "capital_usd": 3000, "monthly_loss_limit_usd": 900}, top=50, simulate=False)
            got = {o["route"] for o in r["options"]} | {o["route"] for o in r["listing_tests"]}
            self.assertNotIn(no, got)
            if home == "NL":
                self.assertIn(yes, got)

    def test_product_bar_follows_the_owners_numbers(self):
        cheap, dear = (choose.product_bar("KW", "cod_dropship", override={"market.local_delivery": x})["by_price"][-1]["max_goods_usd"] for x in (3.0, 9.0))
        self.assertTrue(6.0 < cheap - dear < 8.0)         # delivery is also paid on refused parcels

    def test_product_bar_holds(self):
        bar = choose.product_bar("EG", "cod_stock")["by_price"]
        for row in bar:
            if row["max_goods_usd"]:
                share = row["max_goods_usd"] / (row["price_usd"] / 1.14)
                c = choose.scenario.build("EG", "cod_stock", {"model.goods_share": share, "model.base_price": row["price_usd"] / choose.scenario.tables()["markets"]["EG"]["price_level"]})
                self.assertAlmostEqual(c.unit.contribution / c.median_cpa, 1.25, places=2)

    def test_price_floor(self):
        """Dearer goods need a dearer product, and one dollar under the floor the rule fails."""
        floors = [choose.price_floor("TR", "marketplace_local", g) for g in (0.3, 0.4, 0.5)]
        self.assertEqual(floors, sorted(floors))
        level = scenario.tables()["markets"]["TR"]["price_level"]
        at, under = (scenario.build("TR", "marketplace_local", {"model.goods_share": 0.4, "model.base_price": p / level}) for p in (floors[1], floors[1] - 1))
        self.assertGreaterEqual(at.unit.contribution, 1.25 * at.median_cpa)
        self.assertLess(under.unit.contribution, 1.25 * under.median_cpa)

    def test_a_company_abroad_opens_its_routes(self):
        r = self.pick({"residence": "EG", "capital_usd": 5000, "has_company_in": ["DE"], "markets": ["DE"]}, simulate=False)
        dealer = next(x for x in r["options"] if x["model"] == "dealer_dropship")
        self.assertIn("lives in EG", dealer["through_company_in"])
        self.assertIn("Nobody gave a monthly loss limit", r["notes"][0])
        r = self.pick({"residence": "EG", "capital_usd": 5000, "has_company_in": ["KR"]}, simulate=False)
        self.assertTrue(any("company in KR" in x for x in r["notes"]))

    def test_an_override_can_belong_to_one_model(self):
        """Furniture freight makes the dealer route impossible, says so, and leaves print on demand as it was."""
        i = {"residence": "NL", "capital_usd": 3000, "markets": ["NL"]}
        plain = self.pick(i, simulate=False)
        r = self.pick({**i, "overrides": {"dealer_dropship": {"model.goods_share": 0.65, "model.base_price": 200, "market.local_delivery": 45}}}, simulate=False)
        self.assertTrue(any(k.startswith("dealer_dropship: loses money on every order") for k in r["blocked"]))
        pod = lambda x: next(o["product_must"] for o in x["options"] if o["model"] == "print_on_demand")     # noqa: E731
        self.assertEqual(pod(r), pod(plain))
        with self.assertRaisesRegex(ValueError, "no such model"):
            self.pick({**i, "overrides": {"dealer": {}}}, simulate=False)

    def test_a_click_price_in_dollars(self):
        cpa = lambda **k: scenario.build("NL", "dealer_dropship", {f"market.{a}": b for a, b in k.items()}).median_cpa      # noqa: E731
        self.assertAlmostEqual(cpa(google_click_usd=0.96 * 0.44), cpa(), places=6)
        self.assertAlmostEqual(cpa(google_click_usd=1.05) / cpa(), 1.05 / 0.96 / 0.44, places=6)

    def test_measure_first_says_what_to_measure(self):
        r = self.pick({**self.i, "residence": "TR", "has_company_in": ["TR"], "markets": ["TR"], "capital_usd": 5000, "monthly_loss_limit_usd": 1000}, simulate=False)
        self.assertEqual(r["options"][0]["verdict"], "measure first")
        self.assertIn("measure first", r["answer"])
        self.assertTrue(all(choose.MEASURE[k] in r["answer"] for k in r["options"][0]["unsourced_inputs"]))

    def test_goods_and_zero_capital_are_said(self):
        r = self.pick({**self.i, "residence": "SA", "capital_usd": 0, "ad_money": False, "goods_on_hand_usd": 80000}, simulate=False)
        self.assertIn("already holds goods", r["notes"][0])


class Coverage(unittest.TestCase):
    def test_every_table_holds_its_own_rows(self):
        """Two tables once shared a variable, and the main one showed the rows of the other."""
        from playbook import coverage
        parts = coverage.build().split("\n## ")
        table = lambda name: [r.split(" | ") for r in next(p for p in parts if p.startswith(name)).splitlines() if r.startswith("| ")]      # noqa: E731
        best = table("Best verdict by market")
        simulated = {r["market"] for r in search.results("feasibility")}
        self.assertEqual({r[0].strip("| ") for r in best[1:]} & simulated, simulated)
        self.assertTrue(all(c.split()[0] in [*coverage.RANK, "not"] for r in best[1:] for c in (x.strip(" |") for x in r[1:])))
        for p in parts:
            rows = [r for r in p.splitlines() if r.startswith("| ")]
            self.assertLessEqual(len({r.count("|") for r in rows}), 1, p[:60])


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
