"""Weeks in the made-up store through the real commands: clients, guard, phone signature and files as in a live store."""
import contextlib
import datetime as dt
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
from playbook.ops.guard import b64, unb64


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

    def shop(self, *words):
        """`ops practice ...` on the test's own folder."""
        out = io.StringIO()
        with mock.patch.object(cli, "ROOT", self.state / "root"), contextlib.redirect_stdout(out):
            (self.state / "root").mkdir(exist_ok=True)
            if not (self.state / "root" / "state").exists():
                (self.state / "root" / "state").symlink_to(self.state)
            cli._practice_store(*words)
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
    def test_the_signed_end_of_an_ad_a_person_switched_on(self):
        """--stop-after and --until are signed with the ad, and the daily message says when one is reached while money still goes out."""
        self.new(lang="ar-EG")
        self.world().hand("190001")
        line = ("by-hand", "google: NL shopping,3", "first test", "--stop-after", "5", "--until", "2027-01-20")
        out = self.ops(*line)
        code = out.split("page: ")[1].split()[0]
        signed = json.loads(unb64(code[5:]))
        self.assertEqual((signed["params"]["most_total"], signed["params"]["until"], signed["params"]["worst_day"]), (5.0, "2027-01-20", 6.0))
        self.ops("accept", self.world().owner_signs(code))
        self.assertIn("tells the owner when the signed end is reached", self.ops(*line))
        self.assertNotIn("وقّعت عليها", self.ops("live", "write"))
        self.world().hand("190001=3")
        self.world().hand("190001=on")
        self.world().next(2)
        for mode in ("dry", "write"):
            said = self.ops("live", mode)
            self.assertIn("NL shopping: وصل للنهاية اللي وقّعت عليها", said)
            self.assertNotIn("مفيش حاجة محتاجة منك", said)
        self.assertIn("signed end 5.00 USD; last day 2027-01-20", self.ops("by-hand"))
        self.world().hand("190001")
        self.world().next(2)
        self.assertNotIn("وقّعت عليها", self.ops("live", "write"))      # off: nothing to say any more
        for more, why in ((("--stop-after", "2"), "at least one day"), (("--until", "2026-12-31"), "last day it may run"), (("--until", "20 Feb"), "last day it may run")):
            with self.assertRaisesRegex(SystemExit, why):
                self.ops("by-hand", "google: x,3", "w", *more)
        with self.assertRaisesRegex(SystemExit, "nothing here reads what `meta` spends"):
            self.ops("by-hand", "meta: x,3", "w", "--stop-after", "50")

    def test_by_hand_without_a_shopify_store(self):
        """A shop on another platform: the spend file is all there is, and the caps hold on it."""
        os.environ.pop("PRACTICE")
        for k in [k for k in os.environ if k.startswith(("SHOPIFY_", "META_", "OTHER_", "OWNER_", "PLATFORM_"))]:
            del os.environ[k]
        line = ("by-hand", "google: NL shopping,3", "first test", "--stop-after", "80")
        with self.assertRaisesRegex(SystemExit, "no store is loaded here"):
            self.ops(*line)
        day = lambda n: (dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=n)).isoformat()        # noqa: E731
        spent = lambda *rows: (self.state / "other_ads.csv").write_text("date,usd,product,platform,orders\n" + "".join(f"{r}\n" for r in rows), encoding="utf-8")        # noqa: E731
        seed = bytes(range(32))
        with mock.patch.dict(os.environ, {"OTHER_ADS": "csv", "PLATFORM_LIMITS_SET": "yes", "SHOPIFY_SHOP": "winkel.example.nl", "OWNER_LANG": "nl", "OWNER_PUBLIC_KEY": b64(practice.public(seed))}):
            self.assertIn("no ad was switched on by hand", self.ops("by-hand"))
            code = self.ops(*line).split("page: ")[1].split()[0]
            self.assertEqual(json.loads(unb64(code[5:]))["store"], "winkel.example.nl")
            now = dt.datetime.now(dt.timezone.utc)
            text = f"pba1.{code[5:]}." + b64(json.dumps({"nonce": "n1", "from": now.isoformat(), "until": (now + dt.timedelta(days=1)).isoformat()}).encode())
            self.assertIn("approved once", self.ops("accept", text + "." + b64(practice.sign(seed, text.encode()))))
            self.assertIn("exactly 3.00 USD a day", self.ops(*line))
            self.assertIn("signed end 80.00 USD", self.ops("by-hand"))
            spent(f"{day(0)},81.0,,google,")
            self.assertIn("reached the end you signed (81.00 of 80.00 USD spent)", self.ops("by-hand"))
            for rows, why in (((f"{day(3)},5.0,,google,",), "no row for yesterday from google"), ((f"{day(1)},9.0,,google,",), "cap is 20"),
                              ((f"{day(40)},310.0,,google,", f"{day(1)},0,,google,"), "total loss limit"), ((f"{day(1)},0,,google,", f"{day(1)},9.0,,bing,"), "cap is 20")):
                spent(*rows)
                with self.assertRaisesRegex(SystemExit, why):
                    self.ops("by-hand", "google: second,3", "w")
            (self.state / "products.toml").write_text("[product.7]\nbreakeven_cpa = 40.0\n", encoding="utf-8")
            spent(f"{day(40)},310.0,7,google,10", f"{day(1)},0,,google,")       # ten orders at 40 carry the 310
            self.assertIn("waits for the owner", self.ops("by-hand", "bing: second,3", "w"))

    @unittest.skipUnless(shutil.which("openssl"), "no openssl")
    def test_a_test_order_and_the_language_of_the_rehearsal(self):
        self.new()
        self.assertIn("test order #0001 paid", self.shop("buy", "8000000002"))
        self.assertIn("1 orders ready", self.ops("handoff", "--dry"))
        for what, why in (("8000000009", "no product"), ("", "no product")):
            with self.assertRaisesRegex(SystemExit, why):
                self.shop("buy", what)
        self.assertIn("For you: pay the supplier", self.ops("handoff"))
        with mock.patch.dict(os.environ, {"OWNER_LANG": "de"}):
            self.p.new(1)
        self.assertIn("OWNER_LANG=de\n", (self.p.dir / "practice.env").read_text(encoding="utf-8"))
        self.assertIn("Werbung heute", self.ops("live", "read") and self.ops("live", "dry"))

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
    def test_a_day_in_one_command(self):
        self.new()
        p = self.world()
        p.w["cpa"] = {k: 1.0 for k in p.w["cpa"]}
        p.next(3)
        dry = self.ops("day", "dry")
        self.assertFalse((self.state / "practice" / "handoff").exists())
        out = self.ops("day", "write")
        owner, mine = out.split("--- for you")
        self.assertIn("pay the supplier", owner)
        self.assertNotIn("look first", owner)
        self.assertIn("written: ", mine)
        self.assertIn("not to be sent", dry)
        self.world().hit("shopify_token")              # the store is closed to us: both parts say so, neither hides the other
        out = self.ops("day", "write")
        self.assertIn("orders to who ships FAILED", out)
        self.assertIn("Shopify", out.split("--- for you")[0])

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
