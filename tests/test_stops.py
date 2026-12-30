"""Ads somebody starts while a stop is on, the way back from a broken log of approvals, and partial refunds in the practice store."""
import datetime as dt
import hashlib
import tempfile
import unittest
from pathlib import Path

from playbook.ops import handoff, practice
from playbook.ops.guard import Action, Guard, Refused
from playbook.ops.words import say
from tests.practice_store import Store
from tests.test_ops import POLICY

PRICE_STOP = "price of 8000000001 is 4.90 but the approved price is 49.00"


class StartedDuringAStop(Store):
    def start(self, why):
        self.ops("stop", why)
        with self.world() as p:
            for a in p.w["ads"].values():
                a["active"] = True
            p.w["ads"]["130009"] = {"on": "meta", "product": None, "budget": 3.0, "active": True, "name": "New idea"}

    def test_paused_on_every_platform_and_said(self):
        for why in (PRICE_STOP, "total loss -301.00 USD reached the limit", "ad spend 90.00 USD in a day against a cap of 20", "PAUSE ALL: 2 runs in a row could not read the numbers"):
            with self.subTest(why):
                self.again()
                self.start(why)
                dry, _ = self.day("dry")
                self.assertGreaterEqual(len(self.on()), 6)
                owner, _ = self.day()
                self.assertEqual(self.on(), [] if "PAUSE" in why else ["130009"])       # without a tag nobody knows whose it is: named every day
                if "PAUSE" not in why:
                    self.assertIn("somebody started it while everything is stopped", dry)
                    self.assertEqual(owner.count("somebody started it while everything is stopped"), 5)
                    self.assertIn("130009", owner.replace("New idea", "130009"))

    def test_another_cause_leaves_them_running(self):
        self.start("owner says wait")
        self.day()
        self.assertGreater(len(self.on()), 1)

    def test_blind_during_such_a_stop(self):
        self.start(PRICE_STOP)
        with self.world() as p:
            p.w["broken"] = ["shopify"]
        self.day()          # the first blind run already
        self.assertEqual(self.on(), [])

    def test_in_the_owners_language(self):
        for lang, x in (("ar-EG", "حد شغّله والإيقاف لسه موجود"), ("de", "obwohl alles gestoppt ist"), ("tr", "her şey durdurulmuşken")):
            self.assertIn(x, say("somebody started it while everything is stopped", lang))


class Repair(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = dt.datetime(2027, 1, 5, 9, tzinfo=dt.timezone.utc)
        self.g = Guard(Path(tmp.name), key=b"owner", policy=POLICY, clock=lambda: self.t)
        self.live = {"read_at": self.t, "ads_daily_budget_total": 6, "ads_spent_today": 3, "ads_spent_month": 40, "net_result_total": -20}
        self.raise_ = Action("raise_budget", "ad:1", {"from": 2, "to": 4}, 2, "winner", "back to 2")

    def refused(self, a, text):
        with self.assertRaisesRegex(Refused, text):
            self.g.execute(a, lambda p: self.fail("the write ran"), live=self.live, dry_run=False, current=lambda: a.params["from"])

    def damage(self, n, how=lambda x: x.replace('"', "'", 3)):
        lines = self.g.ledger.read_text(encoding="utf-8").split("\n")
        lines[n] = how(lines[n])
        self.g.ledger.write_text("\n".join(lines), encoding="utf-8")

    def refund(self, order="7", usd=5.0):
        return Action("refund", f"order:{order}", {"order": order, "amount": usd}, usd, "broken")

    def pay(self, a):
        self.g.approve(self.ask(a))
        self.g.execute(a, lambda p: None, None, self.live, dry_run=False)

    def ask(self, a):
        with self.assertRaisesRegex(Refused, "needs the owner"):
            self.g.check(a, self.live)
        return a.id

    def lift(self):
        (self.g.state / "STOP").unlink()

    def test_an_intact_log_is_left_alone(self):
        self.g.log("run")
        raw = self.g.ledger.read_bytes()
        with self.assertRaisesRegex(Refused, "intact"):
            self.g.repair_log()
        self.assertEqual((raw, self.g.stopped), (self.g.ledger.read_bytes(), None))

    def test_what_was_paid_stays_paid(self):
        self.pay(self.refund())
        self.g.approve(self.ask(self.raise_))       # signed and not used
        self.g.mandate("raise_budget", 10, 100, 7)
        self.g.log("run")
        self.damage(0)          # the request of the refund: before every line of today
        old = self.g.ledger.read_bytes()
        with self.assertRaisesRegex(Refused, "ops log repair"):
            self.g.entries()
        e = self.g.repair_log()
        self.assertEqual((e["event"], e["old_sha256"], (self.g.state / e["old_file"]).read_bytes()), ("repair", hashlib.sha256(old).hexdigest(), old))
        self.assertEqual(self.g.entries()[0]["why"], "audit log unreadable at line 1")
        self.assertIn("log of approvals was damaged", self.g.stopped)
        self.refused(self.raise_, "stop switch")
        with self.assertRaisesRegex(Refused, "already ran"):
            self.g.check(self.refund(), self.live)
        self.lift()
        self.refused(self.raise_, "today's caps")
        self.t += dt.timedelta(days=1)
        self.live["read_at"] = self.t
        self.refused(self.raise_, "this month's caps")
        self.t += dt.timedelta(days=31)
        self.live["read_at"] = self.t
        self.refused(self.raise_, "needs the owner")            # neither the approval nor the mandate from before
        with self.assertRaisesRegex(Refused, "already ran"):
            self.g.check(self.refund(), self.live)
        self.assertEqual(self.g.open_writes(), [])      # done lines found their start again

    def test_an_order_in_a_damaged_line_is_not_paid_again(self):
        self.pay(self.refund())
        for n in (2, 3):        # start and done
            self.damage(n)
        self.g.repair_log()
        with self.assertRaisesRegex(Refused, "stands in a damaged line"):
            self.g.check(self.refund("#7"), self.live)
        self.ask(self.refund("8"))          # another one is owed as ever, on a signature

    def test_an_old_gap_costs_today_nothing(self):
        self.t -= dt.timedelta(days=20)
        self.g.log("run")
        self.g.log("run")
        self.t += dt.timedelta(days=20)
        self.g.log("run")
        self.damage(0)
        e = self.g.repair_log()
        self.assertEqual((e["day_used_up"], e["month_used_up"], e["gaps"], e["kept_lines"]), ("", "", 1, 2))
        self.lift()
        self.refused(self.raise_, "needs the owner")

    def test_lost_ends_and_a_lost_file(self):
        for how in (lambda f: f.write_bytes(b"".join(f.read_bytes().splitlines(True)[:1])), lambda f: f.unlink(), lambda f: f.write_bytes(b"\x89PNG\xff\xfe\n"),
                    lambda f: (f.parent / "ledger.head").write_text("{"), lambda f: f.write_bytes(b"".join(f.read_bytes().splitlines(True)[1:]))):
            for _ in range(3):
                self.g.log("run")
            how(self.g.ledger)
            e = self.g.repair_log()
            self.assertEqual((e["day_used_up"], e["month_used_up"]), ("2027-01-05", "2027-01"))
            self.assertEqual(self.g.entries()[-1]["event"], "stop")
            self.lift()
            self.refused(self.raise_, "today's caps")
            self.t += dt.timedelta(seconds=1)

    def test_goods_of_today_count_as_bought(self):
        self.g.log("handed", file="a.csv", orders=1, goods_usd=5.0, ids=["1"])
        self.g.log("run")
        self.damage(1)
        self.g.repair_log()
        self.assertEqual((handoff.today(self.g), handoff.gone_out(self.g)), (POLICY["caps_usd"]["supplier_per_day"], {"1": "a.csv"}))

    def test_in_the_owners_language(self):
        self.g.log("run")
        self.damage(0)
        self.g.repair_log()
        for lang in ("ar-EG", "de", "tr"):
            for x in (self.g.stopped, "lines of the log were lost today: today's caps count as used up", "lines of the log were lost this month: this month's caps count as used up"):
                self.assertNotRegex(say(x, lang), r"\b(the|was|lines|caps)\b")


class RepairInTheStore(Store):
    def test_from_the_damage_to_the_signed_restart(self):
        self.day()
        i = practice.Practice(self.dir).w["orders"][0]["id"]
        self.signed("refund", f"{i},5.00", "scratch")
        f = self.dir / "ops" / "ledger.jsonl"
        raw = f.read_bytes().split(b"\n")
        raw[1] = raw[1].replace(b'"', b"'", 2)
        f.write_bytes(b"\n".join(raw))
        self.assertIn("ops log repair", self.ops("log"))
        out = self.ops("log", "repair")
        self.assertIn("The store is stopped", out)
        self.assertIn("caps count as used up", out)
        self.assertIn("intact", self.ops("log", "repair"))
        self.assertRegex(self.ops("refund", f"{i},5.00", "again"), "already ran|gave money back|damaged line")
        self.assertIn("the log of approvals was damaged", self.day()[0])
        code = self.ops("restart")
        self.assertIn("the stop is lifted", self.ops("accept", practice.Practice(self.dir).owner_signs(code.split("page: ")[1].split()[0])))
        self.assertIn("log intact, stop switch: off", self.ops("log"))


class PartOfTheMoney(Store):
    def test_every_answer_says_partially(self):
        with self.world() as p:
            for o in p.w["orders"]:
                o["fraud"], o["tags"], o["address_fixed"] = False, ["checked"], True
            a, b, c = p.w["orders"][:3]
            a["refunded"], b["refunded"] = 5.0, b["total"]
            for o in (a, b):
                o["changed"] = p.clock().date().isoformat()
        from playbook import __main__ as cli
        cli.STATE = self.state
        cli._practice("live")
        shop = cli._shop()
        want = {a["id"]: "PARTIALLY_REFUNDED", b["id"]: "REFUNDED", c["id"]: "PAID"}
        for i, status in want.items():
            self.assertEqual((shop.to_ship(f"gid://shopify/Order/{i}")["displayFinancialStatus"], shop.find_order(i)["displayFinancialStatus"]), (status, status))
        (self.dir / "tracking.csv").write_text(f"order,company,number\n{a['id']},DHL,PRAC1234567\n{b['id']},DHL,PRAC7654321\n", encoding="utf-8")
        out = self.ops("track")         # the rest of a partly refunded order is owed its parcel number
        self.assertIn("1 orders got", out)
        self.assertRegex(out, "was cancelled or refunded: stop the parcel")
