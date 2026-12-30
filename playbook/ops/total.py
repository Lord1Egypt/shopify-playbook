"""One owner, several stores: adds up what each store's loop wrote and stops all of them at one total loss.

Each store keeps its own copy of the repo, policy and state. Their loss limits do not know of each other; this does.
"""

from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path

from .guard import Guard, now


def add_up(folders: list[str], limit_usd: float, clock=now, max_age_hours: float = 30, policy: dict | None = None) -> dict:
    """folders: the state/ops folder of every store. A store that has not reported counts as unknown, and unknown is not fine."""
    rows, silent = [], []
    for f in map(Path, folders):
        last = f / "last.json"
        if not last.exists():
            silent.append(f"{f}: never reported, run its loop first")
            continue
        try:
            d = json.loads(last.read_text(encoding="utf-8"))
            age = (clock() - dt.datetime.fromisoformat(d["read_at"])).total_seconds() / 3600
            if not math.isfinite(d["net_result_total"]):
                raise ValueError("its result is not a number")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            silent.append(f"{f}: last.json cannot be used ({exc!r:.100}): its loss is unknown and NOT in the total")
            continue
        if age > max_age_hours:
            silent.append(f"{f}: last report {age:.0f} hours ago")
        rows.append({"store": str(f), "stopped": (f / "STOP").exists(), **{k: x for k, x in d.items() if k not in ("seen", "parts")}})
    total = round(sum(r["net_result_total"] for r in rows), 2)
    out = {"total_result_usd": total, "limit_usd": -abs(limit_usd), "room_left_usd": round(total + abs(limit_usd), 2), "stores": rows, "silent": silent, "stopped_now": []}
    if total <= -abs(limit_usd):
        for f in map(Path, folders):
            g = Guard(f, policy=policy, clock=clock)
            if not g.pause_all:      # an ordinary stop leaves the ads running
                g.stop(f"PAUSE ALL: all stores together lost {-total:.2f} USD, the limit is {abs(limit_usd):.2f}")
                out["stopped_now"].append(str(f))
        out["next"] = "Run each store's `ops live write` now: it pauses every ad. Until then the ads still spend."
    return out
