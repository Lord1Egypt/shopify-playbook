"""Weeks in the made-up store through the real commands: clients, guard, phone signature and files as in a live store."""
import contextlib
import io
import json
import os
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
            raised += out.count("زوّد ميزانية ad:")
        t = self.world().truth()
        by = {x["product"]: x for x in t["products"]}
        self.assertGreaterEqual(paused, 3)
        self.assertFalse(any(x["ad_runs"] for x in by.values() if x["true_cost_per_order"] > 50))       # clear losers are off on every platform
        self.assertIn("log intact", self.ops("log"))

    @unittest.skipUnless(shutil.which("openssl"), "no openssl")
    def test_every_trouble_is_noticed(self):
        want = {"meta_token": "Session has expired", "tiktok_token": "40105", "google_token": "invalid_grant", "shopify_token": "install the app", "runaway": "against a cap", "wrong_price": "approved price",
                "stockout": "stock covers", "disputes": "disputes on", "payout_late": "payout", "untagged": "no known product tag", "refunds": "refund rate"}
        for what, text in want.items():
            with self.subTest(what):
                shutil.rmtree(self.p.dir, ignore_errors=True)
                self.p.new(3)
                for x in self.p.w["cpa"]:
                    self.p.w["cpa"][x] = 5.0        # everything sells, so there is something to hit
                self.p.next(8 if what != "refunds" else 27)
                self.p.ship()
                self.p.hit(what)
                if what == "runaway":
                    self.p.next()
                    self.p.ship()
                self.assertIn(text, self.ops("live", "write"))

    def test_other_hosts_are_never_opened(self):
        self.p.w = {"broken": []}
        with self.assertRaisesRegex(RuntimeError, "never opens"):
            self.p.http("GET", "https://example.com/x", {}, None)


if __name__ == "__main__":
    unittest.main()
