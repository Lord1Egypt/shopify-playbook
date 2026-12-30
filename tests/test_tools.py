import csv
import http.server
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from playbook import ROOT, calibrate, search, sources, stock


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
        cols = ["Name", "Email", "Financial Status", "Currency", "Total", "Cancelled at", "Refunded Amount", "Payment Method", "Lineitem name"]
        path = Path(tmp) / "orders.csv"
        with open(path, "w", newline="") as fh:
            w = csv.DictWriter(fh, cols)
            w.writeheader()
            for i in range(n):
                bad = i % 2 == 0
                w.writerow({"Name": f"#{i}", "Email": "someone@example.com", "Financial Status": "voided" if cod and bad else "paid", "Currency": "EGP" if cod else "USD", "Total": "1,000.00" if cod else "50.00",
                            "Cancelled at": "2027-01-01" if cod and bad else "", "Refunded Amount": "10" if i % 10 == 1 else "0",
                            "Payment Method": "Cash on Delivery (COD)" if cod else "Shopify Payments", "Lineitem name": "a"})
                w.writerow({"Name": f"#{i}", "Lineitem name": "b"})         # second product of the same order
        return calibrate.read_orders(path)

    def test_cod(self):
        with tempfile.TemporaryDirectory() as tmp:
            o = self.orders(tmp, cod=True)
        self.assertEqual((o["orders"], o["cod_delivered"], o["average_order"]), (200, 100, 1000.0))
        r = calibrate.override("EG", "cod_stock", o, None, 0.02)
        c = calibrate.scenario.build("EG", "cod_stock", r["override"])
        self.assertAlmostEqual(c.order.price, 20.0, places=1)
        self.assertAlmostEqual(c.unit.delivered, 0.5, delta=0.05)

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


class Cli(unittest.TestCase):
    def test_commands_run(self):
        runs = ("check", "find paymob --limit 2", "show etsy.listing.fee", "gaps china", "stale", "unit US china_dropship --set model.base_price=59", "adtest 60 2 14 20",
                "abtest 0.015 0.2 --per-day 500", "etsy 40 16", "stock 1000 30 40 2 12 --salvage 4", "ops rehearse --days 5", "sim US digital 1000 --runs 60")
        jobs = [(r, subprocess.Popen([sys.executable, "-m", "playbook", *r.split()], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)) for r in runs]
        for r, j in jobs:
            out, err = j.communicate(timeout=120)
            self.assertEqual(j.returncode, 0, f"{r}: {err[-500:]}")
            self.assertTrue(out.strip(), r)

    def test_find(self):
        self.assertEqual(search.get("F:etsy.listing.fee")["value"], 0.2)
        self.assertTrue(any(r["id"] == "etsy" for r in search.find("etsy", "platform")))


if __name__ == "__main__":
    unittest.main()
