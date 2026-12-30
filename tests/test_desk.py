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
CONF = {"store_name": "Fixture Shop", "agent_name": "Mona", "return_window_days": 14, "return_address": "Street 1, Berlin", "review_url": "https://example.com/r"}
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
        for x, ok in (("Buyer@Example.com ", True), ("other@example.com", False), ("", False), ("030 0000000", True), ("+49300000000", True), ("0000", False)):
            self.assertEqual(desk.same_person(ORDER, x), ok, x)
        self.assertFalse(desk.same_person(ORDER | {"email": None, "shippingAddress": None}, "a@b.co"))

    def test_each_day_has_its_macros(self):
        wait = {"damaged_item", "damaged_keep_option", "wrong_item", "return_change_of_mind"}
        self.assertEqual(true_on(order(shipped=None), "2026-12-21"), {"being_prepared"})        # ordered on a Sunday, two working days
        self.assertEqual(true_on(order(shipped=None), "2026-12-26"), {"late_before_shipping"})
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
                text, missing, promise = desk.fill(key, o, f, CONF, lang, given)
                self.assertEqual((missing, "{{" in text, "<!--" in text, "##" in text), ([], False, False, False), (lang, key))
                self.assertNotRegex(text, r"\d{4}-\d\d-\d\d")
                self.assertNotIn("\n\n\n", text)
                self.assertEqual(promise is not None, key in desk.PROMISES, key)
            text = desk.fill("refund_done", o, f, CONF, lang, {})[0]
            self.assertTrue("12.50 EUR" in text and "55" in text and "2027" in text)

    def test_what_nobody_knows_stays_open(self):
        o = order()
        f = desk.facts(o, {}, dt.date(2027, 1, 2))
        text, missing, _ = desk.fill("late_in_transit", o, f, {}, "en", {})
        self.assertEqual(missing, ["last_scan", "agent_name", "store_name"])
        self.assertIn("{{last_scan}}", text)

    def test_a_word_from_outside_cannot_open_a_slot(self):
        o = order(customer={"firstName": "{{return_address}}\n## x"})
        text, *_ = desk.fill("return_change_of_mind", o, desk.facts(o, CONF, dt.date(2026, 12, 30)), CONF, "en", {"return_deadline": "2027-01-09"})
        self.assertEqual(text.count("Berlin"), 1)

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
