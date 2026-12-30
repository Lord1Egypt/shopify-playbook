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
import fcntl
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import tomllib
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .. import ROOT
from . import ed25519

SPENDING = {"activate_ad", "raise_budget", "place_supplier_order", "refund", "start_subscription"}
SAFE_WHEN_STOPPED = {"read", "pause_ad", "lower_budget", "unpublish_product"}      # these never wait for the log, a lock or a signature
BUDGET = {"activate_ad", "raise_budget", "lower_budget"}        # params must hold "from" and "to", in USD a day
ONCE = {"place_supplier_order", "refund"}                       # params must hold "order"; one write per order, ever
EXPOSED = {"start"}                 # logged before the write: from then on the money counts as spent, whatever happens next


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


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def unb64(text: str) -> bytes:
    text = "".join(str(text).split())
    try:
        return base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)
    except ValueError:
        return b""


class Refused(Exception):
    """The action may not run. The message says why and what would allow it."""


class Guard:
    def __init__(self, state: Path, key: bytes | None = None, policy: dict | None = None, clock=now, public_key: str | None = None):
        self.state = Path(state)
        self.state.mkdir(parents=True, exist_ok=True)
        self.policy = policy or tomllib.loads((ROOT / "data" / "ops" / "policy.toml").read_text(encoding="utf-8"))
        self.key = key if key is not None else os.environ.get("OWNER_KEY", "").encode()
        pub = public_key if public_key is not None else (os.environ.get("OWNER_PUBLIC_KEY", "") if key is None else "")
        self.public = unb64(pub) if pub else b""
        if pub and len(self.public) != 32:
            raise ValueError("OWNER_PUBLIC_KEY is not the code the approval page shows")
        self.clock = clock
        self.ledger = self.state / "ledger.jsonl"

    # --- audit log: append-only, each line carries the hash of the one before it

    @contextmanager
    def lock(self, name: str = ".lock"):
        """.lock: one executor at a time, so two agents cannot both pass the cap check. .ledger.lock: one writer of the log."""
        with open(self.state / name, "w") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            yield

    def entries(self) -> list[dict]:
        if not self.ledger.exists():
            self._head_ok(0)
            return []
        out, prev = [], "0" * 64
        self._head_ok(self.ledger.read_bytes().count(b"\n"))
        text = self.ledger.read_text(encoding="utf-8")
        lines = text.split("\n")
        lines.pop()         # empty, or a line cut off by a crash: it was never acknowledged, log() moves it aside
        for n, line in enumerate(lines, 1):
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                raise Refused(f"audit log unreadable at line {n}: stop and compare with the platform") from None
            body = {k: v for k, v in e.items() if k != "hash"}
            if e["prev"] != prev or e["hash"] != self._hash(body):
                raise Refused(f"audit log broken at line {n}: stop and compare with the platform")
            prev = e["hash"]
            out.append(e)
        head = self._head()
        if head and head["count"] and out[head["count"] - 1]["hash"] != head["hash"]:
            raise Refused("audit log does not match its last known state: stop and compare with the platform")
        return out

    def _head(self) -> dict | None:
        """How long the log was after the last write, kept beside it: a log that got shorter has lost something."""
        f = self.state / "ledger.head"
        try:
            return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
        except (ValueError, OSError):
            raise Refused("ledger.head is unreadable: stop and compare the log with the platform") from None

    def _head_ok(self, count: int) -> None:
        head = self._head()
        if head and count < head["count"]:
            raise Refused(f"the audit log has {count} lines and had {head['count']}: lines were lost, stop and compare with the platform")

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
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", errors="replace").strip()
        return text or "STOP file without a reason"

    @property
    def pause_all(self) -> bool:
        """True when the stop also means: pause every ad that runs."""
        return bool(PAUSE_ALL.search(self.stopped or ""))

    def see_stop(self) -> None:
        """A STOP written by hand leaves no log line. Write one, so that signatures given before it stay dead after the file is deleted."""
        text = self.stopped
        if text and not any(e["event"] == "stop" and e.get("text") == text for e in self.entries()):
            self.log("stop", why="found on disk", text=text)

    def stop(self, why: str) -> None:
        """A second stop adds nothing, except PAUSE ALL: that one is stronger than whatever stop is already there."""
        old = self.stopped
        if not old or (PAUSE_ALL.search(why) and not self.pause_all):
            (self.state / "STOP").write_text(f"{self.clock().isoformat()} {why}" + (f"; before that: {old}" if old else ""), encoding="utf-8")
        self._log_safe("stop", why=why, text=self.stopped)      # logged every time: each stop ends the signatures given before it

    # --- owner approvals

    def _sign(self, body: dict) -> str:
        if not self.key:
            raise Refused("no owner key: approvals cannot be checked, so nothing that needs one can run")
        return hmac.new(self.key, json.dumps(body, sort_keys=True).encode(), hashlib.sha256).hexdigest()

    def _box(self, name: str) -> Path:
        p = self.state / name
        p.mkdir(exist_ok=True)
        return p

    def request(self, a: Action) -> str:
        path = self._box("requests") / f"{a.id}.json"
        if not path.exists():
            path.write_text(json.dumps({**asdict(a), "asked": self.clock().isoformat()}, ensure_ascii=False, indent=1), encoding="utf-8")
            self.log("request", id=a.id, kind=a.kind, target=a.target, cost_usd=a.cost_usd, reason=a.reason, undo=a.undo)
        return a.id

    def requested(self, action_id: str) -> Action:
        """The request as written, only if its content still matches its id: what the owner reads is what will run."""
        path = self._box("requests") / f"{action_id}.json"
        if not path.exists():
            raise Refused(f"no request {action_id}")
        d = json.loads(path.read_text(encoding="utf-8"))
        d.pop("asked", None)
        a = Action(**d)
        if a.id != action_id:
            raise Refused(f"request {action_id} was changed after it was written: refuse it")
        said = [e for e in self.entries() if e["event"] == "request" and e["id"] == action_id]
        if not said or (said[-1]["reason"], said[-1]["undo"]) != (a.reason, a.undo):
            raise Refused(f"the reason of request {action_id} is not the one that was logged: refuse it")
        return a

    # --- signatures from the owner's phone

    @staticmethod
    def _code(d: dict) -> str:
        return "pbq1." + b64(json.dumps(d, ensure_ascii=False, sort_keys=True).encode())

    def code_for(self, action_id: str) -> str:
        """What the owner pastes into tools/approve.html. It holds the action itself, so the phone shows what will run."""
        return self._code({"type": "action", **asdict(self.requested(action_id))})

    def code_for_mandate(self, kind: str, per_day_usd: float, total_usd: float, days: int) -> str:
        self._mandate_ok(kind, per_day_usd, total_usd, days)
        return self._code({"type": "mandate", "kind": kind, "per_day_usd": per_day_usd, "total_usd": total_usd, "days": days})

    def code_for_restart(self) -> str:
        if not self.stopped:
            raise Refused("nothing is stopped")
        return self._code({"type": "restart", "stop": self.stopped})

    def _signed(self, token: str, in_time: bool = True) -> tuple[dict, dict]:
        """(what was signed, stamp) of an answer of the page, or Refused."""
        parts = "".join(token.split()).split(".")
        if not self.public:
            raise Refused("no OWNER_PUBLIC_KEY here: the page's signature cannot be checked")
        if len(parts) != 4 or parts[0] != "pba1" or not ed25519.verify(self.public, ".".join(parts[:3]).encode(), unb64(parts[3])):
            raise Refused("this is not signed with the owner's key, or it was changed on the way")
        try:
            d, stamp = (json.loads(unb64(x)) for x in parts[1:3])
            start, until = (dt.datetime.fromisoformat(stamp[k]) for k in ("from", "until"))
            long = dt.timedelta(days=d["days"]) if d["type"] == "mandate" else dt.timedelta(hours=self.policy["platform"]["approval_hours"])
        except (ValueError, KeyError, TypeError):
            raise Refused("the signed text cannot be read") from None
        if in_time and not start - dt.timedelta(minutes=10) <= self.clock() < until:
            raise Refused("the signature is not valid at this time: check the phone's clock, or ask again")
        if until - start > long + dt.timedelta(minutes=1):
            raise Refused("the signature lasts longer than the rules allow")
        return d, stamp

    def accept(self, token: str) -> str:
        """Takes the page's answer. Anyone may hand it in: only the owner could have made it."""
        d, stamp = self._signed(token)
        es = self.entries()
        if any(e.get("nonce") == stamp["nonce"] for e in es):
            raise Refused("this signature was already used")
        if d["type"] == "restart":
            if d["stop"] != self.stopped:
                raise Refused("the stop has changed since: ask the owner again")
            self.log("restart", nonce=stamp["nonce"], was=d["stop"])
            (self.state / "STOP").unlink()
            return "the stop is lifted. Signatures from before it stay void"
        if any(e["event"] == "stop" and when(e) >= dt.datetime.fromisoformat(stamp["from"]) for e in es) or self.stopped:
            raise Refused("everything was stopped after this was signed: ask the owner again")
        body = {"token": token, "nonce": stamp["nonce"], "from": stamp["from"], "until": stamp["until"]}
        if d["type"] == "action":
            a = Action(**{k: v for k, v in d.items() if k != "type"})
            (self._box("approvals") / f"{a.id}.json").write_text(json.dumps({**body, "id": a.id, "kind": a.kind}), encoding="utf-8")
            self.log("approve", id=a.id, until=stamp["until"], nonce=stamp["nonce"], by="phone")
            return f"approved once: {a.kind} {a.target}, up to {a.cost_usd:.2f} USD"
        self._mandate_ok(d["kind"], d["per_day_usd"], d["total_usd"], d["days"])
        (self._box("mandates") / f"{d['kind']}.json").write_text(json.dumps({**body, "kind": d["kind"], "per_day_usd": d["per_day_usd"], "total_usd": d["total_usd"]}), encoding="utf-8")
        self.log("mandate", kind=d["kind"], per_day_usd=d["per_day_usd"], total_usd=d["total_usd"], until=stamp["until"], nonce=stamp["nonce"], by="phone")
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
            d = {**stamp, "kind": said.get("kind"), **({"id": Action(**{k: v for k, v in said.items() if k != "type"}).id} if said["type"] == "action" else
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
        if any(e["event"] == "stop" for e in es[at:]):         # a stop ends every signature given before it, by order in the log and not by clock
            return None
        return None if any(e["event"] == "start" and e.get("nonce") == d["nonce"] and "id" in must for e in es) else d       # one approval, one write

    def last_raise(self, target: str) -> dt.datetime | None:
        return max((when(e) for e in self._exposed() if e["kind"] in ("raise_budget", "activate_ad") and e["target"] == target), default=None)

    def last_cut(self, target: str) -> dt.datetime | None:
        return max((when(e) for e in self.entries() if e["event"] == "done" and e["kind"] == "lower_budget" and e["target"] == target), default=None)

    def _approved(self, a: Action) -> str | None:
        ok = self._valid(self._box("approvals") / f"{a.id}.json", id=a.id, kind=a.kind)
        if ok:
            self._nonce = ok["nonce"]
            return "approval"
        m = self._valid(self._box("mandates") / f"{a.kind}.json", kind=a.kind)
        if m:
            start, until = dt.datetime.fromisoformat(m["from"]), dt.datetime.fromisoformat(m["until"])
            used = [e for e in self._exposed() if e.get("by") == "mandate" and e["kind"] == a.kind and when(e) >= start]

            def full(cost: float, at: dt.datetime) -> float:
                return cost * max(1, math.ceil((until - at).total_seconds() / 86400)) if a.kind in BUDGET else cost
            if (sum(e["cost_usd"] for e in used if when(e).date() == self._today()) + a.cost_usd <= m["per_day_usd"]
                    and sum(full(e["cost_usd"], when(e)) for e in used) + full(a.cost_usd, self.clock()) <= m["total_usd"]):
                return "mandate"
        return None

    # --- what already happened

    def _today(self) -> dt.date:
        return self.clock().astimezone(dt.timezone.utc).date()

    def _exposed(self) -> list[dict]:
        """Every write that was started, minus those a person or a read-back proved not to have happened."""
        es = self.entries()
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

    def check(self, a: Action, live: dict | None = None) -> str:
        """Returns how the action is allowed ("auto", "approval", "mandate") or raises Refused.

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
        if self.stopped:
            raise Refused(f"stop switch is on: {self.stopped}")
        exposed = self._exposed()
        if any(e["id"] == a.id for e in self.open_writes()):
            raise Refused(f"{a.id} was started before and nobody knows if it happened: read the platform, then `ops resolve`")
        if a.kind in ONCE and any(e["kind"] == a.kind and order_key(e.get("once")) == order_key(a.params["order"]) for e in exposed):
            raise Refused(f"{a.kind} for {a.params['order']} already ran")
        if any(e["id"] == a.id and when(e).date() == self._today() for e in exposed):
            raise Refused("the same action already ran today")
        caps = self.policy["caps_usd"]
        if a.kind in SPENDING:
            if a.cost_usd <= 0:
                raise Refused("a spending action must state what it can cost")
            if a.cost_usd > caps["per_action"]:
                raise Refused(f"{a.cost_usd:.2f} USD is over the per-action cap of {caps['per_action']}")
            if live is None:
                raise Refused("spending needs live numbers from the platforms")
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
            worst = (live["ads_daily_budget_total"] + fresh + a.cost_usd) * self.policy["platform"]["overspend_factor"]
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
        if a.kind == "refund" and a.cost_usd <= caps["refund_auto"]:
            done = sum(e["cost_usd"] for e in exposed if e["kind"] == a.kind and e.get("by") == "auto" and when(e).date() == self._today())
            if done + a.cost_usd <= caps.get("refund_auto_per_day", 5 * caps["refund_auto"]):
                return "auto"
        if level == "approve":
            by = self._approved(a)
            if not by:
                raise Refused(f"needs the owner: request {self.request(a)}")
            return by
        return "auto"

    def execute(self, a: Action, do, verify=None, live: dict | None = None, dry_run: bool = True, current=None) -> dict:
        """do(params) performs the write with the checked parameters; verify() reads the target back and returns True when it holds.
        current(): the budget on the platform right now, needed for every real budget change."""
        self._nonce = None
        if a.kind in SAFE_WHEN_STOPPED:
            return self._execute(a, do, verify, live, dry_run, self._log_safe, current)      # no lock: another run may hold it
        with self.lock():
            return self._execute(a, do, verify, live, dry_run, self.log, current)

    def _execute(self, a: Action, do, verify, live, dry_run, log, current) -> dict:
        by = self.check(a, live)
        if a.kind in BUDGET and not dry_run:
            if current is None:
                raise Refused(f"{a.kind} needs the budget as it is on the platform now")
            now_usd = float(current())
            if a.kind == "lower_budget" and not float(a.params["to"]) < now_usd:
                raise Refused(f"the budget is {now_usd:.2f} now: {a.params['to']} would not lower it")
            if a.kind == "raise_budget" and abs(now_usd - float(a.params["from"])) > 0.02:
                raise Refused(f"the budget is {now_usd:.2f} now, not {a.params['from']}: somebody changed it, decide again")
        base = dict(id=a.id, kind=a.kind, target=a.target, cost_usd=a.cost_usd, by=by, reason=a.reason, undo=a.undo, once=a.params.get("order"), nonce=self._nonce)
        if dry_run:
            return log("dry_run", **base)
        started = log("start", **base).get("hash")      # written first: a crash after the write still leaves a trace, and counts as spent
        if by == "approval":        # one approval, one attempt
            (self._box("approvals") / f"{a.id}.json").unlink(missing_ok=True)
            (self._box("requests") / f"{a.id}.json").unlink(missing_ok=True)
        try:
            result = do(dict(a.params))
        except Exception as exc:
            log("unknown", **base, start=started, error=repr(exc)[:300])      # it may have happened: read back, never repeat blindly
            raise
        if verify is not None and not verify():
            log("unverified", **base, start=started)
            self.stop(f"{a.kind} on {a.target} did not read back as written")
            raise Refused("write did not read back as expected; everything is stopped")
        return log("done", **base, start=started, result=str(result)[:200])
