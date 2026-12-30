"""Orders to who ships them and money back, in the practice store and through the commands an agent types."""
import contextlib
import copy
import datetime as dt
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import playbook.__main__ as cli
from playbook.ops import handoff, practice

ECO = {"77": {"landed_cost": 10.0, "approved_price": 40.0}}
GOOD = {"id": "gid://shopify/Order/100000000001", "name": "#1001", "cancelledAt": None, "test": False, "note": None, "tags": [], "phone": None, "displayFinancialStatus": "PAID", "paymentGatewayNames": ["shopify_payments"],
        "risk": {"recommendation": "ACCEPT"}, "currentTotalPriceSet": {"shopMoney": {"amount": "40.0", "currencyCode": "EUR"}}, "totalRefundedSet": {"shopMoney": {"amount": "0.0"}},
        "shippingAddress": {"name": "A", "address1": "Street 1", "address2": None, "zip": "10115", "city": "Berlin", "province": None, "provinceCode": None, "countryCodeV2": "DE", "phone": "+49 30 1234567"},
        "lineItems": {"pageInfo": {"hasNextPage": False}, "nodes": [{"title": "Mat", "variantTitle": "Grey", "sku": "M1", "quantity": 1, "product": {"id": "gid://shopify/Product/77"}, "variant": {"id": "v1"}}]}}


def order(n: int = 1, **change) -> dict:
    o = copy.deepcopy(GOOD)
    o |= {"id": f"gid://shopify/Order/10000000000{n}", "name": f"#100{n}"}
    o["shippingAddress"]["phone"] = f"+49 30 123456{n}"
    for k, v in change.items():
        if isinstance(v, dict) and isinstance(o.get(k), dict):
            o[k] |= v
        else:
            o[k] = v
    return o


class Sorting(unittest.TestCase):
    def ready(self, *orders, store=None, processed=(), cap=100.0):
        class Shop:
            def open_orders(self):
                return list(orders)
        return handoff.ready(Shop(), ECO, store or {}, set(processed), cap)

    def test_a_good_order_goes(self):
        rows, held, cost = self.ready(order())
        self.assertEqual((rows[0]["order"], rows[0]["sku"], held, cost), ("100000000001", "M1", [], 10.0))
        self.assertEqual(self.ready(order(), processed=["100000000001"])[0], [])

    def test_what_a_person_sees_first(self):
        lines = lambda **k: {"pageInfo": {"hasNextPage": False}, "nodes": [{**GOOD["lineItems"]["nodes"][0], **k}]}       # noqa: E731
        for o, why in ((order(risk={"recommendation": "INVESTIGATE"}), "fraud check"), (order(displayFinancialStatus="PENDING"), "not paid"), (order(displayFinancialStatus="PENDING", paymentGatewayNames=["Cash on Delivery (COD)"]), "not confirmed"),
                       (order(shippingAddress={"address1": " "}), "lacks address1"), (order(shippingAddress={"zip": None}), "no postcode"), (order(shippingAddress={"zip": None, "countryCodeV2": "EG", "phone": None}), "no phone"),
                       (order(lineItems=lines(quantity=9)), "9 pieces"), (order(lineItems=lines(product={"id": "gid://shopify/Product/5"})), "not in state/products.toml"), (order(lineItems=lines(product=None)), "not in state/products.toml"),
                       (order(currentTotalPriceSet={"shopMoney": {"amount": "4.0", "currencyCode": "EUR"}}), "far under"), (order(totalRefundedSet={"shopMoney": {"amount": "5.0"}}), "went back")):
            rows, held, _ = self.ready(o)
            self.assertEqual(rows, [], why)
            self.assertIn(why, held[0])
        self.assertIn("ships_to", self.ready(order(), store={"ships_to": ["AT"]})[1][0])
        for tag in ("checked", "Checked"):
            self.assertEqual(len(self.ready(order(risk={"recommendation": "INVESTIGATE"}, tags=[tag]))[0]), 1)
        self.assertEqual(len(self.ready(order(displayFinancialStatus="PENDING", paymentGatewayNames=["Cash on Delivery (COD)"], tags=["confirmed"]))[0]), 1)

    def test_twice_and_over_the_cap(self):
        two = order(2, shippingAddress={"phone": GOOD["shippingAddress"]["phone"]})
        rows, held, _ = self.ready(order(1, shippingAddress={"phone": GOOD["shippingAddress"]["phone"]}), two)
        self.assertEqual((len(rows), "ordered twice" in held[0]), (1, True))
        rows, held, cost = self.ready(order(1), order(2), order(3), cap=25)
        self.assertEqual((len(rows), cost, "supplier_per_day" in held[0]), (2, 20.0, True))

    def test_no_tag_opens_an_order_without_money(self):
        for status in ("REFUNDED", "VOIDED", "EXPIRED", None):
            for tag in ("checked", "confirmed"):
                rows, held, _ = self.ready(order(displayFinancialStatus=status, tags=[tag], paymentGatewayNames=["Cash on Delivery (COD)"]))
                self.assertEqual((rows, "no money" in held[0]), ([], True))
        self.assertIn("by hand", self.ready(order(displayFulfillmentStatus="PARTIALLY_FULFILLED", tags=["checked"]))[1][0])

    def test_removed_pieces_stay_home(self):
        line = GOOD["lineItems"]["nodes"][0]
        o = order(lineItems={"pageInfo": {"hasNextPage": False}, "nodes": [{**line, "quantity": 2, "currentQuantity": 1}, {**line, "sku": "GONE", "currentQuantity": 0}]})
        rows, _, cost = self.ready(o)
        self.assertEqual(([(r["sku"], r["quantity"]) for r in rows], cost), ([("M1", 1)], 10.0))

    def test_one_odd_order_keeps_nobody_waiting(self):
        rows, held, _ = self.ready(order(1, risk=None), order(2))
        self.assertEqual((len(rows), "cannot be read" in held[0]), (1, True))

    def test_a_double_of_a_handed_over_order(self):
        same = {"phone": GOOD["shippingAddress"]["phone"]}
        rows, held, _ = self.ready(order(2, shippingAddress=same), order(1, shippingAddress=same), processed=["100000000001"])
        self.assertEqual((rows, "#1001" in held[0]), ([], True))

    def test_no_formula_reaches_the_supplier(self):
        self.assertEqual([handoff.safe(x) for x in ("=HYPERLINK(1)", "@x", "-2+3|cmd", "+49 30 1", "Ada\n Lane", None, "Ada;=1+1")], ["'=HYPERLINK(1)", "'@x", "'-2+3|cmd", "+49 30 1", "Ada Lane", "", "Ada,=1+1"])

    def test_files_are_named_apart_and_old_ones_go(self):
        with tempfile.TemporaryDirectory() as d:
            now = dt.datetime(2027, 1, 11, tzinfo=dt.timezone.utc)
            a, b = (handoff.write([{"order": "1"}], Path(d), now) for _ in range(2))
            self.assertNotEqual(a, b)
            b.write_text("order\n2\n", encoding="utf-8")
            handoff.tidy(Path(d), now + dt.timedelta(days=20), {"1"})
            self.assertEqual([a.exists(), b.exists()], [False, True])       # nobody has said yet that b went out
            self.assertEqual(handoff.waiting(Path(d), {"1"}), [str(b)])


@unittest.skipUnless(shutil.which("openssl"), "no openssl")
class InTheStore(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)
        for p in (mock.patch.dict(os.environ, {"PRACTICE": "1"}), mock.patch.object(cli, "STATE", self.state), mock.patch.object(cli, "_PRACTICE", None)):
            p.start()
            self.addCleanup(p.stop)
        self.p = practice.Practice(self.state / "practice")
        self.p.new(3)
        self.p.w["cpa"] = {k: 1.0 for k in self.p.w["cpa"]}
        self.p.next(4)

    def world(self):
        self.p = practice.Practice(self.p.dir)
        return self.p

    def ops(self, *words):
        cli.STATE, cli._PRACTICE = self.state, None
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["ops", *words])
        return out.getvalue()

    def test_hand_over_once(self):
        dry = self.ops("handoff", "--dry")
        self.assertFalse((self.p.dir / "handoff").exists())
        out = self.ops("handoff")
        self.assertEqual(dry.splitlines()[1], out.splitlines()[1])
        f = out.split("written: ")[1].split(". Next")[0]
        n = int(out.splitlines()[1].split()[0])
        self.assertGreater(n, 5)
        self.world().next(1)
        with self.assertRaisesRegex(SystemExit, "NOT WRITTEN"):       # forgotten `handed`: the same orders must not go twice
            self.ops("handoff")
        self.assertIn(f"{n} orders noted", self.ops("handed", f))
        self.assertIn("0 orders noted", self.ops("handed", f))
        self.assertNotIn(f.rsplit("/", 1)[1], self.ops("handoff"))
        book = (self.p.dir / "processed.txt").read_text(encoding="utf-8").split()
        self.assertEqual(len(book), len(set(book)))

    def test_money_goes_back_once_and_only_signed(self):
        o = self.p.w["orders"][0]
        self.assertIn(f"would send {o['total']:.2f} USD", self.ops("refund", f"{o['id']},all", "came broken", "--dry"))
        out = self.ops("refund", f"{o['id']},all", "came broken")
        self.assertEqual(self.world().w["orders"][0]["refunded"], 0)
        self.assertIn("approved once", self.ops("accept", self.world().owner_signs(out.split("page: ")[1].split()[0])))
        with self.assertRaisesRegex(SystemExit, "needs the owner|waits|at most"):       # another sum is another request
            print(self.ops("refund", f"{o['id']},{o['total'] + 5}", "came broken"))
        self.assertIn("went back", self.ops("refund", f"{o['id']},all", "came broken"))
        self.assertEqual(self.world().w["orders"][0]["refunded"], o["total"])
        with self.assertRaisesRegex(SystemExit, "nothing left to refund"):
            self.ops("refund", f"{o['id']},all", "came broken")
        self.assertIn("log intact", self.ops("log"))

    def test_owed_money_goes_back_during_a_stop(self):
        o = self.p.w["orders"][1]
        self.ops("stop", "too much spend")
        short = o["id"][-4:]
        out = self.ops("refund", f"{short},all", "cancelled")
        self.assertEqual(self.world().w["orders"][1]["refunded"], 0)
        self.ops("accept", self.world().owner_signs(out.split("page: ")[1].split()[0]))
        self.assertIn("went back", self.ops("refund", f"{short},all", "cancelled"))


if __name__ == "__main__":
    unittest.main()
