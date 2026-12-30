import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from playbook.ops import fake, loop
from playbook.ops.guard import Action, Guard, Refused
from playbook.ops.live import LiveWorld
from playbook.ops.meta import Meta, MetaError
from playbook.ops.shopify import Shopify, ShopifyError


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.t = dt.datetime(2027, 1, 5, 9, tzinfo=dt.timezone.utc)
        self.g = Guard(Path(self.tmp.name), key=b"owner", clock=lambda: self.t)
        self.live = {"read_at": self.t, "ads_daily_budget_total": 8, "ads_spent_today": 3, "ads_spent_month": 40, "net_result_total": -20}
        self.raise_ = Action("raise_budget", "ad:1", {"to": 6}, 2, "winner", "back to 4")

    def refused(self, a, text, live=None):
        with self.assertRaisesRegex(Refused, text):
            self.g.execute(a, lambda: self.fail("the write ran"), live=self.live if live is None else live, dry_run=False)

    def test_spending_waits_for_a_signature_and_runs_once(self):
        self.refused(self.raise_, "needs the owner")
        self.g.approve(self.raise_.id)
        ran = []
        self.g.execute(self.raise_, lambda: ran.append(1), lambda: True, self.live, dry_run=False)
        self.assertEqual(ran, [1])
        self.refused(self.raise_, "already ran today")
        self.t += dt.timedelta(days=1)
        self.live["read_at"] = self.t
        self.refused(self.raise_, "needs the owner")            # yesterday's approval is used up

    def test_changed_action_needs_a_new_signature(self):
        self.refused(self.raise_, "needs the owner")
        self.g.approve(self.raise_.id)
        self.refused(Action("raise_budget", "ad:1", {"to": 7}, 3), "needs the owner")

    def test_forged_and_expired_approvals(self):
        self.refused(self.raise_, "needs the owner")
        agent = Guard(Path(self.tmp.name), key=b"guess", clock=lambda: self.t)
        agent.approve(self.raise_.id)
        self.refused(self.raise_, "signature does not match")
        self.g.approve(self.raise_.id)
        self.t += dt.timedelta(hours=25)
        self.live["read_at"] = self.t
        self.refused(self.raise_, "needs the owner")

    def test_no_key_means_no_spending(self):
        with self.assertRaisesRegex(Refused, "no owner key"):
            g = Guard(Path(self.tmp.name), key=b"", clock=lambda: self.t)
            g.request(self.raise_)
            g.approve(self.raise_.id)

    def test_caps(self):
        self.refused(Action("raise_budget", "ad:1", {"to": 20}, 9), "platform overspend")
        self.refused(Action("place_supplier_order", "s:1", {}, 101), "per-action cap")
        self.refused(Action("activate_ad", "ad:1", {}, 0), "must state")
        self.refused(self.raise_, "hours old", {**self.live, "read_at": self.t - dt.timedelta(hours=2)})
        self.refused(self.raise_, "loss limit", {**self.live, "net_result_total": -300})
        self.refused(self.raise_, "monthly", {**self.live, "ads_spent_month": 299})

    def test_never_and_unknown(self):
        self.refused(Action("change_payout_account", "shop", {}), "never done")
        self.refused(Action("teleport", "shop", {}), "unknown action")

    def test_mandate_limits(self):
        self.g.mandate("place_supplier_order", 60, 100, 7)
        for i, ok in ((1, True), (2, False)):
            a = Action("place_supplier_order", f"order:{i}", {}, 40)
            if ok:
                self.g.execute(a, lambda: None, live=self.live, dry_run=False)
            else:
                self.refused(a, "needs the owner")              # 80 a day is over the signed 60
        self.t += dt.timedelta(days=1)
        self.live["read_at"] = self.t
        self.g.execute(Action("place_supplier_order", "order:3", {}, 40), lambda: None, live=self.live, dry_run=False)
        self.t += dt.timedelta(days=1)
        self.live["read_at"] = self.t
        self.refused(Action("place_supplier_order", "order:4", {}, 40), "needs the owner")      # 120 is over the total
        with self.assertRaises(Refused):
            self.g.mandate("change_price", 1, 1, 1)
        with self.assertRaises(Refused):
            self.g.mandate("refund", 1, 1, 30)

    def test_stop_switch_leaves_only_the_safe_side(self):
        self.g.stop("test")
        self.refused(Action("create_draft_product", "p", {}), "stop switch")
        self.g.execute(Action("pause_ad", "ad:1", {}), lambda: None, lambda: True, dry_run=False)

    def test_write_that_does_not_read_back_stops_everything(self):
        with self.assertRaisesRegex(Refused, "read back"):
            self.g.execute(Action("lower_budget", "ad:1", {"to": 2}), lambda: None, lambda: False, dry_run=False)
        self.assertTrue(self.g.stopped)

    def test_failed_write_is_logged_as_unknown(self):
        def boom():
            raise TimeoutError
        with self.assertRaises(TimeoutError):
            self.g.execute(Action("lower_budget", "ad:1", {"to": 2}), boom, dry_run=False)
        self.assertEqual([e["event"] for e in self.g.entries()], ["start", "unknown"])

    def test_ledger_tampering_is_seen(self):
        for i in range(3):
            self.g.log("note", n=i)
        lines = self.g.ledger.read_text().splitlines()
        lines[1] = lines[1].replace('"n": 1', '"n": 9')
        self.g.ledger.write_text("\n".join(lines) + "\n")
        with self.assertRaisesRegex(Refused, "line 2"):
            self.g.entries()

    def test_dry_run_is_the_default(self):
        self.g.execute(Action("pause_ad", "ad:1", {}), lambda: self.fail("wrote"))


class LoopTest(unittest.TestCase):
    def test_incidents(self):
        def day5(kind):
            r = fake.rehearse(8, 3, {5: kind})
            return r, r["days"][4]
        r, d = day5("runaway")
        self.assertTrue(d["stopped"] and "ad spend" in d["trips"][0] and d["budget"] == 0)
        self.assertEqual(r["days"][-1]["budget"], 0)            # nothing restarts by itself
        self.assertIn("price of", day5("wrong_price")[1]["trips"][0])
        self.assertTrue(any("stock covers" in x for x in day5("stockout")[1]["done"]))
        self.assertTrue(any("unpublish_product" in x for x in day5("refunds")[1]["done"]))
        self.assertIn("hours old", day5("stale")[1]["trips"][0])
        w = fake.rehearse(8, 3, {n: "lost_webhook" for n in range(1, 9)})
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
            g = Guard(Path(tmp), key=b"x", clock=w.clock)
            rep = loop.run(w, g, {}, dry_run=False)
            self.assertTrue(g.stopped)
        self.assertEqual([a.active for a in w.ads.values()], [True, False, False, False])
        self.assertTrue(any("could NOT be paused" in t for t in rep.trips))

    def test_wrong_price_leaves_the_shelf(self):
        d = fake.rehearse(8, 3, {5: "wrong_price"})["days"][4]
        self.assertTrue(any("unpublish_product" in x for x in d["done"]))

    def test_untracked_stock_is_not_a_stockout(self):
        w = fake.FakeWorld(3)
        w.advance()
        for p in w.products.values():
            p.stock, p.sells_per_day = float("inf"), 5
        with tempfile.TemporaryDirectory() as tmp:
            rep = loop.run(w, Guard(Path(tmp), key=b"x", clock=w.clock), {}, dry_run=False)
        self.assertFalse(any("stock" in x for x in rep.done))

    def test_budget_never_passes_the_cap_even_with_an_owner_who_signs_everything(self):
        for seed in range(25):
            r = fake.rehearse(40, seed, auto_approve=True)
            self.assertFalse(r["stopped"] and "cap" in r["stopped"], r["stopped"])
            for d in r["days"]:
                self.assertLessEqual(d["budget"] * 1.25, 20.01)

    def test_loss_limit_holds(self):
        policy = Guard(Path(tempfile.mkdtemp()), key=b"x").policy
        policy = {**policy, "caps_usd": {**policy["caps_usd"], "total_loss_limit": 60}}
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

    def insights(self, preset="last_3d", level="adset"):
        return [{"adset_id": "s1", "spend": {"today": "1", "yesterday": "4", "last_7d": "20", "this_month": "25", "maximum": "60"}[preset]}]


class LiveTest(unittest.TestCase):
    eco = {"77": {"landed_cost": 18.0, "breakeven_cpa": 14.0, "median_cpa": 20.0}}

    def test_snapshot(self):
        s = LiveWorld(FakeShop(), FakeMeta("bottle [pb:77]"), self.eco, {"o0", "o1"}, "2026-01-01", all_orders_scope=True, manual={"disputes_30d": 1}).read()
        ad, p = s.ads[0], s.products[0]
        self.assertEqual((ad.daily_budget, ad.orders_recent, ad.orders_total, ad.spend_total), (4.0, 2, 3, 60.0))
        self.assertEqual((p.price, p.stock, p.orders_30d, p.refunds_30d), (39.0, 20, 2, 1))
        self.assertEqual((s.store_orders, s.processed_orders, s.spend_month, s.net_result), (3, 2, 25.0, 3 * 14 - 60))

    def test_untracked_stock_and_old_store(self):
        shop = FakeShop()
        real = shop.product
        shop.product = lambda gid: {"status": "ACTIVE", "variants": {"nodes": [{**v, "inventoryQuantity": 0, "inventoryItem": {"tracked": False}} for v in real(gid)["variants"]["nodes"]]}}
        s = LiveWorld(shop, FakeMeta("bottle [pb:77]"), self.eco, set(), "2026-01-01", all_orders_scope=True).read()
        self.assertEqual(s.products[0].stock, float("inf"))
        with self.assertRaisesRegex(ValueError, "60 days"):
            LiveWorld(shop, FakeMeta("x"), self.eco, set(), "2026-01-01")

    def test_untagged_active_ad_set_stops_the_read(self):
        with self.assertRaisesRegex(RuntimeError, "no product tag"):
            LiveWorld(FakeShop(), FakeMeta("mystery"), self.eco, set(), "2026-01-01", all_orders_scope=True).read()


if __name__ == "__main__":
    unittest.main()
