"""Settlement and order files of marketplaces. Every sample in tests/fixtures/shop is invented; sums are worked out by hand here."""
import contextlib
import datetime as dt
import io
import json
import tempfile
import unittest
from pathlib import Path

from playbook import ROOT, shop
from playbook.__main__ import main

DIR = ROOT / "tests" / "fixtures" / "shop"
TODAY = dt.date(2026, 12, 30)


def run(name, costs=True, **kw):
    return shop.report(DIR / name, DIR / "costs.csv" if costs else None, today=TODAY, **kw)


def write(text, name="f.csv", enc="utf-8"):
    d = tempfile.mkdtemp()
    p = Path(d, name)
    p.write_bytes(text.encode(enc))
    return p


class Reading(unittest.TestCase):
    def test_numbers(self):
        for s, x in {"1.234,56": 1234.56, "1,234.56": 1234.56, "1 234,5": 1234.5, "₺1.250,00": 1250, "-12,50": -12.5, "12,50-": -12.5, "(12.50)": -12.5, "١٬٢٣٤٫٥٠": 1234.5, "%21,5": 21.5,
                     "1.234.567": 1234567, "0.125": 0.125, "650.5 ج.م": 650.5, "": 0, "-": 0, "1.234": 1234, "1,234": 1234}.items():
            self.assertAlmostEqual(shop.number(s), x, msg=s)
        self.assertAlmostEqual(shop.number("1.234", "."), 1.234)      # the rest of the file proves the sign
        self.assertAlmostEqual(shop.number("1.234", ","), 1234)

    def test_dates(self):
        want = dt.date(2026, 12, 5)
        for s in ("05.12.2026", "5/12/2026 14:30", "2026-12-05T10:00:00Z", "05-12-26", "5 Aralık 2026", "٥/١٢/٢٠٢٦", "5 ديسمبر 2026", "Dec 5, 2026", "1796428800000", "46361"):
            self.assertEqual(shop.date(s), want, s)
        self.assertEqual(shop.date("31.02.2026"), None)
        self.assertTrue(shop._month_first(["12/05/2026", "12/25/2026"]))
        self.assertFalse(shop._month_first(["12/05/2026", "25/12/2026"]))

    def test_one_spelling(self):
        self.assertEqual(shop.fold("SİPARİŞ NO"), shop.fold("Siparis No."))
        self.assertEqual(shop.fold("الإجمالي"), shop.fold("الاجمالى"))

    def test_statuses(self):
        words = shop.maps()["words"]
        for s, k in {"Teslim Edildi": "delivered", "Teslim Edilemedi": "refused", "İade Edildi": "returned", "İPTAL": "cancelled", "Kargoya Verildi": "open", "Not delivered": "refused", "in_delivery": "open", "paid_failed": "cancelled",
                     "returning_from_delivery": "refused", "paid": "open", "تم التسليم": "delivered", "لم يتم التسليم": "refused", "ملغى": "cancelled", "قيد التوصيل": "open", "مرتجع": "returned"}.items():
            self.assertEqual(shop._word(s, words), k, s)
        # every status EasyOrders documents is known
        for s in "pending confirmed pending_payment paid paid_failed processing waiting_for_pickup in_delivery delivered canceled returning_from_delivery request_refund refund_in_progress refunded".split():
            self.assertTrue(shop._word(s, words), s)

    def test_code_pages(self):
        turkish = (DIR / "generic_tr.csv").read_text(encoding="utf-8")
        for enc in ("cp1254", "utf-16", "utf-8-sig"):
            r = shop.report(write(turkish, enc=enc), today=TODAY)
            self.assertEqual({i["name"] for i in r["items"]}, {"Çanta", "Bardak"}, enc)
        arabic = "رقم الطلب;المنتج;الإجمالي;الحالة\n1;كوب;100;تم التسليم\n"
        self.assertEqual(shop.report(write(arabic, enc="cp1256"), today=TODAY)["items"][0]["item"], "كوب")

    def test_excel_is_told_how(self):
        d = Path(tempfile.mkdtemp(), "x.xlsx")
        d.write_bytes(b"PK\x03\x04rest")
        with self.assertRaisesRegex(shop.ShopError, "CSV UTF-8"):
            shop.report(d)

    def test_unknown_header_names_the_way_out(self):
        with self.assertRaisesRegex(shop.ShopError, r"foo \| bar.*map.toml"):
            shop.report(write("foo,bar\n1,2\n"))


class Money(unittest.TestCase):
    def test_turkish_panel_file(self):
        r = run("generic_tr.csv")
        cup, bag = r["items"]
        self.assertEqual((cup["item"], cup["orders"], cup["delivered"], cup["cancelled"], cup["open"]), ("BRD-9", 3, 1, 1, 1))
        self.assertAlmostEqual(cup["kept"], 199.90 - 41.98 - 75.50)
        self.assertAlmostEqual(cup["result"], 82.42 - 90.5 - 40)
        self.assertAlmostEqual(cup["price_for_zero"], 199.90 + 48.08 / (1 - 41.98 / 199.90), delta=0.01)
        # two orders kept, one back: its commission is given back, its two ways of delivery are not; half of returned goods is lost
        self.assertAlmostEqual(bag["kept"], 3750 - 787.5 - 302)
        self.assertAlmostEqual(bag["goods"], 600 * 3.5)
        self.assertEqual(r["payout"], {"days_to_payout": 28, "counted_from": "Teslim Tarihi", "still_to_come": 2893.92, "next": "2027-01-02", "last": "2027-01-05"})
        self.assertNotIn("Uydurma", json.dumps({k: v for k, v in r.items()}, ensure_ascii=False, default=str))
        self.assertIn("Müşteri Adı", r["not_used"])

    def test_a_price_for_zero_ends_at_zero(self):
        text = "order,item,qty,price,commission,delivery,status\n" + "".join(f"{i},a,1,{{p}},{{c}},10,delivered\n" for i in range(4))
        costs = write("item,goods\na,95\n")
        low = shop.report(write(text.format(p="100.00", c="20.00")), costs, vat=20)["items"][0]
        p = low["price_for_zero"]
        self.assertAlmostEqual(shop.report(write(text.format(p=p, c=round(p * 0.2, 2))), costs, vat=20)["items"][0]["result"], 0, delta=0.1)

    def test_vat_when_registered(self):
        a, b = run("generic_tr.csv"), run("generic_tr.csv", vat=20)
        self.assertAlmostEqual(b["total"]["vat"], (5199.9 - 1250) / 6, delta=0.01)
        self.assertAlmostEqual(b["total"]["result"], a["total"]["result"] - b["total"]["vat"], delta=0.02)

    def test_arabic_cash_on_delivery(self):
        i = run("generic_ar.csv")["items"][0]
        self.assertEqual((i["orders"], i["delivered"], i["refused"], i["cancelled"], i["open"]), (5, 2, 1, 1, 1))
        self.assertAlmostEqual(i["result"], 650.5 + 1301 - 3 * 65 - 30 - 3 * 210 - 200)
        self.assertAlmostEqual(i["per_order"], i["result"] / 4, delta=0.01)

    def test_trendyol_settlement(self):
        r = run("trendyol.csv")
        self.assertEqual((r["platform"], r["map"]["basis"], r["counts"]["orders"]), ("trendyol", "page", 2))
        self.assertAlmostEqual(r["total"]["kept"], 400 + 400 - 40 - 400 - 60)       # the transfer to the bank is not income
        self.assertAlmostEqual(r["total"]["commission"], 90)
        self.assertEqual(r["payout"]["days_to_payout"], 28)

    def test_noon_statement(self):
        r = run("noon.csv")
        self.assertEqual((r["platform"], r["currency"], r["counts"]["orders"], r["counts"]["returned"]), ("noon", "EGP", 2, 1))
        self.assertAlmostEqual(r["total"]["kept"], 314 + 314 - 359 - 20)       # what noon pays out
        self.assertAlmostEqual(r["total"]["goods"], 120)                     # two sold, one of an older statement came back
        self.assertEqual(r["total"]["commission"], 56)

    def test_amazon_settlement(self):
        r = run("amazon.txt")
        self.assertAlmostEqual(r["total"]["kept"], 1000 - 150 + 500 - 75 - 500 + 75 - 15 - 20)       # the reserve is not a fee
        self.assertEqual((r["counts"]["delivered"], r["counts"]["returned"], r["total"]["goods"], r["currency"]), (1, 1, 400, "TRY"))
        self.assertIn("Subscription Fee (1)", " ".join(r["notes"]))

    def test_jumia_and_easyorders(self):
        r = run("jumia.csv")
        self.assertEqual((r["platform"], r["map"]["basis"], r["total"]["kept"], r["total"]["ads"]), ("jumia", "guess", 980, 100))
        r = run("easyorders.csv")
        self.assertAlmostEqual(r["total"]["result"], 450 - 2 * 60 - 25 - 150 - 80)
        self.assertIn("calibrate EG cod_stock", r["calibrate"])

    def test_a_file_without_negative_amounts(self):
        t = (DIR / "jumia.csv").read_text(encoding="utf-8").replace("-", "")
        self.assertEqual(shop.report(write(t), DIR / "costs.csv")["total"]["kept"], 980)

    def test_only_a_profit_column(self):
        p = write('[columns]\norder = "no"\nname = "thing"\nprofit = "gain"\nstatus = "how"\n', "map.toml")
        f = write("no,thing,gain,how\n1,mat,90,delivered\n2,mat,90,refused\n")
        r = shop.report(f, own=shop.read_map(p))
        self.assertIn("goods and delivery are taken to be off already", " ".join(r["notes"]))
        self.assertEqual(r["total"]["result"], 180)

    def test_own_map_and_bad_field(self):
        good = write('platform = "hb"\n[columns]\norder = "X1"\nitem = "X2"\nprice = "X3"\nother = ["X4", "X5"]\n', "map.toml")
        r = shop.report(write("X1;X2;X3;X4;X5\n1;a;100,00;5,00;2,50\n"), own=shop.read_map(good))
        self.assertEqual((r["platform"], r["total"]["kept"]), ("hb", 92.5))
        with self.assertRaisesRegex(shop.ShopError, "unknown fields"):
            shop.read_map(write('[columns]\nprise = "x"\n', "map.toml"))

    def test_two_currencies(self):
        with self.assertRaisesRegex(shop.ShopError, "EGP, SAR"):
            shop.report(write("order,item,price,currency\n1,a,5,EGP\n2,a,5,SAR\n"))


class NextStep(unittest.TestCase):
    def rows(self, n, price="100.00", ads="0", back=0, item="a"):
        return "".join(f"{item}{i},{item},{price},{'refused' if i < back else 'delivered'},10,{ads}\n" for i in range(n))
    head = "order,item,price,status,delivery,ads\n"

    def code(self, rows, goods=50, costs=True):
        return shop.report(write(self.head + rows), write(f"item,goods\na,{goods}\nb,{goods}\n") if costs else None)["next"]

    def test_first_true_line(self):
        self.assertEqual(self.code(self.rows(120), costs=False)["code"], "costs")
        self.assertEqual(self.code(self.rows(120, ads="60"))["code"], "under_zero")
        self.assertEqual(self.code(self.rows(5, ads="60"))["code"], "few")          # five orders prove nothing
        self.assertEqual(self.code(self.rows(5), goods=95)["code"], "under_zero")      # a loss before ads needs no proof
        self.assertEqual(self.code(self.rows(120, back=40))["code"], "back")
        self.assertEqual(self.code(self.rows(120, ads="10"))["code"], "raise")
        self.assertEqual(self.code(self.rows(120, ads="35"))["code"], "gate")

    def test_losers_first(self):
        r = shop.report(write(self.head + self.rows(40) + self.rows(40, ads="70", item="b")), write("item,goods\na,50\nb,50\n"))
        self.assertEqual([i["item"] for i in r["items"]], ["b", "a"])

    def test_owner_texts(self):
        self.assertEqual({k: set(v) for k, v in shop.OWNER.items()}, {k: set(shop.OWNER["en"]) for k in ("en", "ar", "de", "tr")})
        for lang in shop.OWNER:
            t = shop.owner_text(run("generic_tr.csv"), lang)
            self.assertNotIn("{", t)
            self.assertIn("Bardak", t)
        self.assertIn("2.742,92", shop.owner_text(run("generic_tr.csv"), "tr"))


class Command(unittest.TestCase):
    def test_compares_with_the_last_file_and_dry_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            state = Path(d)
            a = DIR / "generic_tr.csv"
            b = write(a.read_text(encoding="utf-8").replace("-41,98;-75,50", "-41,98;-95,50"))
            shop.main(a, DIR / "costs.csv", dry=True, state=state)
            self.assertEqual(list(state.rglob("*")), [])
            shop.main(a, DIR / "costs.csv", state=state)
            for _ in range(2):          # looking twice at the new file shows the same change
                r = shop.main(b, DIR / "costs.csv", state=state)
                self.assertEqual(r["changed"]["items"], [{"item": "BRD-9", "kept_per_order": [41.21, 31.21], "per_order": [-24.04, -34.04]}])
                self.assertIn("overlap", r["changed"])
            kept = (state / "shop" / "generic.json").read_text(encoding="utf-8")
            self.assertNotIn("Uydurma", kept)
            self.assertNotIn("1001", kept)

    def test_command_line(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(["shop", str(DIR / "easyorders.csv"), "--costs", str(DIR / "costs.csv"), "--dry", "--owner", "ar"])
        self.assertIn("طلب", out.getvalue())
        with self.assertRaises(SystemExit):
            main(["shop", "nothing.csv", "--dry"])

    def test_every_map_is_complete(self):
        for k, m in shop.maps()["platform"].items():
            self.assertLessEqual(set(m["columns"]), shop.FIELDS, k)
            self.assertIn(m["basis"], ("page", "guess"), k)
            self.assertTrue(m["source"].startswith("https://"), k)
            self.assertLessEqual({shop.fold(h) for h in m["detect"]} - {"government", "shippingcost"}, {shop.fold(h) for hs in m["columns"].values() for h in hs} | {shop.fold(h) for h in ("statement_nr", "item_nr", "settlement-id", "commissionAmount")}, k)

    def test_templates_are_read_by_the_generic_map(self):
        head = (ROOT / "templates" / "shop" / "orders.csv").read_text(encoding="utf-8").strip()
        r = shop.report(write(head + "\n1,a,Mat,05/12/2026,07/12/2026,delivered,1,100.00,10.00,5.00,1.00,0,7.00,20/12/2026,EGP\n"))
        self.assertEqual((r["not_used"], r["total"]["kept"], r["total"]["ads"], r["payout"]["days_to_payout"]), ([], 84, 7, 13))
        self.assertEqual(shop.read_map(ROOT / "templates" / "shop" / "map.toml")["columns"], {})        # nothing filled in yet, and every field is a known one


if __name__ == "__main__":
    unittest.main()
