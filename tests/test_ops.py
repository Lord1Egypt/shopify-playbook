import dataclasses
import datetime as dt
import json
import tempfile
import tomllib
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from playbook.ops import fake, loop
from playbook.ops.guard import Action, Guard, Refused
from playbook.ops.live import LiveWorld, NoMeta, pause_reachable
from playbook.ops.meta import Meta, MetaError
from playbook.ops.shopify import Shopify, ShopifyError
from playbook.ops.tiktok import TikTok, TikTokError

POLICY = tomllib.loads((Path(__file__).parent / "fixtures" / "policy.toml").read_text())


def rehearse(*a, **kw):
    return fake.rehearse(*a, **{"policy": POLICY, **kw})


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.t = dt.datetime(2027, 1, 5, 9, tzinfo=dt.timezone.utc)
        self.g = Guard(Path(self.tmp.name), key=b"owner", policy=POLICY, clock=lambda: self.t)
        self.live = {"read_at": self.t, "ads_daily_budget_total": 6, "ads_spent_today": 3, "ads_spent_month": 40, "net_result_total": -20}
        self.raise_ = Action("raise_budget", "ad:1", {"from": 2, "to": 4}, 2, "winner", "back to 2")

    def refused(self, a, text, live=None):
        with self.assertRaisesRegex(Refused, text):
            self.g.execute(a, lambda p: self.fail("the write ran"), live=self.live if live is None else live, dry_run=False, current=lambda: a.params["from"])

    def test_spending_waits_for_a_signature_and_runs_once(self):
        self.refused(self.raise_, "needs the owner")
        self.g.approve(self.raise_.id)
        ran = []
        self.g.execute(self.raise_, lambda p: ran.append(p["to"]), lambda: True, self.live, dry_run=False, current=lambda: 2)
        self.assertEqual(ran, [4])
        self.refused(self.raise_, "already ran today")
        self.t += dt.timedelta(days=1)
        self.live["read_at"] = self.t
        self.refused(self.raise_, "waits 3 days")               # the same seven days of data may not raise twice
        self.t += dt.timedelta(days=2)
        self.live["read_at"] = self.t
        self.refused(self.raise_, "needs the owner")            # the first approval is used up

    def test_a_stop_ends_every_signature_before_it(self):
        self.refused(self.raise_, "needs the owner")
        self.g.approve(self.raise_.id)
        self.g.mandate("raise_budget", 10, 100, 7)
        self.t += dt.timedelta(minutes=5)
        self.live["read_at"] = self.t
        self.g.stop("owner")
        (Path(self.tmp.name) / "STOP").unlink()
        self.refused(self.raise_, "needs the owner")
        self.t += dt.timedelta(minutes=5)
        self.live["read_at"] = self.t
        self.g.approve(self.raise_.id)
        self.g.execute(self.raise_, lambda p: None, lambda: True, self.live, dry_run=False, current=lambda: 2)

    def test_changed_action_needs_a_new_signature(self):
        self.refused(self.raise_, "needs the owner")
        self.g.approve(self.raise_.id)
        self.refused(Action("raise_budget", "ad:1", {"from": 2, "to": 5}, 3), "needs the owner")

    def test_forged_and_expired_approvals(self):
        self.refused(self.raise_, "needs the owner")
        agent = Guard(Path(self.tmp.name), key=b"guess", policy=POLICY, clock=lambda: self.t)
        agent.approve(self.raise_.id)
        self.refused(self.raise_, "signature does not match")
        self.g.approve(self.raise_.id)
        self.t += dt.timedelta(hours=25)
        self.live["read_at"] = self.t
        self.refused(self.raise_, "needs the owner")

    def test_no_key_means_no_spending(self):
        with self.assertRaisesRegex(Refused, "no owner key"):
            g = Guard(Path(self.tmp.name), key=b"", policy=POLICY, clock=lambda: self.t)
            g.request(self.raise_)
            g.approve(self.raise_.id)

    def test_caps(self):
        self.refused(Action("raise_budget", "ad:1", {"from": 2, "to": 11}, 9), "platform overspend")
        self.refused(Action("place_supplier_order", "s:1", {"order": 1, "amount": 101}, 101), "per-action cap")
        self.refused(Action("activate_ad", "ad:1", {"from": 0, "to": 0}, 0), "must state")
        self.refused(self.raise_, "hours old", {**self.live, "read_at": self.t - dt.timedelta(hours=2)})
        self.refused(self.raise_, "loss limit", {**self.live, "net_result_total": -300})
        self.refused(self.raise_, "monthly", {**self.live, "ads_spent_month": 299})

    def test_never_and_unknown(self):
        self.refused(Action("change_payout_account", "shop", {}), "never done")
        self.refused(Action("teleport", "shop", {}), "unknown action")

    def test_mandate_limits(self):
        self.g.mandate("place_supplier_order", 60, 100, 7)
        for i, ok in ((1, True), (2, False)):
            a = Action("place_supplier_order", "s", {"order": i, "amount": 40}, 40)
            if ok:
                self.g.execute(a, lambda p: None, live=self.live, dry_run=False)
            else:
                self.refused(a, "needs the owner")              # 80 a day is over the signed 60
        self.t += dt.timedelta(days=1)
        self.live["read_at"] = self.t
        self.g.execute(Action("place_supplier_order", "s", {"order": 3, "amount": 40}, 40), lambda p: None, live=self.live, dry_run=False)
        self.t += dt.timedelta(days=1)
        self.live["read_at"] = self.t
        self.refused(Action("place_supplier_order", "s", {"order": 4, "amount": 40}, 40), "needs the owner")      # 120 is over the total
        with self.assertRaises(Refused):
            self.g.mandate("change_price", 1, 1, 1)
        with self.assertRaises(Refused):
            self.g.mandate("refund", 1, 1, 30)

    def test_stop_switch_leaves_only_the_safe_side(self):
        self.g.stop("test")
        self.refused(Action("create_draft_product", "p", {}), "stop switch")
        self.g.execute(Action("pause_ad", "ad:1", {}), lambda p: None, lambda: True, dry_run=False)

    def test_write_that_does_not_read_back_stops_everything(self):
        with self.assertRaisesRegex(Refused, "read back"):
            self.g.execute(Action("lower_budget", "ad:1", {"from": 3, "to": 2}), lambda p: None, lambda: False, dry_run=False, current=lambda: 3)
        self.assertTrue(self.g.stopped)

    def test_failed_write_is_logged_as_unknown(self):
        def boom(p):
            raise TimeoutError
        with self.assertRaises(TimeoutError):
            self.g.execute(Action("lower_budget", "ad:1", {"from": 3, "to": 2}), boom, dry_run=False, current=lambda: 3)
        self.assertEqual([e["event"] for e in self.g.entries()], ["start", "unknown"])

    def test_ledger_tampering_is_seen(self):
        for i in range(3):
            self.g.log("note", n=i)
        lines = self.g.ledger.read_text().splitlines()
        lines[1] = lines[1].replace('"n": 1', '"n": 9')
        self.g.ledger.write_text("\n".join(lines) + "\n")
        with self.assertRaisesRegex(Refused, "line 2"):
            self.g.entries()

    def test_broken_log_never_keeps_an_ad_running(self):
        self.g.log("note")
        self.g.log("note")
        text = self.g.ledger.read_text()
        self.g.ledger.write_text(text + text)           # duplicated lines: the chain is broken
        ran = []
        self.g.execute(Action("pause_ad", "ad:1", {}), lambda p: ran.append(1), lambda: True, dry_run=False)
        self.g.stop("test")
        self.assertTrue(ran and self.g.stopped)
        self.refused(self.raise_, "stop switch|audit log")

    def test_line_cut_by_a_crash_is_moved_aside(self):
        self.g.log("note", n=1)
        with open(self.g.ledger, "a") as fh:
            fh.write('{"at": "2027')
        self.assertEqual(len(self.g.entries()), 1)
        self.g.log("note", n=2)
        self.assertEqual([e["n"] for e in self.g.entries()], [1, 2])

    def test_two_writers_keep_one_chain(self):
        with ThreadPoolExecutor(8) as ex:
            list(ex.map(lambda i: Guard(Path(self.tmp.name), key=b"owner", policy=POLICY).log("note", n=i), range(60)))
        self.assertEqual(len(self.g.entries()), 60)

    def test_unknown_write_is_not_repeated_until_resolved(self):
        a = Action("place_supplier_order", "s", {"order": "A1", "amount": 90}, 90)
        self.refused(a, "needs the owner")
        self.g.approve(a.id)

        def timeout(p):
            raise TimeoutError
        with self.assertRaises(TimeoutError):
            self.g.execute(a, timeout, live=self.live, dry_run=False)
        self.refused(a, "nobody knows")
        self.refused(Action("place_supplier_order", "s", {"order": "A2", "amount": 20}, 20), "supplier cap")      # the unknown 90 counts as spent
        self.g.resolve(a.id, False, "not on the supplier's list")
        self.refused(a, "needs the owner")              # the approval was used up by the attempt

    def test_same_order_is_bought_once_ever(self):
        self.g.mandate("place_supplier_order", 90, 200, 14)
        self.g.execute(Action("place_supplier_order", "s", {"order": "A1", "q": 1, "amount": 20}, 20), lambda p: None, live=self.live, dry_run=False)
        self.t += dt.timedelta(days=2)
        self.live["read_at"] = self.t
        self.refused(Action("place_supplier_order", "s", {"order": "A1", "q": 1.0, "amount": 20.01}, 20.01), "already ran")

    def test_cost_must_follow_from_the_parameters(self):
        self.g.mandate("raise_budget", 5, 50, 7)
        self.refused(Action("raise_budget", "ad:1", {"from": 2, "to": 5000}, 1), "does not match")
        with self.assertRaisesRegex(Refused, "only lower"):
            self.g.execute(Action("lower_budget", "ad:1", {"from": 2, "to": 5000}), lambda p: self.fail("ran"), dry_run=False)
        self.refused(Action("place_supplier_order", "s", {"order": 1, "amount": float("nan")}, float("nan")), "real")
        self.refused(self.raise_, "not complete", {**self.live, "net_result_total": float("nan")})
        self.refused(self.raise_, "hours old", {**self.live, "read_at": self.t + dt.timedelta(hours=3)})

    def test_ad_mandate_counts_the_days_the_raise_keeps_running(self):
        self.g.mandate("raise_budget", 5, 20, 7)        # +2 a day for 7 days = 14, a second +2 would be 28
        self.g.execute(self.raise_, lambda p: None, live=self.live, dry_run=False, current=lambda: 2)
        self.t += dt.timedelta(minutes=5)
        self.live["read_at"] = self.t
        self.refused(Action("raise_budget", "ad:2", {"from": 2, "to": 4}, 2), "needs the owner")

    def test_edited_request_cannot_be_approved(self):
        self.refused(self.raise_, "needs the owner")
        f = Path(self.tmp.name) / "requests" / f"{self.raise_.id}.json"
        f.write_text(f.read_text().replace('"cost_usd": 2', '"cost_usd": 1'))
        with self.assertRaisesRegex(Refused, "changed after"):
            self.g.approve(self.raise_.id)

    def test_dry_run_is_the_default(self):
        self.g.execute(Action("pause_ad", "ad:1", {}), lambda p: self.fail("wrote"))


    def test_the_stop_file_itself_is_the_stop(self):
        f = Path(self.tmp.name) / "STOP"
        for raw, all_ads in ((b"", False), (b"pause all\n", True), ("PAUSE ALL".encode("utf-16"), True), (b"Pause-All ads", True), ("وقف كل الإعلانات".encode(), True), (b"\xff\x00\x81", False)):
            f.write_bytes(raw)
            self.assertTrue(self.g.stopped)
            self.assertEqual(self.g.pause_all, all_ads, raw)
            self.refused(self.raise_, "stop switch")

    def test_a_signature_covers_one_thing_once(self):
        self.refused(self.raise_, "needs the owner")
        self.g.approve(self.raise_.id)
        big = Action("place_supplier_order", "s", {"order": 9, "amount": 90}, 90)
        box = Path(self.tmp.name) / "approvals"
        used = (box / f"{self.raise_.id}.json").read_text()
        (box / f"{big.id}.json").write_text(used)
        self.refused(big, "signed for something else")
        self.g.execute(self.raise_, lambda p: None, live=self.live, dry_run=False, current=lambda: 2)
        (box / f"{self.raise_.id}.json").write_text(used)
        self.t += dt.timedelta(hours=20)                        # next day, the paper itself is still in date
        self.live["read_at"] = self.t
        self.g.policy = {**POLICY, "platform": {**POLICY["platform"], "days_between_raises": 0}}
        self.refused(self.raise_, "needs the owner")
        self.g.mandate("raise_budget", 5, 50, 7)
        m = Path(self.tmp.name) / "mandates"
        (m / "refund.json").write_text((m / "raise_budget.json").read_text())
        self.refused(Action("refund", "o", {"order": 5, "amount": 5}, 5), "signed for something else")

    def test_a_stop_by_hand_or_with_the_clock_set_back_ends_signatures(self):
        self.g.mandate("raise_budget", 5, 50, 7)
        f = Path(self.tmp.name) / "STOP"
        f.write_text("by hand")
        self.g.see_stop()
        f.unlink()
        self.refused(self.raise_, "needs the owner")
        self.g.mandate("raise_budget", 5, 50, 7)
        self.t -= dt.timedelta(minutes=2)
        self.live["read_at"] = self.t
        self.g.stop("owner")
        f.unlink()
        self.refused(self.raise_, "needs the owner")

    def test_a_shorter_log_is_seen(self):
        for i in range(4):
            self.g.log("note", n=i)
        lines = self.g.ledger.read_text().splitlines(keepends=True)
        self.g.ledger.write_text("".join(lines[:2]))
        with self.assertRaisesRegex(Refused, "lines were lost"):
            self.g.entries()
        self.g.ledger.unlink()
        self.refused(self.raise_, "lines were lost")

    def test_one_order_under_many_names(self):
        self.g.mandate("refund", 90, 200, 7)
        self.refused(Action("refund", "o", {"order": 1, "amount": 900}, 1), "does not match the amount")
        self.g.execute(Action("refund", "o", {"order": "1001", "amount": 5}, 5), lambda p: None, live=self.live, dry_run=False)
        for x in ("#1001", " 1001", "gid://shopify/Order/1001"):
            self.refused(Action("refund", "o", {"order": x, "amount": 5}, 5), "already ran")

    def test_budget_writes_look_at_the_budget_first(self):
        lower = Action("lower_budget", "ad:1", {"from": 1000, "to": 900})
        with self.assertRaisesRegex(Refused, "would not lower"):
            self.g.execute(lower, lambda p: self.fail("ran"), dry_run=False, current=lambda: 5)
        self.g.mandate("raise_budget", 5, 50, 7)
        with self.assertRaisesRegex(Refused, "somebody changed it"):
            self.g.execute(Action("raise_budget", "ad:1", {"from": 900, "to": 902}, 2), lambda p: self.fail("ran"), live={**self.live, "ads_daily_budget_total": 1}, dry_run=False, current=lambda: 2)

    def test_the_owner_approves_the_reason_that_was_logged(self):
        self.refused(self.raise_, "needs the owner")
        f = Path(self.tmp.name) / "requests" / f"{self.raise_.id}.json"
        f.write_text(f.read_text().replace("winner", "just a test, costs nothing"))
        with self.assertRaisesRegex(Refused, "reason"):
            self.g.approve(self.raise_.id)

    def test_many_raises_at_once_stay_under_the_cap(self):
        self.g.mandate("raise_budget", 50, 500, 7)

        def go(i):
            try:
                Guard(Path(self.tmp.name), key=b"owner", policy=POLICY, clock=lambda: self.t).execute(Action("raise_budget", f"ad:{i}", {"from": 1, "to": 2}, 1), lambda p: None, live=self.live, dry_run=False, current=lambda: 1)
                return 1
            except Refused:
                return 0
        with ThreadPoolExecutor(8) as ex:
            ran = sum(ex.map(go, range(24)))
        self.assertEqual((6 + ran) * 1.75 <= 20 < (7 + ran) * 1.75, True)


class LoopTest(unittest.TestCase):
    def test_refund_trip_needs_evidence(self):
        self.assertFalse(loop.refunds_too_many(10, 2, 0.10, 0.05))
        self.assertFalse(loop.refunds_too_many(40, 5 / 3.75 * 0.27, 0.10, 0.05))
        self.assertTrue(loop.refunds_too_many(40, 9, 0.10, 0.05))
        self.assertTrue(loop.refunds_too_many(10, 6, 0.10, 0.05))

    def test_blind_runs_watch_the_spend_and_then_stop(self):
        class Broken:
            def __init__(self, today):
                self.today, self.paused = today, 0

            def read(self):
                raise RuntimeError("502")

            def spend_only(self):
                return {"today": self.today, "yesterday": 1.0, "this_month": 5.0, "blind": []}

            def emergency(self):
                self.paused += 1
                return ["pause_ad Meta: 1 paused, all of them off"], []
        for today, runs in ((500.0, 1), (float("nan"), 1), (1.0, 2)):
            with tempfile.TemporaryDirectory() as tmp:
                t = [dt.datetime(2027, 1, 5, tzinfo=dt.timezone.utc)]
                g, w = Guard(Path(tmp), key=b"x", policy=POLICY, clock=lambda t=t: t[0]), Broken(today)
                loop.run(w, g, {}, dry_run=True)
                self.assertFalse(g.stopped)
                for n in range(runs):
                    self.assertEqual(w.paused, 0)
                    loop.run(w, g, {}, dry_run=False)
                    loop.run(w, g, {}, dry_run=False) if n + 1 < runs else None         # a second try right away is the same blind run
                    t[0] += dt.timedelta(hours=24)
                self.assertEqual((w.paused, g.pause_all), (1, True))

    def test_a_number_that_is_none_is_not_good_news(self):
        w = fake.FakeWorld()
        w.advance()
        real = w.read
        w.read = lambda: dataclasses.replace(real(), net_result=float("nan"))
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("net_result is not a number", loop.run(w, Guard(Path(tmp), key=b"x", policy=POLICY), {}).trips[0])

    def test_a_full_disk_does_not_keep_the_ads_on(self):
        w = fake.FakeWorld(incidents={1: "runaway"}, budget=2.7)
        w.advance()
        with tempfile.TemporaryDirectory() as tmp:
            g = Guard(Path(tmp), key=b"x", policy=POLICY, clock=w.clock)

            def full(why):
                raise OSError(28, "No space left on device")
            g.stop = full
            loop.run(w, g, {}, dry_run=False)
        self.assertFalse(any(a.active for a in w.ads.values()))

    def test_incidents(self):
        def day5(kind):
            r = rehearse(8, 3, {5: kind})
            return r, r["days"][4]
        r, d = day5("runaway")
        self.assertTrue(d["stopped"] and "ad spend" in d["trips"][0] and d["budget"] == 0)
        self.assertEqual(r["days"][-1]["budget"], 0)            # nothing restarts by itself
        self.assertIn("price of", day5("wrong_price")[1]["trips"][0])
        self.assertTrue(any("stock covers" in x for x in day5("stockout")[1]["done"]))
        self.assertTrue(any("unpublish_product" in x for x in day5("refunds")[1]["done"]))
        self.assertIn("hours old", day5("stale")[1]["trips"][0])
        w = rehearse(8, 3, {n: "lost_webhook" for n in range(1, 9)})
        self.assertTrue(any("never processed" in t for d in w["days"] for t in d["trips"]))

    def test_one_ad_that_will_not_pause_does_not_save_the_others(self):
        w = fake.FakeWorld(3, incidents={1: "runaway"})
        w.advance()
        real = w.pause_ad

        def flaky(i):
            if i == "a0":
                raise MetaError("500")
            real(i)
        w.pause_ad = flaky
        with tempfile.TemporaryDirectory() as tmp:
            g = Guard(Path(tmp), key=b"x", policy=POLICY, clock=w.clock)
            rep = loop.run(w, g, {}, dry_run=False)
            self.assertTrue(g.stopped)
        self.assertEqual([a.active for a in w.ads.values()], [True, False, False, False])
        self.assertTrue(any("FAILED" in t for t in rep.trips))

    def test_wrong_price_leaves_the_shelf(self):
        d = rehearse(8, 3, {5: "wrong_price"})["days"][4]
        self.assertTrue(any("unpublish_product" in x for x in d["done"]))

    def test_one_platform_error_does_not_end_the_run(self):
        w = fake.FakeWorld(3)
        for _ in range(3):
            w.advance()
        for i, ad in enumerate(w.ads.values()):
            ad.spend_total, ad.orders_total, ad.spend_recent, ad.orders_recent = (200, 14, 90, 7) if i == 0 else (60, 0, 60, 0)

        def minimum(i, usd):
            raise MetaError("budget below minimum")
        w.set_budget = minimum
        with tempfile.TemporaryDirectory() as tmp:
            rep = loop.run(w, Guard(Path(tmp), key=b"x", policy=POLICY, clock=w.clock), {}, dry_run=False)
        self.assertFalse(any(a.active for a in w.ads.values()))         # three losers dropped, the one that cannot be cut is paused
        self.assertNotIn("كله ماشي", loop.owner_text(rep))

    def test_pause_that_does_not_hold_reaches_the_owner(self):
        w = fake.FakeWorld(3, incidents={1: "runaway"})
        w.advance()
        w.pause_ad = lambda i: None
        with tempfile.TemporaryDirectory() as tmp:
            text = loop.owner_text(loop.run(w, Guard(Path(tmp), key=b"x", policy=POLICY, clock=w.clock), {}, dry_run=False))
        self.assertIn("اعملها بإيدك دلوقتي", text)
        self.assertIn("أنا واقف", text)
        self.assertIn("4 إعلانات لسه شغالة", text)        # stopped is not the same as nothing is spending

    def test_month_cap_stops(self):
        w = fake.FakeWorld(3)
        w.advance()
        w.month_spend = 300
        with tempfile.TemporaryDirectory() as tmp:
            rep = loop.run(w, Guard(Path(tmp), key=b"x", policy=POLICY, clock=w.clock), {}, dry_run=False)
        self.assertIn("this month", rep.trips[0])

    def test_rehearsal_follows_the_owners_cap(self):
        for cap in (6, 13, 200):
            p = {**POLICY, "caps_usd": {**POLICY["caps_usd"], "ads_per_day": cap}}
            self.assertFalse(rehearse(3, 3, policy=p)["stopped"])

    def test_untracked_stock_is_not_a_stockout(self):
        w = fake.FakeWorld(3)
        w.advance()
        for p in w.products.values():
            p.stock, p.sells_per_day = float("inf"), 5
        with tempfile.TemporaryDirectory() as tmp:
            rep = loop.run(w, Guard(Path(tmp), key=b"x", policy=POLICY, clock=w.clock), {}, dry_run=False)
        self.assertFalse(any("stock" in x for x in rep.done))

    def test_budget_never_passes_the_cap_even_with_an_owner_who_signs_everything(self):
        for seed in range(25):
            r = rehearse(26, seed, auto_approve=True)
            self.assertFalse(r["stopped"] and "cap" in r["stopped"], r["stopped"])
            for d in r["days"]:
                self.assertLessEqual(d["budget"] * 1.75, 20.01)

    def test_loss_limit_holds(self):
        policy = {**POLICY, "caps_usd": {**POLICY["caps_usd"], "total_loss_limit": 60, "month_loss_limit": 60}}
        for seed in range(25):
            r = fake.rehearse(60, seed, policy=policy)
            self.assertGreater(r["result_before_fixed_costs"], -60 - 20 * 1.1)


class Scripted:
    """Plays back HTTP answers and records what was asked."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, method, url, headers, body, timeout=30):
        self.calls.append((method, url, headers, body))
        status, head, data = self.answers.pop(0)
        return status, head, json.dumps(data).encode()


TOKEN = (200, {}, {"access_token": "t", "expires_in": 86399})
V = {"x-shopify-api-version": "2026-10"}


class ClientTest(unittest.TestCase):
    def shop(self, *answers):
        self.net, self.slept = Scripted(TOKEN, *answers), []
        return Shopify("x.myshopify.com", "id", "secret", transport=self.net, sleep=self.slept.append, clock=lambda: 0)

    def test_throttle_then_success(self):
        s = self.shop((200, V, {"errors": [{"extensions": {"code": "THROTTLED"}}], "extensions": {"cost": {"requestedQueryCost": 600, "throttleStatus": {"currentlyAvailable": 100, "restoreRate": 100}}}}),
                      (200, V, {"data": {"shop": {"name": "x"}}}))
        self.assertEqual(s.gql("query { shop { name } }")["shop"]["name"], "x")
        self.assertEqual(self.slept, [5.0])

    def test_old_version_user_errors_and_failed_write(self):
        with self.assertRaisesRegex(ShopifyError, "served 2027-01"):
            self.shop((200, {"x-shopify-api-version": "2027-01"}, {"data": {}})).gql("query { shop { name } }")
        with self.assertRaisesRegex(ShopifyError, "too low"):
            self.shop((200, V, {"data": {"productUpdate": {"userErrors": [{"message": "too low"}]}}})).set_status("gid://shopify/Product/1", "DRAFT")
        s = self.shop((502, V, {}))
        with self.assertRaisesRegex(ShopifyError, "read the target back"):
            s.set_status("gid://shopify/Product/1", "DRAFT")
        self.assertEqual(len(self.net.calls), 2)                # token + one write, never a second write

    def test_pages(self):
        page = lambda more, i: (200, V, {"data": {"orders": {"pageInfo": {"hasNextPage": more, "endCursor": "c"}, "nodes": [{"id": i}]}}})
        self.assertEqual([o["id"] for o in self.shop(page(True, 1), page(False, 2)).orders_since("2027-01-01")], [1, 2])

    def test_meta(self):
        net = Scripted((400, {}, {"error": {"code": 17, "message": "limit"}}), (200, {}, {"id": "9"}), (400, {}, {"error": {"code": 100, "message": "bad"}}))
        m = Meta("1", "tok", transport=net, sleep=lambda s: None)
        self.assertEqual(m.create_paused_campaign("x"), "9")
        self.assertIn(b"status=PAUSED", net.calls[0][3])
        self.assertNotIn("tok", net.calls[0][1])
        with self.assertRaises(MetaError):
            m.set_budget("5", 100)
        self.assertEqual((m.money(4.5, "USD"), m.money(500, "JPY")), (450, 500))


class FakeShop:
    def orders_since(self, iso):
        now = dt.datetime.now(dt.timezone.utc)
        for i, days in enumerate((1, 2, 40)):
            yield {"id": f"o{i}", "createdAt": (now - dt.timedelta(days=days)).isoformat(), "test": False, "cancelledAt": None,
                   "currentTotalPriceSet": {"shopMoney": {"amount": "45" if i == 0 else "50"}}, "originalTotalPriceSet": {"shopMoney": {"amount": "50"}},
                   "totalRefundedSet": {"shopMoney": {"amount": "5" if i == 0 else "0"}},
                   "lineItems": {"nodes": [{"quantity": 1, "variant": {"id": "v", "product": {"id": "gid://shopify/Product/77"}}}, {"quantity": 1, "variant": None}]}}
        yield {"id": "t", "createdAt": now.isoformat(), "test": True, "cancelledAt": None, "lineItems": {"nodes": []}}

    def product(self, gid):
        return {"status": "ACTIVE", "variants": {"nodes": [{"price": "39.00", "inventoryQuantity": 20}, {"price": "45.00", "inventoryQuantity": -2}]}}


class FakeMeta(Meta):
    def __init__(self, name):
        super().__init__("1", "t")
        self.name = name

    def account_info(self):
        return {"currency": "USD"}

    def adsets(self):
        return [{"id": "s1", "name": self.name, "effective_status": "ACTIVE", "daily_budget": "400"}]

    def insights(self, preset="last_3d", level="adset", since=None):
        return [{"adset_id": "s1", "spend": {"today": "1", "yesterday": "4", "last_7d": "20", "this_month": "25", "maximum": "60"}[preset]}]


class LiveTest(unittest.TestCase):
    eco = {"77": {"landed_cost": 18.0, "breakeven_cpa": 14.0, "median_cpa": 20.0, "approved_price": 39.0}}

    def test_snapshot(self):
        s = LiveWorld(FakeShop(), FakeMeta("bottle [pb:77]"), self.eco, {"o0", "o1"}, "2026-01-01", all_orders_scope=True, manual={"disputes_30d": 1}).read()
        ad, p = s.ads[0], s.products[0]
        self.assertEqual((ad.daily_budget, ad.orders_recent, ad.orders_total, ad.spend_total), (4.0, 2, 3, 60.0))
        self.assertEqual((p.price, p.stock, p.orders_30d, p.refunds_30d), (39.0, 20, 2, 0.1))
        self.assertEqual((s.store_orders, s.processed_orders, s.spend_month, round(s.net_result, 6)), (3, 2, 25.0, round(3 * 14 - 60, 6)))         # a tenth back on one of three orders is inside the planned 5%

    def test_untracked_stock_and_old_store(self):
        shop = FakeShop()
        real = shop.product
        shop.product = lambda gid: {"status": "ACTIVE", "variants": {"nodes": [{**v, "inventoryQuantity": 0, "inventoryItem": {"tracked": False}} for v in real(gid)["variants"]["nodes"]]}}
        s = LiveWorld(shop, FakeMeta("bottle [pb:77]"), self.eco, set(), "2026-01-01", all_orders_scope=True).read()
        self.assertEqual(s.products[0].stock, float("inf"))
        s = LiveWorld(shop, FakeMeta("x"), self.eco, set(), "2026-01-01").read()
        self.assertIn("read_all_orders", s.problems[0])             # it goes on with 58 days instead of going blind

    def test_untagged_ad_set_is_counted_and_reported(self):
        w = LiveWorld(FakeShop(), FakeMeta("mystery"), self.eco, set(), "2026-01-01", all_orders_scope=True)
        s = w.read()
        self.assertEqual((s.ads[0].product, s.ads[0].active, s.spend_yesterday), ("", True, 4.0))
        self.assertIn("no known product tag", s.problems[0])
        w.meta.insights = lambda preset="x", level="adset", since=None: [{"adset_id": "s1", "spend": "500"}]
        paused = []
        w.pause_ad = lambda i: paused.append(i)
        w.ad_state = lambda i: (i not in paused, 4.0)
        with tempfile.TemporaryDirectory() as tmp:
            g = Guard(Path(tmp), key=b"x", policy=POLICY)
            loop.run(w, g, {}, dry_run=False)
            self.assertTrue(g.stopped)
        self.assertEqual(paused, ["s1"])

    def test_money_in_another_currency_and_unclear_status(self):
        m = FakeMeta("bottle [pb:77]")
        m.account_info = lambda: {"currency": "KWD"}
        with self.assertRaisesRegex(ValueError, "USD value"):
            LiveWorld(FakeShop(), m, self.eco, set(), "2026-01-01", all_orders_scope=True)
        m = FakeMeta("bottle [pb:77]")
        m.adsets = lambda: [{"id": "s1", "name": "bottle [pb:77]", "effective_status": "WITH_ISSUES", "daily_budget": "400"}]
        self.assertTrue(LiveWorld(FakeShop(), m, self.eco, set(), "2026-01-01", all_orders_scope=True).read().ads[0].active)

    def test_full_refunds_count_for_an_ad_only_inside_the_plan(self):
        """Break-even already allows for the planned share of returns. What goes beyond it, a refunded test order first of all, is no order an ad has brought."""
        for planned, kept, back, want in ((0.05, 1, 1, 1), (0.05, 3, 2, 3), (0.05, 19, 3, 20), (0.4, 3, 2, 5), (0.4, 1, 1, 1), (0.05, 0, 2, 0)):
            shop = FakeShop()
            one = next(iter(shop.orders_since("")))
            sold = [{**one, "id": f"o{i}", "currentTotalPriceSet": {"shopMoney": {"amount": "50" if i < kept else "0"}}, "totalRefundedSet": {"shopMoney": {"amount": "0" if i < kept else "50"}}} for i in range(kept + back)]
            shop.orders_since = lambda iso, sold=sold: iter(sold)
            s = LiveWorld(shop, FakeMeta("bottle [pb:77]"), {"77": self.eco["77"] | {"planned_refunds": planned}}, set(), "2026-01-01", all_orders_scope=True).read()
            self.assertEqual((s.ads[0].orders_total, s.products[0].orders_30d), (want, kept + back), (planned, kept, back))

    def test_costs_count(self):
        now = dt.datetime.now(dt.timezone.utc).date()
        s = LiveWorld(FakeShop(), FakeMeta("bottle [pb:77]"), self.eco, set(), "2026-01-01", costs=[(now, 100.0)], all_orders_scope=True).read()
        self.assertAlmostEqual(s.net_result, 3 * 14 - 60 - 100)

    def test_orders_of_another_ad_platform_are_not_credited_to_meta(self):
        today = dt.datetime.now(dt.timezone.utc).date()
        kw = dict(all_orders_scope=True)
        rows = [(today - dt.timedelta(days=d), "77", 20.0) for d in (1, 2, 3)]
        s = LiveWorld(FakeShop(), FakeMeta("bottle [pb:77]"), self.eco, set(), "2026-01-01", other_ads=rows, **kw).read()
        self.assertEqual((s.ads[0].orders_recent, s.spend_yesterday, s.problems), (round(2 * 20 / 80), 24.0, []))
        self.assertAlmostEqual(s.net_result, 3 * 14 - 60 - 60)
        loose = LiveWorld(FakeShop(), FakeMeta("bottle [pb:77]"), self.eco, set(), "2026-01-01", other_ads=[(d, "", x) for d, _, x in rows], **kw).read()
        self.assertEqual(loose.ads[0].orders_recent, s.ads[0].orders_recent)
        late = LiveWorld(FakeShop(), FakeMeta("bottle [pb:77]"), self.eco, set(), "2026-01-01", other_ads=[(today - dt.timedelta(days=5), "77", 9.0)], **kw).read()
        self.assertIn("no row for yesterday", late.problems[0])

    def test_tiktok_is_read_counted_and_paused(self):
        day = dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)
        row = lambda name, x: {"dimensions": {"adgroup_id": "9", "stat_time_day": f"{day} 00:00:00"}, "metrics": {"spend": str(x), "adgroup_name": name}}
        ok = lambda rows, pages=1: (200, {}, {"code": 0, "data": {"list": rows, "page_info": {"total_page": pages}}})
        on = lambda *ids: ok([{"adgroup_id": i, "operation_status": "ENABLE"} for i in ids])
        t = Scripted(ok([{"currency": "EUR", "timezone": "Africa/Cairo"}]), ok([row("mat [pb:77]", 60)], 2), ok([row("no tag", 15)]), on())
        start = (day - dt.timedelta(days=10)).isoformat()
        s = LiveWorld(FakeShop(), FakeMeta("bottle [pb:77]"), self.eco, set(), start, platforms=[(TikTok("1", "k", t), 0.5)]).read()
        self.assertEqual((s.spend_yesterday, s.problems, s.ads[0].orders_recent), (4 + 37.5, [], round(2 * 20 / 57.5)))
        self.assertTrue(all("k" not in c[1].split("?")[1].split("&") and c[2]["Access-Token"] == "k" for c in t.calls))
        t = Scripted(on("1", "2"), (200, {}, {"code": 0, "data": {}}), on())
        self.assertEqual(TikTok("1", "k", t).pause_all(), 2)
        self.assertEqual(json.loads(t.calls[1][3])["operation_status"], "DISABLE")
        with self.assertRaisesRegex(TikTokError, "still on"):
            TikTok("1", "k", Scripted(on("1"), (200, {}, {"code": 0, "data": {}}), on("1"))).pause_all()
        with self.assertRaisesRegex(TikTokError, "40001"):
            TikTok("1", "k", Scripted((200, {}, {"code": 40001, "message": "bad token"}))).running()

    def test_one_tagged_ad_elsewhere_is_paused_by_the_api(self):
        """A losing product on TikTok: its own ad group goes off, the one of another product keeps running, no person needed."""
        class Client:
            name, rows = "TikTok", {"1": "mat [pb:77]", "2": "other [pb:88]"}

            def daily(self, since, until):
                return [(until - dt.timedelta(days=d), "mat [pb:77]", 25.0) for d in (1, 2, 3)]

            def running(self):
                return [{"adgroup_id": i, "adgroup_name": n} for i, n in self.rows.items()]

            def pause(self, rows):
                for r in rows:
                    self.rows.pop(r["adgroup_id"])
        c = Client()
        shop = FakeShop()
        shop.orders_since = lambda iso: []
        w = LiveWorld(shop, NoMeta(), self.eco, set(), "2026-01-01", all_orders_scope=True, platforms=[(c, 1.0)])
        policy = {**POLICY, "caps_usd": {**POLICY["caps_usd"], "ads_per_day": 100, "ads_per_month": 9999, "total_loss_limit": 9999, "month_loss_limit": 9999}}
        with tempfile.TemporaryDirectory() as tmp:
            rep = loop.run(w, Guard(Path(tmp), key=b"x", policy=policy), {}, dry_run=False)
        self.assertEqual((list(c.rows), rep.by_hand, rep.running), (["2"], [], 1))        # the other one is on and counts, although it has not spent yet
        self.assertIn("pause_ad ad:other:tiktok:77", rep.done[0])

    def test_a_campaign_with_several_products_is_a_persons(self):
        """The tagged campaign also sells product 88, and an untagged one also spends on 77: pausing by code would hit a winner or miss the loser."""
        class Client:
            name = "Google"
            sells: dict = {}

            def daily(self, since, until):
                return [(until - dt.timedelta(days=d), "[pb:77]", 25.0) for d in (0, 1, 2)]

            def mixed(self):
                return self.sells

            def running(self):
                return [{"id": "1", "name": "mat [pb:77]"}, {"id": "2", "name": "all products"}]

            def pause(self, rows):
                raise AssertionError("must not be paused by code")
        for sells, by_hand in (({}, False), ({"1": {"77"}}, False), ({"1": {"77", "88"}}, True), ({"1": {"77"}, "2": {"77"}}, True)):
            c = Client()
            c.sells = sells
            ad = LiveWorld(FakeShop(), NoMeta(), self.eco, set(), "2026-01-01", all_orders_scope=True, platforms=[(c, 1.0)]).read().ads
            ad = next(a for a in ad if a.product == "77")
            self.assertEqual((ad.active, ad.by_hand), (True, by_hand), sells)

    def test_what_the_api_does_not_see_is_never_called_paused(self):
        """GMV Max spend from the file, on a platform that is also read by API: its own line, still running after the API has paused everything."""
        today = dt.datetime.now(dt.timezone.utc).date()

        class Client:
            name = "TikTok"

            def daily(self, since, until):
                return []

            def running(self):
                return []

            def pause_all(self):
                return 0
        rows = [(today - dt.timedelta(days=d), "77", 4.0, "tiktok", None) for d in (0, 1)]
        w = LiveWorld(FakeShop(), NoMeta(), self.eco, set(), "2026-01-01", all_orders_scope=True, other_ads=rows, platforms=[(Client(), 1.0)])
        with tempfile.TemporaryDirectory() as tmp:
            g = Guard(Path(tmp), key=b"x", policy=POLICY)
            g.stop("PAUSE ALL")
            rep = loop.run(w, g, {}, dry_run=False)
        self.assertEqual(rep.running, 1)
        self.assertIn("tiktok (file) / 77", rep.by_hand[0])
        self.assertEqual(rep.done, [])

    def test_an_order_far_under_the_price_is_a_loss(self):
        shop = FakeShop()
        s = LiveWorld(shop, FakeMeta("bottle [pb:77]"), {"77": {**self.eco["77"], "approved_price": 1.0}}, set(), "2026-01-01", all_orders_scope=True).read()
        dear = LiveWorld(shop, FakeMeta("bottle [pb:77]"), {"77": {**self.eco["77"], "approved_price": 1000.0}}, set(), "2026-01-01", all_orders_scope=True).read()
        self.assertLess(dear.net_result, s.net_result - 60)
        self.assertIn("far under the approved price", " ".join(dear.problems + dear.remarks))

    def test_repeated_and_mass_costs_are_stated(self):
        g = Guard(Path(tempfile.mkdtemp()), key=b"x", policy=POLICY)
        live = {"read_at": g.clock(), "ads_daily_budget_total": 0, "ads_spent_today": 0, "ads_spent_month": 0, "net_result_total": 0}
        for a, why in ((Action("start_subscription", "app", {"amount": 900, "period": "month"}, 1.0), "equal to the cost"), (Action("start_subscription", "app", {"amount": 9}, 9.0), "period"),
                       (Action("send_marketing_message", "list", {"recipients": 50000}, 0.0), "price_each"), (Action("send_marketing_message", "list", {"recipients": 50000, "price_each": 0.08}, 4000.0), "per-action cap"),
                       (Action("start_subscription", "app", {"amount": 9, "period": "month"}, 9.0), "needs the owner"), (Action("send_marketing_message", "list", {"recipients": 50, "price_each": 0}, 0.0), "needs the owner")):
            with self.subTest(a.params), self.assertRaisesRegex(Refused, why):
                g.check(a, live)

    def test_a_few_disputes_on_few_orders_are_said(self):
        g = Guard(Path(tempfile.mkdtemp()), key=b"x", policy=POLICY)
        w = fake.FakeWorld()
        g.clock, read = w.clock, w.read
        w.advance()

        def seen():
            s = read()
            s.disputes_30d, s.prepaid_orders_30d = 4, 40
            return s
        w.read = seen
        self.assertIn("4 disputes on 40", " ".join(loop.run(w, g, {}, dry_run=True).trips))
        for n, orders, stops in ((10, 99, True), (99, 99, True), (9, 100, False), (12, 9000, False)):
            def many(n=n, orders=orders):
                s = read()
                s.disputes_30d, s.prepaid_orders_30d = n, orders
                return s
            w.read = many
            self.assertEqual(bool(loop.run(w, g, {}, dry_run=True).numbers["stop_causes"]), stops, (n, orders))

    def test_stores_together_have_one_limit(self):
        from playbook.ops import total
        t = dt.datetime(2027, 1, 5, 9, tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            dirs = [str(Path(tmp) / n) for n in "abc"]
            for d, x in zip(dirs, (-400, 150, None)):
                Path(d).mkdir()
                if x is not None:
                    (Path(d) / "last.json").write_text(json.dumps({"read_at": t.isoformat(), "net_result_total": x}))
            r = total.add_up(dirs, 300, clock=lambda: t, policy=POLICY)
            self.assertEqual((r["total_result_usd"], r["room_left_usd"], r["stopped_now"], len(r["silent"])), (-250, 50, [], 1))
            (Path(dirs[1]) / "last.json").write_text('{"read_at"')
            r = total.add_up(dirs, 200, clock=lambda: t, policy=POLICY)
            self.assertEqual(len(r["silent"]), 2)                # one never reported, one cannot be read
            self.assertEqual(r["stopped_now"], dirs)
            g = Guard(Path(dirs[2]), key=b"x", policy=POLICY)
            w = fake.FakeWorld()
            g.clock = w.clock
            w.advance()
            loop.run(w, g, {}, dry_run=False)
            self.assertFalse(any(ad.active for ad in w.ads.values()))

    def test_stop_everything_reaches_the_other_platform(self):
        for broken in (False, True):
            w = fake.FakeWorld(incidents={1: "runaway"}, budget=2.7)
            w.pause_elsewhere = (lambda: 1 / 0) if broken else (lambda: (["pause_ad TikTok: 3 paused, all of them off"], []))
            w.advance()
            with tempfile.TemporaryDirectory() as tmp:
                rep = loop.run(w, Guard(Path(tmp), key=b"x", policy=POLICY, clock=w.clock), {}, dry_run=False)
            self.assertTrue(rep.stopped)
            self.assertIn("could not be paused" if broken else "3 paused", " ".join(rep.trips + rep.done))

    def test_pause_all_is_stronger_than_a_stop_already_there(self):
        from playbook.ops import total
        with tempfile.TemporaryDirectory() as tmp:
            g = Guard(Path(tmp), key=b"x", policy=POLICY)
            g.stop("payout hold")
            g.stop("something else")
            self.assertIn("something else", g.stopped)
            self.assertFalse(g.pause_all)
            g.stop("pause all, owner said so")
            self.assertTrue(g.pause_all)
            self.assertIn("payout hold", g.stopped)
            g.stop("PAUSE ALL again")
            self.assertTrue(g.pause_all)
            (Path(tmp) / "STOP").write_text("payout hold")
            (Path(tmp) / "last.json").write_text(json.dumps({"read_at": g.clock().isoformat(), "net_result_total": -500}))
            self.assertEqual(total.add_up([tmp], 200, policy=POLICY)["stopped_now"], [tmp])
            self.assertIn("PAUSE ALL", g.stopped)

    def test_one_dead_token_does_not_save_the_other_platform(self):
        class Dead:
            def pause_all(self):
                raise RuntimeError("token expired")

        def alive():
            sets = {"s1": "ACTIVE", "s2": "PAUSED"}
            m = FakeMeta("x")
            m.adsets = lambda: [{"id": i, "effective_status": x} for i, x in sets.items()]
            m.set_status = lambda i, x: sets.__setitem__(i, x)
            return m, sets
        Dead.name = "TikTok"
        for flip in (False, True):
            m, sets = alive()
            done, failed = pause_reachable(*((Dead(), m) if flip else (m, Dead())))
            self.assertEqual((len(done), len(failed), sets["s1"]), (1, 1, "PAUSED"))
        # the same through the loop, when reading itself fails
        m, sets = alive()
        w = LiveWorld(FakeShop(), m, self.eco, set(), "2026-01-01", all_orders_scope=True, platforms=[(Dead(), 1.0)])
        with tempfile.TemporaryDirectory() as tmp:
            g = Guard(Path(tmp), key=b"x", policy=POLICY)
            g.stop("PAUSE ALL")
            rep = loop.run(w, g, {}, dry_run=True)
            self.assertEqual(sets["s1"], "ACTIVE")
            rep = loop.run(w, g, {}, dry_run=False)
        self.assertEqual(sets["s1"], "PAUSED")
        self.assertIn("TikTok could not be paused", loop.owner_text(rep, "en"))

    def test_first_days_compare_the_same_days(self):
        """A store of 40 days that starts the loop yesterday: old orders are not profit, old spend is not cost."""
        today = dt.datetime.now(dt.timezone.utc).date()
        m, asked = FakeMeta("bottle [pb:77]"), []
        m.insights = lambda preset="x", level="adset", since=None: asked.append((preset, since)) or [{"adset_id": "s1", "spend": "10"}]
        start = (today - dt.timedelta(days=1)).isoformat()
        s = LiveWorld(FakeShop(), m, self.eco, {"o0"}, start).read()
        self.assertEqual((s.store_orders, s.ads[0].orders_total, s.ads[0].orders_recent), (1, 1, 1))
        self.assertAlmostEqual(s.net_result, 14 - 0.05 * (14 + 18) - 10)        # 10% back, 5% planned: the rest costs contribution and goods
        self.assertEqual(dict(asked)["last_7d"], start)
        if today.day > 2:
            self.assertAlmostEqual(s.net_result_month, s.net_result)

    def test_other_platforms_are_judged_and_handed_to_a_person(self):
        today = dt.datetime.now(dt.timezone.utc).date()
        rows = [(today - dt.timedelta(days=d), "77", 25.0, "google", 0) for d in (1, 2, 3)]
        w = LiveWorld(FakeShop(), NoMeta(), self.eco, set(), "2026-01-01", other_ads=rows, all_orders_scope=True)
        ad = w.read().ads[0]
        self.assertEqual((ad.id, ad.by_hand, ad.daily_budget, ad.orders_total, ad.spend_total), ("other:google:77", True, 25.0, 0, 75.0))
        policy = {**POLICY, "caps_usd": {**POLICY["caps_usd"], "ads_per_day": 100, "ads_per_month": 9999, "total_loss_limit": 9999, "month_loss_limit": 9999}}
        with tempfile.TemporaryDirectory() as tmp:
            g = Guard(Path(tmp), key=b"x", policy=policy)
            rep = loop.run(w, g, {}, dry_run=False)
            self.assertIn("google / 77", " ".join(rep.by_hand))
            self.assertIsNone(g.stopped)
            self.assertEqual(rep.running, 1)
            self.assertIn("Do this by hand", loop.owner_text(rep, "en"))
        # its own order count leaves the rest to Meta
        s = LiveWorld(FakeShop(), FakeMeta("bottle [pb:77]"), self.eco, set(), "2026-01-01", other_ads=[(*r[:4], 0) for r in rows], all_orders_scope=True).read()
        self.assertEqual([a.orders_total for a in s.ads], [3, 0])

    def test_raise_counts_the_other_platforms_spend(self):
        today = dt.datetime.now(dt.timezone.utc).date()
        rows = [(today - dt.timedelta(days=1), "77", 90.0, "google", 0)]
        s = LiveWorld(FakeShop(), FakeMeta("bottle [pb:77]"), self.eco, set(), "2026-01-01", other_ads=rows, all_orders_scope=True).read()
        self.assertEqual(sum(a.daily_budget for a in s.ads if a.active), 94.0)

    def test_processed_ids_as_digits(self):
        w = LiveWorld(FakeShop(), FakeMeta("x"), self.eco, {"123", "gid://shopify/Order/5"}, "2026-01-01", all_orders_scope=True)
        self.assertEqual(w.processed, {"gid://shopify/Order/123", "gid://shopify/Order/5"})

    def test_a_new_break_even_does_not_rewrite_old_orders(self):
        week = (dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=7)).isoformat()
        eco = {"77": {**self.eco["77"], "breakeven_cpa": 10.0, "breakeven_from": [["2025-01-01", 14.0], [week, 10.0]]}}
        s = LiveWorld(FakeShop(), FakeMeta("bottle [pb:77]"), eco, set(), "2026-01-01", all_orders_scope=True).read()
        self.assertAlmostEqual(s.net_result, 2 * 10 + 14 - 60)

    def test_owner_reads_their_language_and_money(self):
        rep = loop.Report(asks=[{"kind": "raise_budget", "target": "ad:1", "cost_usd": 10.0, "reason": "x", "undo": "y", "id": "z"}])
        self.assertIn("10.00 دولار (38 SAR)", loop.owner_text(rep, "ar", currency=("SAR", 3.75)))
        for lang in ("de", "tr", "en", "ar", "ar-EG", "ar-SA", "xx"):
            self.assertIn("z", loop.owner_text(rep, lang))
        self.assertEqual({frozenset(v) for v in loop.WORDS.values()}.__len__(), 1)


if __name__ == "__main__":
    unittest.main()
