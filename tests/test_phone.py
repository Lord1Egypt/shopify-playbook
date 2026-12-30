"""Approvals signed on the owner's phone: the signature check against the RFC's vectors, and the page's own code run in Node."""
import datetime as dt
import json
import re
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path

from playbook import ROOT
from playbook.ops import ed25519
from playbook.ops.guard import Action, Guard, Refused, b64, plain, unb64

POLICY = tomllib.loads((ROOT / "data/ops/policy.toml").read_text(encoding="utf-8"))
PAGE = (ROOT / "tools/approve.html").read_text(encoding="utf-8")
# RFC 8032, section 7.1: public key, message, signature
VECTORS = (
    ("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
     "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
    ("3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
     "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"),
    ("fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025", "af82",
     "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a"),
)


class Curve(unittest.TestCase):
    def test_vectors(self):
        for pub, msg, sig in VECTORS:
            p, m, s = bytes.fromhex(pub), bytes.fromhex(msg), bytes.fromhex(sig)
            self.assertTrue(ed25519.verify(p, m, s))
            self.assertFalse(ed25519.verify(p, m + b"x", s))
            for i in (0, 31, 32, 63):
                bad = bytearray(s)
                bad[i] ^= 1
                self.assertFalse(ed25519.verify(p, m, bytes(bad)))

    def test_weak_and_broken_input(self):
        sig = bytes.fromhex(VECTORS[0][2])
        one = (1).to_bytes(32, "little")           # the neutral point: accepts anything in a careless check
        self.assertFalse(ed25519.verify(one, b"anything", one + bytes(32)))
        for pub in (b"", b"\xff" * 32, bytes(31)):
            self.assertFalse(ed25519.verify(pub, b"", sig))
        self.assertIsNone(ed25519._point((ed25519.P + 3).to_bytes(32, "little")))         # the same point written a second way
        s = int.from_bytes(sig[32:], "little") + ed25519.L         # the same signature written a second way
        self.assertFalse(ed25519.verify(bytes.fromhex(VECTORS[0][0]), b"", sig[:32] + s.to_bytes(32, "little")))


@unittest.skipUnless(shutil.which("node"), "no node")
class Phone(unittest.TestCase):
    """The page's own script signs; the guard, which holds only the public key, checks."""

    @classmethod
    def setUpClass(cls):
        cls.core = re.search(r'<script id="core">(.*?)</script>', PAGE, re.S)[1]
        cls.keys = cls.node("""const k = await crypto.subtle.generateKey("Ed25519", true, ["sign", "verify"]);
          console.log(JSON.stringify({jwk: await crypto.subtle.exportKey("jwk", k.privateKey), pub: b64(new Uint8Array(await crypto.subtle.exportKey("raw", k.publicKey)))}));""")

    @classmethod
    def node(cls, body, *args):
        r = subprocess.run(["node", "--input-type=module", "-", *args], input=cls.core + "\nconst argv = process.argv.slice(2);\n" + body, capture_output=True, text=True, timeout=30)
        if r.returncode:
            raise AssertionError(r.stderr[-600:])
        return json.loads(r.stdout)

    def sign(self, code, when=None, hours=24, key=None):
        return self.node("""const k = await crypto.subtle.importKey("jwk", JSON.parse(argv[0]), "Ed25519", false, ["sign"]);
          console.log(JSON.stringify(await signRequest(argv[1], k, Number(argv[2]), Number(argv[3]))));""",
                         json.dumps(key or self.keys["jwk"]), code, str(hours), str(int((when or self.t).timestamp() * 1000)))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.t = dt.datetime(2027, 1, 5, 9, tzinfo=dt.timezone.utc)
        self.g = Guard(self.dir, policy=POLICY, clock=lambda: self.t, public_key=self.keys["pub"])
        self.live = {"read_at": self.t, "ads_daily_budget_total": 6, "ads_spent_today": 3, "ads_spent_month": 40, "net_result_total": -20}
        self.a = Action("raise_budget", "ad:1", {"from": 2, "to": 4}, 2.0, "رابح: 5 طلبات", "back to 2")

    def go(self, a=None):
        return self.g.execute(a or self.a, lambda p: None, lambda: True, {**self.live, "read_at": self.t}, dry_run=False, current=lambda: 2)["event"]

    def test_the_whole_way(self):
        with self.assertRaisesRegex(Refused, "needs the owner"):
            self.go()
        self.assertIn("up to 2.00 USD", self.g.accept(self.sign(self.g.code_for(self.a.id))))
        self.assertEqual(self.go(), "done")
        self.t += dt.timedelta(days=3)
        with self.assertRaisesRegex(Refused, "needs the owner"):
            self.go()

    def test_nobody_here_can_sign(self):
        with self.assertRaises(Refused):
            self.go()
        for call in (lambda: self.g.approve(self.a.id), lambda: self.g.mandate("raise_budget", 5, 50, 7)):
            with self.assertRaisesRegex(Refused, "phone only"):
                call()
        other = self.node('const k = await crypto.subtle.generateKey("Ed25519", true, ["sign", "verify"]); console.log(JSON.stringify(await crypto.subtle.exportKey("jwk", k.privateKey)));')
        good = self.sign(self.g.code_for(self.a.id))
        big = b64(json.dumps({**json.loads(unb64(good.split(".")[1])), "cost_usd": 90, "params": {"from": 2, "to": 92}}).encode())
        for bad in (self.sign(self.g.code_for(self.a.id), key=other), good[:-4] + "AAAA", ".".join([good.split(".")[0], big, *good.split(".")[2:]]), "", "pba1.a.b.c"):
            with self.assertRaises(Refused):
                self.g.accept(bad)
        # a file put there by hand, without the signature behind it
        (self.dir / "approvals").mkdir(exist_ok=True)
        (self.dir / "approvals" / f"{self.a.id}.json").write_text(json.dumps({"id": self.a.id, "kind": "raise_budget", "nonce": "x", "from": self.t.isoformat(), "until": "2030-01-01T00:00:00+00:00"}))
        with self.assertRaisesRegex(Refused, "not signed"):
            self.go()

    def test_once_in_time_and_never_after_a_stop(self):
        with self.assertRaises(Refused):
            self.go()
        code = self.g.code_for(self.a.id)
        token = self.sign(code)
        self.g.accept(token)
        with self.assertRaisesRegex(Refused, "already signed and used"):
            self.g.accept(token)
        with self.assertRaisesRegex(Refused, "not valid at this time"):
            self.g.accept(self.sign(code, self.t - dt.timedelta(hours=25)))
        with self.assertRaisesRegex(Refused, "longer than the rules"):
            self.g.accept(self.sign(code, hours=500))
        late = self.sign(code)
        self.t += dt.timedelta(minutes=5)
        self.g.stop("owner")
        with self.assertRaisesRegex(Refused, "already signed|is stopped"):
            self.g.accept(late)
        restart = self.sign(self.g.code_for_restart())
        self.g.accept(restart)
        self.assertIsNone(self.g.stopped)
        with self.assertRaisesRegex(Refused, "needs the owner"):       # the approval from before the stop stays void
            self.go()
        with self.assertRaisesRegex(Refused, "already signed|is stopped"):
            self.g.accept(late)

    def test_a_signature_fits_one_store_one_moment_one_use(self):
        with self.assertRaises(Refused):
            self.go()
        # another store with the same owner and the same request
        with tempfile.TemporaryDirectory() as tmp:
            other = Guard(Path(tmp), policy=POLICY, clock=lambda: self.t, public_key=self.keys["pub"], store="second.myshopify.com")
            token = self.sign(self.g.code_for_mandate("raise_budget", 5, 50, 7))
            with self.assertRaisesRegex(Refused, "signed for the store"):
                other.accept(token)
        # the same code signed twice
        code = self.g.code_for(self.a.id)
        one, two = self.sign(code), self.sign(code)
        self.g.accept(one)
        with self.assertRaisesRegex(Refused, "already signed"):
            self.g.accept(two)
        # an older, larger mandate held back and handed in after a smaller one
        big = self.sign(self.g.code_for_mandate("raise_budget", 9, 90, 7))
        self.g.accept(self.sign(self.g.code_for_mandate("raise_budget", 1, 10, 7)))
        with self.assertRaisesRegex(Refused, "newer mandate"):
            self.g.accept(big)

    def test_a_mandate_written_by_hand_keeps_the_rules(self):
        """Anyone may write a code. The owner may sign it, the limits of the policy still hold."""
        base = {"type": "mandate", "kind": "raise_budget", "per_day_usd": 5, "total_usd": 50, "days": 7, "serial": "s", "after": ""}
        for change, why in (({"days": 60}, "at most"), ({"kind": "change_price"}, "cannot be covered"), ({"total_usd": -1}, "positive")):
            with self.assertRaisesRegex(Refused, why):
                self.g.accept(self.sign(self.g._code({**base, **change})))
        token = self.sign(self.g.code_for_mandate("raise_budget", 5, 50, 7))
        (self.dir / "STOP").touch()
        with self.assertRaisesRegex(Refused, "is stopped"):
            self.g.accept(token)

    def test_restart_lifts_only_the_stop_it_showed(self):
        self.g.stop("read-back mismatch")
        r = self.sign(self.g.code_for_restart())
        self.t += dt.timedelta(minutes=5)
        self.g.stop("total loss limit")
        self.assertIn("read-back mismatch", self.g.stopped)
        with self.assertRaisesRegex(Refused, "another stop"):
            self.g.accept(r)
        # two stops made by hand, both empty files
        self.g.accept(self.sign(self.g.code_for_restart()))
        (self.dir / "STOP").touch()
        r1, r2 = self.sign(self.g.code_for_restart()), self.sign(self.g.code_for_restart())
        self.g.accept(r2)
        (self.dir / "STOP").touch()
        with self.assertRaisesRegex(Refused, "another stop"):
            self.g.accept(r1)
        self.assertIsNotNone(self.g.stopped)

    def test_a_stop_by_hand_ends_approvals_also_after_the_restart(self):
        for _ in range(2):
            with self.assertRaises(Refused):
                self.go()
            self.g.accept(self.sign(self.g.code_for(self.a.id)))
            (self.dir / "STOP").touch()             # nobody runs the loop while the file is there
            self.g.accept(self.sign(self.g.code_for_restart()))
            with self.assertRaisesRegex(Refused, "needs the owner"):
                self.go()

    def test_a_fast_phone_clock_changes_nothing(self):
        ahead = self.t + dt.timedelta(minutes=9)
        self.g.accept(self.sign(self.g.code_for_mandate("raise_budget", 5, 17, 7), ahead))
        self.assertEqual(self.go(), "done")                 # 2 USD a day until the end: 16 of the 17 are used up
        self.live["ads_daily_budget_total"] = 2
        with self.assertRaisesRegex(Refused, "needs the owner"):
            self.go(Action("raise_budget", "ad:2", {"from": 2, "to": 3}, 1.0))
        code = self.g.code_for_mandate("raise_budget", 4, 40, 7)
        late = self.sign(code, self.t + dt.timedelta(minutes=9))
        self.g.stop("owner")
        self.g.accept(self.sign(self.g.code_for_restart()))
        with self.assertRaisesRegex(Refused, "there was a stop"):
            self.g.accept(late)

    def test_page_and_guard_refuse_what_cannot_be_shown_exactly(self):
        good = {"type": "action", "store": "", "kind": "raise_budget", "target": "ad:1", "params": {"from": 2, "to": 4}, "cost_usd": 2.0, "reason": "سبب\nثاني", "undo": "", "serial": "a", "after": ""}
        ltr = chr(0x202E)
        bad = [{**good, "target": {"a": 1}}, {**good, "target": "ad:1" + ltr}, {**good, "params": {"order": 9007199254740993}}, {**good, "params": {"x": [1]}}, {**good, "extra": 1},
               {**good, "cost_usd": "2"}, {k: v for k, v in good.items() if k != "store"}, {**good, "params": {"price": "9" + chr(0x200B)}}, {**good, "type": "other"}]
        code = lambda d: "pbq1." + b64(json.dumps(d, ensure_ascii=False, sort_keys=True).encode())       # noqa: E731
        read = self.node("console.log(JSON.stringify(JSON.parse(argv[0]).map(c => { try { readRequest(c); return true; } catch (e) { return false; } })));", json.dumps([code(good), *map(code, bad)]))
        self.assertEqual(read, [True] + [False] * len(bad))
        plain(good)
        for d in bad:
            with self.subTest(d), self.assertRaises(Refused):
                plain(d)

    def test_mandate(self):
        self.g.accept(self.sign(self.g.code_for_mandate("raise_budget", 5, 50, 7)))
        self.assertEqual(self.go(), "done")
        self.live["ads_daily_budget_total"] = 2
        f = self.dir / "mandates" / "raise_budget.json"
        f.write_text(f.read_text().replace('"per_day_usd": 5', '"per_day_usd": 500'))          # the copy is not what counts
        with self.assertRaisesRegex(Refused, "needs the owner"):
            self.go(Action("raise_budget", "ad:2", {"from": 2, "to": 5.5}, 3.5))
        with self.assertRaises(Refused):
            self.g.code_for_mandate("change_price", 1, 1, 1)

    def page(self, lang: str, *steps: str) -> dict:
        """The page's second script on a stand-in for the browser, for a phone that speaks `lang`. steps: JavaScript that fills `out`."""
        ui = re.findall(r"<script>(.*?)</script>", PAGE, re.S)[0]
        tags = [dict(re.findall(r'([\w-]+)="([^"]*)"', t)) for t in re.findall(r"<(?:h1|p|button|label|div|dl|section|textarea|select)\b([^>]*)>", PAGE)]
        return self.node("""
          const node = () => ({hidden: false, value: "", textContent: "", kids: [], append(...k) { this.kids.push(...k); }, replaceChildren() { this.kids = []; }, dataset: {}, select() {}});
          const els = {}, marked = [], saved = {}, out = {};
          for (const t of JSON.parse(argv[0])) { const n = node(); if (t.id) els[t.id] = n; if (t["data-t"]) { n.dataset.t = t["data-t"]; marked.push(n); } if (t["data-copy"]) n.dataset.copy = t["data-copy"]; }
          globalThis.document = {documentElement: {}, title: "", getElementById: i => els[i], createElement: node, querySelectorAll: q => marked.filter(n => q === "[data-t]" || n.dataset.copy)};
          Object.defineProperty(globalThis, "navigator", {value: {language: argv[3], languages: [argv[3], "xx"], clipboard: {writeText: async () => {}}}, configurable: true});
          globalThis.localStorage = {m: {}, getItem(k) { return this.m[k] ?? null; }, setItem(k, v) { this.m[k] = v; }}; globalThis.location = {hash: "", pathname: "/"}; globalThis.history = {replaceState() {}};
          const later = r => { setTimeout(() => r.onsuccess && r.onsuccess(), 0); return r; };
          globalThis.indexedDB = {open: () => later({result: {createObjectStore() {}, transaction: () => ({objectStore: () => ({
            put: (v, k) => { saved[k] = v; return later({}); }, get: k => later({result: saved[k]})})})}})};
          const wait = ms => new Promise(r => setTimeout(r, ms));
          const said = () => [document.title, els.title.textContent, els.note.textContent, ...marked.map(n => n.textContent), ...els.rows.kids.map(k => k.textContent)];
          (0, eval)(argv[1].replace('"use strict";', "") + "\\n;globalThis.WORDS = WORDS; globalThis.pick = pick;");
          await wait(20);
          """ + "\n".join(steps) + "\nconsole.log(JSON.stringify(out));", json.dumps(tags), self.core + ui, self.code, lang)

    def test_the_buttons_of_the_page(self):
        """Key once, request read, big number shown, answer accepted by the guard."""
        with self.assertRaises(Refused):
            self.go()
        self.code = self.g.code_for(self.a.id)
        out = self.page("ar-EG", """
          out.before = {first: els.first.hidden, ask: els.ask.hidden};
          await els.make.onclick(); await wait(50);
          els.in.value = argv[2]; els.open.onclick();
          out.shown = {title: els.title.textContent, rows: els.rows.kids.map(k => k.textContent), bad: els.bad.hidden, show: els.show.hidden};
          await els.yes.onclick(); out.answer = els.out.value;
          els.in.value = argv[2].slice(0, -7); els.open.onclick();
          out.readable = true; try { await crypto.subtle.exportKey("pkcs8", saved.pair.privateKey); } catch (e) { out.readable = false; }
          out.pub = els.pub.value; out.broken = els.bad.hidden; out.dir = document.documentElement.dir;
          els.in.value = argv[2]; els.open.onclick(); const quiet = els.refused.hidden; els.no.onclick(); out.no = [quiet, els.refused.hidden, els.refused.textContent, els.show.hidden];
        """)
        self.assertEqual(out["before"], {"first": False, "ask": True})
        self.assertEqual(out["shown"]["title"], "زيادة ميزانية إعلان")
        self.assertIn("2.00 دولار زيادة في اليوم في المتوسط، لحد ما حد يوقفه أو ينزله", out["shown"]["rows"])
        self.assertIn("ad:1", out["shown"]["rows"])
        self.assertTrue(out["shown"]["bad"])
        self.assertFalse(out["broken"])
        self.assertEqual(out["no"], [True, False, "مفيش حاجة اتوافق عليها. ابعت لأ وخلاص.", True])        # "no" says what happened
        self.assertFalse(out["readable"])
        self.assertEqual(out["dir"], "rtl")
        self.t = dt.datetime.now(dt.timezone.utc)
        g = Guard(self.dir, policy=POLICY, clock=lambda: self.t, public_key=out["pub"])
        self.assertIn("approved once", g.accept(out["answer"]))

    def test_every_language_says_everything(self):
        """Same keys everywhere, no word of another language left over, and the owner's choice beats the phone's language."""
        a = Action("activate_ad", "google: NL shopping", {"from": 0.0, "to": 3.0, "worst_day": 6.0, "stop_after": 70.0, "most_total": 80.0, "until": "2027-02-28", "who": "x"}, 3.0, "why", "")
        with self.assertRaises(Refused):
            self.go(a)
        self.code = self.g.code_for(a.id)
        mandate, odd = self.g.code_for_mandate("raise_budget", 5, 50, 7), self.g._code({"type": "action", "kind": "toString", "target": "x", "params": {"constructor": 1}, "cost_usd": 0, "reason": "", "undo": "", "serial": "s", "after": ""})
        self.g.stop("owner")
        others = json.dumps([mandate, odd, self.g.code_for_restart()])
        out = self.page("de-AT", f"const more = {others};", """
          const flat = (o, p = "") => Object.entries(o).flatMap(([k, v]) => typeof v === "string" ? [p + k] : flat(v, p + k + "."));
          out.keys = Object.fromEntries(Object.entries(WORDS).map(([l, w]) => [l, flat(w).sort().join(" ")]));
          out.empty = Object.entries(WORDS).flatMap(([l, w]) => Object.values(w).flatMap(v => typeof v === "string" ? [v] : Object.values(v)).filter(v => !v.trim()).map(() => l));
          out.slots = Object.entries(WORDS).flatMap(([l, w]) => ["raise", "daily", "once", "month", "year", "days"].filter(k => w[k].split("{x}").length !== 2).map(k => l + k));
          out.marks = marked.map(n => n.dataset.t).filter(k => typeof WORDS.en[k] !== "string");
          out.first = [document.documentElement.lang, document.documentElement.dir];
          els.in.value = argv[2]; els.open.onclick();
          out.said = {};
          for (const l of Object.keys(WORDS)) { els.lang.value = l; els.lang.onchange(); out.said[l] = [document.documentElement.dir, ...said()]; }
          for (const c of more) for (const l of Object.keys(WORDS)) { els.lang.value = l; els.lang.onchange(); els.in.value = c; els.open.onclick(); out.said[l].push(...said()); out.said[l].push(els.show.hidden ? "HIDDEN" : "ok"); }
          els.lang.value = "ro"; els.lang.onchange();
          out.kept = pick();
        """)
        self.assertEqual(set(out["keys"]), {"en", "de", "fr", "nl", "tr", "ro", "es", "ar"})
        self.assertEqual(set(re.findall(r'<option value="(\w+)">', PAGE)), set(out["keys"]))
        self.assertEqual(len(set(out["keys"].values())), 1)
        self.assertEqual((out["empty"], out["slots"], out["marks"], out["first"], out["kept"]), ([], [], [], ["de", "ltr"], "ro"))
        for lang, said in out["said"].items():
            text = " ".join(said)
            self.assertEqual(said[0], "rtl" if lang == "ar" else "ltr")
            self.assertNotIn("undefined", text, lang)
            self.assertNotIn("HIDDEN", text, lang)
            self.assertNotIn("native code", text, lang)
            self.assertEqual(bool(re.search("[\u0600-\u06ff]", text)), lang == "ar", lang)
            for raw in ("most_total", "stop_after", "worst_day", "{x}"):
                self.assertNotIn(raw, text, lang)
            self.assertTrue(any(("3.00" if lang in ("en", "ar") else "3,00") in x for x in said) and "80" in said and "2027-02-28" in said, lang)
        self.assertIn("Anzeige einschalten", out["said"]["de"])

    def test_the_language_of_the_phone(self):
        self.code = ""
        for phone, lang in (("nl-BE", "nl"), ("ro", "ro"), ("ar-SA", "ar"), ("ja-JP", "en"), ("", "en"), ("constructor", "en")):
            self.assertEqual(self.page(phone, "out.lang = document.documentElement.lang; out.make = els.make.textContent;")["lang"], lang, phone)

    def test_the_page_calls_nobody(self):
        self.assertIn("default-src 'none'", PAGE)
        self.assertNotRegex(PAGE, r"fetch\(|XMLHttpRequest|WebSocket|sendBeacon|<(img|link|iframe)|src=|https?://")


if __name__ == "__main__":
    unittest.main()
