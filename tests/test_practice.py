"""Weeks in the made-up store through the real commands: clients, guard, phone signature and files as in a live store."""
import contextlib
import io
import json
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from playbook import __main__ as cli
from playbook.ops import ed25519, practice


class Weeks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)
        for p in (mock.patch.dict(os.environ, {"PRACTICE": "1"}), mock.patch.object(cli, "STATE", self.state), mock.patch.object(cli, "_PRACTICE", None)):
            p.start()
            self.addCleanup(p.stop)
        self.p = practice.Practice(self.state / "practice")

    def ops(self, *words):
        cli.STATE, cli._PRACTICE = self.state, None
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["ops", *words])
        return out.getvalue()

    def world(self):
        self.p = practice.Practice(self.p.dir)
        return self.p

    def test_signature_of_the_made_up_owner(self):
        seed = bytes(range(32))
        self.assertTrue(ed25519.verify(practice.public(seed), b"text", practice.sign(seed, b"text")))
        self.assertFalse(ed25519.verify(practice.public(seed), b"texT", practice.sign(seed, b"text")))

    @unittest.skipUnless(shutil.which("openssl"), "no openssl")
    def test_four_weeks(self):
        self.p.new(3)
        raised = paused = 0
        for _ in range(28):
            p = self.world()
            p.next()
            p.ship()
            out = self.ops("live", "write")
            self.assertNotIn("Traceback", out)
            codes = [x.split(": ", 1)[1] for x in self.ops("requests").splitlines() if "code for" in x]
            if codes:
                for c in codes:
                    self.assertIn("approved once", self.ops("accept", self.world().owner_signs(c)))
                out += self.ops("live", "write")
            paused += out.count("وقفت إعلان")
            raised += out.count("زوّدت ميزانية")
        t = self.world().truth()
        by = {x["product"]: x for x in t["products"]}
        self.assertGreaterEqual(paused, 3)
        self.assertGreaterEqual(raised, 1)
        self.assertFalse(any(x["ad_runs"] for x in by.values() if x["true_cost_per_order"] > 50))       # clear losers are off on every platform
        self.assertIn("log intact", self.ops("log"))

    def new(self, seed=3, lang="en"):
        shutil.rmtree(self.p.dir, ignore_errors=True)
        self.p.new(seed)
        f = self.p.dir / "practice.env"
        f.write_text(f.read_text().replace("OWNER_LANG=ar-EG", f"OWNER_LANG={lang}"))

    @unittest.skipUnless(shutil.which("openssl"), "no openssl")
    def test_a_budget_raised_elsewhere_is_said_before_it_is_spent(self):
        self.new()
        self.ops("live", "write")
        self.world().hand("120001=4")
        out = self.ops("live", "write")
        self.assertIn("its budget is 4.00 a day now and was 2.00", out)
        self.assertEqual(self.world().w["ads"]["120001"]["budget"], 4.0)        # under the cap: said, left to the owner
        self.world().hand("120001=60")
        out = self.ops("live", "write")
        self.assertIn("was 4.00", out)
        self.assertEqual(self.world().w["ads"]["120001"]["budget"], 4.0)        # over it: back to what was known, before a cent is spent
        self.world().hand("170001=60")
        out = self.ops("live", "write")
        self.assertFalse(self.world().w["ads"]["170001"]["active"], out)        # TikTok's budget cannot be read back the same day: off
        self.assertNotIn("everything", out.lower().split("ads running")[0])

    @unittest.skipUnless(shutil.which("openssl"), "no openssl")
    def test_an_ad_a_person_switches_on_is_signed_too(self):
        self.new()
        self.world().hand("190001")
        out = self.ops("by-hand", "google: NL shopping,3", "first test of the bench")
        code = out.split("page: ")[1].split()[0]
        self.assertIn("approved once", self.ops("accept", self.world().owner_signs(code)))
        self.assertIn("switch it on in the platform's app at exactly 3.00", self.ops("by-hand", "google: NL shopping,3", "first test of the bench"))
        with self.assertRaisesRegex(SystemExit, "cap is 20"):
            self.ops("by-hand", "google: NL shopping,8", "too much")

    @unittest.skipUnless(shutil.which("openssl"), "no openssl")
    def test_goods_run_out(self):
        """No order yet and no stock: the ad goes off, and the owner hears about it every day until somebody starts it again."""
        self.new()
        p = self.world()
        p.w["products"]["8000000001"]["stock"] = 0
        p.save()
        self.assertIn("stock covers 0.0 days", self.ops("live", "write"))
        self.assertFalse(self.world().w["ads"]["120000"]["active"])
        self.world().hand("8000000001+80")
        self.world().next()
        self.assertIn("In stock now: 80", self.ops("live", "write"))

    @unittest.skipUnless(shutil.which("openssl"), "no openssl")
    def test_the_way_back_from_a_wrong_price(self):
        self.new()
        p = self.world()
        p.hit("wrong_price")
        dry = self.ops("live", "dry")
        self.assertIn("Ads running: 5", dry)          # a dry run changes nothing, so they still run
        self.ops("live", "write"), self.ops("live", "write")
        self.assertIn("CAREFUL", self.ops("restart"))
        pid = next(k for k, x in self.world().w["products"].items() if x["status"] != "ACTIVE")
        out = self.ops("price", pid)                  # during the stop, signed
        self.ops("accept", self.world().owner_signs(out.split("page: ")[1].split()[0]))
        self.assertIn("in the store again", self.ops("price", pid))
        self.ops("live", "dry")                       # `restart` goes by the last run
        out = self.ops("restart")
        self.assertNotIn("CAREFUL", out)
        with self.assertRaises(SystemExit):
            self.ops("publish", pid)                  # not before the restart
        self.ops("accept", self.world().owner_signs(out.split("page: ")[1].split()[0]))
        out = self.ops("publish", pid)
        self.ops("accept", self.world().owner_signs(out.split("page: ")[1].split()[0]))
        self.assertIn("on sale again", self.ops("publish", pid))

    @unittest.skipUnless(shutil.which("openssl"), "no openssl")
    def test_an_error_inside_the_daily_check_is_no_silence(self):
        """Whatever breaks: said the first time, everything off the second time."""
        from unittest import mock

        from playbook.ops import loop
        self.new()
        with mock.patch.object(loop, "worst_day", side_effect=ZeroDivisionError("x")):
            out = self.ops("live", "write")
            self.assertIn("the daily check itself failed", out)
            self.world().next()
            out = self.ops("live", "write")
        self.assertFalse(any(a["active"] for a in self.world().w["ads"].values()), out)

    @unittest.skipUnless(shutil.which("openssl"), "no openssl")
    def test_every_trouble_is_noticed(self):
        want = {"meta_token": "Session has expired", "tiktok_token": "40105", "google_token": "invalid_grant", "shopify_token": "install the app", "runaway": "against a cap", "wrong_price": "approved price",
                "stockout": "stock covers", "disputes": "disputes on", "payout_late": "payout", "untagged": "no known product tag", "refunds": "refund rate"}
        for what, text in want.items():
            with self.subTest(what):
                self.new()
                for x in self.p.w["cpa"]:
                    self.p.w["cpa"][x] = 5.0        # everything sells, so there is something to hit
                self.p.next(8 if what != "refunds" else 27)
                self.p.ship()
                self.p.hit(what)
                if what == "runaway":
                    self.p.next()
                    self.p.ship()
                out = self.ops("live", "write")
                self.assertIn(text, out)
                self.assertNotIn("Nothing needs you today", out)
                on = sum(a["active"] for a in self.world().w["ads"].values())
                if what in ("runaway", "wrong_price", "disputes"):
                    self.assertEqual(on, 0)

    @unittest.skipUnless(shutil.which("openssl"), "no openssl")
    def test_the_owner_reads_arabic(self):
        """No English word is left in what goes to the owner, whatever went wrong. Names of platforms, products and money may stay."""
        for what in practice.TROUBLE:
            with self.subTest(what):
                self.new(5, "ar-EG")
                for x in self.p.w["cpa"]:
                    self.p.w["cpa"][x] = 5.0
                self.p.next(27)
                self.p.ship()
                self.p.hit(what)
                self.p.next()
                if what.endswith("_token"):
                    self.ops("live", "write")
                    self.p = self.world()
                    self.p.next()
                text = "\n".join(x for x in self.ops("live", "write").splitlines() if not x.startswith(("(note)", "(refused)", "PRACTICE")))
                text = re.sub(r"Practice product \d|Test \d|New idea|USD|TikTok|Google|Meta|Shopify\w*|tiktok|google|https?://\S+|\(.*?\)|\b[0-9a-f]{16}\b", "", text)
                self.assertEqual(re.findall(r"[A-Za-z]{3,}", text), [], text)

    @unittest.skipUnless(shutil.which("openssl"), "no openssl")
    def test_practice_and_real_never_mix(self):
        self.new()
        self.p.next()
        with mock.patch.dict(os.environ, {"SHOPIFY_SHOP": "real.myshopify.com", "OWNER_KEY": "real", "META_SYSTEM_USER_TOKEN": "real"}):
            for words in (("stop",), ("pause-all",)):
                with self.assertRaisesRegex(SystemExit, "NOTHING IS STOPPED"):
                    self.ops(*words)
            self.ops("live", "read")
            self.assertEqual((os.environ["SHOPIFY_SHOP"], os.environ["META_SYSTEM_USER_TOKEN"], os.environ.get("OWNER_KEY")), (practice.SHOP, "practice", None))
        with mock.patch.dict(os.environ, {"PRACTICE": "0"}), self.assertRaisesRegex(SystemExit, "unset PRACTICE"):
            self.ops("live", "read")
        os.environ.pop("PRACTICE")
        with mock.patch.dict(os.environ, {"SHOPIFY_SHOP": practice.SHOP}), self.assertRaisesRegex(SystemExit, "belongs to the practice store"):       # practice variables loaded by mistake in real mode
            self.ops("requests")

    @unittest.skipUnless(shutil.which("openssl"), "no openssl")
    def test_way_back_after_a_stop(self):
        self.new()
        self.p.next(5)
        self.p.ship()
        self.p.hit("wrong_price")
        self.assertIn("approved price", self.ops("live", "write"))
        out = self.ops("restart")
        self.assertIn("CAREFUL", out)
        bad = next(k for k, x in self.world().w["products"].items() if x["price"] < 40)
        self.p.hand(f"{bad}=49.00")
        self.ops("live", "dry")
        out = self.ops("restart")
        self.assertNotIn("CAREFUL", out)
        self.assertIn("lifted", self.ops("accept", self.world().owner_signs(out.split(": ")[-1])))
        self.assertIn("No ad is running", self.ops("live", "write"))

    def test_other_hosts_are_never_opened(self):
        self.p.w = {"broken": []}
        with self.assertRaisesRegex(RuntimeError, "never opens"):
            self.p.http("GET", "https://example.com/x", {}, None)


if __name__ == "__main__":
    unittest.main()
