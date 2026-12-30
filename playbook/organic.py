"""Zero-ad-budget path: short video posts into a store. Needs numpy.

Views per post are lognormal with the median and 90th percentile measured on 11.4 million TikTok posts
(F:organic.views.tiktok.median.2to5week, F:organic.views.tiktok.p90.2to5week). Everything after the view is a guess
with a range, because no public dataset links views to orders.
"""

from __future__ import annotations

import math

import numpy as np

from . import scenario
from .facts import load

VIEW_TO_CLICK = (0.001, 0.003, 0.01)    # K: share of viewers who reach the store
CLICK_TO_ORDER = (0.004, 0.010, 0.025)  # H: cold social traffic converts below the 1.5% store median


def simulate(market: str, model: str, posts_per_week: int = 7, months: int = 6, fixed_month: float | None = None,
             runs: int = 4000, seed: int = 11, override: dict | None = None) -> dict:
    rng = np.random.default_rng(seed)
    reg = load()
    med = reg.value("organic.views.tiktok.median.2to5week")
    p90 = reg.value("organic.views.tiktok.p90.2to5week")
    sigma = math.log(p90 / med) / 1.2816
    c = scenario.build(market, model, override)
    fixed = c.fixed_month if fixed_month is None else fixed_month
    posts = round(posts_per_week * 4.33 * months)
    creator = rng.normal(0, 0.5 * sigma, runs)      # some accounts are simply better, all year
    views = med * np.exp(creator[:, None] + rng.normal(0, sigma * math.sqrt(0.75), (runs, posts)))
    rate = rng.triangular(*VIEW_TO_CLICK, runs) * rng.triangular(*CLICK_TO_ORDER, runs)
    orders = rng.poisson(np.minimum(views.sum(1) * rate, 1e7))
    profit = orders * c.unit.contribution - fixed * months
    return dict(market=market, model=model, posts=posts, months=months,
                views_p50=float(np.median(views.sum(1))), orders_p50=float(np.median(orders)),
                orders_p90=float(np.percentile(orders, 90)), p_zero_orders=float(np.mean(orders == 0)),
                p_loss=float(np.mean(profit < 0)), profit_p50=float(np.median(profit)),
                profit_p90=float(np.percentile(profit, 90)), profit_mean=float(profit.mean()),
                contribution_per_order=c.unit.contribution, fixed_month=fixed)
