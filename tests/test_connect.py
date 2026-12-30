"""The first day with real accounts: secrets file, `ops connect check`, first `ops live read`, against the made-up platforms."""
import contextlib
import datetime as dt
import io
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from playbook import ROOT
from playbook import __main__ as cli
from playbook.ops import connect, practice
from playbook.ops.shopify import NoTrust
from tests.practice_store import Store

SECRET = "shpss_never+shown/1"
TOKEN = "EAAneverShown2"


class FirstDay(unittest.TestCase):
    """Not PRACTICE: the commands believe in a real store, only the wire ends at the made-up one."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.state = self.home / "state"
        self.file = self.home / "keys" / "secrets.env"
        self.p = practice.Practice(self.home / "other")
        self.p.new(2)
        self.p.next(4)
        self.answer = {}        # part of an address -> (status, body) instead of the made-up platform's
        clean = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG")}
        for q in (mock.patch.dict(os.environ, clean, clear=True), mock.patch.object(cli, "STATE", self.state), mock.patch.object(cli, "_PRACTICE", None),
                  mock.patch.object(cli, "_wire", lambda: {"transport": self.http, "sleep": lambda s: None}), mock.patch.object(cli, "_clock", lambda: self.p.clock)):
            q.start()
            self.addCleanup(q.stop)

    def http(self, method, url, headers, body, timeout=30):
        for part, (status, d) in self.answer.items():
            if part in url or part in (body or b"").decode("utf-8", "replace"):
                return status, {}, json.dumps(d).encode()
        return self.p.http(method, url.replace("my-store.", "practice."), headers, body)

    def ops(self, *words):
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                self.code = cli.main(["ops", *words])
        except SystemExit as exc:
            self.code = 1
            out.write(str(exc))
        return out.getvalue()

    def fill(self, **more):
        f = {"SHOPIFY_SHOP": "https://admin.shopify.com/store/my-store", "SHOPIFY_CLIENT_ID": "abc", "SHOPIFY_CLIENT_SECRET": SECRET, "STORE_STARTED_AT": self.p.w["start"],
             "META_AD_ACCOUNT_ID": "100", "META_SYSTEM_USER_TOKEN": TOKEN, "META_TOKEN_ENDS": "2027-03-01", "OTHER_ADS": "none", **more}
        for k, v in f.items():
            connect.put(self.file, k, v)

    def start(self, **more):
        self.ops("connect", "new", str(self.file))
        with contextlib.redirect_stdout(io.StringIO()):
            cli.c_init(None)
        self.fill(**more)

    def test_from_nothing_to_the_first_read(self):
        said = self.ops("connect", "new", str(self.file))
        self.assertIn("created", said)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o600)
        said = self.ops("connect", "check")
        self.assertEqual(self.code, 1)
        for x in ("SHOPIFY_CLIENT_SECRET", "META_SYSTEM_USER_TOKEN", "OTHER_ADS", "STORE_STARTED_AT", "playbook init", "read_shopify_payments_accounts"):
            self.assertIn(x, said)
        self.start()
        self.assertIn("kept", self.ops("connect", "new", str(self.file)))        # never emptied
        said = self.ops("connect", "check")
        self.assertEqual(self.code, 0, said)
        self.assertIn("COMPARE with Ads Manager", said)
        self.assertIn("ready to read", said)
        self.assertIn("my-store", os.environ["SHOPIFY_SHOP"])
        got = json.loads(self.ops("live", "read"))
        self.assertEqual(got["store_orders"], sum(o["refunded"] < o["total"] for o in self.p.w["orders"]))

    def test_no_secret_is_ever_printed(self):
        self.start(OWNER_KEY="owner-never-shown")
        for part, status in (("access_token", 400), ("graph.facebook.com", 400), ("graphql", 400)):
            self.answer = {part: (status, {"error": {"code": 190, "message": f"bad {TOKEN} {SECRET} shpss_never%2Bshown%2F1"}, "errors": [{"message": SECRET}]})}
            said = self.ops("connect", "check")
            for x in (SECRET, TOKEN, "shpss_never%2Bshown%2F1", "owner-never-shown"):
                self.assertNotIn(x, said)
            self.assertEqual(self.code, 1)

    def test_every_refusal_names_the_next_click(self):
        self.start()
        denied = {"errors": [{"message": "Access denied for orders field.", "extensions": {"code": "ACCESS_DENIED"}}]}
        for answer, wants in (({"access_token": (400, {"error": "shop_not_permitted"})}, "Develop apps"),
                              ({"access_token": (400, {"error": "app_not_installed"})}, "Install app"),
                              ({"access_token": (200, {"access_token": "x", "scope": "read_products", "expires_in": 86399})}, "read_orders"),
                              ({"orders(first: 100": (200, {"errors": [{"message": "This app is not approved to access the Order object."}]})}, "Protected customer data"),
                              ({"orders(first: 100": (200, denied)}, "Versions"),
                              ({"graph.facebook.com": (400, {"error": {"code": 190, "message": "Error validating access token"}})}, "Generate Token"),
                              ({"graph.facebook.com": (400, {"error": {"code": 100, "message": "Unsupported get request. Object does not exist"}})}, "Assign Assets"),
                              ({"act_100?": (200, {"currency": "EGP", "account_status": 1, "timezone_name": "Africa/Cairo", "spend_cap": "0"})}, "USD for one EGP")):
            with self.subTest(wants=wants):
                self.answer = answer
                said = self.ops("connect", "check")
                self.assertIn("STOP", said)
                self.assertIn(wants, said)
                self.assertEqual(self.code, 1)

    def test_what_can_wait_does_not_stop(self):
        self.start(PLATFORM_LIMITS_SET="")
        self.answer = {"reverse: true) { nodes": (200, {"errors": [{"message": "This app is not approved to use the email field."}]}), "me/permissions": (200, {"data": [{"permission": "ads_read", "status": "granted"}]}),
                       "access_token": (200, {"access_token": "x", "scope": "read_orders,read_products", "expires_in": 86399})}
        said = self.ops("connect", "check")
        self.assertEqual(self.code, 0, said)
        for x in ("emergency stop cannot pause", "`ops handoff`", "60 days", "write_orders for `ops refund`", "PLATFORM_LIMITS_SET"):
            self.assertIn(x, said)

    def test_the_rate_written_the_wrong_way_round(self):
        self.start(ACCOUNT_TO_USD="48")
        self.answer = {"act_100?": (200, {"currency": "EGP", "account_status": 1, "timezone_name": "Africa/Cairo", "spend_cap": "100"})}
        self.assertIn("not units for one USD", self.ops("connect", "check"))
        self.fill(ACCOUNT_TO_USD="0.02", AD_TAX="0.14")
        said = self.ops("connect", "check")
        self.assertEqual(self.code, 0, said)
        self.assertIn("times 1.14 for the tax", said)
        self.assertIn("time zones differ", said)

    def test_a_store_without_any_ads(self):
        self.start(OTHER_ADS="no-ads", META_AD_ACCOUNT_ID="", META_SYSTEM_USER_TOKEN="")
        self.ops("connect", "check")
        self.assertEqual(self.code, 0)
        self.assertEqual(json.loads(self.ops("live", "read"))["ads"], [])
        self.fill(OTHER_ADS="no-ads")
        self.assertIn("no-ads", self.ops("live", "read"))       # a Meta account and "no ads" cannot both be true

    def test_the_file_wins_over_an_old_shell_and_a_typing_error_is_named(self):
        self.start()
        connect.put(self.file, "SHOPIFY_STORE", "x")
        os.environ["META_SYSTEM_USER_TOKEN"] = "old"
        self.assertIn("SHOPIFY_STORE", self.ops("connect", "check"))
        self.assertEqual(os.environ["META_SYSTEM_USER_TOKEN"], TOKEN)
        self.assertNotIn("SHOPIFY_STORE", os.environ)

    def test_a_lost_file_never_blocks_a_stop(self):
        self.start()
        self.file.unlink()
        self.assertIn("stopped", self.ops("stop", "test"))
        self.assertIn("cannot be read", self.ops("connect", "check"))

    def test_not_into_the_repo(self):
        self.assertIn("inside the repo", self.ops("connect", "new", str(ROOT / "x.env")))
        self.assertFalse((ROOT / "x.env").exists())

    def test_the_end_of_the_token_is_said_every_day_before(self):
        self.start(META_TOKEN_ENDS=(self.p.clock().date() + dt.timedelta(days=5)).isoformat())
        self.assertIn("token ends in 5 days", self.ops("live", "dry"))
        self.assertIn("the token ends on", self.ops("connect", "check"))

    def test_tiktok_code_becomes_a_token(self):
        self.start(TIKTOK_APP_ID="1", TIKTOK_APP_SECRET="tt-secret")
        c = json.loads((ROOT / "tests/contracts/tiktok/oauth_access_token.json").read_text(encoding="utf-8"))
        sent = []

        def net(method, url, headers, body, timeout=30):
            sent.append((method, url, json.loads(body)))
            return 200, {}, json.dumps(c["response"]).encode()
        env = connect.read(self.file)
        said = connect.tiktok_token(self.state, env, net, "https://example.com/back?auth_code=c0de&state=1")
        self.assertEqual(sent, [("POST", c["request"]["path"], {"app_id": "1", "secret": "tt-secret", "auth_code": "c0de"})])
        self.assertNotIn("xxxxxxxxxxxxx", said)
        self.assertEqual(connect.read(self.file)["TIKTOK_ACCESS_TOKEN"], "xxxxxxxxxxxxx")
        self.assertIn("Write the right one", said)
        with self.assertRaisesRegex(SystemExit, "no auth_code"):
            connect.tiktok_token(self.state, env, net, "https://example.com/")

    def test_a_machine_without_certificates_is_told_once(self):
        self.start()
        with mock.patch.object(self.p, "http", side_effect=NoTrust("no trusted certificate for x")):
            said = self.ops("connect", "check")
        self.assertEqual(said.count("no trusted certificate"), 1)

    def test_the_template_holds_every_name_the_code_reads(self):
        import re
        code = "".join(f.read_text(encoding="utf-8") for f in [ROOT / "playbook/__main__.py", *(ROOT / "playbook/ops").glob("*.py")])
        used = set(re.findall(r'(?:environ\.get\(|environ\[|\be\.get\(|\be\[|env\.get\()"([A-Z_]+)"', code)) - {"PRACTICE"}
        self.assertLessEqual(used, set(connect.KNOWN))
        self.assertLessEqual({n for n in connect.KNOWN}, set(re.findall(r"[A-Z_]{5,}", (ROOT / "docs/runbooks.md").read_text(encoding="utf-8"))))


class InPractice(Store):
    def test_ready_and_then_each_trouble(self):
        said = self.ops("connect", "check")
        self.assertIn("ready to read", said)
        self.assertNotIn("STOP", said)
        for what, wants in (("meta_token", "Generate Token"), ("tiktok_token", "ops connect tiktok"), ("google_token", "JSON key"), ("shopify_token", "Install app")):
            self.ops("practice", "mend")
            p = practice.Practice(self.dir)
            p.hit(what)
            said = self.ops("connect", "check")
            self.assertIn(wants, said)
            self.assertIn("1 thing to repair", said)
            p.mend()
        self.assertIn("unset PRACTICE", self.ops("connect", "new"))


del Store
