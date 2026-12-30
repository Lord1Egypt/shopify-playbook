"""Which orders leave, which wait, and that the owner hears of every one that waits for them."""
import copy
import csv
import datetime as dt
import json
from unittest import mock

from playbook.ops import handoff, practice
from playbook.ops.guard import Guard, Refused, unb64
from tests.practice_store import Store
from tests.test_handoff import ECO, GOOD, order

LINE = GOOD["lineItems"]["nodes"][0]


def lines(*change):
    return {"pageInfo": {"hasNextPage": False}, "nodes": [{**LINE, **c} for c in change]}


def sort(*orders, eco=ECO, store=None, processed=(), cap=100.0, **more):
    shop = type("Shop", (), {"open_orders": lambda s: copy.deepcopy(list(orders))})()
    return handoff.sort(shop, eco, store or {}, set(processed), cap, **more)


class Reasons(Store):
    days = 1

    def test_checked_lifts_only_what_a_look_answers(self):
        odd = {"risk": {"recommendation": "INVESTIGATE"}, "displayFinancialStatus": "AUTHORIZED"}
        said = sort(order(**odd)).lines()[0]
        self.assertIn("not paid (authorized)", said)          # both reasons at once
        self.assertIn("fraud check", said)
        for tag in ("checked", "ok", "paid-ok", "confirmed", "part-ok"):
            for o in (order(**odd, tags=[tag]), order(displayFinancialStatus="PENDING", tags=[tag]), order(displayFinancialStatus="PARTIALLY_PAID", tags=[tag])):
                self.assertEqual(sort(o).rows, [], tag)
        cash = {"displayFinancialStatus": "PENDING", "paymentGatewayNames": ["Cash on Delivery (COD)"]}
        self.assertIn("not confirmed", sort(order(**cash, tags=["checked"])).lines()[0])
        self.assertEqual(len(sort(order(**cash, tags=["confirmed"])).rows), 1)
        back = {"totalRefundedSet": {"shopMoney": {"amount": "5.0"}}}
        self.assertIn("went back", sort(order(**back, tags=["checked"])).lines()[0])
        self.assertEqual(len(sort(order(**back, tags=["part-ok"])).rows), 1)
        sofa = order(tags=["checked"], lineItems=lines({}, {"title": "Sofa", "quantity": 3, "product": {"id": "gid://shopify/Product/5"}}))
        s = sort(sofa)
        self.assertEqual((s.rows, s.cost, "not in state/products.toml: Sofa" in s.lines()[0]), ([], 0.0, True))

    def test_the_same_order_on_two_pages(self):
        self.assertEqual(len(sort(order(tags=["checked"]), order(tags=["checked"])).rows), 1)

    def test_changed_after_the_hand_over(self):
        was = sort(order())
        now = order(lineItems=lines({"quantity": 3}))
        for o, changed in ((order(), []), (now, ["#1001"]), (order(shippingAddress={"address1": "Street 2"}), ["#1001"]), (now | {"tags": ["checked"]}, ["#1001"])):
            s = sort(o, processed=["100000000001"], given=was.marks)
            self.assertEqual((s.rows, s.changed), ([], changed))

    def test_each_line_against_its_own_price(self):
        eco = {"77": {"landed_cost": 10.0, "approved_prices": {"Grey": 45.0, "Black": 90.0}}}
        half = order(lineItems=lines({"variantTitle": "Black"}), currentTotalPriceSet={"shopMoney": {"amount": "45.0", "currencyCode": "EUR"}})
        self.assertIn("far under", sort(half, eco=eco).lines()[0])
        self.assertEqual(len(sort(order(lineItems=lines({"variantTitle": "Grey"}), currentTotalPriceSet={"shopMoney": {"amount": "45.0", "currencyCode": "EUR"}}), eco=eco).rows), 1)
        self.assertIn("far under", sort(order(currentTotalPriceSet={"shopMoney": {"amount": "30.0", "currencyCode": "EUR"}}), wait={"77": "price"}).lines()[0])

    def test_a_file_without_its_cost(self):
        g, now = Guard(self.state / "g", key=b"k", clock=lambda: dt.datetime(2027, 1, 11, 12, tzinfo=dt.timezone.utc)), dt.datetime(2027, 1, 11, tzinfo=dt.timezone.utc)
        f, book = handoff.write([{"order": "100000000001"}], self.state / "h", now, 12.0), self.state / "p.txt"
        f.with_suffix(".cost").write_text("")
        with self.assertRaisesRegex(Refused, "cost"):
            handoff.handed(f, book, g)
        self.assertFalse(book.exists())
        f.with_suffix(".cost").write_text("12.00")
        book.write_text("100000000001\n")          # it ended between the two notes last time: the goods still count
        handoff.handed(f, book, g)
        handoff.handed(f, book, g)
        self.assertEqual(handoff.today(g), 12.0)


class Leave(Store):
    def file(self):
        return sorted((self.dir / "handoff").glob("2*.csv"))[-1]

    def rows(self):
        with open(self.file(), encoding="utf-8-sig", newline="") as fh:
            return list(csv.DictReader(fh))

    def test_money_back_after_the_file_was_written(self):
        self.ops("handoff")
        ids = [r["order"] for r in self.rows()]
        with self.world() as p:
            o = next(o for o in p.w["orders"] if o["id"] == ids[0])
            o["refunded"], o["changed"] = o["total"], "2027-01-17"
        out = self.ops("handoff")
        self.assertIn(f"TAKE OUT of {self.file()}", out)
        self.assertIn(ids[0], out)
        self.assertNotIn("it never leaves", out)
        out = self.ops("handed", str(self.file()))
        self.assertIn("Nothing was noted", out)
        self.assertEqual((self.dir / "processed.txt").read_text(), "")
        f = self.file()
        f.write_text("".join(x for x in f.read_text(encoding="utf-8-sig").splitlines(True) if ids[0] not in x), encoding="utf-8")
        self.assertIn(f"{len(ids) - 1} orders noted", self.ops("handed", str(f)))

    def test_the_goods_have_left_already(self):
        self.ops("handoff")
        n = len(self.rows())
        with self.world() as p:
            for o in p.w["orders"]:
                o["refunded"], o["changed"] = o["total"], "2027-01-17"
        self.assertIn("Nothing was noted", self.ops("handed", str(self.file())))
        self.assertIn(f"{n} orders noted", self.ops("handed", str(self.file()), "--sent-anyway"))

    def test_a_cancelled_order_in_a_file(self):
        shop = type("Shop", (), {"to_ship": lambda s, g: {"cancelledAt": "2027-01-17T10:00:00Z", "displayFinancialStatus": "PAID"} if g.endswith("1") else {"cancelledAt": None, "displayFinancialStatus": "PAID"}})()
        self.assertEqual(handoff.gone(shop, {"100000000001", "100000000002"}), {"100000000001": "it was cancelled"})

    def test_a_bad_batch_stays_here(self):
        """The run that takes a product off sale because its buyers send it back may not ship three more of it."""
        with self.world() as p:
            def add(n, day, pid, back=lambda i: 0.0):
                for i in range(n):
                    p.w["n"] += 1
                    p.w["orders"].append({"id": str(5000000000 + p.w["n"]), "day": day, "product": pid, "total": 49.0, "refunded": back(i), "changed": "2027-01-17"})
            add(20, "2027-01-15", "8000000001", lambda i: 49.0 * (i % 2 == 0))
            (self.dir / "processed.txt").write_text("\n".join(o["id"] for o in p.w["orders"] if o["product"] == "8000000001") + "\n")
            add(3, "2027-01-17", "8000000001")
            add(2, "2027-01-17", "8000000004")
        owner, mine = self.day()
        self.assertIn("Took off sale Practice product 1", owner)
        self.assertIn("possible bad batch", mine)
        self.assertNotIn("Practice product 1", {r["product"] for r in self.rows()})
        self.assertIn(f"about {16 * len(self.rows()):.2f} USD", owner)
        self.ops("handed", str(self.file()))
        with self.world() as p:
            p.next()
        self.assertIn("possible bad batch", self.ops("handoff", "--dry"))       # tomorrow too
        self.signed("publish", "8000000001")
        self.assertNotIn("possible bad batch", self.ops("handoff", "--dry"))    # the owner says that the goods are fine

    FINE = {"en": "Nothing needs you", "de": "Heute ist nichts zu tun", "tr": "Bugün sizden bir şey", "ar-EG": "مفيش حاجة محتاجة منك"}

    def test_the_owner_hears_of_orders_that_cannot_leave(self):
        real = practice.Practice._shopify

        def closed(p, m, u, h, b):
            return (200, {"errors": [{"message": "This app is not approved to access the Order object"}]}) if b"shippingAddress { name address1 address2" in b else real(p, m, u, h, b)

        def refused():
            pass

        def over():
            with self.world() as p:
                for _ in range(9):
                    p.w["n"] += 1
                    p.w["orders"].append({"id": str(5000000000 + p.w["n"]), "day": "2027-01-17", "product": "8000000002", "total": 49.0, "refunded": 0.0, "changed": "2027-01-17"})
            self.ops("handoff")
            self.ops("handed", str(self.file()))

        def unconfirmed():
            self.ops("handoff")
            with self.world() as p:
                p.w["n"] += 1
                p.w["orders"].append({"id": str(5000000000 + p.w["n"]), "day": "2027-01-17", "product": "8000000002", "total": 49.0, "refunded": 0.0, "changed": "2027-01-17"})
        said = {"en": ("New orders did not go", "over your limit", "did they get it?"), "de": ("nicht zum Lieferanten gegangen", "über Ihrem Tageslimit", "Ist sie angekommen?"),
                "tr": ("tedarikçiye gitmedi", "sınırınızın üzerinde", "aldılar mı?"), "ar-EG": ("ماراحتش للمورد", "فوق حد بضاعة اليوم", "المورد استلمه؟")}
        for lang, texts in said.items():
            self.lang = lang
            for text, make, shop in zip(texts, (refused, over, unconfirmed), (closed, real, real)):
                with self.subTest(lang + " " + text):
                    self.again()
                    make()
                    with mock.patch.object(practice.Practice, "_shopify", shop):
                        owner, _ = self.day()
                    self.assertIn(text, owner)
                    self.assertNotIn(self.FINE[lang], owner)

    def test_a_held_order_that_grows_old(self):
        with self.world() as p:
            # the made-up fraud check flags every id that 17 divides
            p.w["orders"][0]["id"] = str(next(i for i in range(5000000100, 5000000200) if i % 17 == 0 and i % 13))
        owner, _ = self.day()
        self.assertIn("waited for a decision longer than the promised dispatch time", owner)

    def test_owed_money_does_not_wait_for_an_ad_token(self):
        with self.world() as p:
            p.hit("meta_token")
        self.assertIn("went back", self.signed("refund", "5000000001,all", "withdrawal"))
        with self.world() as p:
            next(o for o in p.w["orders"] if o["id"] == "5000000002")["total"] = 180.0       # over per_action: the signature is the limit
        self.assertIn("180.00 USD went back", self.signed("refund", "5000000002,all", "withdrawal"))

    def test_thousands_and_a_parcel_on_the_road(self):
        self.assertIn("mark for thousands", self.ops("refund", "5000000001,1.500", "x"))
        for sent, road in (("2027-01-17", "on the road since 2027-01-17"), ("2027-01-10", "delivered on 2027-01-1")):
            with self.world() as p:
                o = next(o for o in p.w["orders"] if int(o["id"]) % 9)
                o["tracking"], o["sent"] = {"company": "DHL", "number": "PRAC000001"}, sent
            out = self.ops("refund", f"{o['id']},all", "cancelled before shipping")
            self.assertIn("FIRST: the ", out)
            code = out.split("page: ")[1].split()[0]
            self.assertIn(road, json.loads(unb64(code[5:]))["reason"])
