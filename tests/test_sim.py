import dataclasses
import unittest

import numpy as np

from playbook import scenario, sim


def flat(case, **kw):
    """A case with no luck, no scaling effect and no fatigue, so the answer can be worked out by hand."""
    return dataclasses.replace(case, sigma=1e-9, scale_beta=0.0, fatigue_days=1e12, overhead_share=0.0, **kw)


class Sim(unittest.TestCase):
    def setUp(self):
        self.case = scenario.build("US", "china_dropship")

    def test_money_is_conserved(self):
        c = flat(self.case, median_cpa=self.case.unit.contribution * 0.5)
        pol = sim.Policy(slots=1, spend_cap=200)
        r = sim.simulate([c], 5000, pol, days=200, runs=3, luck=False)
        months = np.ceil(200 / 30)
        want = 5000 + r.orders * c.unit.contribution - r.ad_spend - months * c.fixed_month - r.tests * c.test_cost
        np.testing.assert_allclose(r.final, want, rtol=1e-6)
        self.assertTrue((r.final > 5000).all())

    def test_loser_is_bounded(self):
        c = flat(self.case, median_cpa=self.case.unit.contribution * 5)
        r = sim.simulate([c], 5000, sim.Policy(slots=1, max_tests=4), days=365, runs=200, seed=1)
        self.assertLess(r.tests.mean(), 6)
        self.assertTrue((r.final > 3500).all())

    def test_no_margin_never_advertises(self):
        c = dataclasses.replace(self.case, unit=dataclasses.replace(self.case.unit, contribution=-1.0))
        r = sim.simulate([c], 5000, sim.Policy(), runs=10)
        self.assertEqual(r.ad_spend.sum(), 0)
        self.assertTrue((r.final < 5000).all())

    def test_seeded(self):
        a = sim.run("EG", "cod_dropship", 3000, runs=200, draws=10, seed=3).final
        b = sim.run("EG", "cod_dropship", 3000, runs=200, draws=10, seed=3).final
        np.testing.assert_array_equal(a, b)

    def test_stocked_winner_makes_money(self):
        """Regression: advertising an empty shelf used to kill every stocked winner."""
        c = flat(scenario.build("US", "private_label"))
        c = dataclasses.replace(c, median_cpa=c.unit.contribution * 0.45)
        r = sim.simulate([c], 30000, sim.Policy(slots=1), days=365, runs=100, seed=2)
        self.assertGreater(np.median(r.final), 30000)

    def test_shocks_hurt(self):
        # a store that already works, so there is something to lose
        c = dataclasses.replace(self.case, median_cpa=self.case.unit.contribution * 0.5, sigma=0.2)
        pol = sim.Policy(slots=2)
        base = sim.simulate([c], 20000, pol, runs=800, seed=5).final.mean()
        for kind, size, days in (("cpa", 2.0, 60), ("ads_off", 1, 45), ("refund_wave", 0.3, 1), ("runaway", 5, 5),
                                 ("goods", 1.5, 60), ("refuse", 0.3, 60), ("stockout", 1, 20), ("bill", 5000, 1)):
            hit = sim.simulate([c], 20000, pol, runs=800, seed=5, shocks=[sim.Shock(kind, 0, days, size)]).final.mean()
            self.assertLess(hit, base, kind)

    def test_goods_shock_reaches_stock(self):
        c = scenario.build("EG", "cod_stock")
        c = dataclasses.replace(c, median_cpa=c.unit.contribution * 0.5, sigma=0.2)
        base = sim.simulate([c], 10000, sim.Policy(slots=2), runs=400, seed=5).final.mean()
        hit = sim.simulate([c], 10000, sim.Policy(slots=2), runs=400, seed=5, shocks=[sim.Shock("goods", 0, 300, 1.5)]).final.mean()
        self.assertLess(hit, base * 0.97)

    def test_simulated_rule_is_the_operated_rule(self):
        from playbook import adtest
        be, med = self.case.unit.contribution, self.case.median_cpa
        drop, keep = sim.rule_table(be, med, 0.875, sim.Policy())
        for tenths in (10, 20, 30, 50):
            for k in range(0, 12):
                d = adtest.decide(tenths / 10 * be, k, be, med)["decision"]
                want = "kill" if k <= drop[tenths] else "scale" if k >= keep[tenths] else "keep testing"
                self.assertEqual(d, want, (tenths, k))

    def test_small_capital_cannot_start_stock(self):
        r = sim.run("US", "private_label", 300, runs=200, draws=5)
        self.assertLess((r.tests > 0).mean(), 0.05)

    # --- corrections after an independent review: each of these was wrong once

    def test_error_of_the_mean_counts_draws_not_runs(self):
        """Runs that share a draw are not independent, so more runs per draw must not shrink the stated error towards zero."""
        few = sim.run("NL", "dealer_dropship", 5000, runs=400, draws=40, seed=3).summary()["profit_mean_se"]
        many = sim.run("NL", "dealer_dropship", 5000, runs=8000, draws=40, seed=3).summary()["profit_mean_se"]
        self.assertGreater(many, few * 0.4)         # independent runs would give few / 4.5

    def test_fixing_one_input_leaves_the_other_draws_alone(self):
        a = sim.draw_cases("EG", "cod_stock", 12, None, None, 7)[1:]
        b = sim.draw_cases("EG", "cod_stock", 12, None, {"model.base_price": 40}, 7)[1:]
        for x, y in zip(a, b):
            self.assertEqual((x.fixed_month, x.sigma, x.fatigue_days, x.operator_share), (y.fixed_month, y.sigma, y.fatigue_days, y.operator_share))
        self.assertGreater(len({round(x.fatigue_days, 6) for x in a}), 5)

    def test_dear_goods_cost_more(self):
        c = sim.draw_cases("US", "china_dropship", 300, None, {"market.price_level": 1.0}, 7)[1:]
        self.assertGreater(np.corrcoef([x.order.price for x in c], [x.unit_landed for x in c])[0, 1], 0.3)

    def test_owner_does_not_know_a_bad_cost_on_day_one(self):
        """The plan says the product pays; the real parcel loses money on every order. It is found out by orders, not foreseen."""
        good = dataclasses.replace(self.case, median_cpa=self.case.unit.contribution * 0.4)
        bad = dataclasses.replace(good, unit=dataclasses.replace(good.unit, contribution=-3.0, inflow=good.unit.inflow))
        r = sim.simulate([good, bad], 5000, sim.Policy(), runs=400, seed=4)
        self.assertGreater(r.ad_spend[1::2].mean(), 0)
        self.assertLess(r.orders[1::2].mean(), r.orders[0::2].mean())

    def test_a_lot_that_cannot_be_afforded_is_not_bought(self):
        """Dumping the first lots has to stay inside the loss limit, so a stock plan may lose its limit and not half the capital."""
        s = sim.run("AE", "marketplace_stock", 25000, runs=1500, draws=100).summary()
        self.assertLess(s["p_lose_half"], 0.05)

    def test_orders_without_ads_come_late(self):
        c = flat(self.case, median_cpa=self.case.unit.contribution * 0.4, organic_share=0.0)
        o = dataclasses.replace(c, organic_share=0.5)
        got = lambda x, d: sim.simulate([x], 20000, sim.Policy(slots=1, spend_cap=50), days=d, runs=4, luck=False).orders.mean()       # noqa: E731
        early, late = got(o, 20) / got(c, 20), got(o, 300) / got(c, 300)
        self.assertLess(early, 0.75)        # median_cpa already counts the free orders of a listing that ranks
        self.assertGreater(late, 0.85)

    def test_egypt_pays_the_ad_tax_once(self):
        """An unregistered buyer of ads pays Meta's VAT as a cost; a price that already holds VAT means a registered seller, who gets it back."""
        c = scenario.build("EG", "cod_dropship")
        raw = scenario.build("EG", "cod_dropship", {"market.ad_tax": 0.0})
        self.assertEqual(c.median_cpa == raw.median_cpa, c.order.vat > 0)

    def test_the_cash_discount_counts_only_cash_orders(self):
        """A lead that pays cash is cheaper than a card purchase. In a market of cards that discount is worth almost nothing."""
        gain = lambda m: scenario.build(m, "cod_stock").median_cpa / scenario.build(m, "cod_stock", {"model.cod_lead_adj": 1.0}).median_cpa      # noqa: E731
        self.assertAlmostEqual(gain("TR"), 0.99)
        self.assertAlmostEqual(gain("EG"), 0.81)
        self.assertAlmostEqual(scenario.build("AE", "cod_dropship").median_cpa / scenario.build("AE", "cod_dropship", {"model.cod_lead_adj": 1.0}).median_cpa, 0.8)

    def test_platform_tax_fee_is_paid_by_everyone(self):
        for m, md, key, fee in (("TR", "cod_stock", "meta_fee", 0.05), ("GB", "dealer_dropship", "google_fee", 0.02)):
            self.assertAlmostEqual(scenario.build(m, md).median_cpa / scenario.build(m, md, {f"market.{key}": 0.0}).median_cpa, 1 + fee)
        with self.assertRaises(KeyError):
            scenario.build("EG", "cod_stock", {"market.meta_fee": 0.05})       # no such fee is on record there

    def test_marketplace_order_by_hand(self):
        o = scenario.build("TR", "marketplace_local").order
        self.assertAlmostEqual(o.price, 24.85)
        self.assertAlmostEqual(o.goods, 24.85 / 1.2 * 0.4)
        self.assertEqual((o.platform_pct, o.pay_pct, o.cod_fee, o.delivery), (0.21, 0.0, 0.0, 1.59))


if __name__ == "__main__":
    unittest.main()
