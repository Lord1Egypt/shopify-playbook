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


if __name__ == "__main__":
    unittest.main()
