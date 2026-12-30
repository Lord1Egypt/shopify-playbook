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


def filled(**change) -> str:
    text = EXAMPLE.replace("2027-01-08", "2027-01-05").replace("sample_passed = 2027-01-08", "sample_passed = 2027-01-05").replace("legal_read = 2027-01-09", "legal_read = 2027-01-06")
    for a, b in change.items():
        text = re.sub(rf"(?m)^{a} = .*$", f"{a} = {b}", text)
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
        self.file.write_text(filled(daily_usd="5.0"), encoding="utf-8")
        for n in (1, 2):
            (self.file.parent / f"felt-{n}.jpg").write_bytes(b"picture %d" % n)

    def go(self, step: str, dry: bool = False) -> str:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli._launch(str(self.file), step, dry)
        self.p.w = json.loads(self.p.file.read_text(encoding="utf-8"))
        return out.getvalue()

    def sign(self) -> None:
        g = cli._guard()
        for f in (g.state / "requests").glob("*.json"):
            g.accept(self.p.owner_signs(g.code_for(f.stem)))

    def made(self) -> dict:
        return json.loads(self.file.with_suffix(".json").read_text(encoding="utf-8"))

    def test_from_file_to_orders(self):
        self.assertIn("nothing in the file stands against", self.go("check"))
        self.assertIn("would create the draft", self.go("draft", dry=True))
        self.assertFalse(self.file.with_suffix(".json").exists())
        self.assertIn("is in the store", self.go("draft"))
        pid = self.made()["product"]
        self.assertEqual((self.p.w["products"][pid]["status"], self.p.w["products"][pid]["price"]), ("DRAFT", 45.0))
        self.assertEqual(tomllib.loads((self.state / "products.toml").read_text())["product"][pid]["breakeven_cpa"], 14.6)
        with self.assertRaisesRegex(Refused, "needs the owner"):
            self.go("publish")
        self.assertEqual(self.p.w["products"][pid]["status"], "DRAFT")
        self.sign()
        self.assertIn("on sale", self.go("publish"))
        self.assertIn("all paused", self.go("ads"))
        ad = self.p.w["ads"][self.made()["adset"]]
        self.assertEqual((ad["product"], ad["budget"], ad["active"]), (pid, 5.0, False))
        with self.assertRaisesRegex(Refused, "needs the owner"):
            self.go("start")
        self.assertFalse(self.p._runs(self.p.w["ads"][self.made()["adset"]]))
        self.sign()
        self.assertIn("on at 5.0 USD a day", self.go("start"))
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
        self.file.with_suffix(".json").unlink()
        self.p.w["real"] -= 0
        self.go("draft")
        self.assertEqual(self.made()["product"], first["product"])
        with self.assertRaisesRegex(Refused, "already ran today"):
            self.go("ads")
        self.p.next()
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
        for change, why in (({"price": 4.5}, "one of them is wrong"), ({"price": 45.0, "stock": 0}, "nobody could buy"), ({"stock": 40, "status": "DRAFT"}, "not on sale")):
            self.p.w["products"][pid].update(change)
            self.p.save()
            with self.assertRaisesRegex(Refused, why):
                self.go("start")

    def test_the_owner_signs_the_budget_that_runs(self):
        """Somebody raises the paused ad set in Ads Manager between the signature and the start."""
        self.go("draft")
        self.go("ads")
        with contextlib.suppress(Refused):
            self.go("publish")
        self.sign()
        self.go("publish")
        with contextlib.suppress(Refused):
            self.go("start")
        self.sign()
        self.p.w["ads"][self.made()["adset"]]["budget"] = 50.0
        self.p.save()
        with self.assertRaisesRegex(Refused, "over the 5.0 that was approved"):
            self.go("start")

    def test_caps_hold(self):
        self.go("draft")
        self.go("ads")
        with contextlib.suppress(Refused):
            self.go("publish")
        self.sign()
        self.go("publish")
        for a in list(self.p.w["ads"].values())[:3]:
            a["active"], a["budget"] = True, 3.0
        self.p.save()
        with self.assertRaisesRegex(Refused, "with platform overspend, cap is 20"):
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
        rows = [{"order": f"gid://shopify/Order/{ids[0]}", "company": "DHL", "number": "JD0146 0000 1234 5678", "url": "https://www.dhl.de/x"}, {"order": ids[1], "company": "DHL", "number": "JD014600001234567 8", "url": ""},
                {"order": ids[2], "company": "DHL", "number": "JD014600009999", "url": ""}, {"order": "#1007", "company": "DHL", "number": "JD014600001111", "url": ""},
                {"order": ids[3], "company": "DHL", "number": "1.23457E+15", "url": ""}, {"order": "999999999999", "company": "DHL", "number": "JD014600002222", "url": ""}]
        done, left = parcels.upload(shop, g, rows, self.state / "processed.txt", dry_run=True)
        self.assertFalse(any(o.get("tracking") for o in self.p.w["orders"]))
        g.stop("test: people who paid still get their parcel")
        done, left = parcels.upload(shop, g, rows, self.state / "processed.txt")
        self.assertEqual(done, [ids[0]])
        self.assertEqual([x.split(":")[0] for x in left], [f"line {n}" for n in (3, 4, 5, 6, 7)])
        self.assertEqual(self.p.w["orders"][0]["tracking"]["number"], "JD0146 0000 1234 5678")
        self.assertIn(ids[0], (self.state / "processed.txt").read_text())
        self.assertEqual(parcels.upload(shop, g, rows[:1], self.state / "processed.txt"), ([], []))      # no second mail
        with self.assertRaisesRegex(Refused, "stop switch"):
            g.check(Action("create_draft_product", "x"))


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
                            ({"advertiser": '""'}, "legal name"), ({"store_url": '"http://x.com"'}, "https"), ({"price": "true"}, "positive number"), ({"id": '"Wool Mat"'}, "a-z")):
            self.assertTrue(any(why in x for x in self.problems(**change)), (change, self.problems(**change)))
        with_old = filled().replace("price = 45.00", "price = 45.00\ncompare_at = 60.0", 1)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "wool-mat-de.toml").write_text(with_old, encoding="utf-8")
            self.assertTrue(any("really charged" in x for x in launch.Launch(Path(d) / "wool-mat-de.toml", dt.date(2027, 1, 11)).problems()[0]))

    def test_variants(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "wool-mat-de.toml"
            f.write_text(filled(stock='{ "Grey" = 12, "Black" = 3 }').replace('# variant_price', 'variant_price'), encoding="utf-8")
            v = launch.Launch(f, dt.date(2027, 1, 11)).product_input("gid://shopify/Location/1")["variants"]
        self.assertEqual([(x["price"], x["inventoryQuantities"][0]["quantity"], x["sku"]) for x in v], [("45.00", 12, "FELT90-Grey"), ("47.00", 3, "FELT90-Black")])


if __name__ == "__main__":
    unittest.main()
