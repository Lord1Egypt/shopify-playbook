"""Weeks of the practice store with random trouble (tests/soak.py), and one small case for each thing such a run has found."""
import os
import re
import time
import unittest

from playbook.ops import practice
from playbook.ops.words import WORDS, say
from tests import soak
from tests.practice_store import Store


class Soak(unittest.TestCase):
    """SOAK=40 python3 -m unittest tests.test_soak: 40 seeds of 60 days. Without it a few short ones, about 20 seconds."""
    def test_weeks_with_trouble(self):
        n, bad, a = int(os.environ.get("SOAK", 0)), [], time.time()
        for seed in range(1, n + 1) if n else (3, 8, 21, 26, 37, 50):
            if n or time.time() - a < 25:
                bad += soak.play(seed, 60 if n else 32, trouble=0.35 if n else 0.5)[0]
        self.assertEqual(bad, [], "\n".join(bad))


class Found(Store):
    def test_no_quiet_day_while_a_promise_is_due(self):
        with self.world() as p:
            p.ship()
            for o in p.w["orders"]:
                o["tracking"], o["sent"] = {"company": "DHL", "number": "PRAC123456"}, o["day"]
        self.assertIn(WORDS["en"]["fine"], self.day()[0])
        (self.dir / "desk").mkdir(exist_ok=True)
        (self.dir / "desk" / "promises.csv").write_text("due,order,what,done\n2027-01-15,#0001,money must have arrived,\n", encoding="utf-8")
        owner, mine = self.day()
        self.assertIn("promised, due 2027-01-15 #0001", mine)
        self.assertNotIn(WORDS["en"]["fine"], owner)
        (self.dir / "desk" / "promises.csv").write_bytes(b"\x89PNG\xff\xfe")
        self.assertNotIn(WORDS["en"]["fine"], self.day()[0])

    def test_a_pause_ends_an_older_signed_budget(self):
        with self.world() as p:
            p.w["ads"]["190001"]["budget"] = 2.0
        from playbook.ops.guard import Action, Guard
        g = Guard(self.dir / "ops", clock=self.p.clock, key=b"x", public_key="", store=practice.SHOP)
        ad = "ad:other:google:8000000005"
        g.log("done", id="1", kind="raise_budget", target=ad, to=17.24, reason="")
        self.assertEqual(g.signed_budgets(), {ad: 17.24})
        g.execute(Action("pause_ad", ad, {}, 0, "x"), lambda _: None, None, dry_run=False)
        self.assertEqual(g.signed_budgets(), {})         # it said for a week: raise the ad you have just started at 2 to 17.24, approved

    def test_damaged_files_are_named(self):
        (self.dir / "desk.toml").write_text("agent_name", encoding="utf-8")
        self.assertIn("state/desk.toml cannot be used", self.ops("answer", "due"))
        (self.dir / "desk.toml").unlink()
        (self.dir / "processed.txt").write_bytes(b"\x89PNG\xff\xfe")
        self.assertIn("state/processed.txt cannot be used", self.ops("answer", "0001,buyer0001@example.com"))
        (self.dir / "processed.txt").write_bytes(b"")
        (self.dir / "tracking.csv").write_text("order,company,number\n5000000001,DHL,PRAC1234567\n", encoding="utf-8")
        (self.dir / "tracking_sent.csv").write_bytes(b"\x89PNG\xff\xfe\nPRAC7654321,5000000002\nPRAC76")
        self.assertIn("1 orders got", self.ops("track"))
        self.assertIn("\nPRAC1234567,5000000001\n", "\n" + (self.dir / "tracking_sent.csv").read_text(encoding="utf-8", errors="replace"))

    def test_a_lost_processed_file_sends_nothing_twice(self):
        out = self.ops("handoff")
        self.ops("handed", re.search(r"written: (\S+\.csv)", out)[1])
        for f in [self.dir / "processed.txt", *(self.dir / "handoff").glob("2*")]:       # the file with the addresses goes after two weeks
            f.unlink()
        out = self.ops("handoff")
        self.assertRegex(out, r"look first: #0001: it went to the supplier in \S+, and state/processed.txt does not hold it any more")
        self.assertNotIn("written: ", out)
        with self.world() as p:
            p.w["orders"][0]["tags"] = ["again"]
        self.assertIn("1 orders ready", self.ops("handoff"))

    def test_a_stop_with_odd_characters_can_be_lifted(self):
        self.ops("day", "write")
        for raw in ("\ufeffwait".encode("utf-16"), b"\xff\x00\x81", "wait\r\n\x07".encode()):
            (self.dir / "ops" / "STOP").write_bytes(raw)
            out = self.ops("restart")
            self.assertIn("page: ", out)
            self.assertIn("the stop is lifted", self.ops("accept", practice.Practice(self.dir).owner_signs(out.split("page: ")[1].split()[0])))

    def test_a_broken_log_in_the_owners_language(self):
        self.ops("day", "write")
        f = self.dir / "ops" / "ledger.jsonl"
        f.write_bytes(f.read_bytes().replace(b'"', b"'", 2))
        env = self.dir / "practice.env"
        for lang, words in (("de", "das Protokoll aller Schritte lässt sich nicht lesen"), ("tr", "yapılan işlerin kaydı okunamıyor"), ("ar-EG", "السجل اللي فيه كل حاجة اتعملت مش بيتقري")):
            env.write_text(re.sub("OWNER_LANG=.*", f"OWNER_LANG={lang}", env.read_text(encoding="utf-8")), encoding="utf-8")
            owner, mine = self.day()
            self.assertIn(words, owner)
            self.assertNotIn("switched on by hand", owner)
            self.assertIn("(note) could not read the audit log: audit log unreadable at line 1", mine)

    def test_warnings_the_owner_reads_in_their_language(self):
        for line in ("ads on other platforms name unknown products ['8000000004']: use the digits of the Shopify id", "2 orders hold only products that are not in state/products.toml: they count as zero income. A retired product keeps its block",
                     "product 8000000004 is not in the store any more and still has ads", "product 8000000004 has no approved_price in state/products.toml: a wrong price in the store would go unnoticed",
                     "ad set 12 has its budget on the campaign or for its lifetime: the caps cannot see it. Move it to the ad set", "Google does not list what is running there (TimeoutError()): single ads there are paused by hand today",
                     "the other ad platform could not be paused (OSError('x')): do it by hand now", "the Meta ad account is not in normal state (account_status 3): look at Account Quality and billing"):
            for lang in ("ar-EG", "ar", "de", "tr"):
                self.assertNotRegex(say(line, lang), r"\b(the|is|are|and|it|not)\b", lang)

    def test_an_ad_whose_product_lost_its_block(self):
        f = self.dir / "products.toml"
        f.write_text(re.sub(r"(?s)\[product\.8000000001\].*?(?=\[product)", "", f.read_text(encoding="utf-8")), encoding="utf-8")
        self.assertIn("belongs to product 8000000001, which has no block in state/products.toml", self.day()[0])


if __name__ == "__main__":
    unittest.main()
