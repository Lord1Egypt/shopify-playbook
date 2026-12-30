"""Day-by-day bank balance of a running store, from numbers the owner can read off a screen. One currency, the owner's. Standard library only."""

from __future__ import annotations

import datetime as dt

NEEDED = {"bank", "orders_per_day", "order_value", "ads_per_day"}
DEFAULTS = {"start": None, "days": 45, "cod_share": 0.0, "cod_refused": 0.0, "delivery_cost": 0.0, "refused_cost": 0.0, "goods_per_order": 0.0, "fee_pct": 0.03, "refund_share": 0.03,
            "prepaid_payout_days": 5, "cod_payout_days": 7, "stock_units": None, "held_now": 0.0, "held_share": None, "hold_from": None, "hold_until": None, "fixed_per_month": 0.0, "fixed_day": 1,
            "arriving": [], "bills": [], "income": [], "minimum_bank": 0.0,
            "vat_rate": 0.0, "vat_back_per_order": 0.0, "vat_owed_now": 0.0, "vat_payments": [], "losing_ads_per_day": 0.0, "losing_orders_per_day": 0.0}


def _day(x) -> dt.date:
    return x if isinstance(x, dt.date) else dt.date.fromisoformat(str(x))


def read(d: dict) -> dict:
    if miss := NEEDED - set(d):
        raise ValueError(f"missing: {', '.join(sorted(miss))}")
    if odd := set(d) - NEEDED - set(DEFAULTS):
        raise ValueError(f"unknown field {', '.join(sorted(odd))}; known: {', '.join(sorted(NEEDED | set(DEFAULTS)))}")
    p = {**DEFAULTS, **d}
    if (p["held_now"] or p["hold_until"] or p["hold_from"]) and p["held_share"] is None:
        raise ValueError("money is held, so held_share is needed: the share of NEW card and wallet sales that still goes through the holding gateway. "
                         "1 = it takes every payment, 0.25 = one sale in four, 0 = it is off the checkout")
    p["held_share"] = p["held_share"] or 0.0
    if not 0 <= p["held_share"] <= 1 or not 0 <= p["vat_rate"] < 1:
        raise ValueError("held_share and vat_rate are shares between 0 and 1")
    if p["losing_ads_per_day"] > p["ads_per_day"] or p["losing_orders_per_day"] > p["orders_per_day"]:
        raise ValueError("losing_ads_per_day and losing_orders_per_day are parts of ads_per_day and orders_per_day")
    return p


def forecast(d: dict, *, ads: float = 1.0, drop_losers: bool = False, never_released: bool = False, refused: float | None = None) -> dict:
    """ads: share of today's budget; orders follow it one to one, which flatters big cuts a little and big raises a lot.

    goods_per_order is paid on order day when stock_units is not given (dropshipping). With stock_units the goods are already paid
    and new lots are `bills` (money out) and `arriving` (units in).
    vat_rate: order_value includes this tax, which is not the owner's money. It is added up as owed and leaves the bank only through `vat_payments`.
    """
    p = read(d)
    if drop_losers:
        p |= {"ads_per_day": p["ads_per_day"] - p["losing_ads_per_day"], "orders_per_day": p["orders_per_day"] - p["losing_orders_per_day"]}
    start = _day(p["start"] or dt.date.today())
    hold_a = _day(p["hold_from"]) if p["hold_from"] else start
    hold_b = _day(p["hold_until"]) if p["hold_until"] else None
    holding = p["held_now"] > 0 or hold_b is not None or p["hold_from"] is not None
    owed = float(p["vat_owed_now"])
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
        out += sum(x for when, x in [*p["bills"], *p["vat_payments"]] if _day(when) == day) + (p["fixed_per_month"] if day.day == p["fixed_day"] else 0)
        prepaid = orders * (1 - p["cod_share"]) * p["order_value"] * (1 - p["fee_pct"] - p["refund_share"])
        cod = orders * p["cod_share"] * (1 - ref) * p["order_value"] * (1 - p["refund_share"])
        delivered = orders * (1 - p["cod_share"] * ref) * (1 - p["refund_share"])
        owed += delivered * p["order_value"] * p["vat_rate"] / (1 + p["vat_rate"]) - orders * p["vat_back_per_order"] - sum(x for when, x in p["vat_payments"] if _day(when) == day)
        due = day + dt.timedelta(days=p["prepaid_payout_days"])
        if holding and hold_a <= due and (hold_b is None or due < hold_b or never_released):
            held += prepaid * p["held_share"]
            later[due] = later.get(due, 0) + prepaid * (1 - p["held_share"])
        else:
            later[due] = later.get(due, 0) + prepaid
        due = day + dt.timedelta(days=p["cod_payout_days"])
        later[due] = later.get(due, 0) + cod
        got = later.pop(day, 0.0) + sum(x for when, x in p["income"] if _day(when) == day)
        if holding and hold_b == day and not never_released:
            got, held = got + held, 0.0
        bank += got - out
        rows.append({"day": day.isoformat(), "in": round(got), "out": round(out), "bank": round(bank), "held": round(held), **({"tax_owed": round(owed), "bank_less_tax": round(bank - owed)} if p["vat_rate"] or p["vat_owed_now"] else {}), **({"stock": round(stock)} if stock is not None else {})})
    low = min(rows, key=lambda r: r["bank"])
    under = next((r["day"] for r in rows if r["bank"] < p["minimum_bank"]), None)
    return {"lowest_bank": low["bank"], "lowest_day": low["day"], "first_day_under_minimum": under, "end_bank": rows[-1]["bank"], "still_held": rows[-1]["held"],
            **({"end_bank_less_tax_owed": rows[-1]["bank_less_tax"], "tax_owed_at_end": rows[-1]["tax_owed"]} if "tax_owed" in rows[-1] else {}),
            "orders_lost_to_empty_shelf": round(lost), "rows": rows}


def compare(d: dict) -> dict:
    p = read(d)
    cases = {"as it is": {}, "ads cut to 70%": {"ads": 0.7}, "ads off": {"ads": 0.0}}
    if p["losing_ads_per_day"]:
        cases["only the losing ads off"] = {"drop_losers": True}
    if p["cod_share"] > 0:
        cases["10 points more refused"] = {"refused": min(p["cod_refused"] + 0.10, 1.0)}
    if p["held_now"] or p["held_share"]:
        cases["held money never comes"] = {"never_released": True}
        cases["never comes, ads cut to 70%"] = {"never_released": True, "ads": 0.7}
        if p["losing_ads_per_day"]:
            cases["never comes, only the losing ads off"] = {"never_released": True, "drop_losers": True}
    got = {k: forecast(d, **kw) for k, kw in cases.items()}
    return {"cases": {k: {x: y for x, y in v.items() if x != "rows"} for k, v in got.items()},
            "days_as_it_is": got["as it is"]["rows"][:: max(1, p["days"] // 15)],
            "not_in_it": ("" if p["vat_rate"] else "VAT unless vat_rate is set or it is in `bills`, ") + "income tax unless in `bills`, wages unless in fixed_per_month, payouts already on their way unless in `income`",
            "rule": "Decide on the worst case you would not be surprised by. Pay a supplier in full only if the bank stays over minimum_bank with `held money never comes`."}
