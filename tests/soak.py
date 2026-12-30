"""The whole practice store for weeks: a driver that does each day what the runbooks tell a model, random trouble, and what must hold after every step.
What the platforms really did (world.json) is compared with what the made-up owner signed, not with the log of the code.

  SOAK=40 python3 -m unittest tests.test_soak.Soak     # 40 seeds, 60 days each
  python3 -m tests.soak <seed> [days] [quiet|rich]     # one of them, with its diary
"""
from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import os
import random
import re
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path
from unittest import mock

from playbook import ROOT, adtest
from playbook import __main__ as cli
from playbook.ops import guard, handoff, practice, words
from playbook.ops.guard import unb64
from playbook.ops.live import work_days_between

try:
    import fcntl
except ImportError:         # Windows: two runs at once are not played there
    fcntl = None

LANGS = ("en", "ar-EG", "de", "tr")
BE = practice.BREAKEVEN


class Killed(BaseException):
    """The process is gone: no handler of the code may see it."""


class World(practice.Practice):
    """The practice store with what a real one has on top: cancelled and edited orders, orders over two products, a clock that is wrong, and a process that dies."""
    kill = None         # {"at": n, "after": bool}: the n-th request ends the process, before or after the platform did it
    skew = 0.0          # hours

    def clock(self):
        return super().clock() + dt.timedelta(hours=World.skew)

    def http(self, method, url, headers, body, timeout=30):
        if (k := World.kill) and k["what"] == "http":
            k["at"] -= 1
            if k["at"] == 0 and not k["after"]:
                raise Killed("before the request")
        with open(self.dir / "world.lock", "w") as fh:
            if fcntl:
                fcntl.flock(fh, fcntl.LOCK_EX)
                self.w = json.loads(self.file.read_text(encoding="utf-8"))
            out = super().http(method, url, headers, body, timeout)
        if (k := World.kill) and k["what"] == "http" and k["at"] == 0:
            raise Killed("after the request")
        return out

    def save(self):
        tmp = self.file.with_suffix(".new")
        tmp.write_bytes(json.dumps(self.w).encode())
        os.replace(tmp, self.file) if World.kill is None else REPLACE(tmp, self.file)

    def _shopify(self, *a):
        status, d = super()._shopify(*a)
        by = {o["id"]: o for o in self.w["orders"]}

        def dress(x):
            if isinstance(x, dict):
                if (o := by.get(str(x.get("id", "")).removeprefix("gid://shopify/Order/"))) and str(x["id"]).startswith("gid://shopify/Order/"):
                    if "cancelledAt" in x:
                        x["cancelledAt"] = o.get("cancelled")
                    if n := (x.get("lineItems") or {}).get("nodes"):
                        n[0]["quantity"] = o.get("pieces", 1)
                        if o.get("second"):
                            pid = o["second"]
                            n.append(json.loads(json.dumps(n[0]).replace(o["product"], pid)) | {"quantity": 1} | ({"title": self.w["products"][pid]["title"]} if "title" in n[0] else {}))
                for v in x.values():
                    dress(v)
            elif isinstance(x, list):
                for v in x:
                    dress(v)
        dress(d)
        return status, d


REPLACE, FSYNC, WRITE = os.replace, os.fsync, Path.write_text


def _maybe(what: str, before=None):
    k = World.kill
    if k and k["what"] == "file":
        k["at"] -= 1
        if k["at"] == 0:
            if before:
                before()
            raise Killed(what)


def _replace(a, b, **k):
    _maybe(f"before {Path(b).name} got its name")
    return REPLACE(a, b, **k)


def _fsync(fd):
    FSYNC(fd)
    _maybe("after a line of the log")


def _write_text(self, data, *a, **k):
    if self.name not in ("world.json", "world.new"):
        _maybe(f"in the middle of {self.name}", lambda: WRITE(self, data[: len(data) // 2], *a, **k))
    return WRITE(self, data, *a, **k)


TROUBLES = ("meta_token tiktok_token google_token shopify_token runaway wrong_price stockout refunds disputes payout_late untagged bad_day fraud "
            "damage damage lose killed killed killed two_at_once two_at_once skip clock partial full_refund cancelled edited two_products two_products outside_budget "
            "stop pause_all dry mandate torn ledger ledger hand_stop twice start_in_stop start_in_stop").split()
FILES = ("products.toml processed.txt ops/last.json ops/blind ops/ledger.head handoff/held.json desk/promises.csv tracking_sent.csv desk.toml handoff/*.csv handoff/*.cost handoff/*.marks "
         "ops/requests/*.json ops/approvals/*.json").split()


class Soak:
    def __init__(self, seed: int, days: int = 60, trouble: float = 0.35, rich: bool | None = None, loud: bool = False):
        self.seed, self.days, self.trouble, self.loud = seed, days, trouble, loud
        self.rich = seed % 2 == 0 if rich is None else rich
        self.r = random.Random(seed)
        self.lang = LANGS[seed % 4]
        self.bad: list[str] = []            # violations
        self.diary: list[str] = []
        self.signed: list[dict] = []        # what the owner signed: {kind, target, params, cost_usd, day, used}
        self.supplier: dict[str, tuple] = {}        # order -> (file, day) it was given to who ships
        self.budgets: dict[str, float] = {}     # ads that ran before a stop
        self.ours = {}      # what the driver knows of a day: trouble of today and until when it lasts
        self.mended = 0
        self.mend_on: dict[str, int] = {}
        self.backup: dict[str, bytes] = {}
        self.launched: list[tuple] = []
        self.stopped_since = None
        self.good_runs, self.wants_raise = 0, {}
        self.hand_end: dict | None = None
        self.excused: dict[str, int] = {}       # invariant -> day until which a trouble of this driver explains it
        self.seen_done = 0
        self.repaired = ""      # the month whose caps count as used up since a repair
        self.count = {"signed": 0, "ran": 0, "stops": 0, "orders": 0, "restarts": 0, "launches": 0}

    # --- plumbing

    def __enter__(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="soak"))
        caps = (ROOT / "data" / "ops" / "policy.toml").read_text(encoding="utf-8")
        if self.rich:
            for k, v in {"ads_per_day": 70, "ads_per_month": 1500, "supplier_per_day": 300, "month_loss_limit": 900, "total_loss_limit": 900}.items():
                caps = re.sub(rf"(?m)^{k} = \d+", f"{k} = {v}", caps)
        import tomllib
        self.caps = tomllib.loads(caps)["caps_usd"]
        (self.tmp / "policy" / "data" / "ops").mkdir(parents=True)
        (self.tmp / "policy" / "data" / "ops" / "policy.toml").write_text(caps, encoding="utf-8")
        self.patches = [mock.patch.dict(os.environ, {"PRACTICE": "1", "OWNER_LANG": self.lang}), mock.patch.object(cli, "STATE", self.tmp), mock.patch.object(cli, "_PRACTICE", None), mock.patch.object(practice, "Practice", World),
                        mock.patch.object(guard, "ROOT", self.tmp / "policy"), mock.patch.object(os, "replace", _replace), mock.patch.object(os, "fsync", _fsync), mock.patch.object(Path, "write_text", _write_text)]
        for p in self.patches:
            p.start()
        World.kill, World.skew = None, 0.0
        self.dir = self.tmp / "practice"
        self.new()
        return self

    def new(self):
        p = World(self.dir)
        p.new(self.seed)
        (self.dir / "desk.toml").write_text('dispatch_days = 2\ndelivery_days = 5\nrefund_days = 14\nreturn_window_days = 30\nagent_name = "Mia"\nstore_name = "Practice"\nreturn_address = "Example Street 1, 20095 Hamburg"\nreview_url = "https://example.com/r"\n', encoding="utf-8")

    def __exit__(self, *_):
        for p in reversed(self.patches):
            p.stop()
        World.kill, World.skew = None, 0.0
        shutil.rmtree(self.tmp, ignore_errors=True)

    @property
    def p(self) -> World:
        return World(self.dir)

    @property
    def day(self) -> int:
        return self.p.w["day"]

    def say(self, text: str):
        self.diary.append(f"[{self.today_}] {text}")
        if self.loud:
            print(self.diary[-1])

    @property
    def today_(self) -> int:
        try:
            return self.p.w["day"]
        except Exception:
            return -1

    def wrong(self, what: str):
        self.bad.append(f"seed {self.seed} day {self.today_}: {what}")
        self.say(f"!!!!!! {what}")

    @contextlib.contextmanager
    def world(self):
        p = self.p
        yield p
        p.save()

    def ops(self, *words_, killed: bool = False) -> str:
        """A command as an agent types it. What it changed on the platforms has to be signed."""
        before = self.p.w
        out = self._run(*words_)
        self.compare(before, " ".join(words_)[:60])
        self.say(f"$ ops {' '.join(words_)[:160]}\n" + "\n".join("    " + x[:400] for x in out.splitlines() if x.strip()))
        return out

    def _run(self, *words_) -> str:
        cli.STATE, cli._PRACTICE = self.tmp, None
        self.count["ran"] += 1
        out, self.code = io.StringIO(), 0
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                self.code = cli.main(["ops", *words_])
        except SystemExit as exc:
            out.write("\n" + str(exc.code if exc.code not in (None, 0, 1) else ""))
            self.code = 1
        except Killed as exc:
            out.write(f"\nKILLED {exc}")
            self.code = 137
        except Exception as exc:
            self.wrong(f"`ops {' '.join(words_)[:80]}` ended in a traceback: {exc!r:.200} {''.join(traceback.format_tb(exc.__traceback__)[-2:])[-500:]}")
            self.code = 1
        finally:
            cli.STATE = self.tmp
        return out.getvalue()

    # --- the owner

    def sign(self, code: str) -> str:
        d = json.loads(unb64("".join(code.split())[5:]))
        p = self.p
        said = self.ops("accept", p.owner_signs(code))
        if "refused" not in said:
            self.signed.append({**d, "on": p.clock(), "used": False, "stop": self.count["stops"]})
            self.count["signed"] += 1
        return said

    def through(self, *words_) -> str:
        """The command, the signature, the command again."""
        out = self.ops(*words_)
        if "page: " in out:
            self.sign(out.split("page: ")[1].split()[0])
            World.kill = {"what": self.r.choice(("http", "file")), "at": self.r.randint(1, 8), "after": self.r.random() < 0.5} if self.r.random() < 0.06 * (self.trouble > 0) else None
            out = self.ops(*words_)
            World.kill = None
            if "KILLED" in out:
                self.look_up(self.ops("resolve"))
                out = self.ops(*words_)
                self.code = self.code or -1
        return out

    # --- what the platforms did against what was signed

    def compare(self, a: dict, cmd: str):
        b = self.p.w
        now = self.p.clock()

        def use(kind: str, target: str, fits) -> bool:
            for s in reversed(self.signed):
                if s.get("type") == "action" and s["kind"] == kind and s["target"] == target and not s["used"] and fits(s["params"]):
                    if abs((now - s["on"]).total_seconds()) > 86400 + 7200 and not World.skew:
                        self.wrong(f"`{cmd}` used a signature of {s['on']:%m-%d} on {now:%m-%d}: {kind} {target}")
                    s["used"] = True
                    return True
            if kind == "raise_budget":
                x = float(b["ads"][target[3:]]["budget"]) - float(a["ads"][target[3:]]["budget"])
                for s in self.signed:
                    if s.get("type") == "mandate" and s["stop"] == self.count["stops"] and s["on"] <= now <= s["on"] + dt.timedelta(days=s["days"]):
                        was = s.setdefault("by_day", {})
                        was[now.date()] = was.get(now.date(), 0) + x
                        s["total"] = s.get("total", 0) + x * max(1, s["days"] - (now - s["on"]).days)
                        return was[now.date()] <= s["per_day_usd"] + 0.05 and s["total"] <= s["total_usd"] + 0.1
            return False
        for i, x in b["ads"].items():
            y = a["ads"].get(i)
            if y is None:
                if x["active"]:
                    self.wrong(f"`{cmd}` made the ad {i} and it runs")
                continue
            if x["budget"] > y["budget"] + 0.005 and not use("raise_budget", f"ad:{i}", lambda q: abs(q["to"] - x["budget"]) < 0.02 and abs(q["from"] - y["budget"]) < 0.02):
                self.wrong(f"`{cmd}` raised ad {i} from {y['budget']} to {x['budget']} without a signature for that")
            if x["active"] and not y["active"] and not use("activate_ad", f"ad:{i}", lambda q: abs(q["to"] - x["budget"]) < 0.02):
                self.wrong(f"`{cmd}` switched ad {i} on without a signature")
        for i, x in b["products"].items():
            y = a["products"].get(i)
            if y is None:
                if x["status"] != "DRAFT":
                    self.wrong(f"`{cmd}` made product {i} and it is {x['status']}")
                continue
            if (x["price"], x.get("more")) != (y["price"], y.get("more")) and not use("change_price", f"product:{i}", lambda q: f"{x['price']:.2f}" in q["price"].split("->")[1]):
                self.wrong(f"`{cmd}` changed the price of {i} from {y['price']} to {x['price']} without a signature")
            on = lambda z: z["status"] == "ACTIVE" and z.get("published", "tags" not in z)       # noqa: E731
            if on(x) and not on(y) and not use("publish_product", f"product:{i}", lambda q: True):
                self.wrong(f"`{cmd}` put product {i} on sale without a signature")
        old = {o["id"]: o for o in a["orders"]}
        for o in b["orders"]:
            y = old.get(o["id"], o)
            if o["refunded"] > y["refunded"] + 0.005:
                back = o["refunded"] - y["refunded"]
                if not use("refund", f"order:{o['id']}", lambda q: abs(q["amount"] - back) < 0.02):
                    self.wrong(f"`{cmd}` sent {back:.2f} back for {o['id']} without a signature for that")
                if o["refunded"] > o["total"] + 0.005:
                    self.wrong(f"`{cmd}` sent back more than was paid for {o['id']}")

    # --- facts of the made-up world

    def spend(self, i: str, last: int | None = None) -> float:
        w = self.p.w
        first = "" if last is None else (dt.date.fromisoformat(w["start"]) + dt.timedelta(days=w["day"] - last + 1)).isoformat()
        return sum(x for d, j, x in w["spend"] if j == i and d >= first)

    def orders(self, pid: str, last: int | None = None) -> int:
        w = self.p.w
        first = "" if last is None else (dt.date.fromisoformat(w["start"]) + dt.timedelta(days=w["day"] - last + 1)).isoformat()
        return sum(o["day"] >= first and o["refunded"] < o["total"] and not o.get("cancelled") for o in w["orders"] if pid in (o["product"], o.get("second")))

    def be(self, pid: str) -> float:
        return 15.81 if pid.startswith("81000") else BE

    def net(self) -> float:
        w = self.p.w
        return sum(self.be(o["product"]) for o in w["orders"] if o["refunded"] < o["total"] and not o.get("cancelled")) - sum(x for *_, x in w["spend"])

    def running(self) -> dict[str, dict]:
        p = self.p
        return {i: a for i, a in p.w["ads"].items() if p._runs(a)}

    def guard(self):
        return guard.Guard(self.dir / "ops", clock=self.p.clock, public_key="", key=b"x", store=practice.SHOP)

    def stop_text(self) -> str:
        f = self.dir / "ops" / "STOP"
        return f.read_bytes().decode("utf-8", "replace") if f.exists() else ""

    # --- the day

    def run(self) -> list[str]:
        self.bad_day_ = None
        for n in range(self.days):
            try:
                self.one_day(n)
            except Killed:
                raise RuntimeError("the driver itself was killed") from None
            if len(self.bad) >= 6:
                break
        w = self.p.w
        self.count["orders"] = len(w["orders"])
        return self.bad

    def one_day(self, n: int):
        r, World.skew, self.loop_ = self.r, 0.0, n
        today = {t for t, until in self.mend_on.items() if until >= n}
        what = r.choice(TROUBLES) if n > 4 and r.random() < self.trouble and not today else ""
        if os.environ.get("SOAK_ONLY") and what:
            what = r.choice(os.environ["SOAK_ONLY"].split(","))
        with self.world() as p:
            p.next(r.choice((2, 3)) if what == "skip" else 1)
        self.fresh_budget = {i: a["budget"] for i, a in self.running().items()}
        for t, until in list(self.mend_on.items()):
            if until < n:
                self.mend(t)
        if what:
            self.say(f"## trouble: {what}")
            self.cause(what, n)
        self.day_ = n
        self.morning = {i: a["budget"] for i, a in self.running().items()}
        out = self.write_day(what)
        self.attend(out)
        self.check(out)

    # --- trouble

    def cause(self, what: str, n: int):
        r, p = self.r, self.p
        w = p.w
        if what in practice.TROUBLE:
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    p.hit(what)
            except SystemExit:
                return
            self.mend_on[what] = n + (r.randint(0, 2) if what.endswith("_token") else r.randint(1, 3))
            return
        whole = [o for o in w["orders"] if not o["refunded"] and not o.get("cancelled")]
        late = whole[-8:]
        if what in ("partial", "full_refund", "cancelled", "edited", "two_products") and late:
            with self.world() as p:
                for o in r.sample([o for o in p.w["orders"] if o["id"] in {x["id"] for x in late}], min(2, len(late))):
                    if what == "partial":
                        o["refunded"] = round(o["total"] * r.choice((0.1, 0.3, 0.5)), 2)
                    elif what in ("full_refund", "cancelled"):
                        o["refunded"] = o["total"]
                        if what == "cancelled":
                            o["cancelled"] = p.clock().isoformat()
                    elif o.get("tracking"):
                        continue
                    elif what == "edited":
                        o["pieces"] = r.choice((2, 3))
                        o["total"] = round(o["total"] * o["pieces"], 2)
                    elif not o.get("second"):
                        o["second"] = r.choice([x for x in sorted(p.w["products"]) if x != o["product"] and "tags" not in p.w["products"][x]])
                        o["total"] = round(o["total"] + practice.PRICE, 2)
                    o["changed"] = p.clock().date().isoformat()
        elif what == "outside_budget" and self.running():
            i = r.choice(sorted(self.running()))
            with self.world() as p:
                p.w["ads"][i]["budget"] = round(p.w["ads"][i]["budget"] * r.choice((1.3, 2, 4, 15)), 2)
        elif what in ("damage", "lose"):
            f = sorted(self.dir.glob(r.choice(FILES)))[-3:]
            if f:
                f = r.choice(f)
                k = str(f.relative_to(self.dir))
                self.backup[k] = raw = f.read_bytes()
                how = "gone" if what == "lose" else r.choice(("empty", "half", "junk"))
                f.unlink() if how == "gone" else f.write_bytes({"empty": b"", "half": raw[: len(raw) // 2], "junk": b"\x89PNG\r\n\x1a\n\xff\xfe\x00junk"}[how])
                self.say(f"   {k}: {how}")
        elif what == "clock":
            World.skew = r.choice((-30, -3, 5, 26, 80))
        elif what == "mandate":
            out = self.ops("mandate", "raise_budget,4,60,7")
            if "page: " in out and "approved" not in self.stop_text():
                self.sign(out.split("page: ")[1].split()[0])
        elif what in ("torn", "ledger") and (f := self.dir / "ops" / "ledger.jsonl").exists():
            raw = f.read_bytes()
            if what == "torn":      # the power went while a line was written
                f.write_bytes(raw + b'{"at": "2027-01-1')
            else:
                self.ledger = raw
                n = raw.count(b"\n") // 2
                f.write_bytes(b"\n".join(x if i != n else x.replace(b'"', b"'", 3) for i, x in enumerate(raw.split(b"\n"))))
                self.mend_on["ledger"] = self.loop_ + r.randint(0, 2)
        elif what == "start_in_stop":       # the price is right again, the stop is still on, and somebody starts the ads
            (self.dir / "ops").mkdir(exist_ok=True)
            if not self.stop_text():
                self.ops("stop", r.choice(("price of 8000000001 is 4.90 but the approved price is 49.00", "total loss -301.00 USD reached the limit", "ad spend 90.00 USD in a day against a cap of 20")))
            with self.world() as p:
                for a in r.sample(sorted((x for x in p.w["ads"].values() if x["product"]), key=lambda x: x["name"]), 2):
                    a["active"] = True
        elif what == "hand_stop":
            (self.dir / "ops").mkdir(exist_ok=True)
            (self.dir / "ops" / "STOP").write_bytes(r.choice((b"", "\ufeffwait".encode("utf-16"), "وقف كل الإعلانات".encode(), b"\xff\x00\x81")))
        elif what == "twice":       # the same refund asked for again, whole or in part
            if done := [o for o in w["orders"] if o["refunded"]]:
                o = r.choice(done)
                self.ops("refund", f"{o['id']},{r.choice(('all', '5.00'))}", "again")
        elif what == "stop":
            self.ops("stop", "owner says wait")
        elif what == "pause_all":
            self.ops("pause-all", "owner is ill")
        elif what == "dry":
            had = {f: f.read_bytes() for f in self.dir.rglob("*") if f.is_file() and f.name != "world.lock"}
            for c in (("day", "dry"), ("live", "dry"), ("handoff", "--dry"), ("live", "read")):
                self.ops(*c)
            now = {f: f.read_bytes() for f in self.dir.rglob("*") if f.is_file() and f.name != "world.lock"}
            if had != now:
                self.wrong("a dry run wrote " + ", ".join(sorted({f.name for f in set(had) ^ set(now)} | {f.name for f in had if f in now and had[f] != now[f]})))

    def mend(self, t: str):
        del self.mend_on[t]
        self.mended = self.today_
        self.say(f"## mended: {t}")
        if t == "ledger":
            f = self.dir / "ops" / "ledger.jsonl"
            if f.read_bytes().count(b"\n") != self.ledger.count(b"\n"):
                self.wrong("a broken log was written to")
            if self.r.random() < 0.4:       # a good copy was there
                return f.write_bytes(self.ledger) and None
            damaged = f.read_bytes()
            self.ops("log", "repair")
            self.repaired = self.p.clock().date().isoformat()[:7]
            if not self.stop_text():
                self.wrong("a repaired log leaves the store open")
            kept = [x for x in f.parent.glob("ledger.broken-*.jsonl") if x.read_bytes() == damaged]
            es = self.guard().entries()
            doubt = {tuple(x) for x in es[0]["doubt"]}
            ran = {(e["kind"], guard.order_key(e["once"])) for e in map(json.loads, self.ledger.splitlines()) if e["event"] == "start" and e["kind"] in guard.ONCE}
            known = {(e["kind"], guard.order_key(e["once"])) for e in es if e["event"] == "start" and e.get("once")}
            if not kept or es[0]["event"] != "repair" or ran - known - doubt:
                self.wrong(f"the new log forgot {ran - known - doubt or 'the old file'}")
            self.seen_done = len(es)
            return None
        with self.world() as p:
            if t.endswith("_token"):
                p.w["broken"] = [x for x in p.w["broken"] if x != t.removesuffix("_token")]
            elif t == "disputes":
                p.w["disputes"] = []
            elif t == "payout_late":
                p.w["payouts"] = []
            elif t == "untagged":
                for a in p.w["ads"].values():
                    if a["product"] is None:
                        a["active"] = False
            elif t == "stockout":
                for x in p.w["products"].values():
                    x["stock"] = max(x["stock"], 100)

    # --- the run of the day

    def write_day(self, what: str) -> str:
        r = self.r
        if what == "killed":
            World.kill = {"what": r.choice(("http", "file")), "at": r.randint(1, 45), "after": r.random() < 0.5}
            if World.kill["what"] == "file":
                World.kill["at"] = r.randint(1, 8)
            out = self.ops("day", "write")
            World.kill = None
            self.look_up(self.ops("resolve"))
        elif what == "two_at_once" and fcntl:
            before = self.p.w
            pid = os.fork()
            if not pid:
                try:
                    (self.tmp / "other.txt").write_bytes(self._run("day", "write").encode())
                finally:
                    os._exit(0)
            mine = self._run("day", "write")
            os.waitpid(pid, 0)
            self.compare(before, "two at once")
            other = (self.tmp / "other.txt").read_text(encoding="utf-8") if (self.tmp / "other.txt").exists() else ""
            if "Traceback" in other:
                self.wrong(f"the second of two runs broke: {other[-300:]}")
            self.say(f"two runs at once\n--- one\n{mine}\n--- two\n{other}")
            both = [m for x in (mine, other) for m in re.findall(r"written: (\S+)\.  ?Next", x)]
            if len(both) > 1:
                a, b = ({y["order"] for y in handoff.table(Path(f), ("order",))} for f in both[:2])
                if a & b:
                    self.wrong(f"two runs wrote the same orders into {both}")
            return mine if "written: " in mine else mine if "written: " not in other else other
        if what == "killed" and r.random() < 0.3 and "KILLED" in out:       # the runbook's way after a crash without a message
            self.ops("pause-all", "loop error")
        out = self.ops("day", "write")
        if World.skew:      # noticed, and the clock is right again
            World.skew = 0.0
            out = self.ops("day", "write")
        return out

    def look_up(self, out: str):
        """`ops resolve`: what the platform shows of a write nobody knows about."""
        w = self.p.w
        for ident, kind, target in re.findall(r"open: (\w+) (\w+) (\S+)", out):
            i = target.split(":", 1)[1] if ":" in target else target
            e = next((e for e in reversed(self.guard().entries()) if e["event"] == "start" and e["id"] == ident), {})
            if kind in ("pause_ad", "activate_ad"):
                j = next((k for k, x in w["ads"].items() if f"other:{x['on']}:{x['product']}" == i), i)
                did = w["ads"].get(j, {}).get("active", False) == (kind == "activate_ad")
            elif kind in ("raise_budget", "lower_budget"):
                j = next((k for k, x in w["ads"].items() if f"other:{x['on']}:{x['product']}" == i), i)
                did = abs(w["ads"][j]["budget"] - float(e["to"])) < 0.02
            elif kind in ("refund", "upload_tracking"):
                o = next(o for o in w["orders"] if o["id"] == i)
                did = bool(o["refunded"] if kind == "refund" else o.get("tracking"))
            elif kind in ("publish_product", "unpublish_product"):
                did = (w["products"][i]["status"] == "ACTIVE" and w["products"][i].get("published", "tags" not in w["products"][i])) == (kind == "publish_product")
            elif kind == "change_price":
                did = w["products"][i]["price"] == w["products"][i].get("list", practice.PRICE)
            elif kind == "create_draft_product":
                did = any(f"pb-launch-{i.split(':')[-1]}" in p.get("tags", []) for p in w["products"].values())
            else:
                did = False
            self.ops("resolve", f"{ident},{'happened' if did else 'not-happened'}")

    # --- what the messages ask for

    def attend(self, out: str):
        """The model's and the owner's part of the day, by the runbooks."""
        r = self.r
        if re.search(r"\(8\d{9,}\)|belongs to product", out) or "not in state/products.toml" in out:
            out += "\nproducts.toml cannot be used"
        if "nobody knows if it happened" in out:
            self.look_up(self.ops("resolve"))
        self.repair(out)
        self.hand_over(out)
        if r.random() < 0.85:
            self.parcels()
        self.customers()
        if r.random() < 0.8:
            self.requests()
        self.by_hand()
        self.way_back()
        self.restock()
        if self.day_ >= 6 and self.day_ % 7 == 0:
            self.launch()
        self.google_by_hand()

    def repair(self, out: str):
        """A file that a message names is put back; one that nobody misses stays as it is."""
        for k in list(self.backup):
            name = Path(k).name
            if re.search(rf"{re.escape(name)}[^\n]*(cannot|missing|unreadable|empty|must be)|cannot use[^\n]*{re.escape(name)}", out) or (k == "ops/ledger.head" and "audit log" in out):
                f = self.dir / k
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(self.backup.pop(k))
                self.say(f"## {k} put back")
            elif k.startswith("handoff/") and k.endswith(".cost") and "its .cost file is missing" in out:
                (self.dir / k).write_bytes(self.backup.pop(k))

    def give(self, f: Path):
        """The file goes to who ships, and `ops handed` is typed at once."""
        rows = handoff.table(f, ("order",))
        ids = {x["order"] for x in rows}
        p, now = self.p, self.day
        for o in p.w["orders"]:
            if o["id"] not in ids:
                continue
            if o["id"] in self.supplier:
                self.wrong(f"order {o['id']} was given to the supplier on day {self.supplier[o['id']][1]} in {self.supplier[o['id']][0]}, and stands in {f.name} again")
            if o["refunded"] >= o["total"] or o.get("cancelled"):
                self.wrong(f"order {o['id']} is {'cancelled' if o.get('cancelled') else 'refunded'} and leaves in {f.name}")
            elif p.held(o):
                self.wrong(f"order {o['id']} should be held and leaves in {f.name}")
        for i in ids:
            self.supplier[i] = (f.name, now)

    def hand_over(self, out: str):
        r = self.r
        for name in re.findall(r"look first: #(\d+): ([^\n]*)", out):
            self.look(*name)
        for _ in range(3):
            files = [Path(x) for x in dict.fromkeys(re.findall(r"(/\S+?/handoff/[\d-]+\.csv)", out))]
            files = [f for f in files if f.exists()]
            if not files or not ("written: " in out or "not confirmed yet" in out or "NOT WRITTEN" in out):
                break
            for f in files:
                try:
                    ids = handoff.orders_in(f)
                except Exception:
                    continue        # a damaged file: `repair` or the owner's question
                given = {i for i, (g, _) in self.supplier.items() if g == f.name}
                if not given:
                    if r.random() < 0.1:
                        self.say(f"## {f.name} forgotten today")
                        return
                    for line in re.findall(rf"TAKE OUT of {re.escape(str(f))} [^\n]*", out):
                        self.take_out(f, set(re.findall(r"(\d{9,}) \(", line)))
                    if not handoff.orders_in(f):
                        f.unlink()
                        continue
                    check = self.ops("handed", str(f), "--dry")
                    if m := re.findall(r"(\d{9,}): ", check) if "Nothing was noted" in check else []:
                        self.take_out(f, set(m))
                        if not handoff.orders_in(f):
                            f.unlink()
                            continue
                    elif "refused" in check:
                        self.repair(check)
                        check = self.ops("handed", str(f), "--dry")
                    if "refused" in check:
                        continue
                    self.give(f)
                    World.kill = {"what": "file", "at": 1, "after": False} if r.random() < 0.02 else None
                done = self.ops("handed", str(f))
                World.kill = None
                if "Nothing was noted" in done:
                    done = self.ops("handed", str(f), "--sent-anyway")
            if "NOT WRITTEN" not in out:
                break
            out = self.ops("handoff")

    def take_out(self, f: Path, ids: set[str]):
        lines = f.read_text(encoding="utf-8-sig").splitlines(keepends=True)
        f.write_bytes(("\ufeff" + "".join(x for x in lines if x.split(",")[0] not in ids)).encode())
        self.say(f"## {', '.join(sorted(ids))} taken out of {f.name}")

    def order(self, short: str) -> dict:
        return next((o for o in self.p.w["orders"] if o["id"].endswith(short)), {})

    def look(self, short: str, why: str):
        """A held order: what a person does about it, on most days."""
        r, o = self.r, self.order(short)
        if not o or r.random() < 0.3:
            return
        if "the address lacks" in why:
            with self.world() as p:
                p.hand(f"{o['id']}=address")
        if "fraud check" in why:
            if r.random() < 0.3:
                self.refund(o, "all")
            else:
                with self.world() as p:
                    p.hand(f"{o['id']}=checked")
        elif "part of the money" in why:
            with self.world() as p:
                x = next(x for x in p.w["orders"] if x["id"] == o["id"])
                x["tags"] = [*x.get("tags", []), "part-ok"]
        elif "under the approved price" in why or "one buyer" in why or "same buyer" in why:
            if r.random() < 0.5:
                with self.world() as p:
                    p.hand(f"{o['id']}=checked")
            else:
                self.refund(o, "all")
        elif "possible bad batch" in why and r.random() < 0.4:
            self.refund(o, "all")

    def refund(self, o: dict, amount: str):
        out = self.through("refund", f"{o['id']},{amount}", "back")
        if "FIRST" in out and o["id"] in self.supplier:
            pass
        now = self.order(o["id"])
        if self.code == 0 and now["refunded"] <= o["refunded"]:
            self.wrong(f"`ops refund` says it is done and nothing went back for {o['id']}: {out[-200:]}")

    def parcels(self):
        p = self.p
        rows = [o for o in p.w["orders"] if o["id"] in self.supplier and self.supplier[o["id"]][1] < p.w["day"] and not o.get("tracking") and int(o["id"]) % 23]
        if rows:
            (self.dir / "tracking.csv").write_bytes(("order,company,number,url\n" + "".join(f"{o['id']},DHL,PRAC{o['id'][-6:]}X,\n" for o in rows)).encode())
            World.kill = {"what": "http", "at": self.r.randint(3, 9), "after": True} if self.r.random() < 0.02 else None
            out = self.ops("track")
            World.kill = None
            if "KILLED" in out:
                self.look_up(self.ops("resolve"))
                self.ops("track")

    def customers(self):
        r, p = self.r, self.p
        for _ in range(r.choice((0, 0, 1, 2))):
            if not p.w["orders"]:
                break
            o = r.choice(p.w["orders"][-40:])
            who = f"{o['id'][-4:]},buyer{o['id'][-4:]}@example.com"
            out = self.ops("answer", who)
            if m := re.search(r"^true today: (.+)$", out, re.M):
                k = r.choice(m[1].split(", "))
                more = [x for n in re.findall(rf"^before {k}: .*--set (\w+)=yes", out, re.M) for x in ("--set", f"{n}=yes")]
                self.ops("answer", who, k, *more, "--sent")
        due = self.ops("answer", "due")
        for name in dict.fromkeys(re.findall(r"^\d{4}-\d\d-\d\d #(\d+)", due, re.M)):
            if r.random() < 0.6:
                self.ops("answer", f"done,{name}")

    def requests(self):
        codes = re.findall(r"code for the owner's approval page: (\S+)", self.ops("requests"))
        signed = 0
        for c in codes:
            d = json.loads(unb64(c[5:]))
            if d["kind"] in ("raise_budget",) and self.r.random() < 0.8:
                signed += "approved once" in self.sign(c)
        if signed:
            World.kill = {"what": "http", "at": self.r.randint(20, 45), "after": self.r.random() < 0.5} if self.r.random() < 0.05 else None
            out = self.ops("live", "write")
            World.kill = None
            if "KILLED" in out:
                self.look_up(self.ops("resolve"))
                self.ops("live", "write")

    def by_hand(self):
        """A raise on TikTok or Google is signed here and typed there."""
        try:
            es = self.guard().entries()
        except guard.Refused:
            return
        for e in es[self.seen_done:]:
            if e["event"] == "done" and e["kind"] == "raise_budget" and e["target"].startswith("ad:other:"):
                _, _, on, pid = e["target"].split(":")
                with self.world() as p:
                    for a in p.w["ads"].values():
                        if (a["on"], a["product"]) == (on, pid):
                            a["budget"] = float(e["to"])
                            self.say(f"## a person sets {e['target']} to {e['to']}")
                for s in self.signed:
                    if s.get("type") == "action" and s["kind"] == "raise_budget" and s["target"] == e["target"] and s["params"]["to"] == e["to"]:
                        s["used"] = True
        self.seen_done = len(es)

    def way_back(self):
        """rb.restart after a stop, rb.bad-price before it."""
        if not self.stop_text():
            self.stopped_since = None
            self.remember = {i: a["budget"] for i, a in self.running().items()}
            return
        w = self.p.w
        if self.stopped_since is None:
            self.stopped_since = w["day"]
            self.count["stops"] += 1
            self.was_on = {i: self.fresh_budget.get(i, b) for i, b in getattr(self, "remember", {}).items()}
        for i, x in w["products"].items():
            if x["price"] < x.get("list", practice.PRICE) and "shopify" not in w["broken"] and "wrong_price" not in self.mend_on:
                self.through("price", i)
        with self.world() as p:         # a runaway is set back while it is off
            for i, a in p.w["ads"].items():
                if not a["active"] and i in self.was_on and a["budget"] > self.was_on[i] + 0.01:
                    a["budget"] = self.was_on[i]
        if self.day == self.stopped_since or self.stop_text() and self.r.random() < 0.1:
            return
        out = self.ops("restart")
        if "CAREFUL" in out or "page: " not in out:
            return
        if "is lifted" not in self.sign(out.split("page: ")[1].split()[0]):
            return
        self.count["restarts"] += 1
        self.stopped_since = None
        w = self.p.w
        for i, x in w["products"].items():
            if x["status"] != "ACTIVE" and x.get("published", "tags" not in x):
                self.through("publish", i)
        on = {}
        for i, b in self.was_on.items():
            a = w["ads"][i]
            if a["active"] or (i == "190001" and self.hand_end) or self.p.w["products"].get(a["product"], {}).get("status") != "ACTIVE":
                continue
            s, n = self.spend(i), self.orders(a["product"])
            if n >= 10:
                if self.spend(i, 7) / max(self.orders(a["product"], 7), 1) < 0.8 * self.be(a["product"]):
                    on[i] = max(round(b * 2 / 3, 2), 1.0)
            elif s < self.be(a["product"]) or (adtest.decide(s, n, self.be(a["product"]), practice.MEDIAN)["decision"] != "kill" and s < 5 * self.be(a["product"])):
                on[i] = b
        room = self.caps["ads_per_day"] / 1.75 - sum(a["budget"] * (2 / 1.75 if a["on"] == "google" else 1) for a in self.running().values())
        with self.world() as p:
            for i, b in sorted(on.items(), key=lambda x: x[1]):
                if room >= b * 1.15:
                    p.w["ads"][i] |= {"budget": b, "active": True}
                    room -= b * 1.15
                    self.say(f"## a person switches {i} on at {b}")

    def restock(self):
        with self.world() as p:
            for i, x in p.w["products"].items():
                if x["stock"] < 15 and self.r.random() < 0.4 and "stockout" not in self.mend_on:
                    x["stock"] += 100
                    self.say(f"## 100 pieces of {i} came")
                    if not self.stop_text():
                        for j, a in p.w["ads"].items():
                            if a["product"] == i and not (j == "190001" and self.hand_end) and not a["active"] and self.fresh_budget.get(j) and x["status"] == "ACTIVE":
                                a["active"] = True
                                self.say(f"## a person starts {j} again")
                        if sum(a["budget"] for a in p.w["ads"].values() if p._runs(a)) * 1.75 > self.caps["ads_per_day"]:
                            for j, a in p.w["ads"].items():
                                if a["product"] == i:
                                    a["active"] = False

    def launch(self):
        """rb.launch from the file to the start, as far as the cap has room."""
        if self.stop_text() or self.p.w["broken"] or self.net() < -0.8 * self.caps["total_loss_limit"]:
            return
        from tests.test_launch import filled, png
        if self.launched and not self.launched[-1][1]:
            f = self.launched[-1][0]
        else:
            k = len(self.launched) + 1
            f = self.dir / "launch" / f"mat-{k}.toml"
            f.parent.mkdir(exist_ok=True)
            text = filled(daily_usd="3.0" if not self.rich else "8.0", price_usd="45.0", id=f'"mat-{k}"', title=f'"Filzmatte {"ABCDEFGHIJKLMNOP"[k]}"', store_url=f'"https://mats.example.net/products/felt-mat-{k}"', stock='{ "Grau" = 60, "Schwarz" = 60 }')
            f.write_bytes(text.encode())
            for n in (1, 2):
                (f.parent / f"felt-{n}.jpg").write_bytes(png(1080, 1080 + n))
            self.launched.append((f, False))
            check = self.ops("launch", str(f), "check")
            if "STOPS IT" in check:
                raise RuntimeError(check)
        for step in ("draft", "publish"):
            out = self.through("launch", str(f), step)
            if self.code:
                self.look_up(self.ops("resolve"))
                return
        pid = json.loads(next(f.parent.glob(f"{f.stem}.*.json")).read_text(encoding="utf-8"))["product"]
        if not any(o["product"] == pid for o in self.p.w["orders"]):
            p = self.p
            p.buy(pid)
            self.refund(p.w["orders"][-1], "all")
        self.ops("launch", str(f), "ads")
        if self.code:
            return
        out = self.through("launch", str(f), "start")
        if "on at" in out or "it runs already" in out:
            self.launched[-1] = (f, True)
            self.count["launches"] += 1
        elif "have to go first" in out or "waits for the owner" in out:
            pass
        elif "refused" in out:
            self.say("   not started")

    def google_by_hand(self):
        """The Google ad starts again as a person's own test with a signed end."""
        p = self.p
        a = p.w["ads"]["190001"]
        if self.hand_end is None and self.day_ > 12 and not a["active"] and not self.stop_text() and not p.w["broken"] and self.r.random() < 0.15 and p.w["products"][a["product"]]["status"] == "ACTIVE" and self.net() > -0.7 * self.caps["total_loss_limit"]:
            until = (p.clock().date() + dt.timedelta(days=self.r.randint(4, 12))).isoformat()
            out = self.through("by-hand", "google: Practice product 5,2", "test", "--stop-after", "15", "--until", until)
            if "signed and logged" in out:
                self.hand_end = {"until": until, "most": 15.0, "from": self.spend("190001"), "day": self.day}
                with self.world() as p:
                    p.w["ads"]["190001"] |= {"active": True, "budget": 2.0}

    # --- what must hold after a day

    def check(self, out: str):
        p, w = self.p, self.p.w
        day, today, running, broken = w["day"], p.clock().date(), self.running(), set(w["broken"])
        owner, _, mine = out.partition("--- for you")
        lang = words.WORDS.get(self.lang) or words.WORDS[self.lang.split("-")[0]]
        blind = "cannot read the platforms" in out or "unread:" in out or "KILLED" in out or "FAILED" in out
        # the log
        try:
            es = self.guard().entries()
        except guard.Refused as exc:
            es = None
            if "ops/ledger.head" not in self.backup and "ledger" not in self.mend_on:
                self.wrong(f"the log: {exc}")
        # an ad on after a stop
        if "PAUSE ALL" in self.stop_text() or (self.stop_text() and ("ad spend" in self.stop_text() or "price of" in self.stop_text() or "loss" in self.stop_text() or "dispute rate" in self.stop_text())):
            if left := [i for i, a in running.items() if a["on"] not in broken and (a["product"] or "PAUSE ALL" in self.stop_text())]:
                self.wrong(f"everything is stopped ({self.stop_text()[:120]}) and {', '.join(left)} still run")
        # the caps
        total = sum(a["budget"] for a in running.values())
        if not blind and not broken and total > self.caps["ads_per_day"] + 0.01:
            self.wrong(f"budgets of {total:.2f} a day run, the cap is {self.caps['ads_per_day']}")
        if not blind and not broken and running and self.net() < -self.caps["total_loss_limit"] - 60:
            self.wrong(f"the true result is {self.net():.2f} and ads run: {', '.join(running)}")
        # the result it tells is not much better than the true one: the loss limit hangs on it
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
            told, n = json.loads((self.dir / "ops" / "last.json").read_text(encoding="utf-8"))["net_result_total"], len(w["orders"])
            if not blind and not broken and "ops/last.json" not in self.backup and told > self.net() + 0.06 * n * BE + 40:
                self.wrong(f"the message says {told:.2f}, the true result is {self.net():.2f} with {n} orders")
        # the owner reads their own language
        if self.lang != "en" and (m := re.search(r"[^\n]*\b(the|were|could|cannot|and|of|for)\b[^\n]*", re.sub(r"\([^()]*(\([^()]*\))?[^()]*\)", "", owner.split("---", 1)[-1].partition("\n")[2]))):
            self.wrong(f"English in a message in {self.lang}: {m[0][:300]}")
        # orders
        text = out + "\n".join(self.diary[-30:])
        for f in handoff.files(self.dir / "handoff"):        # written and forgotten for a day
            with contextlib.suppress(guard.Refused, OSError):
                text += " ".join(handoff.orders_in(f)) if f.name[:10] == today.isoformat() else ""
        for o in w["orders"]:
            if o["refunded"] >= o["total"] or o.get("cancelled") or o["id"] in self.supplier or "shopify" in broken:
                continue
            if work_days_between(dt.date.fromisoformat(o["day"]), today) > 1 and f"#{o['id'][-4:]}" not in text and o["id"] not in text and "could not be read" not in mine and "NOT WRITTEN" not in out and "cannot be used" not in out and not self.orders_unread(out):
                self.wrong(f"order {o['id']} of {o['day']} is paid, not handed over, and nobody says so")
                break
        # nothing needs you
        if lang["fine"] in owner:
            why = []
            if self.stop_text():
                why.append("a stop")
            with contextlib.suppress(guard.Refused):
                if [d for d in self.guard().waiting()[0] if not d["signed"] and dt.datetime.fromisoformat(d["asked"]) < p.clock() - dt.timedelta(hours=3)]:
                    why.append("a request that waits")
            if "(customer) promised, due" in mine:
                why.append("a promise that is due")
            if "FAILED" in out or "(refused)" in mine or "nobody knows if it happened" in out or "cannot be read" in mine:
                why.append("a failed step")
            old = [o["id"] for o in w["orders"] if not o.get("tracking") and o["refunded"] < o["total"] and not o.get("cancelled") and o["day"] and work_days_between(dt.date.fromisoformat(o["day"]), today) > 4]
            if old:
                why.append(f"orders {', '.join(old[:4])} older than four working days without a parcel")
            if why:
                self.wrong(f"\"{lang['fine']}\" stands there with {'; '.join(why)}")
        # each ad by its own rule
        if not blind and not broken and "clock" not in out:
            for i, a in running.items():
                if a["product"] is None or a["product"] not in w["products"] or i not in self.morning or (i == "190001" and self.hand_end and self.hand_end["day"] == day):
                    continue
                s, n, be = self.spend(i), self.orders(a["product"]), self.be(a["product"])
                yesterday = s - self.spend(i, 1)
                if s > 5.6 * be and yesterday > 5 * be and n < 10 and n * be < 0.6 * s:
                    self.wrong(f"ad {i} spent {s:.2f} for {n} orders (break-even {be}) and still runs")
                if n >= 10 and self.spend(i, 7) > 3.6 * be and self.spend(i, 7) / max(self.orders(a["product"], 7), 1) > 1.8 * be:
                    self.wrong(f"ad {i} lost clearly in the last 7 days ({self.spend(i, 7):.2f} for {self.orders(a['product'], 7)} orders) and still runs")
        if self.hand_end and w["ads"]["190001"]["active"] and not blind and not broken:
            h = self.hand_end
            if today.isoformat() > h["until"] or self.spend("190001") - h["from"] > h["most"] + 3:
                self.wrong(f"the Google ad runs past its signed end ({h}, spent {self.spend('190001') - h['from']:.2f})")
        if es is not None:
            self.winners(out, blind or bool(broken), es)
        # the way back
        if self.stopped_since is not None and not self.mend_on and day - max(self.stopped_since, self.mended) > 8 and self.net() > -0.85 * self.caps["total_loss_limit"] and not re.search(r"loss|month|refund rate", self.stop_text()):
            self.wrong(f"stopped for {day - self.stopped_since} days, nothing is broken any more: {self.stop_text()[:200]}")
            self.stopped_since = day

    @staticmethod
    def orders_unread(out: str) -> bool:
        return "orders to who ships" in out

    def winners(self, out: str, blind: bool, es: list[dict]):
        """A clear winner that nobody may raise for a week although nothing is wrong."""
        w = self.p.w
        ask = {e["target"] for e in es if e["event"] == "request" and e["kind"] == "raise_budget" and (self.p.clock() - dt.datetime.fromisoformat(e["at"])).days < 8}
        free = self.caps["ads_per_day"] - sum(a["budget"] * (2 if a["on"] == "google" else 1.75) for a in self.running().values())
        trouble = blind or self.repaired == self.p.clock().date().isoformat()[:7] or self.stop_text() or self.mend_on or "no budget increases" in out
        for i, a in self.running().items():
            pid = a["product"]
            if pid is None:
                continue
            key = f"ad:{i}" if a["on"] == "meta" else f"ad:other:{a['on']}:{pid}"
            n7, s7, be = self.orders(pid, 7), self.spend(i, 7), self.be(pid)
            refunded = sum(o["product"] == pid and o["refunded"] > 0 for o in w["orders"])
            good = not trouble and n7 >= 4 and s7 / n7 < 0.5 * be and self.spend(i) > 2 * be and self.orders(pid) >= 10 and free > 0.3 * a["budget"] * 1.8 and refunded < 2 and key not in ask and sum(x["product"] == pid for x in self.running().values()) == 1
            self.wants_raise[i] = self.wants_raise.get(i, 0) + 1 if good else 0
            if self.wants_raise[i] == 4:
                self.wrong(f"ad {i} is a clear winner for four days ({n7} orders for {s7:.2f} in 7 days, budget {a['budget']}, room {free:.2f}) and nobody asks for a raise")


def play(seed: int, days: int = 60, **k) -> tuple[list[str], dict, list[str]]:
    with Soak(seed, days, **k) as s:
        try:
            s.run()
        except Exception:
            s.bad.append(f"seed {seed} day {s.today_}: the driver broke: {traceback.format_exc()[-1500:]}")
        return s.bad, s.count, s.diary


def main():
    seed, days = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 60
    a = time.time()
    k = {"rich": sys.argv[3] == "rich"} if len(sys.argv) > 3 else {}
    bad, count, diary = play(seed, days, **k)
    print(*diary, sep="\n")
    print("=" * 20, count, f"{time.time() - a:.0f} s", *bad, sep="\n")


if __name__ == "__main__":
    main()
