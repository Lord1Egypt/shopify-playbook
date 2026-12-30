"""The owner already holds goods: what price clears them, and is it worth selling one by one? Standard library only.

Demand model: weekly sales = base_sales * (price / base_price) ** -elasticity. With that shape and a deadline, the best plan
is one steady price: the higher of the margin-best price and the price that clears the stock in time. Prices move only when
measured sales differ from the plan, so run `reprice` every week with the real numbers.
"""

from __future__ import annotations

import math


def best_price(units: float, base_price: float, base_sales: float, elasticity: float, weeks: float, *, cost_per_sale: float = 0.0,
               fee_pct: float = 0.0, ad_pct: float = 0.0, holding_week: float = 0.0, salvage: float = 0.0, vat: float = 0.0) -> dict:
    """vat: share of tax inside the price a registered seller hands over, 0.15 for 15%. cost_per_sale: delivery, packing, fixed fees. salvage: what a liquidator pays per unit at the end. What the goods cost
    the owner is not an input: that money is spent either way."""
    if elasticity <= 1:
        raise ValueError("elasticity must be above 1: below that the model says to raise the price for ever")
    keep = 1 / (1 + vat) - fee_pct - ad_pct
    if keep <= 0:
        raise ValueError("tax, fees and ads take the whole price")
    floor = (cost_per_sale + max(salvage - holding_week * weeks / 2, 0)) / keep      # below this, sell the lot instead
    free = floor * elasticity / (elasticity - 1)
    clear = base_price * (base_sales * weeks / units) ** (1 / elasticity)
    price = max(free, clear)
    rate = base_sales * (price / base_price) ** -elasticity
    sold = min(units, rate * weeks)
    left = units - sold
    avg_held = units - rate * weeks / 2 if left else units / 2
    cash = sold * (price * keep - cost_per_sale) + left * salvage - avg_held * holding_week * weeks
    return {"price": round(price, 2), "floor_price": round(floor, 2), "weeks_to_clear": round(units / rate, 1) if rate else None,
            "sold": round(sold), "left": round(left), "cash_from_retail": round(cash, 2), "cash_from_one_lot_now": round(units * salvage, 2),
            "advice": "sell one by one" if cash > units * salvage else "sell the lot now"}


def compare_offer(units: float, base_price: float, base_sales: float, elasticity: float, weeks: float, *, offer: float = 0.0, later: float = 0.0, one_product: bool = False, **kw) -> dict:
    """offer: a trader's price per unit for the lot today. later: what a trader would pay per unit for the rest at the end; 0 if nobody promised.
    one_product: the units are all the same thing, so a smaller lot sells as fast. Otherwise the lot is many lines and
    keeping a part of it keeps that part of the demand too."""
    def retail(n: float, end: float) -> dict:
        return best_price(n, base_price, base_sales * (1 if one_product else n / units), elasticity, weeks, salvage=end, **kw)
    alone, lot = retail(units, later), round(units * offer, 2)
    splits = []
    for share in (0.05, 0.1, 0.25, 0.5):
        n = units * share
        r = retail(n, later)
        splits.append({"keep_units": round(n), "sell_to_trader": round(units - n), "price": r["price"], "cash_total": round(r["cash_from_retail"] + (units - n) * offer, 2),
                       "assumes": "the trader pays the same price for what is left; if you keep the lines that sell best, retail does better than this" if not one_product else "the trader pays the same price for a smaller lot: ask"})
    lo, hi = 0.0, max(units / weeks, base_sales) * 50        # weekly sales at base_price that make selling alone equal to the offer
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if best_price(units, base_price, max(mid, 1e-6), elasticity, weeks, salvage=later, **kw)["cash_from_retail"] >= lot else (mid, hi)
    best = max([{"plan": "sell all one by one", "cash": alone["cash_from_retail"]}, {"plan": "take the offer for all", "cash": lot},
                *({"plan": f"keep {s['keep_units']}, sell the rest to the trader", "cash": s["cash_total"]} for s in splits)], key=lambda x: x["cash"])
    alone.pop("advice"), alone.pop("cash_from_one_lot_now")
    return {"one_by_one": alone, "offer_today": lot, "split": splits, "best_on_these_inputs": best,
            "weekly_sales_needed_to_beat_the_offer": round(hi, 1), "test_first": f"list {max(20, math.ceil(4 * hi))} units: they must sell in two weeks at twice the needed pace to be sure, or in four at the pace itself",
            "price_plan": "one steady price to the deadline; lower it only when real sales lag: `reprice` every week. Goods with an expiry date: --weeks ends when shops and buyers stop taking them, months before the date",
            "warning": "The rest is worth 0 at the end unless a trader promised a price in writing (--later)."}


def reprice(units_left: float, price: float, sold_last_weeks: list[int], elasticity: float, weeks_left: float, prior_sales: float, prior_weeks: float = 2.0, **kw) -> dict:
    """Blend the plan with what really sold (gamma-Poisson), then solve again from today's price."""
    rate = (prior_sales * prior_weeks + sum(sold_last_weeks)) / (prior_weeks + len(sold_last_weeks))
    out = best_price(units_left, price, max(rate, 0.05), elasticity, weeks_left, **kw)
    out["measured_weekly_sales"] = round(rate, 2)
    out["change_pct"] = round((out["price"] / price - 1) * 100, 1)
    return out


def fitted_elasticity(p1: float, q1: float, p2: float, q2: float) -> float:
    """From two prices tried for the same number of days. Under about 20 sales at each price this is mostly noise."""
    if min(q1, q2) <= 0 or p1 == p2:
        raise ValueError("needs sales at two different prices")
    return -math.log(q2 / q1) / math.log(p2 / p1)
