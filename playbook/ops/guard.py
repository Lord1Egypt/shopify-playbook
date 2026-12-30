"""Approval gate, spend caps, idempotency, stop switch and audit log.

Separation of duties: the agent proposes, the executor holds the API tokens and the verification key, the owner signs.
Run the executor under its own user account. If the agent's own process can read OWNER_KEY, there is no gate.
"""

from __future__ import annotations

import datetime as dt
import fcntl
import hashlib
import hmac
import json
import os
import tomllib
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .. import ROOT

SPENDING = {"activate_ad", "raise_budget", "place_supplier_order", "refund", "start_subscription"}
SAFE_WHEN_STOPPED = {"read", "pause_ad", "lower_budget", "unpublish_product"}


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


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


class Refused(Exception):
    """The action may not run. The message says why and what would allow it."""


class Guard:
    def __init__(self, state: Path, key: bytes | None = None, policy: dict | None = None, clock=now):
        self.state = Path(state)
        self.state.mkdir(parents=True, exist_ok=True)
        self.policy = policy or tomllib.loads((ROOT / "data" / "ops" / "policy.toml").read_text(encoding="utf-8"))
        self.key = key if key is not None else os.environ.get("OWNER_KEY", "").encode()
        self.clock = clock
        self.ledger = self.state / "ledger.jsonl"

    # --- audit log: append-only, each line carries the hash of the one before it

    @contextmanager
    def lock(self):
        """One executor at a time, so two agents cannot both pass the cap check."""
        with open(self.state / ".lock", "w") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            yield

    def entries(self) -> list[dict]:
        if not self.ledger.exists():
            return []
        out, prev = [], "0" * 64
        for n, line in enumerate(self.ledger.read_text(encoding="utf-8").splitlines(), 1):
            e = json.loads(line)
            body = {k: v for k, v in e.items() if k != "hash"}
            if e["prev"] != prev or e["hash"] != self._hash(body):
                raise Refused(f"audit log broken at line {n}: stop and compare with the platform")
            prev = e["hash"]
            out.append(e)
        return out

    @staticmethod
    def _hash(body: dict) -> str:
        return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def log(self, event: str, **data) -> dict:
        es = self.entries()
        body = {"at": self.clock().isoformat(), "event": event, "prev": es[-1]["hash"] if es else "0" * 64, **data}
        body["hash"] = self._hash(body)
        with open(self.ledger, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(body, ensure_ascii=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        return body

    # --- stop switch

    @property
    def stopped(self) -> str | None:
        f = self.state / "STOP"
        return f.read_text(encoding="utf-8") if f.exists() else None

    def stop(self, why: str) -> None:
        if not self.stopped:
            (self.state / "STOP").write_text(f"{self.clock().isoformat()} {why}", encoding="utf-8")
            self.log("stop", why=why)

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
            self.log("request", id=a.id, kind=a.kind, target=a.target, cost_usd=a.cost_usd)
        return a.id

    def approve(self, action_id: str) -> None:
        """Run by the owner, on the owner's device or account, with the owner's key."""
        if not (self._box("requests") / f"{action_id}.json").exists():
            raise Refused(f"no request {action_id}")
        body = {"id": action_id, "until": (self.clock() + dt.timedelta(hours=self.policy["platform"]["approval_hours"])).isoformat()}
        (self._box("approvals") / f"{action_id}.json").write_text(json.dumps({**body, "sig": self._sign(body)}), encoding="utf-8")
        self.log("approve", id=action_id, until=body["until"])

    def mandate(self, kind: str, per_day_usd: float, total_usd: float, days: int) -> None:
        m = self.policy["mandate"]
        if kind not in m["allowed"]:
            raise Refused(f"{kind} cannot be covered by a mandate")
        if not 0 < days <= m["max_days"]:
            raise Refused(f"a mandate lasts at most {m['max_days']} days")
        start = self.clock()
        body = {"kind": kind, "per_day_usd": per_day_usd, "total_usd": total_usd, "from": start.isoformat(),
                "until": (start + dt.timedelta(days=days)).isoformat()}
        (self._box("mandates") / f"{kind}.json").write_text(json.dumps({**body, "sig": self._sign(body)}), encoding="utf-8")
        self.log("mandate", **body)

    def _valid(self, path: Path) -> dict | None:
        if not path.exists():
            return None
        d = json.loads(path.read_text(encoding="utf-8"))
        sig = d.pop("sig", "")
        if not hmac.compare_digest(sig, self._sign(d)):
            raise Refused(f"{path.name}: signature does not match the owner key")
        return d if dt.datetime.fromisoformat(d["until"]) > self.clock() else None

    def _approved(self, a: Action) -> str | None:
        if self._valid(self._box("approvals") / f"{a.id}.json"):
            return "approval"
        m = self._valid(self._box("mandates") / f"{a.kind}.json")
        if m:
            used = [e for e in self.entries() if e["event"] == "done" and e.get("by") == "mandate" and e["kind"] == a.kind and e["at"] >= m["from"]]
            today = self.clock().date().isoformat()
            if (sum(e["cost_usd"] for e in used if e["at"][:10] == today) + a.cost_usd <= m["per_day_usd"]
                    and sum(e["cost_usd"] for e in used) + a.cost_usd <= m["total_usd"]):
                return "mandate"
        return None

    # --- the gate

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
        if self.stopped and a.kind not in SAFE_WHEN_STOPPED:
            raise Refused(f"stop switch is on: {self.stopped}")
        if any(e["event"] == "done" and e["id"] == a.id and e["at"][:10] == self.clock().date().isoformat() for e in self.entries()) \
                and a.kind not in SAFE_WHEN_STOPPED:
            raise Refused("the same action already ran today")
        caps = self.policy["caps_usd"]
        if a.kind in SPENDING:
            if a.cost_usd <= 0:
                raise Refused("a spending action must state what it can cost")
            if a.cost_usd > caps["per_action"]:
                raise Refused(f"{a.cost_usd:.2f} USD is over the per-action cap of {caps['per_action']}")
            if live is None:
                raise Refused("spending needs live numbers from the platforms")
            age = (self.clock() - live["read_at"]).total_seconds() / 3600
            if age > 1:
                raise Refused(f"live numbers are {age:.1f} hours old")
            if live["net_result_total"] <= -caps["total_loss_limit"]:
                raise Refused("total loss limit reached: close down, do not spend")
        if a.kind in ("activate_ad", "raise_budget"):
            since = live["read_at"].isoformat()     # raises made after the numbers were read are not in them yet
            fresh = sum(e["cost_usd"] for e in self.entries() if e["event"] == "done" and e["kind"] in ("activate_ad", "raise_budget") and e["at"] >= since)
            worst = (live["ads_daily_budget_total"] + fresh + a.cost_usd) * self.policy["platform"]["overspend_factor"]
            if worst > caps["ads_per_day"]:
                raise Refused(f"daily budgets could spend {worst:.2f} USD with platform overspend, cap is {caps['ads_per_day']}")
            if live["ads_spent_month"] + a.cost_usd > caps["ads_per_month"]:
                raise Refused("monthly ad cap reached")
            if a.kind == "raise_budget":
                hour = (self.clock() - dt.timedelta(hours=1)).isoformat()
                n = sum(e["event"] == "done" and e["target"] == a.target and e["kind"] in ("raise_budget", "lower_budget") and e["at"] > hour for e in self.entries())
                if n >= self.policy["platform"]["budget_changes_per_hour"]:
                    raise Refused("too many budget changes on this ad set in the last hour")
        if a.kind == "place_supplier_order":
            today = self.clock().date().isoformat()
            done = sum(e["cost_usd"] for e in self.entries() if e["event"] == "done" and e["kind"] == a.kind and e["at"][:10] == today)
            if done + a.cost_usd > caps["supplier_per_day"]:
                raise Refused("daily supplier cap reached")
        if a.kind == "refund" and a.cost_usd <= caps["refund_auto"]:
            return "auto"
        if level == "approve":
            by = self._approved(a)
            if not by:
                raise Refused(f"needs the owner: request {self.request(a)}")
            return by
        return "auto"

    def execute(self, a: Action, do, verify=None, live: dict | None = None, dry_run: bool = True) -> dict:
        """do() performs the write; verify() reads the target back and returns True when it holds."""
        with self.lock():
            by = self.check(a, live)
            base = dict(id=a.id, kind=a.kind, target=a.target, cost_usd=a.cost_usd, by=by, reason=a.reason, undo=a.undo)
            if dry_run:
                return self.log("dry_run", **base)
            self.log("start", **base)       # written first: a crash after the write still leaves a trace
            try:
                result = do()
            except Exception as exc:
                self.log("unknown", **base, error=repr(exc)[:300])      # it may have happened: read back, never repeat blindly
                raise
            if verify is not None and not verify():
                self.log("unverified", **base)
                self.stop(f"{a.kind} on {a.target} did not read back as written")
                raise Refused("write did not read back as expected; everything is stopped")
            if by == "approval":        # one approval, one write
                (self._box("approvals") / f"{a.id}.json").unlink(missing_ok=True)
                (self._box("requests") / f"{a.id}.json").unlink(missing_ok=True)
            return self.log("done", **base, result=str(result)[:200])
