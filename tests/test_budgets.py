"""A daily budget on TikTok or Google goes down by code, never up. TikTok changes it at the next midnight, so the next run reads it back."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from playbook.ops import loop
from playbook.ops.google import GoogleAds, GoogleAdsError
from playbook.ops.guard import Guard
from playbook.ops.live import LiveWorld, NoMeta
from playbook.ops.tiktok import TikTok, TikTokError
from tests.test_contracts import Net, contract
from tests.test_ops import POLICY, FakeShop

UTC = dt.timezone.utc
ECO = {"77": {"landed_cost": 18.0, "breakeven_cpa": 14.0, "median_cpa": 30.0, "approved_price": 50.0}}
ROW = {"adgroup_id": "{{adgroup_id}}", "budget": 100.0, "budget_mode": "BUDGET_MODE_DAY", "campaign_automation_type": "MANUAL", "operation_status": "ENABLE", "adgroup_name": "mat [pb:77]"}


class Calls(unittest.TestCase):
    def tiktok(self, *answers, hour=12):
        self.net = Net(contract("tiktok/advertiser_info")["response"], *answers)
        t = TikTok("{{advertiser_id}}", "{{Access-Token}}", transport=self.net, sleep=lambda s: None)
        t.clock = lambda: dt.datetime(2026, 12, 30, *hour if isinstance(hour, tuple) else (hour,), tzinfo=t.zone()).timestamp()
        return t

    def test_tiktok_as_documented(self):
        c = contract("tiktok/adgroup_budget_update")
        self.tiktok(c["response"]).lower([ROW], 0.5)
        call = self.net.calls[-1]
        self.assertEqual((call["method"], call["url"], json.loads(call["body"])), (c["request"]["method"], c["request"]["path"], c["request"]["body"]))

    def test_tiktok_refuses_what_it_cannot_lower(self):
        for row, factor in ((ROW, 1.2), (ROW, 1), (ROW | {"campaign_automation_type": "UPGRADED_SMART_PLUS"}, 0.7), (ROW | {"budget_mode": "BUDGET_MODE_TOTAL"}, 0.7), (ROW | {"campaign_automation_type": None}, 0.7)):
            t = self.tiktok()
            with self.assertRaisesRegex(TikTokError, "only downward"):
                t.lower([row], factor)
            self.assertEqual([c for c in self.net.calls if c["method"] == "POST"], [])
        with self.assertRaisesRegex(TikTokError, "23:55"):
            self.tiktok(hour=(23, 56)).lower([ROW], 0.7)

    def test_twenty_at_a_time_and_whole_cents(self):
        self.tiktok({"code": 0, "data": {}}, {"code": 0, "data": {}}).lower([ROW | {"adgroup_id": str(i), "budget": 33.33} for i in range(25)], 0.7)
        sent = [json.loads(c["body"])["scheduled_budget"] for c in self.net.calls if c["method"] == "POST"]
        self.assertEqual(([len(x) for x in sent], sent[0][0]["scheduled_budget"]), ([20, 5], 23.33))

    def google(self, *answers):
        self.net = Net(*answers)
        return GoogleAds("CUSTOMER_ID", lambda: ("ACCESS_TOKEN", 1e12), transport=self.net, sleep=lambda s: None)

    def test_google_as_documented(self):
        lst, c = contract("google/stream_campaign_list"), contract("google/budget_lower")
        g = self.google(lst["response"], contract("google/stream_customer")["response"], c["response"])
        g.customer = "CUSTOMER_ID"
        g.lower(g.running(), 10 / 15)
        call = self.net.calls[-1]
        self.assertEqual((call["url"], json.loads(call["body"])), (c["request"]["path"], c["request"]["body"]))

    def test_google_leaves_a_shared_budget_alone(self):
        row = {"id": "1", "budget": {"id": "9", "amountMicros": "15000000", "period": "DAILY", "referenceCount": "2", "explicitlyShared": True}}
        self.assertFalse(GoogleAds.lowerable([row]))
        self.assertTrue(GoogleAds.lowerable([row, row | {"id": "2"}]))         # every campaign it pays for is one of ours
        for rows, factor in (([row], 0.7), ([row, row | {"id": "2"}], 1.1)):
            with self.assertRaisesRegex(GoogleAdsError, "only downward"):
                self.google().lower(rows, factor)

    def test_google_says_too_low(self):
        lst, c = contract("google/stream_campaign_list"), contract("google/budget_below_minimum")
        g = self.google(lst["response"], contract("google/stream_customer")["response"], (400, c["response"]))
        with self.assertRaisesRegex(GoogleAdsError, "BUDGET_BELOW_PER_DAY_MINIMUM"):
            g.lower(g.running(), 0.1)


class Platform:
    """TikTok or Google with one tagged ad. obeys=False: takes the call and changes nothing."""

    def __init__(self, name, clock, budget=100.0, obeys=True):
        self.name, self.clock, self.budget, self.obeys, self.on, self.coming, self.writes = name, clock, budget, obeys, True, None, 0

    def zone(self):
        return UTC

    def daily(self, since, until):
        return [(until - dt.timedelta(days=d), "mat [pb:77]", 20.0) for d in range(1, 8)]

    def running(self):
        if self.coming and self.clock().date() > self.coming[0]:
            self.budget, self.coming = self.coming[1], None
        return [ROW | {"adgroup_id": "1", "id": "1", "budget": self.budget}] if self.on else []

    a_day = staticmethod(TikTok.a_day)
    lowerable = staticmethod(TikTok.lowerable)

    def lower(self, rows, factor):
        self.writes += 1
        if self.obeys:
            if self.name == "TikTok":
                self.coming = (self.clock().date(), rows[0]["budget"] * factor)
            else:
                self.budget = rows[0]["budget"] * factor

    def pause(self, rows):
        self.on = False


class Loop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.now, self.before, self.last = dt.datetime.now(UTC).replace(hour=19, minute=0), None, None
        policy = {**POLICY, "caps_usd": {**POLICY["caps_usd"], "ads_per_day": 500, "ads_per_month": 9999, "total_loss_limit": 9999, "month_loss_limit": 9999}}
        self.guard = Guard(Path(tmp.name), key=b"x", policy=policy, clock=lambda: self.now)

    def day(self, client, dry=False, spent=125.0, days=0):
        """One daily run: ten orders in seven days, 12.50 each against a break-even of 14."""
        self.now += dt.timedelta(days=days)
        w = LiveWorld(FakeShop(), NoMeta(), ECO, set(), "2026-01-01", all_orders_scope=True, platforms=[(client, 1.0)], clock=lambda: self.now)
        read = w.read

        def numbers():
            s = read()
            for a in s.ads:
                a.orders_total, a.spend_total, a.orders_recent, a.spend_recent, a.spend_today, a.spend_yesterday = 20, 250.0, 10, spent, 0.0, 20.0
            s.problems, s.processed_orders = [], s.store_orders
            for p in s.products:
                p.stock = float("inf")
            return s
        w.read = numbers
        rep = loop.run(w, self.guard, {}, dry_run=dry, before=self.before)
        self.before = rep.numbers.get("budgets") if not dry else self.before
        return rep

    def test_tiktok_waits_for_midnight_and_is_read_back(self):
        c = Platform("TikTok", lambda: self.now)
        self.assertIn("lower_budget ad:other:tiktok:77", self.day(c, dry=True).done[0])
        self.assertEqual(c.writes, 0)
        rep = self.day(c)
        self.assertEqual((c.writes, rep.by_hand, rep.trips, self.guard.stopped), (1, [], [], None))
        self.assertIn("from 100.00 to 70.00 USD a day", rep.done[0])
        for lang, word in (("en", "midnight"), ("de", "Mitternacht"), ("tr", "gece yarısı"), ("ar-EG", "نص الليل")):
            self.assertIn(word, loop.owner_text(rep, lang))
        rep = self.day(c)           # the same evening: nothing is judged as failed yet
        self.assertEqual((rep.trips, c.on, c.writes), ([], True, 1))
        self.assertIn("counts from the next midnight", " ".join(rep.notes))
        rep = self.day(c, days=1)
        self.assertEqual((rep.trips, c.on, c.budget), ([], True, 70.0))
        self.assertIn("read back, its budget is 70.00", " ".join(rep.notes))
        self.assertNotIn("read back", " ".join(self.day(c, days=1).notes))       # said once

    def test_tiktok_that_did_not_lower_is_paused(self):
        c = Platform("TikTok", lambda: self.now, obeys=False)
        self.day(c)
        rep = self.day(c, days=1)
        self.assertFalse(c.on)
        self.assertIn("its budget is still 100.00 a day, it was lowered to 70.00", rep.trips[0])
        for lang, word in (("de", "immer noch"), ("tr", "hâlâ"), ("ar", "لسه")):
            self.assertIn(word, loop.owner_text(rep, lang))

    def test_google_is_read_back_at_once(self):
        c = Platform("Google", lambda: self.now)
        rep = self.day(c)
        self.assertEqual((round(c.budget, 2), rep.by_hand, rep.trips, self.guard.stopped), (70.0, [], [], None))
        c = Platform("Google", lambda: self.now, obeys=False)
        self.now += dt.timedelta(days=4)
        self.before = None
        self.day(c)
        self.assertTrue(self.guard.stopped)       # as on Meta: a write that does not read back stops everything

    def test_a_raise_stays_a_signature_and_a_persons_hand(self):
        c = Platform("Google", lambda: self.now)
        rep = self.day(c, spent=50.0)
        self.assertEqual((c.writes, [a["kind"] for a in rep.asks]), (0, ["raise_budget"]))
        w = LiveWorld(FakeShop(), NoMeta(), ECO, set(), "2026-01-01", all_orders_scope=True, platforms=[(c, 1.0)], clock=lambda: self.now)
        w.read()
        with self.assertRaisesRegex(ValueError, "only be lowered"):
            w.set_budget("other:google:77", 130.0)
        self.assertEqual(c.writes, 0)

    def test_what_code_cannot_lower_goes_to_a_person(self):
        c = Platform("Google", lambda: self.now)
        c.lowerable = lambda rows: False
        rep = self.day(c)
        self.assertEqual((c.writes, c.on), (0, True))
        self.assertIn("lower_budget google / 77", rep.by_hand[0])


if __name__ == "__main__":
    unittest.main()
