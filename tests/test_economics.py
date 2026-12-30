import math
import unittest

from playbook.economics import Order, breakeven_roas, share_of_stores_profitable, unit


class HandWorked(unittest.TestCase):
    def test_prepaid_simple(self):
        # 40 - 10 goods - 5 ship - (2.9% of 40 + 0.30 = 1.46) = 23.54
        u = unit(Order(price=40, goods=10, inbound=5, pay_pct=0.029, pay_fixed=0.30))
        self.assertAlmostEqual(u.contribution, 23.54)
        self.assertAlmostEqual(breakeven_roas(Order(price=40, goods=10, inbound=5, pay_pct=0.029, pay_fixed=0.30)), 40 / 23.54)

    def test_vat_inclusive(self):
        # 48 at 20% VAT is 40 net
        self.assertAlmostEqual(unit(Order(price=48, vat=0.2, goods=10)).contribution, 30)

    def test_cod(self):
        # 100 placed, 80 confirmed and shipped, 20 refused, 60 delivered.
        # sales 60*12=720; goods 80*4=320 less 20 returned to stock at full value 80 => 240; delivery 80*1.5=120;
        # COD fee 60*0.2=12; refusal fee 20*0.5=10. 720-240-120-12-10 = 338 => 3.38 per placed order
        u = unit(Order(price=12, goods=4, delivery=1.5, cod_share=1, cod_confirm=0.8, cod_refuse=0.25,
                       cod_fee=0.2, rto_cost=0.5, rto_resale=1))
        self.assertAlmostEqual(u.delivered, 0.6)
        self.assertAlmostEqual(u.contribution, 3.38)

    def test_returns(self):
        # 10% returned: sales 90, goods 30 less 0.1*0.5*30=1.5 recovered, return cost 0.1*6
        u = unit(Order(price=100, goods=30, return_rate=0.1, return_cost=6, resale=0.5))
        self.assertAlmostEqual(u.contribution, 90 - 28.5 - 0.6)

    def test_disputes(self):
        u = unit(Order(price=50, goods=10, dispute_rate=0.02, dispute_fee=15))
        self.assertAlmostEqual(u.contribution, 40 - 0.02 * 65)

    def test_cash_legs_add_up(self):
        o = Order(price=30, vat=0.19, goods=6, inbound=4, duty_fixed=5, delivery=1, pay_pct=0.03, pay_fixed=0.3,
                  platform_pct=0.02, return_rate=0.1, return_cost=3, cod_share=0.4, cod_confirm=0.8, cod_refuse=0.2,
                  cod_fee=1, rto_cost=2, rto_resale=0.5, dispute_rate=0.01, dispute_fee=15, handling=0.5)
        u = unit(o)
        self.assertAlmostEqual(u.inflow - u.upfront - u.later, u.contribution)

    def test_share(self):
        self.assertAlmostEqual(share_of_stores_profitable(40, 40, 0.9), 0.5)
        self.assertEqual(share_of_stores_profitable(-1, 40, 0.9), 0)
        self.assertTrue(math.isclose(share_of_stores_profitable(40 * math.e ** 0.9, 40, 0.9), 0.8413, rel_tol=1e-3))


if __name__ == "__main__":
    unittest.main()
