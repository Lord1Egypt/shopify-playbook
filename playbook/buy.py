"""Buying a store: what the price needs to be true. Standard library only."""

from __future__ import annotations


def deal(price: float, monthly_profit: float, *, yearly_change: float = -0.3, haircut: float = 0.2, owner_hours_month: float = 40, hour_value: float = 15,
         stock_to_buy: float = 0, one_off: float = 0, months: int = 36, resale_multiple_monthly: float = 0) -> dict:
    """haircut: share of the seller's stated profit that does not survive checking and handover. yearly_change: profit trend after you own it.
    resale_multiple_monthly: what you sell it for at the end, as a multiple of the last month's profit; 0 = assume nothing."""
    if price <= 0 or months < 1:
        raise ValueError("price and months must be positive")
    paid = price + stock_to_buy + one_off
    m = monthly_profit * (1 - haircut)
    step = (1 + yearly_change) ** (1 / 12)
    cash, back = -paid, None
    for t in range(1, months + 1):
        cash += m - owner_hours_month * hour_value
        if back is None and cash >= 0:
            back = t
        m *= step
    cash += max(m, 0) * resale_multiple_monthly
    first = monthly_profit * (1 - haircut) - owner_hours_month * hour_value
    # highest price that is paid back in 24 months under the same assumptions
    m, worth = monthly_profit * (1 - haircut), 0.0
    for _ in range(24):
        worth += m - owner_hours_month * hour_value
        m *= step
    return {"all_in_price": round(paid, 2), "multiple_of_stated_yearly_profit": round(price / (12 * monthly_profit), 2) if monthly_profit > 0 else None,
            "first_month_after_checks": round(first, 2), "payback_months": back, "cash_after": {"months": months, "usd": round(cash, 2)},
            "most_to_pay_for_24_month_payback": round(max(worth - stock_to_buy - one_off, 0), 2)}
