"""Is this product a winner or noise? Standard library only.

Prior: product CPAs are lognormal around the market median. Evidence: orders are Poisson(spend / CPA).
The posterior chance that the true CPA is below break-even is what a keep/kill decision should rest on.
"""

from __future__ import annotations

import math


def _grid(median: float, sigma: float, n: int = 400):
    for i in range(n):
        z = -4 + 8 * (i + 0.5) / n
        yield median * math.exp(sigma * z), math.exp(-z * z / 2)


def posterior(spend: float, orders: int, breakeven: float, median_cpa: float, sigma: float = 0.875) -> dict:
    """Chance the product beats break-even, and the expected profit per ad dollar if it is kept."""
    if breakeven <= 0:
        raise ValueError("break-even CPA is not positive: this offer loses money before any advertising")
    if spend <= 0:
        raise ValueError("no spend yet, nothing to judge")
    logs = []
    for cpa, w in _grid(median_cpa, sigma):
        lam = spend / cpa
        logs.append((cpa, math.log(w) - lam + orders * math.log(lam)))
    top = max(x for _, x in logs)       # work in logs: with hundreds of orders the plain product underflows
    num = den = value = 0.0
    for cpa, x in logs:
        p = math.exp(x - top)
        den += p
        num += p * (cpa <= breakeven)
        value += p * (breakeven / cpa - 1)
    return {"p_profitable": num / den, "profit_per_ad_usd": value / den}


def decide(spend: float, orders: int, breakeven: float, median_cpa: float, sigma: float = 0.875,
           kill_below: float = 0.10, scale_above: float = 0.60) -> dict:
    r = posterior(spend, orders, breakeven, median_cpa, sigma)
    p = r["p_profitable"]
    r["decision"] = "kill" if p < kill_below else "scale" if p >= scale_above and orders >= 3 else "keep testing"
    r["observed_cpa"] = spend / orders if orders else None
    if orders >= 10:        # enough orders: the price of the next one decides, not the chance of being a winner
        ratio = r["observed_cpa"] / breakeven
        r["decision"] = "scale" if ratio <= 0.7 else "hold" if ratio <= 0.8 else "cut budget by 30%" if ratio <= 1.3 else "kill"
        r["share_of_breakeven"] = round(ratio, 2)
    return r


def table(breakeven: float, median_cpa: float, sigma: float = 0.875, multiples=(1, 2, 3, 4, 5, 6, 8, 10)) -> list[dict]:
    """For each spend (in break-even CPAs): fewest orders that avoid a kill, and that allow scaling."""
    rows = []
    for m in multiples:
        spend = m * breakeven
        keep = scale = None
        for k in range(0, int(4 * m) + 6):
            d = decide(spend, k, breakeven, median_cpa, sigma)["decision"]
            if keep is None and d != "kill":
                keep = k
            if d == "scale":
                scale = k
                break
        rows.append({"spend_in_breakevens": m, "spend_usd": round(spend, 2), "min_orders_to_continue": keep, "min_orders_to_scale": scale})
    return rows


def _z(p: float) -> float:
    lo, hi = -8.0, 8.0
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if 0.5 * (1 + math.erf(mid / math.sqrt(2))) < p else (lo, mid)
    return (lo + hi) / 2


def ab_sample(base: float, lift: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Visitors (or orders) per arm for a two-sided test. lift is relative: 0.2 = +20%, -0.33 = a fall by a third."""
    p1, p2 = base, base * (1 + lift)
    pbar = (p1 + p2) / 2
    a = _z(1 - alpha / 2) * math.sqrt(2 * pbar * (1 - pbar))
    b = _z(power) * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))
    return math.ceil((a + b) ** 2 / (p1 - p2) ** 2)
