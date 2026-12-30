import csv
import http.server
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from playbook import ROOT, calibrate, cash, search, sources, stock


class Stock(unittest.TestCase):
    def test_hand_worked(self):
        # keep 75% of price, 5 per sale, salvage 4: floor 12, free price 24; clearing 1000 in 12 weeks: 30*sqrt(480/1000) = 20.78
        r = stock.best_price(1000, 30, 40, 2, 12, cost_per_sale=5, fee_pct=.05, ad_pct=.2, salvage=4)
        self.assertEqual((r["floor_price"], r["price"], r["sold"], r["left"]), (12.0, 24.0, 750, 250))
        self.assertAlmostEqual(r["cash_from_retail"], 750 * (24 * .75 - 5) + 250 * 4)

    def test_price_is_the_best_on_a_grid(self):
        def cash(p, units=1000, weeks=12):
            s = min(units, 40 * (p / 30) ** -2 * weeks)
            return s * (p * .75 - 5) + (units - s) * 4
        best = max((cash(p / 10), p / 10) for p in range(100, 800))[1]
        self.assertAlmostEqual(best, 24.0, places=1)

    def test_nothing_sells_means_lot(self):
        self.assertEqual(stock.best_price(1000, 30, 0.1, 2, 12, holding_week=0.2, salvage=4)["advice"], "sell the lot now")

    def test_offer_against_retail(self):
        kw = dict(cost_per_sale=7, fee_pct=0.161, holding_week=0.0187)
        r = stock.compare_offer(4000, 26, 50, 1.8, 13, offer=5, one_product=True, **kw)
        need = r["weekly_sales_needed_to_beat_the_offer"]
        self.assertAlmostEqual(stock.best_price(4000, 26, need, 1.8, 13, **kw)["cash_from_retail"], 20000, delta=150)
        self.assertGreater(r["offer_today"], r["one_by_one"]["cash_from_retail"])       # nobody promised to buy the rest
        self.assertIn("keep", r["best_on_these_inputs"]["plan"])
        lines = stock.compare_offer(4000, 26, 50, 1.8, 13, offer=5, **kw)["split"][0]["cash_total"]
        self.assertLess(lines, r["split"][0]["cash_total"])         # a twentieth of the lines does not sell as fast as all of them

    def test_vat_leaves_the_price(self):
        a, b = stock.best_price(1000, 30, 40, 2, 12, cost_per_sale=5, vat=0.15), stock.best_price(1000, 30, 40, 2, 12, cost_per_sale=5, fee_pct=1 - 1 / 1.15)
        self.assertEqual(a, b)
        self.assertLess(a["cash_from_retail"], stock.best_price(1000, 30, 40, 2, 12, cost_per_sale=5)["cash_from_retail"])

    def test_elasticity(self):
        self.assertAlmostEqual(stock.fitted_elasticity(30, 40, 24, 62.5), 2.0)


class Buy(unittest.TestCase):
    def test_hand_worked(self):
        from playbook.buy import deal
        r = deal(12000, 1000, yearly_change=0, haircut=0, owner_hours_month=0)      # one year of profit, nothing decays
        self.assertEqual((r["payback_months"], r["multiple_of_stated_yearly_profit"], r["most_to_pay_for_24_month_payback"]), (12, 1.0, 24000))
        self.assertIsNone(deal(50000, 1000, yearly_change=-0.5)["payback_months"])


class Sources(unittest.TestCase):
    def test_against_a_local_server(self):
        pages = {"/ok": "<p>The fee is <b>6.5%</b> of the sale price.</p>" + "x " * 200, "/moved": "<p>The fee is 7.5% of the sale price.</p>" + "x " * 200,
                 "/gone": "<p>Nothing here about it</p>" + "x " * 200, "/robots.txt": "User-agent: *\nDisallow: /private"}
        seen = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                body = pages.get(self.path)
                self.send_response(200 if body else 403)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write((body or "").encode())

            def log_message(self, *a):
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        base = f"http://127.0.0.1:{srv.server_port}"
        quote = "The fee is 6.5% of the sale price."
        rows = sources.verify([{"id": p, "source_url": base + p, "quote": quote} for p in ("/ok", "/moved", "/gone", "/blocked", "/private")], pause=0)
        self.assertEqual([r["state"] for r in rows], ["found", "changed", "missing", "unreadable", "unreadable"])
        self.assertNotIn("/private", seen)          # robots.txt is respected


class Calibrate(unittest.TestCase):
    def orders(self, tmp, n=200, cod=False):
        cols = ["Name", "Email", "Financial Status", "Currency", "Total", "Cancelled at", "Refunded Amount", "Payment Method", "Lineitem name", "Lineitem quantity", "Created at", "Taxes"]
        path = Path(tmp) / "orders.csv"
        with open(path, "w", newline="") as fh:
            w = csv.DictWriter(fh, cols)
            w.writeheader()
            for i in range(n):
                bad = i % 2 == 0
                w.writerow({"Name": f"#{i}", "Email": "someone@example.com", "Financial Status": "voided" if cod and bad else "paid", "Currency": "EGP" if cod else "USD", "Total": "1,000.00" if cod else "50.00",
                            "Cancelled at": "2027-01-01" if cod and bad else "", "Refunded Amount": "10" if i % 10 == 1 else "0",
                            "Payment Method": "Cash on Delivery (COD)" if cod else "Shopify Payments", "Lineitem name": "a",
                            "Lineitem quantity": 1, "Created at": "2026-11-01 10:00:00 +0200", "Taxes": "4.00"})
                w.writerow({"Name": f"#{i}", "Lineitem name": "b", "Lineitem quantity": 1})         # second product of the same order
        return calibrate.read_orders(path)

    def test_cod(self):
        with tempfile.TemporaryDirectory() as tmp:
            o = self.orders(tmp, cod=True)
        self.assertEqual((o["orders"], o["cod_delivered"], o["average_order"]), (200, 100, 1000.0))
        r = calibrate.override("EG", "cod_stock", o, None, 0.02)
        c = calibrate.scenario.build("EG", "cod_stock", r["override"])
        self.assertAlmostEqual(c.order.price, 20.0, places=1)
        self.assertAlmostEqual(c.unit.delivered, 0.5, delta=0.05)

    def test_parcels_on_the_road_are_not_refusals(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "o.csv"
            with open(p, "w", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["Name", "Financial Status", "Currency", "Total", "Cancelled at", "Refunded Amount", "Payment Method", "Created at", "Taxes", "Lineitem quantity"])
                for i in range(200):
                    w.writerow([i, "paid" if i < 100 else "pending", "EGP", 1000, "", 0, "COD", "2026-12-01" if i < 100 else "2026-12-20", 0, 1])
            o = calibrate.read_orders(p)
        self.assertEqual((o["cod_orders"], o["cod_delivered"], o["cod_not_settled_left_out"]), (100, 100, 100))

    def test_tax_units_and_small_refunds(self):
        with tempfile.TemporaryDirectory() as tmp:
            o = self.orders(tmp)
            path = Path(tmp) / "orders.csv"
            on_top = calibrate.read_orders(path, tax_included=False)
        self.assertEqual((o["average_order"], on_top["average_order"], o["units_per_order"]), (50.0, 46.0, 2.0))
        self.assertAlmostEqual(o["refund_share_of_sales"], 20 * 10 / (200 * 50))       # 10% of orders got a fifth back: 2%, not 10%
        r = calibrate.override("US", "china_dropship", o, None, 1.0)
        self.assertTrue(any("--goods" in n for n in r["notes"]))
        self.assertEqual(calibrate.override("US", "china_dropship", o, None, 1.0, 16.0)["override"]["model.goods"], 16.0)

    def test_ads_set_the_measured_cost(self):
        with tempfile.TemporaryDirectory() as tmp:
            o = self.orders(tmp)
            p = Path(tmp) / "ads.csv"
            p.write_text('Campaign name,Amount spent (USD),Impressions\n"","4,000.00",100000\nA,"3,000.00",70000\nB,1000,30000\n')
            ads = calibrate.read_ads(p)
        self.assertEqual((ads["spend"], ads["cpm"]), (4000.0, 40.0))
        r = calibrate.override("US", "china_dropship", o, ads, 1.0)
        self.assertEqual(r["measured_cpa_usd"], 20.0)
        self.assertAlmostEqual(calibrate.scenario.build("US", "china_dropship", r["override"]).median_cpa, 20.0, places=1)

    def test_ten_orders_do_not_swing_the_rate(self):
        few, many = calibrate.blend_rate(5, 10, 0.05, 0.02, 0.1)[0], calibrate.blend_rate(500, 1000, 0.05, 0.02, 0.1)[0]
        self.assertLess(few, 0.12)
        self.assertGreater(many, 0.4)


    def test_goods_figure_replaces_freight_and_duty(self):
        o, _ = calibrate.from_counts("placed=100,delivered=95,average=50,prepaid=95")
        o["cod_orders"] = 0
        ov = calibrate.override("GB", "china_dropship", o, None, 1.27, 14.0)["override"]
        from playbook import scenario
        c = scenario.build("GB", "china_dropship", ov)
        self.assertAlmostEqual(c.order.goods + c.order.inbound + c.order.duty_fixed + c.order.duty_pct * c.order.goods, 14.0)

    def test_counts_without_a_store(self):
        o, ads = calibrate.from_counts("placed=40,delivered=22,average=850,ads=3200")
        self.assertEqual((o["orders"], o["cod_delivered"], ads["spend"]), (40, 22, 3200))
        r = calibrate.override("EG", "cod_dropship", o, ads, 0.02)
        self.assertAlmostEqual(r["measured_cpa_usd"], 3200 / 40 * 0.02 * 1.14, places=2)
        for bad in ("placed=4,delivered=5,average=1", "placed=4", "x=1"):
            with self.assertRaises(ValueError):
                calibrate.from_counts(bad)


class Cash(unittest.TestCase):
    base = {"bank": 1000, "orders_per_day": 10, "order_value": 100, "ads_per_day": 200, "start": "2027-01-01", "days": 10, "fee_pct": 0.0, "refund_share": 0.0,
            "goods_per_order": 30, "delivery_cost": 10, "prepaid_payout_days": 3}

    def test_hand_worked(self):         # out 200 + 300 + 100 a day; in 1000 a day from day 4
        r = cash.forecast(self.base)
        self.assertEqual([x["bank"] for x in r["rows"][:4]], [400, -200, -800, -400])
        self.assertEqual((r["lowest_bank"], r["first_day_under_minimum"]), (-800, "2027-01-02"))

    def test_hold_moves_money_and_never_loses_it(self):
        free, hold = cash.forecast(self.base), cash.forecast({**self.base, "hold_until": "2027-01-08", "held_share": 1})
        self.assertEqual(hold["rows"][6]["held"], 4000)
        self.assertEqual((hold["end_bank"], hold["still_held"]), (free["end_bank"], 0))
        self.assertEqual(cash.forecast({**self.base, "hold_until": "2027-01-08", "held_share": 1}, never_released=True)["still_held"], 10000)

    def test_one_gateway_holds_a_quarter(self):
        with self.assertRaisesRegex(ValueError, "held_share"):
            cash.forecast({**self.base, "held_now": 6000})
        gone = cash.forecast({**self.base, "held_now": 6000, "held_share": 0}, never_released=True)
        self.assertEqual((gone["end_bank"], gone["still_held"]), (cash.forecast(self.base)["end_bank"], 6000))
        part = cash.forecast({**self.base, "held_now": 6000, "held_share": 0.25})
        self.assertEqual(part["end_bank"], cash.forecast(self.base)["end_bank"] - 7 * 250)

    def test_tax_is_not_the_owners_money(self):
        r = cash.forecast({**self.base, "vat_rate": 0.25, "vat_back_per_order": 5, "vat_owed_now": 100, "vat_payments": [["2027-01-05", 100]]})
        self.assertEqual(r["tax_owed_at_end"], 10 * (10 * 20 - 50))
        self.assertEqual(r["end_bank"], cash.forecast(self.base)["end_bank"] - 100)
        self.assertEqual(r["end_bank_less_tax_owed"], r["end_bank"] - r["tax_owed_at_end"])

    def test_dropping_the_losers_beats_cutting_everything(self):
        c = cash.compare({**self.base, "losing_ads_per_day": 100, "losing_orders_per_day": 1})["cases"]
        self.assertGreater(c["only the losing ads off"]["end_bank"], c["as it is"]["end_bank"])

    def test_shelf_and_refusals(self):
        d = {**self.base, "stock_units": 25, "cod_share": 1.0, "cod_refused": 0.5, "cod_payout_days": 1}
        r = cash.forecast(d)
        self.assertEqual([x["stock"] for x in r["rows"][:3]], [20, 15, 10])      # half of what ships comes back
        self.assertGreater(r["orders_lost_to_empty_shelf"], 0)
        with self.assertRaisesRegex(ValueError, "missing"):
            cash.forecast({"bank": 1})


class Cli(unittest.TestCase):
    def test_commands_run(self):
        runs = ("check", "find paymob --limit 2", "show etsy.listing.fee", "gaps china", "stale", "unit US china_dropship --set model.base_price=59", "adtest 60 2 14 20",
                "abtest 0.015 0.2 --per-day 500", "etsy 40 16", "stock 1000 30 40 2 12 --offer 4", "ops rehearse --days 5", "cash data/cash.example.toml", "calibrate EG cod_dropship --counts placed=40,delivered=22,average=850,ads=3200 --fx 0.0185", "reprice 800 24 12,9 2 8 20", "suppliers --into EG", "legal de", "sim US digital 1000 --runs 60")
        jobs = [(r, subprocess.Popen([sys.executable, "-m", "playbook", *r.split()], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)) for r in runs]
        for r, j in jobs:
            out, err = j.communicate(timeout=120)
            self.assertEqual(j.returncode, 0, f"{r}: {err[-500:]}")
            self.assertTrue(out.strip(), r)

    def test_find(self):
        self.assertEqual(search.get("F:etsy.listing.fee")["value"], 0.2)
        self.assertTrue(any(r["id"] == "etsy" for r in search.find("etsy", "platform")))

    def test_suppliers(self):
        de = search.suppliers("DE", max_share=0.65)
        ids = [r["id"] for r in de]
        self.assertIn("sup.dropshippers-pl", ids)       # sells into "EU"
        self.assertNotIn("sup.hatoch", ids)             # 0.85 of its own shop price
        self.assertNotIn("sup.markaz", ids)             # Pakistan only
        known = [r["goods_share"][0] for r in de if r.get("goods_share")]
        self.assertEqual(known, sorted(known))
        self.assertTrue(all("goods_share" not in r for r in de[len(known):]))
        self.assertEqual({r["subkind"] for r in search.suppliers(kind="pod")}, {"pod"})

    def test_refunds_nobody_counted_stay_the_repos_rate(self):
        from playbook import calibrate
        orders, ads = calibrate.from_counts("placed=360,delivered=340,average=1290,ads=20000,prepaid=all")
        self.assertEqual((orders["cod_orders"], orders["orders"], orders["refund_share_of_sales"]), (0, 340, None))
        got = calibrate.override("TR", "marketplace_local", orders, ads, 0.0194, 11)
        self.assertNotIn("model.return_rate", got["override"])
        self.assertIn("model.return_rate", calibrate.override("TR", "marketplace_local", *calibrate.from_counts("placed=360,delivered=340,average=1290,refunded=0,prepaid=all"), 0.0194, 11)["override"])

    def test_price_and_goods_in_money_for_every_model(self):
        """`--set model.goods=9` was refused for half of the models, without the right word."""
        from playbook import economics, scenario
        for market, model in (("EG", "cod_dropship"), ("US", "china_dropship"), ("TR", "marketplace_local")):
            for tax in ({}, {"common.cost_vat": 0.14, "market.vat": 0.0}):
                o = scenario.build(market, model, {"price_usd": 38.33, "goods_usd": 9, **tax}).order
                self.assertAlmostEqual(o.price, 38.33)
                self.assertAlmostEqual(o.goods, 9)
        with self.assertRaisesRegex(KeyError, "goods_share"):
            scenario.build("EG", "cod_dropship", {"model.goods": 9})
        c = scenario.build("TR", "cod_stock", {"model.repeat_orders_90d": 0.5})
        self.assertAlmostEqual(economics.breakeven_roas(c.order, c.unit), c.order.price / c.unit.contribution)

    def test_a_country_closed_to_parcels_lists_its_own_suppliers(self):
        """`suppliers --into EG` put parcel agents from China first and the two cards that work there between posters and US liquidation."""
        for into, first in (("EG", {"sup.taager", "sup.cairo-wholesale"}), ("TR", {"sup.ews-xml", "sup.merter-laleli"})):
            home, parcels, lots = search.closed_to_parcels(into, search.suppliers(into))
            self.assertLessEqual(first, {r["id"] for r in home})
            self.assertTrue(all(into in r["ships_from"] for r in home))
            self.assertLessEqual({"sup.cj", "sup.brandsgateway", "sup.syncee"}, {r["id"] for r in parcels})
            self.assertIn("sup.alibaba", {r["id"] for r in lots})
        de = search.suppliers("DE")
        self.assertEqual(search.closed_to_parcels("DE", de), (de, [], []))

    def test_fix_quotes(self):
        from unittest import mock
        from playbook import quotes
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "data").mkdir()
            (root / "data/quotes.toml").write_text("""[[quote]]
file = "a.md"
text = "loss {}%, median {}"
values = [{result = "x", where = {}, column = "p", mul = 100}, {result = "x", where = {}, column = "m"}]
""")
            (root / "a.md").write_text("before loss 7%, median -1,250 after")
            with mock.patch.object(quotes, "ROOT", root), mock.patch.object(quotes.search, "results", lambda *a, **k: [{"p": "0.94", "m": "2000.4"}]):
                self.assertEqual(len(quotes.check()), 1)
                self.assertEqual(quotes.check(fix=True), [])
            self.assertEqual((root / "a.md").read_text(), "before loss 94%, median 2,000 after")


if __name__ == "__main__":
    unittest.main()
