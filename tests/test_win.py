"""The win-condition solver and the repeat-order unit it leans on."""

import unittest

from playbook import scenario, sim, win


class Win(unittest.TestCase):
    def test_a_lever_moves_only_its_own_number(self):
        now = scenario.build("TR", "cod_stock")
        cheap = scenario.build("TR", "cod_stock", win.override("TR", "cod_stock", "goods", 0.5, {}))
        self.assertAlmostEqual(cheap.order.goods, now.order.goods / 2)
        self.assertEqual((cheap.order.price, cheap.median_cpa), (now.order.price, now.median_cpa))
        dear = scenario.build("TR", "cod_stock", win.override("TR", "cod_stock", "price", 1.5, {}))
        self.assertAlmostEqual(dear.order.goods, now.order.goods)       # the same goods at the same cost
        self.assertAlmostEqual(dear.order.price, 1.5 * now.order.price)
        ads = scenario.build("TR", "cod_stock", win.override("TR", "cod_stock", "ads", 0.5, {}))
        self.assertAlmostEqual(ads.median_cpa, now.median_cpa / 2)
        abs_price = scenario.build("US", "china_dropship", win.override("US", "china_dropship", "price", 1.5, {}))
        self.assertAlmostEqual(abs_price.order.goods, scenario.build("US", "china_dropship").order.goods)

    def test_the_solved_value_reaches_the_target_and_a_smaller_move_does_not(self):
        job = ("TR", "cod_stock", 5000)
        x = win.solve((*job, "ads", 0.35, {}))["x"]
        self.assertLessEqual(win._loss((*job, win.override("TR", "cod_stock", "ads", x, {}))), 0.35)
        self.assertGreater(win._loss((*job, win.override("TR", "cod_stock", "ads", min(1.0, x * 1.25), {}))), 0.35)

    def test_what_nobody_has_seen_is_not_called_reachable(self):
        d = win.describe("TR", "cod_stock", "goods", 0.2, {})
        self.assertFalse(d["goods_cost_in_range"])
        self.assertIn("guessed by this repo", d["goods_range"])         # a K range was called "seen before"
        self.assertFalse(win.reachable(d))
        self.assertTrue(win.reachable(win.describe("TR", "cod_stock", "goods", 0.8, {})))

    def test_already_there(self):
        r = win.conditions("TR", "cod_stock", 5000, 0.9, parallel=False)
        self.assertNotIn("ways", r)

    def test_it_counts_the_tests_of_the_product_it_asks_for(self):
        """Break-even 12.78 at 38.33 USD: 63 USD a test. Nine of them passed the stop of 428.57 that `choose` had printed."""
        d = win.describe("EG", "cod_dropship", "price", 38.33 / 21.15, {"common.cost_vat": 0.14, "market.vat": 0.0}, 428.57)
        self.assertAlmostEqual(d["test_money_per_product"], 63.3, delta=1.5)
        self.assertLessEqual(d["products_that_fit_your_stop"], 6)
        self.assertLessEqual(d["products_that_fit_your_stop"] * d["test_money_per_product"], 428.57)
        r = win.conditions("EG", "cod_dropship", 1500, 0.9, {"common.cost_vat": 0.14, "market.vat": 0.0}, parallel=False, stop=428.57)
        self.assertEqual(r["stop_usd"], 428.57)
        self.assertIn("WITH VAT", r["goods_figures"])
        self.assertIn("BEFORE VAT", win.conditions("EG", "cod_dropship", 1500, 0.95, parallel=False)["goods_figures"])

    def test_a_lever_that_helps_only_half_way_is_found(self):
        """Goods x 0.1 and price x 3 make one test of a dear product cost more than the stop: nothing starts, the fixed bills are lost, and the lever looked useless."""
        for lever in ("goods", "price"):
            got = win.solve(("GB", "high_ticket", 5000, lever, 0.75, {}))
            self.assertIsNotNone(got, lever)
            self.assertLessEqual(win._loss(("GB", "high_ticket", 5000, win.override("GB", "high_ticket", lever, got["x"], {}))), 0.75)

    def test_a_target_is_a_share(self):
        for bad in (40, -1, 0, float("nan")):
            with self.assertRaises(ValueError):
                win.conditions("TR", "cod_stock", 5000, bad)

    def test_repeat_orders_never_make_a_store_worse(self):
        """Goods for later orders of a buyer are bought later: they once ate the test lot, and a loyal buyer looked like a loss."""
        loss = [sim.run("TR", "cod_stock", 5000, runs=800, draws=80, override={"model.repeat_orders_90d": r}).summary()["p_loss"] for r in (0, 0.6, 1.5)]
        self.assertGreater(loss[0], loss[1] + 0.05)
        self.assertGreater(loss[1], loss[2])


if __name__ == "__main__":
    unittest.main()
