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
        self.assertFalse(d["goods_cost_seen_before"])
        self.assertFalse(win.reachable(d))
        self.assertTrue(win.reachable(win.describe("TR", "cod_stock", "goods", 0.8, {})))

    def test_already_there(self):
        r = win.conditions("TR", "cod_stock", 5000, 0.9, parallel=False)
        self.assertNotIn("ways", r)

    def test_repeat_orders_never_make_a_store_worse(self):
        """Goods for later orders of a buyer are bought later: they once ate the test lot, and a loyal buyer looked like a loss."""
        loss = [sim.run("TR", "cod_stock", 5000, runs=800, draws=80, override={"model.repeat_orders_90d": r}).summary()["p_loss"] for r in (0, 0.6, 1.5)]
        self.assertGreater(loss[0], loss[1] + 0.05)
        self.assertGreater(loss[1], loss[2])


if __name__ == "__main__":
    unittest.main()
