"""Damaged files, empty answers, wrong clocks: the protection of the ads runs all the same, and what was done is said."""
import datetime as dt
from unittest import mock

from playbook.ops import desk, practice
from tests.practice_store import Store


class Damage(Store):
    def damage(self, what):
        d = self.dir
        if what == "costs":
            (d / "costs.csv").write_text("date,usd,what\n2027-01-15,1,234.50,sample\n")
        elif what == "binary":
            (d / "costs.csv").write_bytes(b"\xff\xfe\x00\xd8\x81")
        elif what == "products":
            (d / "products.toml").write_text("[product.1\n")
        elif what == "key":
            self.env("GOOGLE_ADS_KEY_FILE=/nowhere/key.json")
        elif what == "tax":
            self.env("AD_TAX=0,14")
        elif what == "test orders":
            (d / "products.toml").write_text("[store]\ncount_test_orders = true\n" + (d / "products.toml").read_text())
        elif what == "last":
            (d / "ops").mkdir(exist_ok=True)
            (d / "ops" / "last.json").write_text("null")
        elif what == "owner key":
            self.env("OWNER_PUBLIC_KEY=abc")
        elif what == "blind":
            (d / "ops").mkdir(exist_ok=True)
            (d / "ops" / "blind").write_bytes(b"\xff\xfe\x81")

    SAID = {"costs": "state/costs.csv", "binary": "state/costs.csv", "products": "state/products.toml", "key": "GOOGLE_ADS_KEY_FILE", "tax": "AD_TAX", "test orders": "state/products.toml", "owner key": "OWNER_PUBLIC_KEY"}

    def test_pause_all_needs_no_readable_file(self):
        for what in (*self.SAID, "last", "blind"):
            with self.subTest(what):
                self.again()
                self.damage(what)
                self.ops("pause-all", "owner")
                self.ops("live", "write")
                self.assertEqual(self.on(), ["190001"] if what == "key" else [])       # Google cannot be reached without its key, the others can

    def test_a_damaged_file_is_said_and_the_second_run_pauses_everything(self):
        for what, name in self.SAID.items():
            with self.subTest(what):
                self.again()
                self.damage(what)
                out = self.ops("live", "write")
                self.assertIn(name, out)
                self.assertNotIn("Nothing needs you", out)
                self.assertEqual(len(self.on()), 5)
                with self.world() as p:
                    p.next()
                self.ops("live", "write")
                self.assertEqual(self.on(), ["190001"] if what == "key" else [])

    def test_a_runaway_budget_behind_a_damaged_file(self):
        with self.world() as p:
            p.hit("runaway")
            p.next()
        self.damage("products")
        self.assertIn("against a cap", self.ops("live", "write"))
        self.assertEqual(self.on(), [])

    def test_a_policy_that_cannot_be_read(self):
        from playbook import __main__ as cli
        with mock.patch.object(cli, "_guard", side_effect=ValueError("Expected '=' (at line 9)")):
            self.assertIn("PAUSE ALL", self.ops("pause-all"))
            self.assertIn("data/ops/policy.toml", self.ops("live", "write"))
        self.assertEqual(self.on(), [])

    def test_a_clock_that_was_wrong_once(self):
        (self.dir / "ops").mkdir()
        (self.dir / "ops" / "blind").write_text("1 2028-01-05T09:00:00+00:00")
        with self.world() as p:
            p.hit("shopify_token")
        self.ops("live", "write")
        self.assertEqual(self.on(), [])

    def test_what_was_done_is_said_whatever_fails_after_it(self):
        def bad_currency():
            self.env("OWNER_CURRENCY=SAR:3,75")

        def bad_promises():
            (self.dir / "desk").mkdir()
            (self.dir / "desk" / "promises.csv").write_bytes(b"\xff\x81")
        for damage, note in ((bad_currency, "OWNER_CURRENCY"), (bad_promises, "promises.csv")):
            self.again()
            damage()
            with self.world() as p:
                p.hit("wrong_price")
            owner, mine = self.day()
            self.assertIn("the approved price is 49.00", owner)
            self.assertIn("Paused ad", owner)
            self.assertIn(note, mine)

    def test_promises_saved_by_a_spreadsheet(self):
        (self.dir / "desk").mkdir()
        (self.dir / "desk" / "promises.csv").write_text("\ufeffdue;order;what;done\n2027-01-15;#0001;money must have arrived;\n", encoding="utf-8")
        self.assertIn("due 2027-01-15 #0001: money must have arrived [the store: ", self.ops("live", "write"))

    def test_the_handoff_folder_never_blinds_the_ads(self):
        d = self.dir / "handoff"
        d.mkdir()
        (d / "2027-01-17-1.csv").write_text("order;name\n5000000001;A\n")
        (d / "2026 prices.csv").write_text("x\n1\n")
        self.assertNotIn("nothing was judged", self.ops("live", "write"))
        (d / "2027-01-17-2.csv").write_text("name\nA\n")
        out = self.ops("live", "write")
        self.assertNotIn("nothing was judged", out)
        self.assertIn("state/handoff/2027-01-17-2.csv cannot be read", out)
        self.assertEqual(len(self.on()), 5)

    def test_an_empty_answer_is_no_answer(self):
        real, real_meta = practice.Practice._shopify, practice.Practice._meta

        def no_orders(p, m, u, h, b):
            status, d = real(p, m, u, h, b)
            if b"UPDATED_AT" in b:
                d["data"]["orders"]["nodes"] = []
            return status, d

        def no_spend(p, m, u, h, b):
            return (200, {"data": []}) if u.path.endswith("insights") else real_meta(p, m, u, h, b)
        for name, broken, said in (("_shopify", no_orders, "Shopify"), ("_meta", no_spend, "Meta")):
            with self.subTest(name):
                self.again()
                with self.world() as p:
                    p.ship()
                self.ops("live", "write")
                with mock.patch.object(practice.Practice, name, broken):
                    out = self.ops("live", "write")
                    self.assertIn("the last run saw", out)
                    self.assertIn(said, out)
                    self.assertEqual(len(self.on()), 5)
                    with self.world() as p:
                        p.next()
                    self.ops("live", "write")
                    self.assertEqual(self.on(), [])

    def test_a_write_without_an_answer(self):
        real = practice.Practice._shopify

        def lost(p, m, u, h, b):
            out = real(p, m, u, h, b)
            return (599, {"no_answer": "timed out"}) if b"refundCreate(" in b else out
        words = ("refund", "5000000001,10.00", "x")
        self.ops("accept", practice.Practice(self.dir).owner_signs(self.ops(*words).split("page: ")[1].split()[0]))
        with mock.patch.object(practice.Practice, "_shopify", lost):
            out = self.ops(*words)
        self.assertIn("ops resolve", out)
        self.assertNotIn("Nothing was changed", out)
        with self.world() as p:
            p.hit("shopify_token")
        self.assertIn("Nothing was changed there", self.ops(*words))

    def test_a_dry_run_writes_nothing(self):
        with self.world() as p:
            p.w["cpa"] = dict.fromkeys(p.w["cpa"], 1.0)
            for _ in range(6):
                p.next()
                p.ship()
        before = self.files()
        out = self.ops("day", "dry") + self.ops("live", "dry") + self.ops("handoff", "--dry")
        self.assertIn("Raise the budget of", out)
        self.assertEqual(self.files(), before)
        self.assertIn("nothing waits for the owner", self.ops("requests"))


class Promises(Store):
    def test_a_promise_ends_when_the_store_shows_it(self):
        """The buyer has the parcel: no line may say that the money has to go back."""
        def o(**k):
            return {"cancelledAt": None, "displayFinancialStatus": "PAID", "totalRefundedSet": {"presentmentMoney": {"amount": "0"}}, "fulfillments": [], "phone": None, "paymentGatewayNames": [],
                    "shippingAddress": {"name": "A", "address1": None, "city": "B", "zip": "1", "countryCodeV2": "DE"}, **k}
        gone = {"fulfillments": [{"status": "SUCCESS", "createdAt": "2027-01-18T10:00:00Z", "deliveredAt": None}]}
        there = {"fulfillments": [{"status": "SUCCESS", "createdAt": "2027-01-18T10:00:00Z", "deliveredAt": "2027-01-23T10:00:00Z"}]}
        whole = {"shippingAddress": {"name": "A", "address1": "C 1", "city": "B", "zip": "1", "countryCodeV2": "DE"}}
        what = lambda key, n=0: desk.PROMISES[key][n][1]       # noqa: E731
        for text, order, over in ((what("address_missing"), o(), False), (what("address_missing"), o(**gone), True), (what("address_missing"), o(**whole), True), (what("address_missing") + desk.COURIER, o(**whole), False),
                                  (what("late_in_transit", 1), o(**gone), False), (what("late_in_transit", 1), o(**there), True), (what("late_before_shipping"), o(**gone), True), (what("wrong_item"), o(**there), False),
                                  (what("wrong_item"), o(displayFinancialStatus="REFUNDED"), True), (what("refund_done"), o(displayFinancialStatus="REFUNDED"), False), (what("being_prepared"), o(cancelledAt="2027-01-20T10:00:00Z"), True)):
            self.assertEqual(desk.kept(text, order), over, text)
        desk.keep(self.dir / "desk", dt.date(2027, 1, 16), "#0001", what("address_missing"))
        desk.keep(self.dir / "desk", dt.date(2027, 1, 16), "#0002", what("wrong_item"))
        out = self.ops("answer", "due")
        self.assertNotIn("#0001", out)
        self.assertIn("#0002: the right item must be on its way [the store: not shipped]", out)
