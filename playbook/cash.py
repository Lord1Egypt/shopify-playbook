"""Day-by-day bank balance of a running store, from numbers the owner can read off a screen. One currency, the owner's. Standard library only."""

from __future__ import annotations

import datetime as dt

NEEDED = {"bank", "orders_per_day", "order_value", "ads_per_day"}
DEFAULTS = {"start": None, "days": 45, "cod_share": 0.0, "cod_refused": 0.0, "delivery_cost": 0.0, "refused_cost": 0.0, "goods_per_order": 0.0, "fee_pct": 0.03, "refund_share": 0.03,
            "prepaid_payout_days": 5, "cod_payout_days": 7, "stock_units": None, "held_now": 0.0, "hold_from": None, "hold_until": None, "fixed_per_month": 0.0, "fixed_day": 1,
            "arriving": [], "bills": [], "income": [], "minimum_bank": 0.0}


def _day(x) -> dt.date:
    return x if isinstance(x, dt.date) else dt.date.fromisoformat(str(x))


def read(d: dict) -> dict:
    if miss := NEEDED - set(d):
        raise ValueError(f"missing: {', '.join(sorted(miss))}")
    if odd := set(d) - NEEDED - set(DEFAULTS):
        raise ValueError(f"unknown field {', '.join(sorted(odd))}; known: {', '.join(sorted(NEEDED | set(DEFAULTS)))}")
    return {**DEFAULTS, **d}


def forecast(d: dict, *, ads: float = 1.0, never_released: bool = False, refused: float | None = None) -> dict:
    """ads: share of today's budget; orders follow it one to one, which flatters big cuts a little and big raises a lot.

    goods_per_order is paid on order day when stock_units is not given (dropshipping). With stock_units the goods are already paid
    and new lots are `bills` (money out) and `arriving` (units in).
    """
    p = read(d)
    start = _day(p["start"] or dt.date.today())
    hold_a = _day(p["hold_from"]) if p["hold_from"] else start
    hold_b = _day(p["hold_until"]) if p["hold_until"] else None
    holding = p["held_now"] > 0 or hold_b is not None
    bank, held, stock = float(p["bank"]), float(p["held_now"]), p["stock_units"]
    ref = p["cod_refused"] if refused is None else refused
    later: dict[dt.date, float] = {}
    rows, lost = [], 0.0
    for i in range(p["days"]):
        day = start + dt.timedelta(days=i)
        want = p["orders_per_day"] * ads
        if stock is not None:
            stock += sum(n for when, n in p["arriving"] if _day(when) == day)
            orders = min(want, max(stock, 0))
            stock -= orders * (1 - p["cod_share"] * ref)      # refused parcels come back to the shelf
        else:
            orders = want
        lost += want - orders
        out = p["ads_per_day"] * ads * (orders / want if want else 0) + orders * p["delivery_cost"] + orders * p["cod_share"] * ref * p["refused_cost"]
        out += orders * p["goods_per_order"] if stock is None else 0
        out += sum(x for when, x in p["bills"] if _day(when) == day) + (p["fixed_per_month"] if day.day == p["fixed_day"] else 0)
        prepaid = orders * (1 - p["cod_share"]) * p["order_value"] * (1 - p["fee_pct"] - p["refund_share"])
        cod = orders * p["cod_share"] * (1 - ref) * p["order_value"] * (1 - p["refund_share"])
        due = day + dt.timedelta(days=p["prepaid_payout_days"])
        if holding and hold_a <= due and (hold_b is None or due < hold_b or never_released):
            held += prepaid
        else:
            later[due] = later.get(due, 0) + prepaid
        due = day + dt.timedelta(days=p["cod_payout_days"])
        later[due] = later.get(due, 0) + cod
        got = later.pop(day, 0.0) + sum(x for when, x in p["income"] if _day(when) == day)
        if holding and hold_b == day and not never_released:
            got, held = got + held, 0.0
        bank += got - out
        rows.append({"day": day.isoformat(), "in": round(got), "out": round(out), "bank": round(bank), "held": round(held), **({"stock": round(stock)} if stock is not None else {})})
    low = min(rows, key=lambda r: r["bank"])
    under = next((r["day"] for r in rows if r["bank"] < p["minimum_bank"]), None)
    return {"lowest_bank": low["bank"], "lowest_day": low["day"], "first_day_under_minimum": under, "end_bank": rows[-1]["bank"], "still_held": rows[-1]["held"],
            "orders_lost_to_empty_shelf": round(lost), "rows": rows}


def compare(d: dict) -> dict:
    p = read(d)
    cases = {"as it is": {}, "ads cut to 70%": {"ads": 0.7}, "ads off": {"ads": 0.0}}
    if p["cod_share"] > 0:
        cases["10 points more refused"] = {"refused": min(p["cod_refused"] + 0.10, 1.0)}
    if p["held_now"] or p["hold_until"]:
        cases["held money never comes"] = {"never_released": True}
        cases["never comes, ads cut to 70%"] = {"never_released": True, "ads": 0.7}
    got = {k: forecast(d, **kw) for k, kw in cases.items()}
    return {"cases": {k: {x: y for x, y in v.items() if x != "rows"} for k, v in got.items()},
            "days_as_it_is": got["as it is"]["rows"][:: max(1, p["days"] // 15)],
            "not_in_it": "VAT and income tax unless listed in `bills`, wages unless in fixed_per_month, payouts already on their way unless in `income`",
            "rule": "Decide on the worst case you would not be surprised by. Pay a supplier in full only if the bank stays over minimum_bank with `held money never comes`."}
