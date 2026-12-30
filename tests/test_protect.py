"""Prices of variants, signed ends of ads by hand, refund waves and what the owner reads about them."""
import json
import re

from playbook.ops import loop, practice
from playbook.ops.guard import unb64
from tests.practice_store import Store
from tests.test_launch import filled


class Variants(Store):
    PID = "8100000001"

    def setUp(self):
        super().setUp()
        text = filled(price_usd="45.0")
        text = text[:text.index("\n[ads]")].replace('# variant_price = { "Schwarz" = 47.00 }', 'variant_price = { "Schwarz" = 90.00 }')
        self.launch = self.dir / "launch"
        self.launch.mkdir()
        self.launch = self.launch / "wool-mat-de.toml"
        self.launch.write_text(text, encoding="utf-8")
        self.ops("launch", str(self.launch), "draft")

    def test_a_draft_that_was_never_published(self):
        self.assertIn("was never published in the web shop", self.ops("publish", self.PID))
        self.assertIn("nothing waits", self.ops("requests"))

    def test_the_dearer_variant_is_watched_too(self):
        self.signed("launch", str(self.launch), "publish")
        with self.world() as p:
            p.ship()
            p.w["products"][self.PID].update(more=[45.0], stock=500)
        out = self.ops("live", "write")
        self.assertIn("(Schwarz) is 45.00 but the approved price is 90.00", out)
        self.assertEqual((self.on(), practice.Practice(self.dir).w["products"][self.PID]["status"]), ([], "DRAFT"))
        self.assertIn("Schwarz", self.ops("restart").split("code for")[0])
        out = self.signed("price", self.PID)
        self.assertIn("Grau 45.00, Schwarz 90.00 in the store again", out)
        self.assertEqual(practice.Practice(self.dir).w["products"][self.PID]["more"], [90.0])
        out = self.ops("restart")
        self.assertNotIn("CAREFUL", out)
        self.ops("accept", practice.Practice(self.dir).owner_signs(out.split("page: ")[1].split()[0]))
        self.assertIn("is on sale again", self.signed("publish", self.PID))

    def test_both_wrong_and_one_price_for_all(self):
        with self.world() as p:
            p.w["products"][self.PID].update(price=5.0, more=[7.0])
        out = self.ops("price", self.PID)
        self.assertIn("Grau 5.00, Schwarz 7.00 -> Grau 45.00, Schwarz 90.00", json.loads(unb64(out.split("page: ")[1].split()[0][5:]))["params"]["price"])
        f = self.dir / "products.toml"
        f.write_text(re.sub(r"approved_prices = .*", "approved_price = 45.0", f.read_text(encoding="utf-8")), encoding="utf-8")
        self.assertIn('approved_prices = { "Grau" = 45.0, "Schwarz" = 45.0 }', self.ops("price", self.PID))


class ByHand(Store):
    END = ("--stop-after", "60", "--until")

    def off(self):
        with self.world() as p:
            for a in p.w["ads"].values():
                a["active"] = False
            p.ship()

    def test_an_old_signature_leaves_a_newer_campaign_alone(self):
        self.off()
        self.signed("by-hand", "google: spring test,2", "first", *self.END, "2027-01-18")
        self.signed("by-hand", "google: Test 5,2", "second", *self.END, "2027-02-28")
        with self.world() as p:
            p.w["ads"]["190001"]["active"] = True
            p.next(2)
        out = self.ops("live", "write")
        self.assertNotIn("reached the end", out)
        self.assertEqual(self.on(), ["190001"])
        self.assertIn("closed", self.ops("by-hand", "done", "google: spring test"))
        self.assertNotIn("spring test", self.ops("by-hand"))
        self.assertIn("google: Test 5", self.ops("by-hand", "done", "google: nothing"))

    def test_the_end_says_what_it_brought_and_asks_no_raise(self):
        self.off()
        with self.world() as p:
            p.w["cpa"]["8000000005"] = 0.7
            p.w["products"]["8000000005"]["stock"] = 500
        self.signed("by-hand", "google: Practice product 5,2", "first", "--stop-after", "7", "--until", "2027-02-20")
        with self.world() as p:
            p.w["ads"]["190001"]["active"] = True
        for _ in range(5):
            with self.world() as p:
                p.next()
                p.ship()
            out = self.ops("live", "write")
            if "reached the end" in out:
                break
        self.assertIn("it pays. Shall it go on, with a new end that you sign?", out)
        self.assertNotIn("Raise the budget", out)
        self.assertEqual(self.on(), [])

    def test_a_campaign_that_runs_already_is_not_counted_twice(self):
        out = self.ops("by-hand", "google: Practice product 5 [pb:8000000005],2", "first", "--stop-after", "25", "--until", "2027-01-30")
        self.assertIn("waits for the owner", out)
        got = self.ops("accept", practice.Practice(self.dir).owner_signs(out.split("page: ")[1].split()[0]))
        self.assertIn("up to 25.00 USD in all, 2.00 USD a day", got)
        self.assertIn("It runs already", self.ops("by-hand", "google: Practice product 5 [pb:8000000005],2", "first", "--stop-after", "25", "--until", "2027-01-30"))

    def test_a_comma_in_the_budget(self):
        self.assertIn("nothing was done: is it 6.50 USD a day?", self.ops("by-hand", "google: NL shopping,6,50", "x", *self.END, "2027-02-20"))

    def test_the_day_of_a_signature_is_the_accounts(self):
        import zoneinfo

        from playbook import __main__ as cli
        g = type("G", (), {"entries": lambda s: [{"event": "done", "kind": "activate_ad", "target": "google: x", "to": 2, "at": "2027-01-18T02:00:00+00:00", "result": "{}"}]})()
        self.assertEqual(cli._by_hand_signed(g, zoneinfo.ZoneInfo("America/Los_Angeles"))["google: x"]["day"].isoformat(), "2027-01-17")


class Words(Store):
    days = 6

    def test_no_answer_is_no_cancellation(self):
        from playbook import ROOT
        for f in (ROOT / "templates/whatsapp").glob("*.md"):
            body = f.read_text(encoding="utf-8").split("-->")[1]
            text = body.split("## cod_no_answer\n")[1].split("\n")[0]
            self.assertIn("{{order_number}}", text)
            self.assertNotRegex(text, "as you asked|زي ما طلبت|حسب رغبتك|İsteğiniz üzerine")

    def test_no_arabic_page_claims_a_tax_the_seller_may_not_take(self):
        from playbook import ROOT
        for f in ("policies/eg.ar.md", "policies/terms.ar.md"):
            body = (ROOT / "templates" / f).read_text(encoding="utf-8").split("-->")[1]
            self.assertNotRegex(body, "شامل[ةا]?ً? ?الضريبة|شاملًا الضريبة")

    def test_arabic_days(self):
        import datetime as dt

        from playbook.ops import desk
        from tests.test_desk import CONF, order
        o = order(delivered="2026-12-24")
        for n, form in ((2, "خلال يومين من وصول"), (7, "خلال 7 أيام من وصول"), (14, "خلال 14 يوم من وصول")):
            conf = CONF | {"refund_days": n}
            self.assertIn(form, desk.fill("return_change_of_mind", o, desk.facts(o, conf, dt.date(2026, 12, 30)), conf, "ar-EG", {})[0])
        conf = CONF | {"dispatch_days": 2}
        self.assertIn("خلال يومين عمل", desk.fill("damaged_item", o, desk.facts(o, conf, dt.date(2026, 12, 30)), conf, "ar-EG", {})[0])

    def test_a_checked_order_that_still_waits_gets_no_day(self):
        import datetime as dt

        from playbook.ops import desk
        from tests.test_desk import CONF, order
        o = order(shipped=None, tags=["checked"])
        for why, held in (("possible bad batch: x", True), ("Shopify's fraud check says investigate; possible bad batch: x", True), ("US is not in ships_to", False)):
            self.assertEqual(bool(desk.facts(o, CONF, dt.date(2026, 12, 21), held={o["name"]: why})["held"]), held, why)

    def test_practice_takes_the_names_of_the_messages(self):
        with self.world() as p:
            self.assertIn("off", p.hand("other:google:8000000005"))
            p.hit("fraud")
        self.assertIn("fraud check says investigate", self.ops("handoff", "--dry"))

    def test_the_seller_is_a_country_code(self):
        import contextlib
        import io

        from playbook import __main__ as cli
        with contextlib.redirect_stdout(io.StringIO()) as out:
            for x in ("germany", "D1"):
                with self.assertRaisesRegex(SystemExit, "two-letter ISO code"):
                    cli.main(["legal", "FR", "--goods", "mug", "--seller", x])
            cli.main(["legal", "FR", "--goods", "mug", "--seller", "UK"])       # read as GB
            out.truncate(0), out.seek(0)
            cli.main(["unit", "TR", "cod_stock", "--set", "model.repeat_orders_90d=0.5"])
        d = json.loads(out.getvalue())
        self.assertAlmostEqual(d["breakeven_roas"], d["inputs"]["price"] / d["breakeven_cpa"], places=1)


class Refunds(Store):
    days = 10

    def sell(self, n, back, left=True):
        """n orders of product 1 on the 18th, the first `back` of them refunded; left=False: before they left."""
        with self.world() as p:
            for i in range(n):
                p.w["n"] += 1
                p.w["orders"].append({"id": str(5000000000 + p.w["n"]), "day": "2027-01-18", "product": "8000000001", "total": 49.0, "refunded": 49.0 if i < back else 0.0, "changed": "2027-01-21"})
        with open(self.dir / "processed.txt", "a") as fh:
            fh.writelines(o["id"] + "\n" for o in p.w["orders"] if left or not o["refunded"])
        with self.world() as p:
            for o in p.w["orders"]:
                o["tracking"], o["sent"] = {"company": "DHL", "number": "PRAC" + o["id"]}, "2027-01-19"
            if not left:
                for o in p.w["orders"]:
                    if o["refunded"]:
                        del o["tracking"], o["sent"]

    def test_a_refund_wave_leads_to_no_raise(self):
        self.sell(7, 0)
        self.assertIn("Raise the budget of Test 1", self.ops("live", "dry"))
        for back, left in ((2, True), (3, False)):
            with self.subTest(left):
                self.again()
                self.ops("live", "write")
                self.sell(9, back, left)
                out = self.ops("live", "write")
                self.assertIn(f"Practice product 1: {back} of 9 buyers of 30 days got their money back ({back * 49:.2f} USD). No budget increase for it", out)
                self.assertNotIn("Raise the budget of Test 1", out)

    def test_the_cause_of_a_big_change_is_named(self):
        self.sell(12, 0)
        self.ops("live", "write")
        with self.world() as p:
            for o in [o for o in p.w["orders"] if o["product"] == "8000000001"][:3]:
                o["refunded"] = o["total"]
        self.assertRegex(self.ops("live", "write"), r"That is -\d+\.\d\d USD since the last message, mostly money that went back to buyers: -\d+\.\d\d USD")

    def test_goods_of_every_piece_are_lost(self):
        real, out = practice.Practice._shopify, []
        (self.dir / "processed.txt").write_text("5000000001\n")
        from unittest import mock
        for n in (1, 5):
            def sh(p, m, u, h, b, n=n):
                status, d = real(p, m, u, h, b)
                if b"UPDATED_AT" in b:
                    o = d["data"]["orders"]["nodes"][0]
                    o["cancelledAt"], o["lineItems"]["nodes"][0]["quantity"] = "2027-01-16T10:00:00Z", n
                return status, d
            with mock.patch.object(practice.Practice, "_shopify", sh):
                out.append(json.loads(self.ops("live", "read").partition("\n")[2])["net_result"])
        self.assertAlmostEqual(out[0] - out[1], 64.0, places=2)

    def test_a_small_winner_goes_to_the_pace_of_a_test(self):
        """2 a day at a break-even of 17: in one signature to 10.20, not in seven of 30%."""
        with self.world() as p:
            for i in ("120001", "120002", "170001", "190001"):
                p.w["ads"][i]["active"] = False
        self.sell(7, 0)
        out = self.ops("live", "write")
        self.assertIn('"to": 10.2', self.ops("requests"), out)

    def test_the_first_look_has_a_day(self):
        self.days = 6
        self.again()
        self.assertRegex(self.ops("live", "dry"), r"too early to judge: the first look comes at 17\.00, in about \d+ days at this pace")

    def test_arabic_numbers_and_one_name_for_the_money(self):
        rep = loop.Report(asks=[{"id": "ab", "kind": "raise_budget", "target": "ad:1", "cost_usd": 0.6, "params": {}, "reason": "3 orders in 7 days at 4.45, break-even 17.00", "undo": "back to 2.00"}] * 2)
        text = loop.owner_text(rep, "ar-EG")
        for x in ("قرارين مستنيين موافقتك", "3 أوردرات في 7 أيام", "لحد 0.60 دولار", "ترجع لـ 2.00 دولار في اليوم", "رقم الموافقة ab"):
            self.assertIn(x, text)
        self.assertNotIn("USD", text)
        for n, x in ((1, "أوردر واحد"), (2, "أوردرين"), (12, "12 أوردر")):
            self.assertIn(x, loop.say(f"{n} orders in 7 days at 4.45, break-even 17.00", "ar-EG"))
        rep = loop.Report(trips=["product:7: 4 of 11 buyers of 30 days got their money back (196.00 USD). No budget increase for it until the reason is known", "price of 7 (Schwarz) is 45.00 but the approved price is 90.00"])
        for lang in ("ar-EG", "de", "tr"):
            self.assertNotRegex(loop.owner_text(rep, lang), r"\b(buyers|approved|but|the|until)\b")
