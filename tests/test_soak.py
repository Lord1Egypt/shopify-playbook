"""Weeks of the practice store with random trouble (tests/soak.py), and one small case for each thing such a run has found."""
import multiprocessing
import os
import re
import shutil
import time
import unittest
from pathlib import Path
from unittest import mock

from playbook.ops import practice
from playbook.ops.words import WORDS, say
from tests import soak
from tests.practice_store import Store


def play(seed: int) -> tuple:
    return soak.play(seed, int(os.environ.get("SOAK_DAYS", 60)))[:2]


@unittest.skipUnless(shutil.which("openssl"), "no openssl")
class Soak(unittest.TestCase):
    """SOAK=40 python3 -m unittest tests.test_soak.Soak: 40 seeds of 60 days (SOAK_DAYS), about 3 seconds each on 4 cores. Without it a few short ones, 30 seconds at most."""
    def test_weeks_with_trouble(self):
        n, runs, a = int(os.environ.get("SOAK", 0)), [], time.time()
        if n:
            with multiprocessing.get_context("fork").Pool() as pool:
                runs = pool.map(play, range(1, n + 1), chunksize=1)
        for seed in () if n else (3, 8, 21, 26, 37, 50):
            if time.time() - a < 22:
                runs.append(soak.play(seed, 32, trouble=0.5)[:2])
        bad = [x for b, _ in runs for x in b]
        self.assertEqual(bad, [], "\n".join(bad))
        for k in ("signed", "stops", "restarts", "launches"):       # a driver that does nothing finds nothing
            self.assertGreater(sum(c[k] for _, c in runs), 0, k)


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

    def test_a_winner_is_asked_up_to_the_cap_and_not_a_cent_over(self):
        with self.world() as p:
            for i, usd in {"120001": 4.0, "120002": 2.99, "170001": 1.2, "190001": 0.0}.items():
                p.w["ads"][i].update(budget=usd or 1.0, active=bool(usd))
            p.w["orders"] += [{"id": str(5000000900 + k), "day": "2027-01-1" + str(4 + k % 3), "product": "8000000001", "total": 49.0, "refunded": 0.0, "changed": "2027-01-16", "tracking": {"company": "DHL", "number": f"PRAC90{k}"}, "sent": "2027-01-16"} for k in range(12)]
            p.w["spend"] += [["2027-01-15", "120000", 12.0]]
            p.ship()
        out = self.ops("live", "write")
        self.assertNotIn("could spend 20.0", out)
        self.assertIn("Decision", out + self.ops("requests").replace("raise_budget", "Decision"))
        new = float(re.search(r'"kind": "raise_budget".*?"to": ([\d.]+)', self.ops("requests"))[1])
        self.assertLessEqual((new + 4 + 2.99 + 1.2) * 1.75, 20)
        self.assertGreater((new + 0.02 + 4 + 2.99 + 1.2) * 1.75, 20)

    def test_a_line_written_while_the_log_is_read(self):
        from playbook.ops.guard import Guard
        a, b = (Guard(self.dir / "ops", clock=self.p.clock, key=b"x", public_key="", store=practice.SHOP) for _ in "ab")
        a.log("run")
        read, once = Path.read_bytes, []

        def busy(f):
            raw = read(f)
            if f == a.ledger and not once:
                once.append(1)
                b.log("run")
            return raw
        with mock.patch.object(Path, "read_bytes", busy):
            self.assertEqual(len(a.entries()), 1)        # it said that lines were lost, and nothing could be raised
        self.assertEqual(len(a.entries()), 2)

    def test_an_ad_whose_product_lost_its_block(self):
        f = self.dir / "products.toml"
        f.write_text(re.sub(r"(?s)\[product\.8000000001\].*?(?=\[product)", "", f.read_text(encoding="utf-8")), encoding="utf-8")
        self.assertIn("belongs to product 8000000001, which has no block in state/products.toml", self.day()[0])


if __name__ == "__main__":
    unittest.main()
