"""Approval gate, spend caps, idempotency, stop switch and audit log.

Separation of duties: the agent proposes, the executor holds the API tokens and the verification key, the owner signs.
Two ways to sign:
  OWNER_PUBLIC_KEY  the owner signs on a phone with tools/approve.html. This machine holds only the public half, so nobody here,
                    agent or executor, can make an approval. Preferred.
  OWNER_KEY         one shared secret, typed approvals at a terminal of the executor's own user account. If the agent's process can
                    read it, there is no gate.
"""

from __future__ import annotations

import base64
import datetime as dt
import errno
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import tomllib
import unicodedata
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .. import ROOT
from . import ed25519
from .words import say

try:
    import fcntl

    def hold(fh) -> None:
        fcntl.flock(fh, fcntl.LOCK_EX)
except ImportError:         # Windows
    import msvcrt

    def hold(fh) -> None:
        while True:
            try:
                return msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)       # waits ten seconds by itself, then raises
            except OSError as exc:
                if exc.errno != errno.EDEADLOCK:
                    raise

SPENDING = {"activate_ad", "raise_budget", "place_supplier_order", "refund", "start_subscription"}
SAFE_WHEN_STOPPED = {"read", "pause_ad", "lower_budget", "unpublish_product"}      # these never wait for the log, a lock or a signature
OWED = {"upload_tracking", "refund", "change_price"}      # run during a stop too and are logged: people who paid wait, and a wrong price is part of the trouble. Refund and price then need their own signature
BUDGET = {"activate_ad", "raise_budget", "lower_budget"}        # params must hold "from" and "to", in USD a day
ONCE = {"place_supplier_order", "refund"}                       # params must hold "order"; one write per order, ever
UNSEEN = ("Cf", "Cc", "Zl", "Zp", "Cs", "Co")       # kinds of characters nobody sees: tricks hide in them
EXPOSED = {"start"}                 # logged before the write: from then on the money counts as spent, whatever happens next


# When data/ops/policy.toml or a key cannot be read: enough to stop and to pause, and nothing else is allowed.
STOP_ONLY = {"caps_usd": {}, "platform": {"approval_hours": 24}, "trips": {}, "actions": {}, "mandate": {"allowed": [], "max_days": 0}}


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def when(e: dict) -> dt.datetime:
    return dt.datetime.fromisoformat(e["at"]).astimezone(dt.timezone.utc)


@dataclass(frozen=True)
class Action:
    kind: str
    target: str                     # "meta:adset:123", "shopify:product:9"
    params: dict = field(default_factory=dict)
    cost_usd: float = 0.0           # most this can cost: for a budget, the new daily budget minus the old one
    reason: str = ""
    undo: str = ""

    @property
    def id(self) -> str:
        body = json.dumps([self.kind, self.target, self.params, round(self.cost_usd, 2)], sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(body.encode()).hexdigest()[:16]


def order_key(x) -> str:
    """"#1001", " 1001" and "gid://shopify/Order/1001" are the same order."""
    return str(x).strip().rsplit("/", 1)[-1].lstrip("#").strip().lower()


PAUSE_ALL = re.compile(r"pause[\s_-]*all|(?:وقف|اوقف|أوقف|إيقاف|ايقاف)\s+كل", re.I)


# the causes the loop and `ops total` write into STOP
MONEY = re.compile(r"ad spend .*USD|\bprice of .* but the approved price|\btotal loss |this month's loss |stores together lost |dispute rate |could not read the numbers")


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def unb64(text: str) -> bytes:
    text = "".join(str(text).split())
    try:
        return base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)
    except ValueError:
        return b""


def plain(d: dict) -> None:
    """Only what the owner's page shows exactly as it runs: known fields, simple values, no invisible or direction-changing characters, no number a phone would round."""
    want = {"action": {"type", "store", "kind", "target", "params", "cost_usd", "reason", "undo", "serial", "after"},
            "mandate": {"type", "store", "kind", "per_day_usd", "total_usd", "days", "serial", "after"}, "restart": {"type", "store", "stop", "serial", "after"}}.get(d.get("type"))

    def ok(x, free: bool = False) -> bool:
        if isinstance(x, str):
            return all(unicodedata.category(c) not in UNSEEN or (free and c in "\n\u200c\u200d") for c in x)
        return x is None or isinstance(x, bool) or (isinstance(x, (int, float)) and math.isfinite(x) and abs(x) < 2 ** 53)
    texts, numbers = {"kind", "target", "store", "serial", "after"}, {"cost_usd", "per_day_usd", "total_usd", "days"}
    if (want is None or set(d) != want or not all(isinstance(d[k], str) and ok(d[k]) for k in texts & want)
            or not all(isinstance(d[k], (int, float)) and not isinstance(d[k], bool) and ok(d[k]) for k in numbers & want)
            or not all(isinstance(d[k], str) and ok(d[k], True) for k in {"reason", "undo", "stop"} & want)
            or ("params" in want and not (isinstance(d["params"], dict) and all(ok(k) and ok(v) for k, v in d["params"].items())))):
        raise Refused("the request holds something the owner's page cannot show exactly (unknown field, nested value, invisible character or a number too long)")


def action_of(d: dict) -> Action:
    return Action(**{k: d[k] for k in ("kind", "target", "params", "cost_usd", "reason", "undo")})


class Refused(Exception):
    """The action may not run. The message says why and what would allow it."""


class Guard:
    def __init__(self, state: Path, key: bytes | None = None, policy: dict | None = None, clock=now, public_key: str | None = None, store: str | None = None):
        """store: its permanent domain. It is part of every code the owner signs, so a signature works in one store only."""
        self.state = Path(state)
        self.state.mkdir(parents=True, exist_ok=True)
        self.policy = policy or tomllib.loads((ROOT / "data" / "ops" / "policy.toml").read_text(encoding="utf-8"))
        self.key = key if key is not None else os.environ.get("OWNER_KEY", "").encode()
        pub = public_key if public_key is not None else (os.environ.get("OWNER_PUBLIC_KEY", "") if key is None else "")
        self.public = unb64(pub) if pub else b""
        if pub and len(self.public) != 32:
            raise ValueError("OWNER_PUBLIC_KEY is not the code the approval page shows")
        self.store = store if store is not None else os.environ.get("SHOPIFY_SHOP", "")
        self.clock = clock
        self.lang = os.environ.get("OWNER_LANG", "ar-EG")       # what the owner reads on the phone page
        self.ledger = self.state / "ledger.jsonl"

    # --- audit log: append-only, each line carries the hash of the one before it

    @contextmanager
    def lock(self, name: str = ".lock"):
        """.lock: one executor at a time, so two agents cannot both pass the cap check. .ledger.lock: one writer of the log."""
        with open(self.state / name, "w") as fh:
            hold(fh)        # the system lets go when the file is closed
            yield

    def entries(self) -> list[dict]:
        head = self._head()         # before the log: another run may write a line between the two reads, and the log is never behind its head
        if not self.ledger.exists():
            self._head_ok(0, head)
            return []
        out, prev, raw = [], "0" * 64, self.ledger.read_bytes()
        self._head_ok(raw.count(b"\n"), head)
        lines = raw.decode("utf-8", errors="replace").split("\n")
        lines.pop()         # empty, or a line cut off by a crash: it was never acknowledged, log() moves it aside
        for n, line in enumerate(lines, 1):
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                raise Refused(f"audit log unreadable at line {n}: stop and compare with the platform, then `ops log repair`") from None
            if not isinstance(e, dict) or e.get("prev") != prev or e.get("hash") != self._hash({k: v for k, v in e.items() if k != "hash"}):
                raise Refused(f"audit log broken at line {n}: stop and compare with the platform, then `ops log repair`")
            prev = e["hash"]
            out.append(e)
        if head and head["count"] and out[head["count"] - 1]["hash"] != head["hash"]:
            raise Refused("audit log does not match its last known state: stop and compare with the platform, then `ops log repair`")
        return out

    def _head(self) -> dict | None:
        """How long the log was after the last write, kept beside it: a log that got shorter has lost something."""
        f = self.state / "ledger.head"
        try:
            return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
        except (ValueError, OSError):
            raise Refused("ledger.head is unreadable: stop and compare the log with the platform, then `ops log repair`") from None

    @staticmethod
    def _head_ok(count: int, head: dict | None) -> None:
        if head and count < head["count"]:
            raise Refused(f"the audit log has {count} lines and had {head['count']}: lines were lost, stop and compare with the platform, then `ops log repair`")

    @staticmethod
    def _hash(body: dict) -> str:
        return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def log(self, event: str, **data) -> dict:
        with self.lock(".ledger.lock"):
            if self.ledger.exists():
                raw = self.ledger.read_bytes()
                if raw and not raw.endswith(b"\n"):
                    cut = raw.rfind(b"\n") + 1
                    with open(self.state / "ledger.torn", "ab") as fh:
                        fh.write(raw[cut:] + b"\n")
                    with open(self.ledger, "r+b") as fh:
                        fh.truncate(cut)
            es = self.entries()
            body = {"at": self.clock().astimezone(dt.timezone.utc).isoformat(), "event": event, "prev": es[-1]["hash"] if es else "0" * 64, **data}
            body["hash"] = self._hash(body)
            with open(self.ledger, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(body, ensure_ascii=False) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            tmp = self.state / "ledger.head.tmp"
            tmp.write_text(json.dumps({"count": len(es) + 1, "hash": body["hash"]}), encoding="utf-8")
            os.replace(tmp, self.state / "ledger.head")
        return body

    def _log_safe(self, event: str, **data) -> dict:
        """For the safe side: a broken log must never keep an ad running."""
        try:
            return self.log(event, **data)
        except Exception as exc:
            body = {"at": self.clock().isoformat(), "event": event, "log_error": repr(exc)[:200], **data}
            try:
                with open(self.state / "fallback.jsonl", "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(body, ensure_ascii=False, default=str) + "\n")
            except OSError:
                pass
            return body

    # --- stop switch

    @property
    def stopped(self) -> str | None:
        """The file being there is the stop, whatever is in it: empty, another encoding, unreadable."""
        f = self.state / "STOP"
        if not f.exists():
            return None
        try:
            raw = f.read_bytes()
        except OSError as exc:
            return f"STOP exists and cannot be read ({exc.strerror})"
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", errors="replace")
        text = "".join(c if unicodedata.category(c) not in UNSEEN or c in "\n\u200c\u200d" else " " for c in text).strip()        # what the owner's page cannot show would make the restart impossible to sign
        return text or "STOP file without a reason"

    @property
    def pause_all(self) -> bool:
        """True when the stop also means: pause every ad that runs."""
        return bool(PAUSE_ALL.search(self.stopped or ""))

    @property
    def money_stop(self) -> bool:
        """True when everything was stopped over money, a price, a loss or numbers nobody could read: no ad may run until it is lifted, whoever starts it."""
        return self.pause_all or bool(MONEY.search(self.stopped or ""))

    def see_stop(self) -> None:
        """A STOP written by hand leaves no log line. Write one, so that signatures given before it stay dead after the file is deleted.
        The file's own time tells two hand-made stops with the same words apart."""
        text, made = self.stopped, self._stop_time()
        if text and not any(e["event"] == "stop" and (e.get("text"), e.get("made")) == (text, made) for e in self.entries()):
            self.log("stop", why="found on disk", text=text, made=made)

    def _stop_time(self) -> int | None:
        try:
            return (self.state / "STOP").stat().st_mtime_ns
        except OSError:
            return None

    def _halt(self, es: list[dict], *more) -> str:
        """The last stop or restart in the log. Every code carries it: what was signed before a stop never fits after it, whatever a clock says."""
        return next((e["hash"] for e in reversed(es) if e["event"] in ("stop", "restart") or (e["event"], e.get("kind")) in more), "")

    def stop(self, why: str) -> None:
        """Every new reason is added to the file, the newest first: who lifts the stop has to read all of them."""
        self._write_stop(why)
        self._log_safe("stop", why=why, text=self.stopped, made=self._stop_time())      # logged every time: each stop ends the signatures given before it

    def _write_stop(self, why: str) -> None:
        old = self.stopped
        if not old or (why not in old and len(old) < 1500) or (PAUSE_ALL.search(why) and not self.pause_all):
            (self.state / "STOP").write_text(f"{self.clock().isoformat()} {why}" + (f"; before that: {old}" if old else ""), encoding="utf-8")

    # --- a new log after a broken one

    def _salvage(self) -> tuple[list[dict], list[dict], bool]:
        """(lines whose own hash holds, gaps, does the tail end where the last write ended). A gap: what stood in its text and the time of the next good line, None when there is none."""
        raw = self.ledger.read_bytes() if self.ledger.exists() else b""
        good, gaps, prev, open_ = [], [], "0" * 64, None
        lines = raw.split(b"\n")
        lines.pop()         # empty, or cut off by a crash and never acknowledged
        for line in lines:
            try:
                e = json.loads(line)
                if e["hash"] != self._hash({k: v for k, v in e.items() if k != "hash"}):
                    raise ValueError
                when(e), e["event"]
            except (ValueError, KeyError, TypeError):
                open_ = open_ or {"text": "", "before": None}
                open_["text"] += line.decode("utf-8", errors="replace") + "\n"
                gaps += [open_] * (open_ not in gaps)
                continue
            if any(e["hash"] == x["hash"] for x in good[-1:]):
                continue        # the same line twice
            if e["prev"] != prev and open_ is None:
                gaps.append(open_ := {"text": "", "before": None})
            if open_ is not None:
                open_["before"], open_ = e["at"], None
            prev = e["hash"]
            good.append(e)
        try:
            head = self._head()
            whole = head is not None and (head["count"], head["hash"]) == (len(lines), prev)
        except (Refused, KeyError, TypeError):
            whole = False
        return good, gaps, whole

    def repair_log(self) -> dict:
        """The way back from a log that `entries` refuses. The damaged file stays under a dated name; a new chain starts with its hash and the reason, takes over every line whose own hash
        still holds (what was paid, refunded and handed over stays known) and ends with a stop, so that no signature from before fits. What cannot be read counts against us:
        the caps of the day and the month it may be from are used up, and an order named in it is paid or refunded at most by hand."""
        with self.lock(), self.lock(".ledger.lock"):
            try:
                self.entries()
            except Refused as exc:
                reason = str(exc).split(": ")[0]
            else:
                raise Refused("the log is intact: nothing to repair")
            good, gaps, whole = self._salvage()
            at = self.clock().astimezone(dt.timezone.utc)
            if not whole:       # the last lines may be missing: they can be from this minute
                gaps = [g for g in gaps if g["before"]] + [{"text": "".join(g["text"] for g in gaps if not g["before"]), "before": None}]
            until = [at if g["before"] is None else dt.datetime.fromisoformat(g["before"]).astimezone(dt.timezone.utc) for g in gaps]
            doubt = sorted({(kind, order_key(o)) for g in gaps for line in g["text"].split("\n") for kind in ONCE if kind in line
                            for o in re.findall(r"""["']once["']\s*:\s*["']([^"']+)["']""", line)})
            stamp, old = at.strftime("%Y-%m-%dT%H%M%S"), self.ledger.read_bytes() if self.ledger.exists() else b""
            self._write_stop(f"the log of approvals was damaged ({reason}) and a new one was started on {at.date()}")       # first: whatever fails below, the store stays stopped
            kept = f"ledger.broken-{stamp}.jsonl"
            self._keep(kept, old)
            for box in ("approvals", "mandates", "requests"):       # none of them fits the new chain
                if (self.state / box).exists():
                    os.replace(self.state / box, self.state / f"{box}.broken-{stamp}")
            chain, new = [], {}

            def add(body: dict) -> dict:
                body = {k: v for k, v in body.items() if k not in ("prev", "hash")} | {"prev": chain[-1]["hash"] if chain else "0" * 64}
                chain.append({**body, "hash": self._hash(body)})
                return chain[-1]
            first = add({"at": at.isoformat(), "event": "repair", "old_file": kept, "old_sha256": hashlib.sha256(old).hexdigest(), "why": reason, "kept_lines": len(good), "gaps": len(gaps),
                         "day_used_up": at.date().isoformat() if any(t.date() >= at.date() for t in until) else "",
                         "month_used_up": at.date().isoformat()[:7] if any(t.date() >= at.date().replace(day=1) for t in until) else "", "doubt": doubt})
            for e in good:
                new[e["hash"]] = add({**e, "carried": True, **({"start": new.get(e["start"], e["start"])} if "start" in e else {})})["hash"]
            add({"at": at.isoformat(), "event": "stop", "why": "log repaired", "text": self.stopped, "made": self._stop_time()})
            self._keep("ledger.new", "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in chain).encode())
            os.replace(self.state / "ledger.new", self.ledger)
            self._keep("ledger.head.tmp", json.dumps({"count": len(chain), "hash": chain[-1]["hash"]}).encode())
            os.replace(self.state / "ledger.head.tmp", self.state / "ledger.head")
        return first

    def _keep(self, name: str, raw: bytes) -> None:
        with open(self.state / name, "wb") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())

    def used_up(self, what: str) -> bool:
        """After a repair: lines that nobody can read may be from this day ("day") or month, so its caps count as used."""
        now_ = self._today().isoformat()[:10 if what == "day" else 7]
        return any(e["event"] == "repair" and e[f"{what}_used_up"] == now_ for e in self.entries())

    # --- owner approvals

    def _sign(self, body: dict) -> str:
        if not self.key:
            raise Refused("no owner key: approvals cannot be checked, so nothing that needs one can run")
        return hmac.new(self.key, json.dumps(body, sort_keys=True).encode(), hashlib.sha256).hexdigest()

    def _box(self, name: str) -> Path:
        """For writing. Reading takes self.state / name, so that a look creates nothing."""
        p = self.state / name
        p.mkdir(exist_ok=True)
        return p

    def request(self, a: Action) -> str:
        """Writes the request, and writes it anew when its reason has changed, a day has passed or everything was stopped since: the owner signs today's numbers."""
        path = self._box("requests") / f"{a.id}.json"
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
            es = self.entries()
            said = max((i for i, e in enumerate(es) if e["event"] == "request" and e.get("serial") == old["serial"]), default=-1)
            fresh = ((old["reason"], old["undo"]) == (a.reason, a.undo) and said >= 0 and not any(e["event"] in ("stop", "restart") for e in es[said:])
                     and self.clock() - dt.datetime.fromisoformat(old["asked"]) < dt.timedelta(hours=self.policy["platform"]["approval_hours"]))
        except (OSError, ValueError, KeyError, TypeError):
            fresh = False
        if not fresh:
            serial = secrets.token_hex(6)
            self.log("request", id=a.id, kind=a.kind, target=a.target, cost_usd=a.cost_usd, reason=a.reason, undo=a.undo, serial=serial)
            path.write_text(json.dumps({**asdict(a), "asked": self.clock().isoformat(), "serial": serial}, ensure_ascii=False, indent=1), encoding="utf-8")
        return a.id

    def withdraw(self, kind: str, target: str, keep: str) -> int:
        """A newer request for the same thing replaces the older ones, signed or not: the owner never sees two that differ in one number."""
        n = 0
        for f in self._box("requests").glob("*.json"):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if f.stem != keep and (d.get("kind"), d.get("target")) == (kind, target):
                self.log("withdrawn", id=f.stem, kind=kind, target=target, serial=d.get("serial", ""))
                f.unlink()
                (self._box("approvals") / f.name).unlink(missing_ok=True)
                n += 1
        return n

    def waiting(self) -> tuple[list[dict], list[str]]:
        """(requests the owner can still answer, ids of those that are void by age or by a stop)."""
        box, fresh, old = self.state / "requests", [], []
        es = self.entries() if box.exists() else []
        for f in sorted(box.glob("*.json")) if box.exists() else []:
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                said = max((i for i, e in enumerate(es) if e["event"] == "request" and e.get("serial") == d["serial"]), default=-1)
                ok = said >= 0 and not any(e["event"] in ("stop", "restart") for e in es[said:]) and self.clock() - dt.datetime.fromisoformat(d["asked"]) < dt.timedelta(hours=self.policy["platform"]["approval_hours"])
            except (OSError, ValueError, KeyError, TypeError):
                ok, d = False, {}
            if ok:
                signed = any(e["event"] == "approve" and e["id"] == f.stem for e in es[said:])
                fresh.append({"id": f.stem, **{k: v for k, v in d.items() if k != "serial"}, "signed": signed})
            else:
                old.append(f.stem)
        return fresh, old

    def serial(self, action_id: str) -> str:
        return json.loads((self._box("requests") / f"{action_id}.json").read_text(encoding="utf-8")).get("serial", "")

    def requested(self, action_id: str) -> Action:
        """The request as written, only if its content still matches its id: what the owner reads is what will run."""
        path = self._box("requests") / f"{action_id}.json"
        if not path.exists():
            raise Refused(f"no request {action_id}")
        d = json.loads(path.read_text(encoding="utf-8"))
        d.pop("asked", None)
        serial = d.pop("serial", "")
        a = Action(**d)
        if a.id != action_id:
            raise Refused(f"request {action_id} was changed after it was written: refuse it")
        said = [e for e in self.entries() if e["event"] == "request" and e["id"] == action_id]
        if not said or (said[-1]["reason"], said[-1]["undo"], said[-1].get("serial", "")) != (a.reason, a.undo, serial):
            raise Refused(f"the reason of request {action_id} is not the one that was logged: refuse it")
        return a

    # --- signatures from the owner's phone

    @staticmethod
    def _text(d: dict) -> bytes:
        return json.dumps(d, ensure_ascii=False, sort_keys=True).encode()

    def _code(self, d: dict) -> str:
        d = {**d, "store": self.store}
        plain(d)
        return "pbq1." + b64(self._text(d))

    def code_for(self, action_id: str) -> str:
        """What the owner pastes into tools/approve.html. It holds the action itself, so the phone shows what will run."""
        a = self.requested(action_id)
        self.see_stop()
        return self._code({"type": "action", **asdict(a), "serial": self.serial(action_id), "after": self._halt(self.entries())})

    def code_for_mandate(self, kind: str, per_day_usd: float, total_usd: float, days: int) -> str:
        self._mandate_ok(kind, per_day_usd, total_usd, days)
        self.see_stop()
        return self._code({"type": "mandate", "kind": kind, "per_day_usd": per_day_usd, "total_usd": total_usd, "days": days, "serial": secrets.token_hex(6),
                           "after": self._halt(self.entries(), ("mandate", kind))})

    def code_for_restart(self) -> str:
        if not self.stopped:
            raise Refused("nothing is stopped")
        self.see_stop()
        return self._code({"type": "restart", "stop": say(self.stopped, self.lang), "serial": secrets.token_hex(6), "after": self._halt(self.entries())})

    def _signed(self, token: str, in_time: bool = True) -> tuple[dict, dict]:
        """(what was signed, stamp) of an answer of the page, or Refused."""
        parts = "".join(token.split()).split(".")
        if not self.public:
            raise Refused("no OWNER_PUBLIC_KEY here: the page's signature cannot be checked")
        if len(parts) != 4 or parts[0] != "pba1" or not ed25519.verify(self.public, ".".join(parts[:3]).encode(), unb64(parts[3])):
            raise Refused("this is not signed with the owner's key, or it was changed on the way")
        try:
            d, stamp = (json.loads(unb64(x)) for x in parts[1:3])
            plain(d)
            if self._text(d) != unb64(parts[1]):
                raise ValueError
            start, until = (dt.datetime.fromisoformat(stamp[k]) for k in ("from", "until"))
            long = dt.timedelta(days=d["days"]) if d["type"] == "mandate" else dt.timedelta(hours=self.policy["platform"]["approval_hours"])
        except (ValueError, KeyError, TypeError):
            raise Refused("the signed text cannot be read") from None
        if d["store"] != self.store:
            raise Refused(f"this was signed for the store {d['store'] or 'without a name'}, not for {self.store or 'this one'}")
        if in_time and not start - dt.timedelta(minutes=10) <= self.clock() < until:
            raise Refused("the signature is not valid at this time: check the phone's clock, or ask again")
        if until - start > long + dt.timedelta(minutes=1):
            raise Refused("the signature lasts longer than the rules allow")
        return d, stamp

    def accept(self, token: str) -> str:
        """Takes the page's answer. Anyone may hand it in: only the owner could have made it."""
        d, stamp = self._signed(token)
        self.see_stop()
        es = self.entries()
        if any(e["event"] in ("approve", "mandate", "restart") and (e.get("nonce") == stamp["nonce"] or e.get("serial") == d["serial"]) for e in es):
            raise Refused("this request was already signed and used: ask again if it is needed twice")
        if any(e["event"] == "withdrawn" and e.get("serial") == d["serial"] for e in es):
            raise Refused("a newer request replaced this one: `ops requests` prints the code that counts")
        used = {"nonce": stamp["nonce"], "serial": d["serial"], "by": "phone"}
        if d["type"] == "restart":
            if d["after"] != self._halt(es) or d["stop"] != say(self.stopped, self.lang):
                raise Refused("there is another stop since this was signed: `ops restart` prints a new code, show the owner the new reason")
            self.log("restart", was=d["stop"], **used)
            (self.state / "STOP").unlink()
            return "the stop is lifted. Signatures from before it stay void. Ads that were paused stay paused: docs/runbooks.md rb.restart"
        if self.stopped and not (d["type"] == "action" and action_of(d).kind in OWED):
            raise Refused(f"everything is stopped: {self.stopped}")
        if d["after"] != self._halt(es, *([("mandate", d["kind"])] if d["type"] == "mandate" else [])):
            raise Refused("there was a stop, a restart or a newer mandate after this code was printed: ask the owner again with a new one")
        body = {"token": token, "nonce": stamp["nonce"], "from": stamp["from"], "until": stamp["until"]}
        if d["type"] == "action":
            a = action_of(d)
            (self._box("approvals") / f"{a.id}.json").write_text(json.dumps({**body, "id": a.id, "kind": a.kind}), encoding="utf-8")
            self.log("approve", id=a.id, until=stamp["until"], **used)
            m = a.params.get("most_total")
            return f"approved once: {a.kind} {a.target}, up to " + (f"{m:.2f} USD in all, {a.cost_usd:.2f} USD a day" if isinstance(m, (int, float)) else f"{a.cost_usd:.2f} USD" + " a day" * (a.kind in ("activate_ad", "raise_budget")))
        self._mandate_ok(d["kind"], d["per_day_usd"], d["total_usd"], d["days"])
        (self._box("mandates") / f"{d['kind']}.json").write_text(json.dumps({**body, "kind": d["kind"], "per_day_usd": d["per_day_usd"], "total_usd": d["total_usd"]}), encoding="utf-8")
        self.log("mandate", kind=d["kind"], per_day_usd=d["per_day_usd"], total_usd=d["total_usd"], until=stamp["until"], **used)
        return f"mandate for {d['kind']}: {d['per_day_usd']} USD a day, {d['total_usd']} USD in total, {d['days']} days"

    def approve(self, action_id: str) -> None:
        """Run by the owner, on the owner's device or account, with the owner's key."""
        if self.public:
            raise Refused("this store takes approvals from the owner's phone only: `ops requests` prints the code, `ops accept` takes the answer")
        a = self.requested(action_id)
        body = {"id": action_id, "kind": a.kind, "nonce": secrets.token_hex(8), "from": self.clock().isoformat(), "until": (self.clock() + dt.timedelta(hours=self.policy["platform"]["approval_hours"])).isoformat()}
        (self._box("approvals") / f"{action_id}.json").write_text(json.dumps({**body, "sig": self._sign(body)}), encoding="utf-8")
        self.log("approve", id=action_id, until=body["until"], nonce=body["nonce"])

    def mandate(self, kind: str, per_day_usd: float, total_usd: float, days: int) -> None:
        """The owner signs once. For ads, every raise is charged as extra a day x days left, so total_usd is real money."""
        if self.public:
            raise Refused("this store takes mandates from the owner's phone only: `ops mandate` prints the code there")
        self._mandate_ok(kind, per_day_usd, total_usd, days)
        start = self.clock()
        body = {"nonce": secrets.token_hex(8), "kind": kind, "per_day_usd": per_day_usd, "total_usd": total_usd, "from": start.isoformat(),
                "until": (start + dt.timedelta(days=days)).isoformat()}
        (self._box("mandates") / f"{kind}.json").write_text(json.dumps({**body, "sig": self._sign(body)}), encoding="utf-8")
        self.log("mandate", **body)

    def _mandate_ok(self, kind: str, per_day_usd: float, total_usd: float, days: int) -> None:
        m = self.policy["mandate"]
        if not all(math.isfinite(x) and x > 0 for x in (per_day_usd, total_usd)):
            raise Refused("a mandate needs positive amounts")
        if kind not in m["allowed"]:
            raise Refused(f"{kind} cannot be covered by a mandate")
        if not 0 < days <= m["max_days"]:
            raise Refused(f"a mandate lasts at most {m['max_days']} days")

    def _valid(self, path: Path, **must) -> dict | None:
        """must: what the signed text has to say, so that a signature for one thing cannot be filed under another."""
        if not path.exists():
            return None
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            raise Refused(f"{path.name}: not readable") from None
        if self.public:         # the file is only a copy: everything that counts is read out of the signed text again
            said, stamp = self._signed(str(d.get("token", "")), in_time=False)
            d = {**stamp, "kind": said.get("kind"), **({"id": action_of(said).id} if said["type"] == "action" else
                                                       {"per_day_usd": said.get("per_day_usd"), "total_usd": said.get("total_usd")})}
        else:
            sig = d.pop("sig", "")
            if not hmac.compare_digest(sig, self._sign(d)):
                raise Refused(f"{path.name}: signature does not match the owner key")
        if any(d.get(k) != v for k, v in must.items()):
            raise Refused(f"{path.name}: signed for something else")
        if "id" not in must and "per_day_usd" not in d:
            raise Refused(f"{path.name}: this is not a mandate")
        if dt.datetime.fromisoformat(d["until"]) <= self.clock():
            return None
        es = self.entries()
        at = next((i for i, e in enumerate(es) if e["event"] in ("approve", "mandate") and e.get("nonce") == d.get("nonce")), None)
        if at is None:
            raise Refused(f"{path.name}: this signature was never logged")
        if any(e["event"] in ("stop", "restart") for e in es[at:]):         # a stop ends every signature given before it, by order in the log and not by clock
            return None
        return None if any(e["event"] == "start" and e.get("nonce") == d["nonce"] and "id" in must for e in es) else {**d, "_logged": es[at]["hash"]}       # one approval, one write

    def signed_budgets(self) -> dict[str, float]:
        """target -> the daily budget it got from here last, by signature or by lowering it. A pause ends it: whoever starts the ad again starts with a number of that day."""
        out = {}
        for e in self.entries():
            if e["event"] == "done" and "to" in e:
                out[e["target"]] = float(e["to"])
            elif e["event"] == "done" and e["kind"] == "pause_ad":
                out.pop(e["target"], None)
        return out

    def off_for_stock(self) -> dict[str, dt.datetime]:
        """target -> when the loop paused it because the goods ran out, unless it was switched on from here since."""
        out = {}
        for e in self.entries():
            if e["event"] == "done" and e["kind"] in ("pause_ad", "activate_ad"):
                out.pop(e["target"], None)
                if e["kind"] == "pause_ad" and "stock covers" in e["reason"]:
                    out[e["target"]] = when(e)
        return out

    def last_reason(self, kind: str, target: str) -> str:
        return next((e.get("reason", "") for e in reversed(self._exposed()) if e["kind"] == kind and e["target"] == target), "")

    def refunds_since_run(self) -> list[tuple[str, str]]:
        """(order, sum) of the money that went back since the last daily run."""
        es = self.entries()
        n = max((i for i, e in enumerate(es) if e["event"] == "run"), default=-1)
        return [(e["params"].get("title", e["target"]), e["params"].get("in_store_currency", f"{e['cost_usd']:.2f} USD")) for e in es[n + 1:] if e["event"] == "done" and e.get("kind") == "refund" and "params" in e]

    def last_raise(self, target: str) -> dt.datetime | None:
        return max((when(e) for e in self._exposed() if e["kind"] in ("raise_budget", "activate_ad") and e["target"] == target), default=None)

    def last_cut(self, target: str) -> dt.datetime | None:
        return max((when(e) for e in self.entries() if e["event"] == "done" and e["kind"] == "lower_budget" and e["target"] == target), default=None)

    def _approved(self, a: Action) -> str | None:
        ok = self._valid(self.state / "approvals" / f"{a.id}.json", id=a.id, kind=a.kind)
        if ok:
            self._nonce = ok["nonce"]
            return "approval"
        m = self._valid(self.state / "mandates" / f"{a.kind}.json", kind=a.kind)
        if m:
            until, es = dt.datetime.fromisoformat(m["until"]), self._exposed(since=m["_logged"])         # by order in the log: a phone's clock may run ahead
            used = [e for e in es if e.get("by") == "mandate" and e["kind"] == a.kind]

            def full(cost: float, at: dt.datetime) -> float:
                return cost * max(1, math.ceil((until - at).total_seconds() / 86400)) if a.kind in BUDGET else cost
            if (sum(e["cost_usd"] for e in used if when(e).date() == self._today()) + a.cost_usd <= m["per_day_usd"]
                    and sum(full(e["cost_usd"], when(e)) for e in used) + full(a.cost_usd, self.clock()) <= m["total_usd"]):
                return "mandate"
        return None

    # --- what already happened

    def _today(self) -> dt.date:
        return self.clock().astimezone(dt.timezone.utc).date()

    def _exposed(self, since: str | None = None) -> list[dict]:
        """Every write that was started, minus those a person or a read-back proved not to have happened. since: the hash of a log line."""
        es = self.entries()
        if since:
            es = es[next(i for i, e in enumerate(es) if e["hash"] == since):]
        undone = {e["start"] for e in es if e["event"] == "resolved" and not e["happened"]}
        return [e for e in es if e["event"] in EXPOSED and e["hash"] not in undone]

    def open_writes(self) -> list[dict]:
        """Started, but nobody knows whether they happened. Each blocks its own repeat until resolve()."""
        es = self.entries()
        closed = {e.get("start") for e in es if e["event"] in ("done", "resolved")}
        return [e for e in es if e["event"] == "start" and e["hash"] not in closed]

    def resolve(self, action_id: str, happened: bool, how: str) -> None:
        """After looking at the platform: did the unknown write happen?"""
        hit = [e for e in self.open_writes() if e["id"] == action_id]
        if not hit:
            raise Refused(f"no open write {action_id}")
        for e in hit:
            self.log("resolved", id=action_id, start=e["hash"], happened=happened, how=how)

    # --- the gate

    def _shape(self, a: Action) -> None:
        """The stated cost must follow from the parameters."""
        if not math.isfinite(a.cost_usd) or a.cost_usd < 0:
            raise Refused("the cost must be a real, non-negative number")
        if a.kind in BUDGET:
            try:
                old, new = float(a.params["from"]), float(a.params["to"])
            except (KeyError, TypeError, ValueError):
                raise Refused(f"{a.kind} needs params from and to, USD a day") from None
            if not (math.isfinite(old) and math.isfinite(new) and old >= 0 and new >= 0):
                raise Refused("budgets must be real, non-negative numbers")
            if a.kind == "lower_budget":
                if new >= old:
                    raise Refused("lower_budget may only lower")
            elif abs((new if a.kind == "activate_ad" else new - old) - a.cost_usd) > 0.011:
                raise Refused(f"stated cost {a.cost_usd:.2f} does not match the budget change {old} -> {new}")
        if a.kind in ONCE and not a.params.get("order"):
            raise Refused(f"{a.kind} needs params order: the id that makes it unique")
        if a.kind in ONCE:
            try:
                amount = float(a.params["amount"])
            except (KeyError, TypeError, ValueError):
                raise Refused(f"{a.kind} needs params amount, USD: what is really paid") from None
            if not math.isfinite(amount) or abs(amount - a.cost_usd) > 0.011:
                raise Refused(f"stated cost {a.cost_usd:.2f} does not match the amount {a.params['amount']}")

        if a.kind == "start_subscription" and not (a.params.get("period") in ("month", "year") and self._same(a.params.get("amount"), a.cost_usd)):
            raise Refused("start_subscription needs params amount (USD, equal to the cost) and period (month or year): what is charged again and again")
        if a.kind == "send_marketing_message":
            n, each = a.params.get("recipients"), a.params.get("price_each")
            if not (isinstance(n, int) and n > 0 and isinstance(each, (int, float)) and each >= 0 and self._same(n * each, a.cost_usd)):
                raise Refused("send_marketing_message needs params recipients and price_each (USD), and the cost is their product: 0 only when sending is free")

    @staticmethod
    def _same(x, cost: float) -> bool:
        return isinstance(x, (int, float)) and math.isfinite(x) and abs(x - cost) <= 0.011

    def check(self, a: Action, live: dict | None = None, dry_run: bool = False) -> str:
        """Returns how the action is allowed ("auto", "approval", "mandate") or raises Refused. dry_run: the request is named and not written.

        live: numbers read from the platforms minutes ago:
          ads_daily_budget_total  sum of active daily budgets, ads_spent_today, ads_spent_month, net_result_total, read_at
        """
        level = self.policy["actions"].get(a.kind)
        if level is None:
            raise Refused(f"unknown action {a.kind}: add it to data/ops/policy.toml first")
        if level == "never":
            raise Refused(f"{a.kind} is never done by the agent; hand it to the owner")
        self._shape(a)
        if a.kind in SAFE_WHEN_STOPPED and level == "auto":
            return "auto"           # before anything that could fail: stopping losses needs no log and no permission
        if self.stopped and a.kind not in OWED:
            raise Refused(f"stop switch is on: {self.stopped}")
        exposed = self._exposed()
        if any(e["id"] == a.id for e in self.open_writes()):
            raise Refused(f"{a.id} was started before and nobody knows if it happened: read the platform, then `ops resolve`")
        if a.kind in ONCE and any(e["kind"] == a.kind and order_key(e.get("once")) == order_key(a.params["order"]) for e in exposed):
            raise Refused(f"{a.kind} for {a.params['order']} already ran")
        if a.kind in ONCE and any(e["event"] == "repair" and [a.kind, order_key(a.params["order"])] in e["doubt"] for e in self.entries()):
            raise Refused(f"{a.kind} for {a.params['order']} stands in a damaged line of the old log and may have run: look at the platform, and if it did not, do it there by hand")
        if a.kind in SPENDING and a.kind not in OWED and self.used_up("day"):
            raise Refused("lines of the log were lost today: today's caps count as used up")
        if a.kind in SPENDING and a.kind not in OWED and self.used_up("month"):
            raise Refused("lines of the log were lost this month: this month's caps count as used up")
        if any(e["id"] == a.id and when(e).date() == self._today() for e in exposed):
            raise Refused("the same action already ran today")
        caps = self.policy["caps_usd"]
        if a.kind in SPENDING or (a.kind == "send_marketing_message" and a.cost_usd > 0):
            if a.cost_usd <= 0:
                raise Refused("a spending action must state what it can cost")
            if a.cost_usd > caps["per_action"] and a.kind != "refund":      # a refund over it is owed all the same: it waits for a signature of its own, below
                raise Refused(f"{a.cost_usd:.2f} USD is over the per-action cap of {caps['per_action']}")
            if live is None and a.kind not in OWED:
                raise Refused("spending needs live numbers from the platforms")
        if (a.kind in SPENDING and a.kind not in OWED) or (a.kind == "send_marketing_message" and a.cost_usd > 0):        # money that is owed does not hang on the ads
            if not all(math.isfinite(live[k]) for k in ("ads_daily_budget_total", "ads_spent_today", "ads_spent_month", "net_result_total")):
                raise Refused("live numbers are not complete")
            age = (self.clock() - live["read_at"]).total_seconds() / 3600
            if not -0.1 <= age <= 1:
                raise Refused(f"live numbers are {age:.1f} hours old")
            if live.get("net_result_month", 0) <= -caps.get("month_loss_limit", math.inf):
                raise Refused("this month's loss limit is reached: no new spending until next month")
            if live["net_result_total"] <= -caps["total_loss_limit"]:
                raise Refused("total loss limit reached: close down, do not spend")
        if a.kind in ("activate_ad", "raise_budget"):
            # raises made after the numbers were read are not in them yet
            fresh = sum(e["cost_usd"] for e in exposed if e["kind"] in ("activate_ad", "raise_budget") and when(e) >= live["read_at"])
            f = self.policy["platform"]
            own = float(a.params.get("worst_day", 0.0)) if a.kind == "activate_ad" else 0.0       # Google may spend twice the day's budget
            worst = (live["ads_daily_budget_total"] + fresh) * f["overspend_factor"] + max(own, a.cost_usd * f["overspend_factor"]) + live.get("ads_google_budget", 0.0) * (f.get("overspend_factor_google", f["overspend_factor"]) - f["overspend_factor"])
            if worst > caps["ads_per_day"]:
                raise Refused(f"daily budgets could spend {worst:.2f} USD with platform overspend, cap is {caps['ads_per_day']}")
            if live["ads_spent_month"] + a.cost_usd > caps["ads_per_month"]:
                raise Refused("monthly ad cap reached")
            if a.kind == "raise_budget":
                hour = self.clock() - dt.timedelta(hours=1)
                n = sum(e["target"] == a.target and e["kind"] in ("raise_budget", "lower_budget") and when(e) > hour for e in exposed)
                if n >= self.policy["platform"]["budget_changes_per_hour"]:
                    raise Refused("too many budget changes on this ad set in the last hour")
                wait, last = self.policy["platform"].get("days_between_raises", 3), self.last_raise(a.target)
                if last and self.clock() - last < dt.timedelta(days=wait) - dt.timedelta(hours=2):
                    raise Refused(f"raised on {last.date()}: the next raise waits {wait} days, the numbers it rests on are still the old ones")
        if a.kind == "place_supplier_order":
            done = sum(e["cost_usd"] for e in exposed if e["kind"] == a.kind and when(e).date() == self._today())
            if done + a.cost_usd > caps["supplier_per_day"]:
                raise Refused("daily supplier cap reached")
        if a.kind == "refund" and a.cost_usd <= caps["refund_auto"] and not self.stopped and not self.used_up("day"):
            done = sum(e["cost_usd"] for e in exposed if e["kind"] == a.kind and e.get("by") == "auto" and when(e).date() == self._today())
            if done + a.cost_usd <= caps.get("refund_auto_per_day", 5 * caps["refund_auto"]):
                return "auto"
        if level == "approve":
            by = self._approved(a)
            if not by or (by == "mandate" and a.cost_usd > caps["per_action"]):
                raise Refused(f"needs the owner: request {a.id if dry_run else self.request(a)}")
            return by
        return "auto"

    def execute(self, a: Action, do, verify=None, live: dict | None = None, dry_run: bool = True, current=None) -> dict:
        """do(params) performs the write with the checked parameters; verify() reads the target back and returns True when it holds.
        current(): the budget on the platform right now, needed for every real budget change."""
        self._nonce = None
        if a.kind in SAFE_WHEN_STOPPED or dry_run:
            return self._execute(a, do, verify, live, dry_run, self._log_safe, current)      # no lock: another run may hold it
        with self.lock():
            return self._execute(a, do, verify, live, dry_run, self.log, current)

    def _execute(self, a: Action, do, verify, live, dry_run, log, current) -> dict:
        by = self.check(a, live, dry_run)
        if a.kind in BUDGET and not dry_run:
            if current is None:
                raise Refused(f"{a.kind} needs the budget as it is on the platform now")
            now_usd = float(current())
            if a.kind == "lower_budget" and not float(a.params["to"]) < now_usd:
                raise Refused(f"the budget is {now_usd:.2f} now: {a.params['to']} would not lower it")
            if a.kind == "activate_ad" and now_usd > float(a.params["to"]) + 0.02:
                raise Refused(f"the ad's budget is {now_usd:.2f}, over the {a.params['to']} that was approved: lower it first")
            if a.kind == "raise_budget" and abs(now_usd - float(a.params["from"])) > 0.02:
                raise Refused(f"the budget is {now_usd:.2f} now, not {a.params['from']}: somebody changed it, decide again")
        base = dict(id=a.id, kind=a.kind, target=a.target, cost_usd=a.cost_usd, by=by, reason=a.reason, undo=a.undo, once=a.params.get("order"), nonce=self._nonce, **({"to": a.params["to"]} if a.kind in BUDGET else {}))
        if dry_run:
            return {"event": "dry_run", **base}         # a look leaves no trace: no line in the log, no request
        started = log("start", **base).get("hash")      # written first: a crash after the write still leaves a trace, and counts as spent
        if by == "approval":        # one approval, one attempt
            (self._box("approvals") / f"{a.id}.json").unlink(missing_ok=True)
            (self._box("requests") / f"{a.id}.json").unlink(missing_ok=True)
        try:
            result = do(dict(a.params))
        except Exception as exc:
            log("unknown", **base, start=started, error=repr(exc)[:300])      # it may have happened: read back, never repeat blindly
            exc.open_write = a.id
            raise
        try:
            held = verify is None or verify()
        except Exception as exc:
            exc.open_write = a.id
            raise
        if not held:
            log("unverified", **base, start=started)
            self.stop(f"{a.kind} on {a.target} did not read back as written")
            raise Refused("write did not read back as expected; everything is stopped")
        return log("done", **base, start=started, result=str(result)[:200])
