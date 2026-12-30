"""Customer replies: the right person, true macros only, dates from the store, promises kept."""
import copy
import datetime as dt
import json
import re
import tempfile
import unittest
from pathlib import Path

from playbook import ROOT
from playbook.ops import desk

ORDER = json.loads((ROOT / "tests/contracts/shopify/client_find_order.json").read_text(encoding="utf-8"))["response"]["data"]["orders"]["nodes"][0]
CONF = {"store_name": "Fixture Shop", "agent_name": "Mona", "return_window_days": 14, "return_address": "Street 1, Berlin", "review_url": "https://example.com/r", "dispatch_days": 2, "delivery_days": 5, "refund_days": 14}
LANGS = ("en", "de", "fr", "nl", "tr", "ar-EG", "ar-SA")


def order(shipped="2026-12-22", delivered=None, refund=None, **more):
    o = copy.deepcopy(ORDER) | more
    if not shipped:
        o["fulfillments"] = []
    else:
        o["fulfillments"][0] |= {"createdAt": shipped + "T09:00:00Z", "deliveredAt": delivered and delivered + "T09:00:00Z"}
    if refund:
        o["refunds"] = [{"id": "gid://shopify/Refund/55", "createdAt": refund + "T09:00:00Z", "totalRefundedSet": {"presentmentMoney": {"amount": "12.5", "currencyCode": "EUR"}}}]
        o["totalRefundedSet"] = {"presentmentMoney": {"amount": "12.5"}}
    return o


def true_on(o, day, conf=CONF):
    f = desk.facts(o, conf, dt.date.fromisoformat(day))
    return {k for k in desk.keys() if desk.why_not(k, f) is None} - {"other_address"}


class Desk(unittest.TestCase):
    def test_only_the_buyer(self):
        for x, ok in (("Buyer@Example.com ", True), ("other@example.com", False), ("", False), ("030 0000000", True), ("+49300000000", True), ("+44300000000", False), ("0000", False)):
            self.assertEqual(desk.same_person(ORDER, x), ok, x)
        self.assertFalse(desk.same_person(ORDER | {"email": None, "shippingAddress": None}, "a@b.co"))

    def test_each_day_has_its_macros(self):
        wait = {"damaged_item", "damaged_keep_option", "wrong_item", "return_change_of_mind"}
        self.assertEqual(true_on(order(shipped=None), "2026-12-21"), {"being_prepared"})        # ordered on a Sunday, two working days
        self.assertEqual(true_on(order(shipped=None), "2026-12-26"), {"late_before_shipping"})
        gone = ORDER["shippingAddress"] | {"address1": None}
        self.assertEqual(true_on(order(shipped=None, shippingAddress=gone), "2026-12-21"), {"address_missing"})       # the same test as hand-off
        self.assertEqual(true_on(order(), "2026-12-24"), wait | {"on_the_way"})
        self.assertEqual(true_on(order(), "2027-01-02"), wait | {"late_in_transit"})
        self.assertEqual(true_on(order(delivered="2026-12-24"), "2026-12-30"), wait | {"review_request"})
        self.assertEqual(true_on(order(delivered="2026-12-24"), "2027-01-20"), (wait - {"return_change_of_mind"}) | {"outside_policy"})
        self.assertNotIn("outside_policy", true_on(order(), "2027-06-01"))       # no delivery date: nobody can say the window is over
        self.assertEqual(true_on(order(refund="2026-12-29", displayFinancialStatus="REFUNDED"), "2026-12-30"), {"refund_done"})
        self.assertEqual(true_on(order(cancelledAt="2026-12-21T00:00:00Z"), "2026-12-30"), set())

    def test_every_macro_fills_in_every_language(self):
        given = {"last_scan": "Leipzig", "new_date": "2027-01-05", "partial_refund": "10.00 EUR", "action_taken": "x", "what_went_wrong": "x", "return_courier": "x", "return_code": "x"}
        o = order(delivered="2026-12-24", refund="2026-12-29")
        for lang in LANGS:
            f = desk.facts(o, CONF, dt.date(2026, 12, 30))
            for key in desk.keys(lang):
                own = {k: x for k, x in given.items() if "{{" + k + "}}" in (ROOT / f"templates/support/{lang}.md").read_text(encoding="utf-8")}
                text, missing, promises = desk.fill(key, o, f, CONF, lang, own)
                self.assertEqual((missing, "{{" in text, "<!--" in text, "##" in text), ([], False, False, False), (lang, key))
                self.assertNotRegex(text, r"\d{4}-\d\d-\d\d")
                self.assertNotIn("\n\n\n", text)
                self.assertEqual(len(promises), len(desk.PROMISES.get(key, [])), key)
            text = desk.fill("refund_done", o, f, CONF, lang, {})[0]
            self.assertTrue(("12,50 EUR" if lang in ("de", "fr", "nl", "tr") else "12.50 EUR") in text and "55" in text and "2027" in text)

    def test_what_nobody_knows_stays_open(self):
        o = order()
        f = desk.facts(o, {}, dt.date(2027, 1, 2))
        text, missing, _ = desk.fill("late_in_transit", o, f, {}, "en", {})
        self.assertEqual(missing, ["last_scan", "agent_name", "store_name"])
        self.assertIn("dispatch_days (state/desk.toml, as published)", desk.fill("being_prepared", order(shipped=None), desk.facts(order(shipped=None), {}, dt.date(2026, 12, 21)), {}, "en", {})[1])
        self.assertIn("{{last_scan}}", text)

    def test_a_word_from_outside_cannot_open_a_slot(self):
        o = order(customer={"firstName": "{{return_address}}\n## x"})
        text, *_ = desk.fill("return_change_of_mind", o, desk.facts(o, CONF, dt.date(2026, 12, 30)), CONF, "en", {})
        self.assertEqual(text.count("Berlin"), 1)

    def test_the_store_wins_over_what_is_typed(self):
        o = order(refund="2026-12-29")
        f = desk.facts(o, CONF, dt.date(2026, 12, 30))
        for key, given in (("refund_done", {"refund_amount": "900.00 EUR"}), ("damaged_keep_option", {"partial_refund": "4000.00 EUR"}), ("damaged_keep_option", {"partial_refund": "ten"})):
            with self.assertRaises(desk.Refused):
                desk.fill(key, o, f, CONF, "en", given)
        late = order(shipped=None)
        for day in ("2020-01-01", "2027-02-30", "soon"):
            with self.assertRaises(desk.Refused):
                desk.fill("late_before_shipping", late, desk.facts(late, CONF, dt.date(2026, 12, 30)), CONF, "en", {"new_date": day})

    def test_two_parcels_part_orders_and_unpaid(self):
        o = order(delivered="2026-12-24")
        o["fulfillments"].append({"status": "SUCCESS", "createdAt": "2027-01-05T09:00:00Z", "deliveredAt": None, "estimatedDeliveryAt": None, "trackingInfo": [{"company": "DHL", "number": "CP2", "url": None}]})
        f = desk.facts(o, CONF, dt.date(2027, 1, 8))
        self.assertEqual((f["delivered"], f["tracking"], desk.why_not("on_the_way", f)), (None, "CP2", None))
        self.assertIn("CP2", desk.fill("on_the_way", o, f, CONF, "en", {})[0])        # no link: the number stands in its place
        self.assertEqual(true_on(order(displayFulfillmentStatus="PARTIALLY_FULFILLED"), "2026-12-24"), set())
        self.assertEqual(true_on(order(shipped=None, displayFinancialStatus="PENDING"), "2026-12-21"), set())
        self.assertIn("being_prepared", true_on(order(shipped=None, displayFinancialStatus="PENDING", paymentGatewayNames=["Cash on Delivery (COD)"]), "2026-12-21"))
        self.assertNotIn("damaged_item", true_on(order(refund="2026-12-23"), "2026-12-24"))       # a full refund is no longer the whole sum

    def test_an_order_at_the_supplier(self):
        o = order(shipped=None)
        f = desk.facts(o, CONF, dt.date(2026, 12, 30), {o["id"].rsplit("/", 1)[1]})
        self.assertIn("Ask there first", desk.why_not("late_before_shipping", f))
        self.assertIsNone(desk.why_not("late_before_shipping", f | {"supplier_said": True}))

    def test_goods_back_within_14_days_of_the_notice(self):
        o = order(delivered="2026-12-24")
        self.assertIn("20 January 2027", desk.fill("return_change_of_mind", o, desk.facts(o, CONF, dt.date(2027, 1, 6)), CONF, "en", {})[0])
        o["shippingAddress"]["countryCodeV2"] = "US"
        self.assertIn("7 January 2027", desk.fill("return_change_of_mind", o, desk.facts(o, CONF, dt.date(2027, 1, 6)), CONF, "en", {})[0])

    def test_the_refund_runs_from_the_notice_in_the_eu(self):
        o = order(delivered="2026-12-24")
        f = desk.facts(o, CONF, dt.date(2027, 1, 6))
        text, _, kept = desk.fill("return_change_of_mind", o, f, CONF, "de", {})
        self.assertIn("innerhalb von 14 Tagen ab Eingang Ihres Widerrufs", text)
        self.assertEqual([(str(d), "refund due" in w) for d, w in kept], [("2027-01-20", True), ("2027-01-20", False)])
        _, _, kept = desk.fill("return_change_of_mind", o, f, CONF, "de", {"withdrawal_day": "2027-01-02"})       # answered four days late
        self.assertEqual(str(kept[0][0]), "2027-01-16")
        self.assertEqual(str(desk.fill("return_change_of_mind", o, f, CONF | {"refund_days": 30}, "de", {})[2][0][0]), "2027-01-20")
        with self.assertRaises(desk.Refused):
            desk.fill("return_change_of_mind", o, f, CONF, "de", {"withdrawal_day": "2027-01-07"})
        self.assertIn("14 days of your withdrawal", desk.fill("return_change_of_mind", o, f, CONF, "en", {})[0])
        for land in ("US", "GB"):
            o["shippingAddress"]["countryCodeV2"] = land
            text, _, kept = desk.fill("return_change_of_mind", o, desk.facts(o, CONF, dt.date(2027, 1, 6)), CONF, "en", {})
            self.assertIn("14 days of receiving it", text)
            self.assertEqual(len(kept), 1)

    def test_the_answer_is_due_before_the_new_day(self):
        o = order(shipped=None)
        f = desk.facts(o, CONF, dt.date(2027, 1, 20))        # a Wednesday
        for new in ("2027-01-21", "2027-01-20"):
            with self.assertRaises(desk.Refused):
                desk.fill("late_before_shipping", o, f, CONF, "en", {"new_date": new})
        with self.assertRaisesRegex(desk.Refused, "2027-01-22 is the first"):
            desk.fill("late_before_shipping", o, f, CONF, "en", {"new_date": "2027-01-21"})
        for new, answer in (("2027-01-22", "2027-01-21"), ("2027-01-25", "2027-01-22"), ("2027-02-10", "2027-01-25")):
            text, _, kept = desk.fill("late_before_shipping", o, f, CONF, "en", {"new_date": new})
            self.assertEqual([str(d) for d, _ in kept], [answer, new])
            self.assertIn("cancel and refund", kept[0][1])
        text, _, kept = desk.fill("late_before_shipping", o, f, CONF, "de", {"new_date": "2027-01-25"})       # silence ends no German contract
        self.assertNotIn("automatisch", text)
        self.assertIn("silence cancels nothing", kept[0][1])

    def test_a_held_order_gets_no_day(self):
        look = lambda o, held=None: desk.facts(o, CONF, dt.date(2026, 12, 21), held=held)       # noqa: E731
        risky = order(shipped=None, risk={"recommendation": "INVESTIGATE"})
        for key in ("being_prepared", "late_before_shipping", "address_missing"):
            self.assertIn("fraud check", desk.why_not(key, look(risky)))
        self.assertIsNone(desk.why_not("being_prepared", look(risky | {"tags": ["checked"]})))
        self.assertIn("supplier_per_day", desk.why_not("being_prepared", look(order(shipped=None), {"#1007": "the goods of today would pass supplier_per_day (100 USD)"})))
        self.assertIsNone(desk.why_not("being_prepared", look(order(shipped=None), {"#1007": "the address lacks city"})))       # corrected since

    def test_what_a_person_says_first(self):
        f = desk.facts(order(), CONF, dt.date(2027, 1, 2))
        self.assertEqual(desk.needs("late_in_transit", f)[0], "trace")
        self.assertEqual([bool(desk.needs("review_request", f | {"country": c})) for c in ("DE", "AT", "US")], [True, True, False])
        o = order(shipped=None)
        o["shippingAddress"]["name"] = "Buyer 0001"
        self.assertIn("looks like an address or a code", desk.fill("being_prepared", o, desk.facts(o, CONF, dt.date(2026, 12, 21)), CONF, "de", {})[1][0])
        self.assertIn("10,00 EUR", desk.fill("damaged_keep_option", order(), f, CONF, "de", {"partial_refund": "10,00 EUR"})[0])

    def test_days_of_the_place(self):
        o = order(delivered="2026-12-24")
        o["fulfillments"][0]["deliveredAt"] = "2026-12-24T22:30:00Z"
        self.assertEqual(desk.facts(o, CONF | {"time_zone": "Africa/Cairo"}, dt.date(2026, 12, 30))["delivered"], dt.date(2026, 12, 25))
        self.assertEqual(desk.work_days(dt.date(2026, 12, 24), 1, [4, 5]), dt.date(2026, 12, 27))

    def test_language(self):
        self.assertEqual([desk.language({"customerLocale": x, "shippingAddress": {"countryCodeV2": c}}) for x, c in (("de-AT", "AT"), ("ar", "EG"), ("ar-AE", "AE"), ("pl", "PL"), (None, "US"))], ["de", "ar-EG", "ar-SA", "en", "en"])
        self.assertEqual(desk.say(dt.date(2027, 3, 1), "de"), "1. März 2027")
        self.assertEqual({len(v.split()) for v in desk.MONTHS.values()}, {12})

    def test_promises(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            desk.keep(d, dt.date(2027, 1, 5), "#1007", "write again")
            desk.keep(d, dt.date(2027, 1, 9), "#1008", "write again")
            self.assertEqual(desk.due(d, dt.date(2027, 1, 4)), [])
            self.assertEqual(desk.due(d, dt.date(2027, 1, 6)), ["2027-01-05 #1007: write again"])
            self.assertEqual((desk.done(d, "1007", dt.date(2027, 1, 6)), desk.due(d, dt.date(2027, 1, 6))), (1, []))
            self.assertEqual(len(desk.due(d, dt.date(2027, 2, 1))), 1)


if __name__ == "__main__":
    unittest.main()
