"""A product from file to running test, and parcel numbers, in the practice store and through the same commands an agent types."""
import contextlib
import datetime as dt
import io
import json
import os
import re
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import playbook.__main__ as cli
from playbook import ROOT
from playbook.ops import launch, parcels, practice
from playbook.ops.guard import Action, Guard, Refused

EXAMPLE = (ROOT / "data" / "launch.example.toml").read_text(encoding="utf-8")


REAL = {"page_id": '"100000000000777"', "pixel_id": '"200000000000888"', "advertiser": '"Mats Ltd"', "store_url": '"https://mats.example.net/products/felt-mat"'}


def filled(**change) -> str:
    """The example with its placeholders replaced, the way an agent has to."""
    text = EXAMPLE.replace("2027-01-08", "2027-01-05").replace("legal_read = 2027-01-09", "legal_read = 2027-01-06").replace("/0000/0000/", "/0123/4567/")
    for a, b in {**REAL, **change}.items():
        text = re.sub(rf"(?m)^{a} = .*$", lambda _: f"{a} = {b}", text)
    return text


class InTheStore(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.p = practice.Practice(self.tmp / "practice")
        self.p.new(3)
        for a in self.p.w["ads"].values():      # leaves room under the daily cap
            a["active"] = False
        self.p.save()
        env = dict(x.split("=", 1) for x in (self.p.dir / "practice.env").read_text().split("\n") if x)
        self.state = self.p.dir
        for q in (mock.patch.dict(os.environ, env), mock.patch.object(cli, "STATE", self.state), mock.patch.object(cli, "_PRACTICE", self.p)):
            q.start()
            self.addCleanup(q.stop)
        self.file = self.state / "launch" / "wool-mat-de.toml"
        self.file.parent.mkdir()
        self.file.write_text(filled(daily_usd="5.0", price_usd="45.0"), encoding="utf-8")
        for n in (1, 2):
            (self.file.parent / f"felt-{n}.jpg").write_bytes(b"picture %d" % n)

    def go(self, step: str, dry: bool = False) -> str:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli._launch(str(self.file), step, dry)
        if code and step != "check":
            raise Refused(out.getvalue())
        self.p.w = json.loads(self.p.file.read_text(encoding="utf-8"))
        return out.getvalue()

    def sign(self) -> None:
        g = cli._guard()
        for f in (g.state / "requests").glob("*.json"):
            g.accept(self.p.owner_signs(g.code_for(f.stem)))

    def made(self) -> dict:
        return json.loads(self.json().read_text(encoding="utf-8"))

    def json(self) -> Path:
        return self.file.with_name(f"wool-mat-de.{practice.SHOP.removesuffix('.myshopify.com')}.json")

    def on_sale(self) -> str:
        self.go("draft")
        self.go("ads")
        with contextlib.suppress(Refused):
            self.go("publish")
        self.sign()
        self.go("publish")
        return self.made()["product"]

    def edit(self, **change) -> None:
        self.file.write_text(filled(**{"daily_usd": "5.0", "price_usd": "45.0", "stock": '{ "Grey" = 20, "Black" = 20 }', **change}), encoding="utf-8")

    def test_from_file_to_orders(self):
        self.assertIn("nothing in the file stands against", self.go("check"))
        self.assertIn("would create the draft", self.go("draft", dry=True))
        self.assertFalse(self.json().exists())
        self.assertIn("is in the store", self.go("draft"))
        pid = self.made()["product"]
        self.assertEqual((self.p.w["products"][pid]["status"], self.p.w["products"][pid]["price"]), ("DRAFT", 45.0))
        self.assertEqual(tomllib.loads((self.state / "products.toml").read_text())["product"][pid]["breakeven_cpa"], 14.6)
        with self.assertRaisesRegex(Refused, "waits for the owner"):
            self.go("publish")
        self.assertEqual(self.p.w["products"][pid]["status"], "DRAFT")
        self.sign()
        self.assertIn("on sale", self.go("publish"))
        self.assertIn("all paused", self.go("ads"))
        ad = self.p.w["ads"][self.made()["adset"]]
        self.assertEqual((ad["product"], ad["budget"], ad["active"]), (pid, 5.0, False))
        with self.assertRaisesRegex(Refused, "waits for the owner"):
            self.go("start")
        self.assertFalse(self.p._runs(self.p.w["ads"][self.made()["adset"]]))
        self.sign()
        self.assertIn("on at 5.00 USD a day", self.go("start"))
        self.assertTrue(self.p._runs(self.p.w["ads"][self.made()["adset"]]))
        self.p.w["cpa"][pid] = 1.0
        self.p.next(3)
        self.assertTrue(any(o["product"] == pid for o in self.p.w["orders"]))
        seen = next(a for a in cli._open(cli._parts("read")).read().ads if a.id == self.made()["adset"])
        self.assertTrue(seen.active and seen.product == pid)

    def test_a_second_run_makes_nothing_twice(self):
        """The state file is lost, as after a crash between the write and the note."""
        self.go("draft")
        self.go("ads")
        first = self.made()
        self.json().unlink()
        self.p.w["real"] -= 0
        self.go("draft")
        self.assertEqual(self.made()["product"], first["product"])
        self.go("ads")
        self.assertEqual({k: self.made()[k] for k in ("campaign", "adset", "ads")}, {k: first[k] for k in ("campaign", "adset", "ads")})
        self.assertEqual((len(self.p.w["campaigns"]), len(self.p.w["creatives"])), (1, 2))
        self.assertEqual((self.state / "products.toml").read_text().count(f"[product.{first['product']}]"), 1)

    def test_no_ad_to_a_page_that_is_not_there(self):
        self.go("draft")
        self.go("ads")
        with self.assertRaisesRegex(Refused, "not on sale"):
            self.go("start")
        with contextlib.suppress(Refused):
            self.go("publish")
        self.sign()
        self.go("publish")
        pid = self.made()["product"]
        for change, why in (({"price": 4.5}, "one of them is wrong"), ({"price": 45.0, "stock": 0}, "restock first"), ({"stock": 40, "status": "DRAFT"}, "not on sale")):
            self.p.w["products"][pid].update(change)
            self.p.save()
            with self.assertRaisesRegex(Refused, why):
                self.go("start")

    def test_what_is_signed_is_what_runs(self):
        """Between `ads` and `start` somebody changes the campaign in Ads Manager, or the file. Each difference stops the start, also after the signature."""
        self.on_sale()
        with contextlib.suppress(Refused):
            self.go("start")
        self.sign()
        s, c = self.made()["adset"], self.made()["campaign"]
        whole = json.dumps(self.p.w)

        def tamper(why: str, do) -> None:
            self.p.w = json.loads(whole)
            do(self.p.w)
            self.p.save()
            with self.assertRaisesRegex(Refused, why):
                self.go("start")
            self.assertFalse(self.p._runs(self.p.w["ads"][s]))
        tamper("daily budget is 5000, the file's 500", lambda w: w["ads"][s].update(budget=50.0))
        tamper("budget sits on the campaign", lambda w: w["campaigns"][c].update(budget=30.0))
        tamper("the file says DE", lambda w: w["ads"][s]["targeting"]["geo_locations"].update(countries=["DE", "US"]))
        tamper("pixel differs", lambda w: w["ads"][s]["promoted_object"].update(pixel_id="9"))
        tamper("in the same campaign is on", lambda w: w["ads"].update({"999": {**w["ads"][s], "id": "999", "active": True, "budget": 3.0}}))
        tamper("the store has the product at /products/other", lambda w: w["products"][self.made()["product"]].update(handle="other"))
        tamper("not on sale", lambda w: w["products"][self.made()["product"]].update(published=False))
        self.p.w = json.loads(whole)
        self.p.save()
        for change, why in (({"daily_usd": "4.0"}, "daily budget is 500, the file's 400"), ({"message": '"Other words"'}, "the file changed after"), ({"breakeven_cpa": "13.0"}, "make them equal"),
                            ({"country_of_sale": '["DE", "AT"]', "countries": '["DE", "AT"]'}, "the file says DE, AT")):
            self.edit(**change)
            with self.assertRaisesRegex(Refused, why):
                self.go("start")
        self.edit()
        self.assertIn("on at 5.00", self.go("start"))

    def test_a_launch_belongs_to_one_store_and_one_file(self):
        self.go("draft")
        other = self.file.with_name("mat-two.toml")
        other.write_text(self.file.read_text().replace('"wool-mat-de"', '"mat-two"'), encoding="utf-8")
        self.json().rename(self.json().with_name(self.json().name.replace("wool-mat-de", "mat-two")))
        with self.assertRaisesRegex(Refused, "belongs to the launch wool-mat-de"):
            launch.Launch(other, dt.date(2027, 1, 11), practice.SHOP)
        self.assertEqual(launch.Launch(self.file, dt.date(2027, 1, 11), "real.myshopify.com").made, {})        # practice leaves no trace in the real store
        self.assertTrue(any("must be called" in x for x in launch.Launch(self.file, dt.date(2027, 1, 11), "x").problems()[0]) is False)

    def test_dry_writes_nothing(self):
        def files():
            return {str(f): f.read_bytes() for f in self.state.rglob("*") if f.is_file()}
        self.go("draft", dry=True)
        self.go("draft")
        self.go("ads", dry=True)
        self.go("ads")
        before = files()
        self.go("publish", dry=True)
        self.assertEqual(files(), before)
        with contextlib.suppress(Refused):
            self.go("publish")
        self.sign()
        self.go("publish")
        before = files()
        self.assertIn("would ask the owner", self.go("start", dry=True))
        self.assertEqual(files(), before)

    def test_the_loop_knows_a_launch(self):
        """A draft is no product off sale, and a request that waits is said every day."""
        from playbook.ops import loop
        self.go("draft")
        with contextlib.suppress(Refused):
            self.go("publish")
        rep = loop.run(cli._open(cli._parts("read")), cli._guard(), {})
        pid = self.made()["product"]
        self.assertNotIn(f"product:{pid}", rep.quiet)
        self.assertEqual([w["kind"] for w in rep.waiting], ["publish_product"])
        self.assertIn("1 قرار مستني موافقتك", loop.owner_text(rep))
        self.p.next(2)
        self.assertEqual(cli._guard().waiting()[0], [])

    def test_the_cheapest_variant_is_the_approved_price(self):
        self.file.write_text(filled(daily_usd="5.0", price_usd="45.0").replace("# variant_price = { \"Black\" = 47.00 }", "variant_price = { \"Black\" = 40.00 }"), encoding="utf-8")
        self.go("draft")
        self.assertEqual(tomllib.loads((self.state / "products.toml").read_text())["product"][self.made()["product"]]["approved_price"], 40.0)

    def test_the_wrong_currency_and_the_same_goods_twice(self):
        self.p.w["currency"] = "EUR"
        self.p.save()
        self.file.write_text(filled(daily_usd="5.0", price="45.00", price_usd="45.0"), encoding="utf-8")       # 45 EUR written as 45 USD
        with self.assertRaisesRegex(Refused, "the store sells in EUR: one EUR is about 1.066 USD, the file says 1"):
            self.go("draft")
        self.file.write_text(filled(daily_usd="5.0"), encoding="utf-8")
        self.go("draft")
        with self.assertRaisesRegex(Refused, "waits for the owner"):
            self.go("publish")
        self.assertIn(" EUR", cli._guard().waiting()[0][0]["params"]["price"])
        self.file.with_name("mat-two.toml").write_text(self.file.read_text().replace('"wool-mat-de"', '"mat-two"'), encoding="utf-8")
        self.assertIn("has the same title or store_url", self.go("check"))

    def test_caps_hold(self):
        self.on_sale()
        for a in list(self.p.w["ads"].values())[:3]:
            a["active"], a["budget"] = True, 3.0
        self.p.save()
        with self.assertRaisesRegex(Refused, "2.57 USD a day have to go first"):
            self.go("start")

    def test_parcels(self):
        self.p.w["cpa"] = {k: 1.0 for k in self.p.w["cpa"]}
        for a in self.p.w["ads"].values():
            a["active"] = True
        self.p.next(3)
        ids = [o["id"] for o in self.p.w["orders"]][:4]
        self.p.w["orders"][2]["refunded"] = 49.0
        self.p.save()
        g, shop = cli._guard(), cli._open(cli._parts("read")).shop
        def row(order, number, url=""):
            return {"order": order, "company": "DHL", "number": number, "url": url}
        rows = [row(f"gid://shopify/Order/{ids[0]}", "JD0146 0000 1234 5678", "https://www.dhl.de/x"), row(ids[1], "JD0146000077"), row(ids[2], "JD014600009999"), row("#1007", "JD014600001111"),
                row(ids[3], "1.23457E+15"), row("999999999999", "JD014600002222")]
        book = self.state / "processed.txt"
        done, left = parcels.upload(shop, g, rows, book, dry_run=True)
        self.assertEqual(done, [ids[0], ids[1]])
        self.assertFalse(any(o.get("tracking") for o in self.p.w["orders"]))
        g.stop("test: people who paid still get their parcel")
        done, left = parcels.upload(shop, g, rows, book)
        self.assertEqual(done, [ids[0], ids[1]])
        self.assertEqual([x.split(":")[0] for x in left], [f"line {n}" for n in (4, 5, 6, 7)])
        self.assertEqual(self.p.w["orders"][0]["tracking"]["number"], "JD0146 0000 1234 5678")
        self.assertIn(ids[0], book.read_text())
        self.assertEqual(parcels.upload(shop, g, rows[:1], book), ([], []))      # no second mail
        self.assertIn("is shipped already with JD014600001234", parcels.upload(shop, g, [row(ids[0], "JD014600005555")], book)[1][0])
        self.assertIn("already went to the customer", parcels.upload(shop, g, [row(ids[3], "JD0146000077")], book)[1][0])
        with self.assertRaisesRegex(Refused, "stop switch"):
            g.check(Action("create_draft_product", "x"))


    def test_one_part_of_two(self):
        """Half the order is on hold: a person decides, and a gateway error on one order does not keep the next one waiting."""
        part = lambda i, status, left: {"node": {"id": i, "status": status, "supportedActions": [{"action": "CREATE_FULFILLMENT"}] if status == "OPEN" else [], "lineItems": {"edges": [{"node": {"id": "x", "remainingQuantity": left}}]}}}      # noqa: E731

        class Shop:
            sent = []

            def to_ship(self, gid):
                if gid.endswith("1"):
                    raise OSError("502")
                got = {"trackingInfo": [{"number": n} for f, n in self.sent if f == gid]}
                parts = [part(gid, "CLOSED" if got["trackingInfo"] else "OPEN", 0 if got["trackingInfo"] else 1)] + ([part("b", "ON_HOLD", 1)] if gid.endswith("2") else [])
                return {"name": gid[-4:], "cancelledAt": None, "displayFinancialStatus": "PAID", "fulfillments": [got], "fulfillmentOrders": {"edges": parts}}

            def fulfil(self, part, company, number, url, notify):
                self.sent.append((part, number))
        rows = [{"order": f"55500000{n}", "company": "DHL", "number": f"JD0146000{n}"} for n in (1001, 1002, 1003)]
        done, left = parcels.upload(Shop(), cli._guard(), rows, self.state / "processed.txt")
        self.assertEqual((done, len(Shop.sent)), (["555000001003"], 1))
        self.assertIn("502", left[0])
        self.assertIn("in 2 parts", left[1])


class TheRows(unittest.TestCase):
    def test_contradictions_hold_both_rows(self):
        row = lambda o, n, u="": {"order": o, "company": "DHL", "number": n, "url": u}      # noqa: E731
        self.assertEqual(set(parcels.wrong([row("100000000001", "JD01460001"), row("100000000002", "jd-0146 0001"), row("100000000003", "JD01460003")])), {2, 3})
        self.assertEqual(set(parcels.wrong([row("100000000001", "JD01460001"), row("100000000001", "JD01460002")])), {2, 3})
        for r in (row("100000000001", "2027-01-12"), row("100000000001", "100000000001"), row("100000000001", "JD0146"), row("100000000001", "JD01460001", "https://dhl.de/a b"), row("100000000001", "1.2E+15")):
            self.assertEqual(set(parcels.wrong([r])), {2}, r)
        self.assertEqual(parcels.wrong([row("100000000001", "JD01460001")], {"JD01460001": "100000000001"}), {})

    def test_what_spreadsheets_write(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "t.csv"
            f.write_text("\ufeffOrder;Company;Number;URL\n100000000001;DHL;JD01460001;\n", encoding="utf-8")
            self.assertEqual(parcels.read(f)[0]["number"], "JD01460001")
            f.write_text("100000000001,DHL,JD01460001\n", encoding="utf-8")
            with self.assertRaisesRegex(SystemExit, "first line must hold"):
                parcels.read(f)


class TheFile(unittest.TestCase):
    def problems(self, **change):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "wool-mat-de.toml"
            f.write_text(filled(**change), encoding="utf-8")
            for n in (1, 2):
                (Path(d) / f"felt-{n}.jpg").write_bytes(b"x")
            return launch.Launch(f, dt.date(2027, 1, 11)).problems({"ads_per_day": 20})[0]

    def test_the_example_is_ready_once_the_papers_are_there(self):
        self.assertEqual(self.problems(), [])

    def test_what_stops_a_launch(self):
        for change, why in (({"media_rights": '""'}, "not yours"), ({"sample_passed": "2027-02-01"}, "past day"), ({"legal_read": '"yes"'}, "past day"), ({"title": '"Mat {{name}}"'}, "placeholder"),
                            ({"landed_cost": "60.0"}, "cost more than the price"), ({"breakeven_cpa": "31.0"}, "fees, tax or delivery"), ({"daily_usd": "12.0"}, "over ads_per_day"),
                            ({"advertiser": '""'}, "legal name"), ({"store_url": '"http://x.com"'}, "https"), ({"price": "true"}, "positive number"), ({"id": '"Wool Mat"'}, "a-z"), ({"price": "inf"}, "positive number"),
                            ({"id": '"other"'}, "must be called other.toml"), ({"stock": "40"}, "how many of each"), ({"stock": '{ "Gray" = 1, "Black" = 2 }'}, "Grey, Black"), ({"options": '["Grey"]'}, "product.options"),
                            ({"countries": '"DE"'}, "list of two capital"), ({"countries": '["DE", "FR"]'}, "may not be sold yet"), ({"store_url": '"https://shop.net/products/Felt Mat"'}, "must be this product's page"),
                            ({"page_id": '"100000000000001"'}, "still the example's"), ({"title": '"Mat\\u200b"'}, "invisible"), ({"daily_usd": "nan"}, "positive number"), ({"images": '["https://cdn.shopify.com/s/files/1/0000/0000/files/a.jpg"]'}, "still the example's")):
            self.assertTrue(any(why in x for x in self.problems(**change)), (change, self.problems(**change)))
        with_old = filled().replace("price = 45.00", "price = 45.00\ncompare_at = 60.0", 1)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "wool-mat-de.toml").write_text(with_old, encoding="utf-8")
            self.assertTrue(any("really charged" in x for x in launch.Launch(Path(d) / "wool-mat-de.toml", dt.date(2027, 1, 11)).problems()[0]))

    def test_the_untouched_example_never_leaves(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "wool-mat-de.toml"
            f.write_text(EXAMPLE, encoding="utf-8")
            bad = launch.Launch(f, dt.date(2027, 2, 1)).problems()[0]
        self.assertEqual(sum("still the example's" in x for x in bad), 5, bad)

    def test_a_typo_in_a_variant(self):
        for special, why in (('{ "Blak" = 47.0 }', "names Blak"), ('{ "Black" = 0 }', "positive number"), ('{ "Black" = 9.0 }', "under cost")):
            with tempfile.TemporaryDirectory() as d:
                f = Path(d) / "wool-mat-de.toml"
                f.write_text(filled().replace('# variant_price = { "Black" = 47.00 }', f"variant_price = {special}"), encoding="utf-8")
                self.assertTrue(any(why in x for x in launch.Launch(f, dt.date(2027, 1, 11)).problems()[0]), why)

    def test_variants(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "wool-mat-de.toml"
            f.write_text(filled(stock='{ "Grey" = 12, "Black" = 3 }').replace('# variant_price', 'variant_price'), encoding="utf-8")
            x = launch.Launch(f, dt.date(2027, 1, 11))
            self.assertEqual([p for p in x.problems()[0] if "picture" not in p], [])
            v = x.product_input("gid://shopify/Location/1")["variants"]
        self.assertEqual([(x["price"], x["inventoryQuantities"][0]["quantity"], x["sku"]) for x in v], [("45.00", 12, "FELT90-Grey"), ("47.00", 3, "FELT90-Black")])


if __name__ == "__main__":
    unittest.main()
