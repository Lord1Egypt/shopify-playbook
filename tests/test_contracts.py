"""The clients against the platforms' published documentation: what we send must match, what they answer must be read right.

tests/contracts/<platform>/*.json: request and answer with source page. "origin" says whether the answer is the page's own sample or built from its schema.
"""
import datetime as dt
import json
import unittest
from unittest import mock
import urllib.parse
from pathlib import Path

from playbook import ROOT
from playbook.ops.google import GoogleAds, GoogleAdsError, service_account_token
from playbook.ops.live import LiveWorld, NoMeta
from playbook.ops.meta import HOURLY_BUDGET_LIMIT, Meta, MetaError
from playbook.ops.shopify import API_VERSION, Shopify, ShopifyError
from playbook.ops.tiktok import TikTok, TikTokError

UTC = dt.timezone.utc


def contract(name: str) -> dict:
    return json.loads((ROOT / "tests" / "contracts" / f"{name}.json").read_text(encoding="utf-8"))


class Net:
    """Plays back answers in order and records the calls. An answer: body, or (status, body), or (status, headers, body)."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, method, url, headers, body, timeout=30):
        self.calls.append({"method": method, "url": url, "headers": headers, "body": body})
        a = self.answers.pop(0)
        status, head, data = a if isinstance(a, tuple) and len(a) == 3 else (a[0], {}, a[1]) if isinstance(a, tuple) else (200, {}, a)
        return status, head, data if isinstance(data, bytes) else json.dumps(data).encode()


def words(q: str) -> str:
    return " ".join(q.split())


class ShopifyContract(unittest.TestCase):
    def shop(self, *answers, token=None):
        self.net, self.slept = Net(token or contract("shopify/token")["response"], *answers), []
        return Shopify("x.myshopify.com", "id", "secret", transport=self.net, sleep=self.slept.append, clock=lambda: 0)

    def test_token(self):
        c = contract("shopify/token")
        s = self.shop()
        self.assertEqual(s.token(), c["response"]["access_token"])
        call = self.net.calls[0]
        self.assertEqual(call["url"], "https://x.myshopify.com" + c["request"]["path"])
        self.assertEqual(call["headers"], c["request"]["headers"])
        self.assertEqual(set(urllib.parse.parse_qs(call["body"].decode())), set(c["request"]["body_form"]))
        self.assertEqual(s.scopes, {"read_products"})

    def test_token_reasons(self):
        s = self.shop(token=(400, b'{"error":"shop_not_permitted"}'))
        with self.assertRaisesRegex(ShopifyError, "same organization") as e:
            s.token()
        self.assertNotIn("secret", str(e.exception))

    def test_queries_only_ask_for_documented_fields(self):
        """Every word of our query is a word of a contract request for the same object."""
        s = self.shop(contract("shopify/client_orders_since")["response"], contract("shopify/client_product")["response"], contract("shopify/shop_info")["response"],
                      contract("shopify/disputes")["response"], contract("shopify/payouts")["response"])
        list(s.orders_since("2026-05-01")), s.product("gid://shopify/Product/77"), s.info(), s.disputes(), s.payouts()
        import re
        known = {"reverse"}     # documented argument of both connections
        for f in (ROOT / "tests/contracts/shopify").glob("*.json"):
            known |= set(re.findall(r"[A-Za-z]+", json.dumps(json.loads(f.read_text())["request"])))
        for call in self.net.calls[1:]:
            self.assertIn(f"/admin/api/{API_VERSION}/graphql.json", call["url"])
            q = json.loads(call["body"])["query"]
            self.assertLessEqual(set(re.findall(r"[A-Za-z]+", q)), known)

    def test_writes_match(self):
        for name, run in (("client_set_status", lambda s, v: s.set_status(v["product"]["id"], v["product"]["status"])),
                          ("client_set_prices", lambda s, v: s.set_prices(v["productId"], {x["id"]: x["price"] for x in v["variants"]}))):
            c = contract(f"shopify/{name}")
            s = self.shop(c["response"])
            v = c["request"]["body"]["variables"]
            run(s, v)
            sent = json.loads(self.net.calls[1]["body"])
            self.assertEqual((words(sent["query"]), sent["variables"]), (words(c["request"]["body"]["query"]), v))

    def test_launch_calls_match(self):
        """What a launch and a parcel number send, variable for variable, and what is read out of the answer."""
        runs = {"client_create_draft": (lambda s, v: s.create_draft({k: x for k, x in v["productSet"].items() if k != "status"}), lambda r: r["status"] == "DRAFT"),
                "client_find_by_tag": (lambda s, v: s.find_by_tag("pb-launch-fixture"), lambda r: len(r) == 1),
                "client_page": (lambda s, v: s.page(v["id"], v["publicationId"]), lambda r: r["publishedOnPublication"] and r["handle"] == "fixture-mat"),
                "client_locations": (lambda s, v: s.location(), lambda r: r == "gid://shopify/Location/1"),
                "client_publications": (lambda s, v: s.online_store(), lambda r: r == "gid://shopify/Publication/244171671"),
                "client_publish": (lambda s, v: s.publish(v["id"], v["publicationId"]), lambda r: r["publishedOnPublication"]),
                "client_to_ship": (lambda s, v: s.to_ship(v["id"]), lambda r: r["name"] == "#1007"),
                "client_open_orders": (lambda s, v: s.open_orders(), lambda r: r[0]["shippingAddress"]["city"] == "Berlin"),
                "client_find_order": (lambda s, v: s.find_order("#1007"), lambda r: r["fulfillments"][0]["trackingInfo"][0]["company"] == "DHL"),
                "client_personal": (lambda s, v: s.personal(), lambda r: r is True),
                "client_refund_quote": (lambda s, v: s.refund_quote(v["id"]), lambda r: r["suggestedRefund"]["maximumRefundableSet"]["shopMoney"]["amount"] == "40.0"),
                "client_refund": (lambda s, v: s.refund(v["input"], v["key"]), lambda r: r["id"].endswith("/2")),
                "client_fulfil": (lambda s, v: s.fulfil(v["fulfillment"]["lineItemsByFulfillmentOrder"][0]["fulfillmentOrderId"], *(v["fulfillment"]["trackingInfo"][k] for k in ("company", "number", "url")), True),
                                  lambda r: r["status"] == "SUCCESS")}
        for name, (run, ok) in runs.items():
            c = contract(f"shopify/{name}")
            s = self.shop(c["response"])
            v = c["request"]["body"]["variables"]
            self.assertTrue(ok(run(s, v)), name)
            sent = json.loads(self.net.calls[1]["body"])
            self.assertEqual((words(sent["query"]), sent["variables"]), (words(c["request"]["body"]["query"]), v))
        two = {"data": {"locations": {"nodes": [{"id": "1", "name": "a", "isActive": True}, {"id": "2", "name": "b", "isActive": True}]}}}
        self.assertIsNone(self.shop(two).location())        # a person says where

    def test_a_filter_that_is_ignored_is_an_error(self):
        with self.assertRaisesRegex(ShopifyError, "filter was ignored"):
            self.shop(contract("shopify/error_search_warning")["response"]).gql("query { x }")

    def test_protected_data_is_loud(self):
        with self.assertRaisesRegex(ShopifyError, "not approved to access"):
            self.shop(contract("shopify/error_protected_data")["response"]).gql("query { x }")

    def test_html_error_page(self):
        s = self.shop((502, b"<html>bad gateway</html>"), (200, b"<html>"), {"data": {"ok": 1}})
        self.assertEqual(s.gql("query { x }"), {"ok": 1})
        with self.assertRaisesRegex(ShopifyError, "read the target back"):
            self.shop((502, b"<html>")).gql("mutation { x }")

    def test_orders_become_a_result(self):
        """The seven documented cases: paid, half refunded, returned, voided, expired, deleted variant, test order."""
        c = contract("shopify/client_orders_since")["response"]
        s = self.shop(c, contract("shopify/client_product")["response"], token={**contract("shopify/token")["response"], "scope": "read_products,read_all_orders"})
        s.token()
        eco = {"77": {"landed_cost": 8.0, "breakeven_cpa": 10.0, "median_cpa": 20.0, "approved_price": 39.0, "planned_refunds": 0.0}}
        now = dt.datetime(2026, 5, 9, 12, tzinfo=UTC)
        w = LiveWorld(s, NoMeta(), eco, set(), "2026-05-01", all_orders_scope=True, store={"cash_on_delivery": True}, clock=lambda: now)
        snap = w.read()
        nodes = c["data"]["orders"]["nodes"]
        sold = [n for n in nodes if not n["test"] and n["displayFinancialStatus"] not in ("VOIDED", "EXPIRED")]
        self.assertEqual(snap.store_orders, len(sold))
        with_product = [n for n in sold if any((x.get("variant") or {}).get("product") or x.get("product") for x in n["lineItems"]["nodes"])]
        gone = [max(float(n["totalRefundedSet"]["shopMoney"]["amount"]), float(n["originalTotalPriceSet"]["shopMoney"]["amount"]) - float(n["currentTotalPriceSet"]["shopMoney"]["amount"]))
                / float(n["originalTotalPriceSet"]["shopMoney"]["amount"]) for n in with_product]
        self.assertAlmostEqual(snap.net_result, 10 * len(with_product) - 18 * sum(gone))
        self.assertTrue(snap.products[0].active)            # UNLISTED still sells
        self.assertEqual(snap.products[0].stock, 20)        # the untracked variant does not make the stock endless

    def test_deleted_product_does_not_blind_the_loop(self):
        none = {"data": {"orders": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}
        s = self.shop(none, contract("shopify/client_product_deleted")["response"])
        eco = {"77": {"landed_cost": 8.0, "breakeven_cpa": 10.0, "median_cpa": 20.0, "approved_price": 39.0}}
        self.assertFalse(LiveWorld(s, NoMeta(), eco, set(), "2026-12-01", clock=lambda: dt.datetime(2026, 12, 9, tzinfo=UTC)).read().products[0].active)

    def test_disputes_and_payouts_feed_the_trips(self):
        d, p = contract("shopify/disputes")["response"], contract("shopify/payouts")["response"]
        nodes = [e["node"] for e in d["data"]["shopifyPaymentsAccount"]["disputes"]["edges"]]
        s = self.shop(d, p, token={**contract("shopify/token")["response"], "scope": "read_shopify_payments_accounts,read_shopify_payments_disputes,read_shopify_payments_payouts"})
        s.token()
        w = LiveWorld(s, NoMeta(), {}, set(), "2026-09-01")
        got = w._processor(dt.date(2026, 9, 12), {}, {})
        self.assertEqual(got["disputes_30d"], sum(n["type"] == "CHARGEBACK" for n in nodes))
        self.assertEqual(got["payout_days_late"], 0)            # payouts of the sample are from August
        late = self.shop(p, token={**contract("shopify/token")["response"], "scope": "read_shopify_payments_accounts,read_shopify_payments_payouts"})
        late.token()
        self.assertGreater(LiveWorld(late, NoMeta(), {}, set(), "2026-08-01")._processor(dt.date(2026, 8, 13), {}, {})["payout_days_late"], 2)

    def test_disputes_are_asked_by_day_not_by_id(self):
        """From January 2027 a new dispute may carry a lower id than an old one."""
        s = self.shop(contract("shopify/disputes")["response"])
        s.clock = lambda: dt.datetime(2027, 1, 30, tzinfo=UTC).timestamp()
        self.assertEqual(len(s.disputes()), len(contract("shopify/disputes")["response"]["data"]["shopifyPaymentsAccount"]["disputes"]["edges"]))
        self.assertEqual(json.loads(self.net.calls[-1]["body"])["variables"], {"q": "initiated_at:>='2026-10-02'"})

    def test_nothing_that_2027_01_removes_is_used(self):
        code = "".join(f.read_text(encoding="utf-8") for f in (ROOT / "playbook" / "ops").glob("*.py"))
        for gone in ("automaticDiscounts", "DiscountAutomaticConnection", "marketCurrencySettingsUpdate", "MetaobjectAdminAccess", "metafieldInteger"):       # F:shopify.api.2027-01.stable
            self.assertNotIn(gone, code)

    def test_no_right_to_the_payments_account_does_not_blind_the_loop(self):
        none = {"data": {"orders": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}
        s = self.shop(none, token={**contract("shopify/token")["response"], "scope": "read_orders,read_shopify_payments_disputes"})
        s.token()
        seen = LiveWorld(s, NoMeta(), {}, set(), "2026-12-01", clock=lambda: dt.datetime(2026, 12, 9, tzinfo=UTC)).read()
        self.assertTrue(any("read_shopify_payments_accounts" in p for p in seen.problems))

    def test_no_query_asks_for_the_customer_object(self):
        """It needs read_customers, a right nobody was told to grant: every reply would have failed."""
        import inspect
        self.assertNotRegex(inspect.getsource(Shopify), r"customer \{")

    def test_store_name_as_people_paste_it(self):
        from playbook.ops.shopify import permanent
        for x in ("my-store", "https://my-store.myshopify.com/", "my-store.myshopify.com/admin", "https://admin.shopify.com/store/my-store/settings/apps", '"my-store.myshopify.com" '):
            self.assertEqual(permanent(x), "my-store.myshopify.com")
        self.assertEqual(permanent("shop.example.com"), "shop.example.com")     # refused by the client, in its own words

    def test_a_machine_without_time_zones_says_so(self):
        import zoneinfo
        info = {"currency": "USD", "timezone_name": "Africa/Cairo"}
        with mock.patch.object(zoneinfo, "ZoneInfo", side_effect=zoneinfo.ZoneInfoNotFoundError("x")):
            w = LiveWorld(self.shop(), mock.Mock(account_info=lambda: info), {}, set(), "2026-12-01")
        self.assertIn("tzdata", w.trouble[0])


class MetaContract(unittest.TestCase):
    def meta(self, *answers):
        self.net, self.slept = Net(*answers), []
        return Meta("1", "tok", transport=self.net, sleep=self.slept.append)

    def test_lists_and_fields(self):
        c = contract("meta/adsets_list")
        m = self.meta(c["response"])
        self.assertEqual([s["id"] for s in m.adsets()], [s["id"] for s in c["response"]["data"]])
        url = urllib.parse.urlsplit(self.net.calls[0]["url"])
        self.assertEqual(url.path.split("/")[1], urllib.parse.urlsplit(c["request"]["path"]).path.split("/")[1])         # same API version as documented
        asked = set(urllib.parse.parse_qs(url.query)["fields"][0].split(","))
        self.assertLessEqual(asked, set(c["request"]["params"]["fields"].split(",")))
        self.assertEqual(self.net.calls[0]["headers"]["Authorization"], "Bearer tok")

    def test_insights_reads_every_page(self):
        row = contract("meta/insights_adset_day")["response"]["data"][0]
        first = {"data": [row], "paging": {"cursors": {"after": "A"}, "next": "https://..."}}
        m = self.meta(first, {"data": [{**row, "adset_id": "2"}], "paging": {"cursors": {"after": "B"}}})
        self.assertEqual(len(m.insights("today")), 2)
        self.assertIn("after=A", self.net.calls[1]["url"])

    def test_until_is_the_accounts_day(self):
        info = {**contract("meta/account_info")["response"], "timezone_name": "Pacific/Kiritimati"}     # UTC+14
        m = self.meta(info, {"data": []})
        m.insights("maximum", since="2026-12-01")
        span = json.loads(urllib.parse.parse_qs(urllib.parse.urlsplit(self.net.calls[1]["url"]).query)["time_range"][0])
        self.assertEqual(span["until"], (dt.datetime.now(UTC) + dt.timedelta(hours=14)).date().isoformat())

    def test_rights_of_the_token(self):
        m = self.meta(contract("meta/me_permissions")["response"])
        self.assertEqual(m.permissions(), {"ads_read"})
        self.assertEqual(self.net.calls[0]["url"], contract("meta/me_permissions")["request"]["path"])

    def test_error_codes(self):
        errs = contract("meta/error_rate_limits")["response"]
        for name in ("account_score", "account_calls", "use_case", "insights"):
            m = self.meta((400, errs[name]), {"data": []})
            self.assertEqual(m.adsets(), [], name)
            self.assertEqual(len(self.slept), 1)
        self.assertEqual(errs["budget_4_per_hour"]["error"]["error_subcode"], HOURLY_BUDGET_LIMIT)
        m = self.meta((400, errs["budget_4_per_hour"]))
        with self.assertRaisesRegex(MetaError, "4 times"):
            m.set_budget("1", 500)
        self.assertEqual(self.slept, [])            # an hour's block is not waited out
        m = self.meta((502, b"<html>"), {"id": "9"})
        with self.assertRaises(MetaError):
            m.create_paused_campaign("x")           # creating is never repeated blindly

    def test_launch_calls_match(self):
        """Form fields as documented, everything PAUSED, and a failed creation is not repeated."""
        form = lambda i: {k: v[0] for k, v in urllib.parse.parse_qs(self.net.calls[i]["body"].decode()).items()}      # noqa: E731
        want = lambda n: contract(f"meta/{n}")["request"]["form"]      # noqa: E731
        m = self.meta(*(contract(f"meta/{n}")["response"] for n in ("adset_create_paused", "adimage_upload", "adcreative_create", "ad_create_paused")))
        self.assertEqual(m.create_paused_adset("fixture [pb:78]", "120000000", 600, ["DE"], "200", "Example GmbH"), "120000001")
        h = m.upload_image(b"\x89PNG")
        self.assertEqual(m.create_link_ad("fixture ad 1", "120000001", "100", "https://example.com/p?utm_source=meta", h, "Text", "Headline"), "120000003")
        for i, n in enumerate(("adset_create_paused", "adimage_upload", "adcreative_create", "ad_create_paused")):
            self.assertEqual(form(i), want(n), n)
        self.assertEqual({form(i).get("status", "PAUSED") for i in range(4)}, {"PAUSED"})
        for n, adset in (("adset_whole", True), ("campaign_whole", False)):
            c = contract(f"meta/{n}")
            self.assertEqual(self.meta(c["response"]).whole(c["response"]["id"], adset), c["response"])
            self.assertEqual({k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(self.net.calls[0]["url"]).query).items()}, c["request"]["query"])
        m = self.meta({"id": "1"})
        m.create_paused_adset("x", "1", 600, ["US"], "2", ages=(25, 55))
        self.assertEqual(json.loads(form(0)["targeting"])["targeting_automation"], {"advantage_audience": 0})
        self.assertNotIn("dsa_payor", form(0))
        m = self.meta((502, b"<html>"), {"id": "9"})
        with self.assertRaises(MetaError):
            m.create_paused_adset("x", "1", 600, ["US"], "2")

    def test_pause_all_uses_few_writes(self):
        sets = [{"id": str(i), "name": "x", "status": "ACTIVE", "effective_status": "ACTIVE", "campaign_id": "c"} for i in range(40)]
        off = [{**s, "effective_status": "CAMPAIGN_PAUSED"} for s in sets]
        m = self.meta({"data": sets}, contract("meta/campaign_pause")["response"], {"data": off}, {"data": off})
        self.assertEqual(m.pause_all(), 40)
        self.assertEqual([c["method"] for c in self.net.calls].count("POST"), 1)
        soon = [{**sets[0], "status": "PAUSED", "effective_status": "IN_PROCESS"}]
        m = self.meta({"data": sets[:1]}, {"success": True}, {"data": sets[:1]}, {"success": True}, {"data": soon})
        self.assertEqual(m.pause_all(), 1)


class TikTokContract(unittest.TestCase):
    def tiktok(self, *answers):
        self.net, self.slept = Net(*answers), []
        return TikTok("1", "tok", transport=self.net, sleep=self.slept.append)

    @staticmethod
    def listed(*rows):
        c = contract("tiktok/adgroup_get")["response"]
        return {**c, "data": {"list": list(rows), "page_info": {"total_page": 1}}}

    def test_report(self):
        c = contract("tiktok/report_adgroup_day")
        t = self.tiktok(c["response"])
        day = dt.date(2026, 12, 29)
        self.assertEqual(t.daily(day, day), [(day, "Chair test [pb:1234567890]", 14.68)])
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.net.calls[0]["url"]).query)
        want = c["request"]["params"]
        for k in ("report_type", "data_level"):
            self.assertEqual(q[k][0], want[k])
        self.assertEqual(json.loads(q["dimensions"][0]), want["dimensions"])

    def test_smart_plus_has_its_own_address(self):
        on = [{"adgroup_id": "m", "operation_status": "ENABLE", "campaign_automation_type": "MANUAL"}, {"adgroup_id": "s", "operation_status": "ENABLE", "campaign_automation_type": "UPGRADED_SMART_PLUS"}]
        t = self.tiktok(self.listed(*on), contract("tiktok/adgroup_status_update")["response"], contract("tiktok/smart_plus_adgroup_status_update")["response"], self.listed())
        self.assertEqual(t.pause_all(), 2)
        posts = [(c["url"].split("v1.3/")[1], json.loads(c["body"])["adgroup_ids"]) for c in self.net.calls if c["method"] == "POST"]
        paths = [urllib.parse.urlsplit(contract(f"tiktok/{n}")["request"]["path"]).path.split("v1.3/")[1] for n in ("adgroup_status_update", "smart_plus_adgroup_status_update")]
        self.assertEqual(posts, [(paths[0], ["m"]), (paths[1], ["s"])])

    def test_a_failure_inside_code_zero_is_seen(self):
        on = {"adgroup_id": "s", "operation_status": "ENABLE", "campaign_automation_type": "UPGRADED_SMART_PLUS"}
        t = self.tiktok(self.listed(on), contract("tiktok/smart_plus_adgroup_status_update")["response_failed"], self.listed(on))
        with self.assertRaisesRegex(TikTokError, "does not exist"):
            t.pause_all()

    def test_one_bad_group_does_not_keep_the_others_on(self):
        rows = [{"adgroup_id": str(i), "operation_status": "ENABLE", "campaign_automation_type": "MANUAL"} for i in range(45)]
        state = {r["adgroup_id"]: "ENABLE" for r in rows}

        def net(method, url, headers, body, timeout=30):
            if method == "GET":
                return 200, {}, json.dumps(self.listed(*[{**r, "operation_status": state[r["adgroup_id"]]} for r in rows])).encode()
            ids = json.loads(body)["adgroup_ids"]
            if "7" in ids:
                return 200, {}, b'{"code": 40002, "message": "not allowed"}'
            state.update(dict.fromkeys(ids, "DISABLE"))
            return 200, {}, b'{"code": 0, "data": {}}'
        with self.assertRaisesRegex(TikTokError, "1 ad groups are still on"):
            TikTok("1", "k", transport=net, sleep=lambda s: None).pause_all()
        self.assertEqual([i for i, s in state.items() if s == "ENABLE"], ["7"])

    def test_rate_limit_is_waited_out(self):
        t = self.tiktok(contract("tiktok/error_rate_limit")["response"], {"code": 40133, "message": "x"}, self.listed())
        self.assertEqual(t.running(), [])
        self.assertEqual(self.slept, [10, 30])


class GoogleContract(unittest.TestCase):
    def google(self, *answers):
        self.net, self.slept = Net(*answers), []
        return GoogleAds("123-456-7890", lambda: ("tok", 1e12), transport=self.net, sleep=self.slept.append)

    def test_cost_per_product_adds_up_to_the_bill(self):
        a, b = contract("google/stream_campaign_day"), contract("google/stream_product_day")
        shop = json.loads(json.dumps(b["response"]).replace("ITEM_ID", "shopify_DE_1234567890_99").replace("14680000", "10000000"))
        g = self.google(a["response"], shop)
        day = dt.date(2026, 12, 29)
        self.assertEqual(g.daily(dt.date(2026, 12, 1), dt.date(2026, 12, 30)), [(day, "[pb:1234567890]", 10.0), (day, "Shopping test", 4.68)])
        for call, c in zip(self.net.calls, (a, b)):
            self.assertEqual(words(json.loads(call["body"])["query"]), words(c["request"]["body"]["query"]))
            self.assertEqual(call["url"], c["request"]["path"].replace("CUSTOMER_ID", "1234567890"))
            self.assertNotIn("developer-token", call["headers"])

    def test_pause_reads_back(self):
        lst = contract("google/stream_campaign_list")
        off = json.loads(json.dumps(lst["response"]).replace("ENABLED", "PAUSED"))
        g = self.google(lst["response"], contract("google/campaign_pause")["response"], off)
        self.assertEqual(g.pause_all(), 1)
        self.assertEqual(words(json.loads(self.net.calls[0]["body"])["query"]), words(lst["request"]["body"]["query"]))
        self.assertEqual(json.loads(self.net.calls[1]["body"]), contract("google/campaign_pause")["request"]["body"])
        with self.assertRaisesRegex(GoogleAdsError, "still on"):
            self.google(lst["response"], contract("google/partial_failure")["response"], lst["response"]).pause_all()

    def test_account_and_errors(self):
        g = self.google(contract("google/stream_customer")["response"])
        self.assertEqual((g.currency(), str(g.zone())), ("USD", "Africa/Cairo"))
        err = contract("google/error_sample")["response"]
        for body in (err, [err]):       # the stream may wrap it
            with self.assertRaisesRegex(GoogleAdsError, "REQUIRED"):
                self.google((400, body)).query("SELECT x")
        busy = json.loads(json.dumps(err).replace("REQUIRED", "RESOURCE_TEMPORARILY_EXHAUSTED"))
        self.assertEqual(self.google((429, busy), [{"requestId": "x"}]).query("SELECT x"), [])

    def test_service_account(self):
        net = Net({"access_token": "a", "expires_in": 3599})
        key = {"client_email": "x@y", "token_uri": "https://oauth2.googleapis.com/token", "private_key": "never sent"}
        tok, until = service_account_token(key, net, clock=lambda: 1000, sign=lambda b: b"sig")
        self.assertEqual((tok, until), ("a", 4599))
        self.assertNotIn(b"never sent", net.calls[0]["body"])

    def test_real_signature(self):
        import base64
        import shutil
        import subprocess
        import tempfile
        if not shutil.which("openssl"):
            self.skipTest("no openssl")
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["openssl", "genrsa", "-out", f"{d}/k.pem", "2048"], check=True, capture_output=True)
            subprocess.run(["openssl", "rsa", "-in", f"{d}/k.pem", "-pubout", "-out", f"{d}/p.pem"], check=True, capture_output=True)
            net = Net({"access_token": "a"})
            service_account_token({"client_email": "x@y", "token_uri": "https://t", "private_key": Path(d, "k.pem").read_text()}, net)
            jwt = urllib.parse.parse_qs(net.calls[0]["body"].decode())["assertion"][0]
            text, sig = jwt.rsplit(".", 1)
            Path(d, "s").write_bytes(base64.urlsafe_b64decode(sig + "=="))
            r = subprocess.run(["openssl", "dgst", "-sha256", "-verify", f"{d}/p.pem", "-signature", f"{d}/s"], input=text.encode(), capture_output=True)
            self.assertEqual(r.returncode, 0)


class Sources(unittest.TestCase):
    def test_every_contract_names_its_page(self):
        for f in (ROOT / "tests/contracts").rglob("*.json"):
            d = json.loads(f.read_text(encoding="utf-8"))
            self.assertTrue(d["source_url"].startswith("https://") and d["read"] and d["origin"], f)


if __name__ == "__main__":
    unittest.main()
