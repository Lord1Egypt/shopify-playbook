"""The owner already holds goods: what price clears them, and is it worth selling one by one? Standard library only.

Demand model: weekly sales = base_sales * (price / base_price) ** -elasticity. With that shape and a deadline, the best plan
is one steady price: the higher of the margin-best price and the price that clears the stock in time. Prices move only when
measured sales differ from the plan, so run `reprice` every week with the real numbers.
"""

from __future__ import annotations

import math


def best_price(units: float, base_price: float, base_sales: float, elasticity: float, weeks: float, *, cost_per_sale: float = 0.0,
               fee_pct: float = 0.0, ad_pct: float = 0.0, holding_week: float = 0.0, salvage: float = 0.0) -> dict:
    """cost_per_sale: delivery, packing, fixed fees. salvage: what a liquidator pays per unit at the end. What the goods cost
    the owner is not an input: that money is spent either way."""
    if elasticity <= 1:
        raise ValueError("elasticity must be above 1: below that the model says to raise the price for ever")
    keep = 1 - fee_pct - ad_pct
    if keep <= 0:
        raise ValueError("fees and ads take the whole price")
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
