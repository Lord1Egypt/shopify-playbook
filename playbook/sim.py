"""Daily cash simulation of one store, vectorised over runs. Needs numpy.

What it models: product testing with false winners and false losers, scaling with rising CPA, creative fatigue, payout
delay, refunds, cash on delivery, stock lots with lead time, monthly costs, a stop-loss, and shocks.
What it does not model: income tax, the owner's hours, financing, interest.

Two layers of uncertainty:
  parameters  every K and H number is redrawn from its lo..v..hi triangle, `draws` times
  luck        operator skill, product quality and daily orders, `runs // draws` times per draw
"""

from __future__ import annotations

import dataclasses
import functools
import statistics
import zlib
from dataclasses import dataclass, field

import numpy as np

from . import params, scenario
from .scenario import Case

SALVAGE = 0.4       # share of landed cost recovered when stock is dumped
RESERVE_DAYS = 90   # how long a rolling reserve is kept
RANK_DAYS = 60      # H: how long a listing needs to earn its orders without ads
LEARN_ORDERS = 30   # H: orders after which the owner knows the real contribution; until then the planned one decides
PRICE_COST = 0.7    # H: correlation of price and goods cost over the products an owner could pick: dear things cost more


@dataclass(frozen=True)
class Policy:
    slots: int = 1              # products worked on at the same time
    sequential: bool = True     # judge every day with adtest, as the live loop does; False = one look at the end of the test budget
    kill_p: float = 0.10        # sequential: drop when the chance of a winner is below this
    scale_p: float = 0.60       # sequential: keep when it is above this, with 3 orders or more
    max_mult: float = 5.0       # sequential: still undecided after this many break-even CPAs = drop
    test_mult: float = 3.0      # test budget per product, in break-even CPAs: sets the daily pace, and the end without sequential
    test_days: int = 5
    min_daily: float = 5.0
    keep_below: float = 0.7     # without sequential: keep a product when observed CPA <= keep_below * break-even
    scale_up: float = 1.3
    raise_from: int = 0         # orders a product must have before its budget goes up at all
    scale_down: float = 0.7
    scale_when: float = 0.70    # scale when recent CPA <= this share of break-even
    trim_when: float = 0.80     # cut budget above this share: the last dollar costs more than the average one
    cash_reserve: float = 0.15  # share of capital never put into ads or stock
    max_loss: float = 0.35      # stop when this share of capital is gone, as `choose` and the runbooks order
    max_tests: int = 10         # stop after this many products if the business is still below its starting money
    stock_evidence: float = 15  # orders a product must have before a factory lot is bought
    spend_cap: float = float("inf")     # USD per day over all products
    set_aside: bool = True      # keep money for VAT, refunds and returns already owed out of the ad budget
    rolling_reserve: float = 0.0        # share of payouts the processor keeps for RESERVE_DAYS
    second_gateway: float = 0.0         # share of sales outside the main processor (untouched by a hold)

    @staticmethod
    def for_capital(capital: float, **kw) -> "Policy":
        slots = int(np.clip(round((capital / 2000) ** 0.45), 1, 40))
        return Policy(slots=slots, **kw)


@dataclass(frozen=True)
class Shock:
    """kind: cpa, viral, ads_off, hold, goods, refuse, refund_wave, runaway, stockout, bill"""
    kind: str
    offset: int = 0         # days after the trigger
    days: int = 1
    size: float = 1.0       # multiplier or share, by kind


@dataclass
class Result:
    capital: float
    final: np.ndarray
    insolvent: np.ndarray
    stopped_day: np.ndarray
    winners: np.ndarray
    tests: np.ndarray
    peak_spend: np.ndarray
    ad_spend: np.ndarray
    orders: np.ndarray
    unfilled: np.ndarray
    crunch_days: np.ndarray
    curve: np.ndarray = field(repr=False, default=None)
    draws: int = 1          # run i used parameter draw i % draws

    def mean_se(self, p: np.ndarray) -> float:
        """Runs that share one draw of the unknown parameters are not independent: the error of the mean comes from the draws."""
        if self.draws < 2:
            return float(np.std(p) / np.sqrt(len(p)))
        by_draw = p.reshape(-1, self.draws).mean(0)
        return float(np.std(by_draw, ddof=1) / np.sqrt(self.draws))

    def summary(self) -> dict:
        p = self.final - self.capital
        q = np.percentile(p, [5, 25, 50, 75, 95])
        return dict(
            capital=self.capital, runs=len(p),
            p_loss=float(np.mean(p < 0)), p_lose_half=float(np.mean(p < -0.5 * self.capital)),
            p_insolvent=float(np.mean(self.insolvent)), p_double=float(np.mean(p > self.capital)),
            p_started=float(np.mean(self.tests > 0)), p_winner=float(np.mean(self.winners > 0)),
            profit_p5=float(q[0]), profit_p25=float(q[1]), profit_p50=float(q[2]), profit_p75=float(q[3]),
            profit_p95=float(q[4]), profit_mean=float(np.mean(p)),
            profit_mean_se=self.mean_se(p),
            profit_mean_without_best_5pct=float(np.mean(np.sort(p)[: max(1, int(len(p) * 0.95))])),
            tests_mean=float(np.mean(self.tests)), ad_spend_p50=float(np.median(self.ad_spend)),
            peak_spend_p95=float(np.percentile(self.peak_spend, 95)),
            crunch_days_mean=float(np.mean(self.crunch_days)),
            unfilled_share=float(self.unfilled.sum() / max(1.0, self.unfilled.sum() + self.orders.sum())),
        )


def _triangle(u: float, lo: float, v: float, hi: float) -> float:
    """Inverse of the triangular distribution, so the same u gives the same quantile."""
    c = (v - lo) / (hi - lo)
    return lo + ((hi - lo) * (v - lo) * u) ** 0.5 if u < c else hi - ((hi - lo) * (hi - v) * (1 - u)) ** 0.5


def draw_cases(market: str, model: str, draws: int, rng: np.random.Generator | None, override: dict | None = None,
               shared_seed: int | None = None) -> list[Case]:
    """Central case first, then cases with every uncertain parameter redrawn.
    Draw k of a parameter depends on its name and the seed alone: stores that share a table share its unknowns, and fixing one input
    with `--set` leaves every other draw as it was, so two results can be compared."""
    raw = {n: params.load_raw(n) for n in ("markets", "channels", "models")}
    fixed = scenario.model_terms(market, model, override)
    ch = fixed.get("channel", raw["models"][model]["channel"])
    pools = {"market": raw["markets"][market], "model": raw["models"][model],
             "channel": raw["channels"][ch], "common": raw["channels"]["common"]}
    cases = [scenario.build(market, model, fixed)]
    owner = {"market": market, "model": model, "channel": ch, "common": ""}
    quant: dict[str, np.ndarray] = {}
    if shared_seed is None:
        shared_seed = int(rng.integers(2 ** 31))

    def draw_u(key: str, scope: str) -> np.ndarray:
        if key not in quant:
            r = np.random.default_rng([shared_seed, zlib.crc32(f"{key}/{owner[scope]}".encode())])
            quant[key] = (r.permutation(draws) + r.random(draws)) / draws       # one draw from each of `draws` equal slices: half the noise of plain random draws
            if key == "model.goods":        # an absolute cost follows the price; goods_share does by itself
                nd = statistics.NormalDist()
                p = draw_u("model.base_price", "model")
                quant[key] = np.array([nd.cdf(PRICE_COST * nd.inv_cdf(min(max(a, 1e-9), 1 - 1e-9)) + (1 - PRICE_COST ** 2) ** 0.5 * nd.inv_cdf(min(max(b, 1e-9), 1 - 1e-9)))
                                       for a, b in zip(p, quant[key])])
        return quant[key]
    for d in range(draws - 1):
        ov = dict(fixed)
        for scope, pool in pools.items():
            for name, p in pool.items():
                key = f"{scope}.{name}"
                if key not in fixed and params.is_param(p) and p.get("lo", 0) < p.get("hi", 0):
                    ov[key] = _triangle(draw_u(key, scope)[d], p["lo"], p["v"], p["hi"])
        cases.append(scenario.build(market, model, ov))
    return cases


def _rule(be: float, median: float, sigma: float, pol: Policy) -> tuple[np.ndarray, np.ndarray]:
    """rule_table depends on median / be only: rounded to 2% it is computed once per ratio instead of once per draw."""
    return _rule_cached(round(np.log(median / be) / 0.02) * 0.02, sigma, pol)


@functools.lru_cache(4096)
def _rule_cached(log_ratio: float, sigma: float, pol: Policy):
    return rule_table(1.0, float(np.exp(log_ratio)), sigma, pol)


def rule_table(be: float, median: float, sigma: float, pol: Policy, step: float = 0.1) -> tuple[np.ndarray, np.ndarray]:
    """For every spend (in steps of `step` break-evens): the most orders that still mean drop, the fewest that mean keep. Same maths as adtest."""
    z = -4 + 8 * (np.arange(400) + 0.5) / 400
    cpa, logw = median * np.exp(sigma * z), -z * z / 2
    m = np.arange(0, int(round(pol.max_mult / step)) + 2) * step * be
    k = np.arange(0, 41)
    lam = np.maximum(m[:, None], 1e-9) / cpa[None, :]
    logs = logw[None, None, :] - lam[:, None, :] + k[None, :, None] * np.log(lam)[:, None, :]
    p = np.exp(logs - logs.max(2, keepdims=True))
    win = (p * (cpa <= be)).sum(2) / p.sum(2)
    drop = np.where(win < pol.kill_p, k, -1).max(1)
    keep = np.where((win >= pol.scale_p) & (k >= 3), k, 10_000).min(1)
    drop[m < 0.9 * be] = -1         # nothing is judged before about one break-even is spent
    keep[m < 0.9 * be] = 10_000
    return drop, keep


def simulate(cases: list[Case], capital: float, policy: Policy, days: int = 365, runs: int = 1000, seed: int = 0,
             shocks: list[Shock] | None = None, trigger: tuple[int, int] = (60, 200), keep_curve: bool = False,
             luck: bool = True, skill_z: np.ndarray | None = None, trigger_day: np.ndarray | None = None) -> Result:
    rng = np.random.default_rng(seed)
    n = len(cases)
    R, S = max(1, runs // n) * n, policy.slots
    idx = np.arange(R) % n
    col = lambda f: np.array([f(c) for c in cases], float)[idx]        # noqa: E731

    be = col(lambda c: c.unit.contribution)
    med = col(lambda c: c.median_cpa)
    sigma = col(lambda c: c.sigma)
    opsh = col(lambda c: c.operator_share)
    inflow = col(lambda c: c.unit.inflow)
    stock_model = cases[0].stock
    landed = np.maximum(col(lambda c: c.unit_landed), 0.01)
    if stock_model:     # goods are paid for in lots, and returned goods come back as units, not as money
        upfront = col(lambda c: c.unit.upfront - c.unit.shipped * c.unit_landed)
        again = col(lambda c: c.repeat / (1 + c.repeat))        # share of the goods that later orders of the same buyer take: paid when the money is in, not from the first lots
        later = col(lambda c: c.unit.later + c.unit.recovered) + again * np.maximum(col(lambda c: c.unit.goods_cost), 0)
        units_net = (1 - again) * np.maximum(col(lambda c: c.unit.goods_cost), 0) / landed
        moq = np.maximum(col(lambda c: c.moq), 1)
        test_lot = np.maximum(col(lambda c: c.test_moq), 1)
        test_bill = test_lot * landed * col(lambda c: c.test_markup)
        lead = col(lambda c: c.lead_days).astype(int)
    else:
        upfront, later = col(lambda c: c.unit.upfront), col(lambda c: c.unit.later)
    payout = col(lambda c: c.payout_days).astype(int)
    fixed = col(lambda c: c.fixed_month)
    test_cost = col(lambda c: c.test_cost)
    beta, ref = col(lambda c: c.scale_beta), col(lambda c: c.scale_ref)
    fatigue = col(lambda c: c.fatigue_days)
    order_cap = col(lambda c: c.gmv_cap / c.order.price)
    overhead = col(lambda c: c.overhead_share)

    W = days + 2 * RESERVE_DAYS + 200
    due_in, due_out = np.zeros((R, W)), np.zeros((R, W))
    owed_in, owed_out = np.zeros(R), np.zeros(R)        # running totals of the two ledgers
    if stock_model:
        L = int(lead.max()) + 2
        ring = np.zeros((R, S, L))      # stock on its way, by arrival day modulo L
        pend = np.zeros((R, S))
    rows = np.arange(R)

    if skill_z is None:     # pass the same skill_z to several stores to give them the same operator
        skill_z = rng.normal(0, 1, R) if luck else np.zeros(R)
    skill = skill_z[:R] * sigma * np.sqrt(opsh)
    psig = (sigma * np.sqrt(1 - opsh))[:, None]

    def new_cpa(shape):
        z = rng.normal(0, 1, shape) if luck else np.zeros(shape)
        return med[:, None] * np.exp(skill[:, None] + psig * z)

    cash = np.full(R, float(capital))
    floor_cash = policy.cash_reserve * capital
    test_total = np.maximum(policy.test_mult * np.where(cases[0].unit.contribution > 0, max(cases[0].unit.contribution, 0.01), be), policy.min_daily * 2)
    test_daily = np.maximum(test_total / policy.test_days, policy.min_daily)

    organic = col(lambda c: c.organic_share)
    # Before the first orders are settled the owner judges with the planned contribution, after LEARN_ORDERS with the real one.
    plan = max(cases[0].unit.contribution, 0.01)
    if policy.sequential:       # of the ad price only the published median is known
        tab = [_rule(max(b, 0.01), cases[0].median_cpa, cases[0].sigma, policy) for b in (*(c.unit.contribution for c in cases), plan)]
        drop_at, keep_at = np.array([x[0] for x in tab]), np.array([x[1] for x in tab])
        last = drop_at.shape[1] - 1

    IDLE, TEST, SCALE = 0, 1, 2
    state = np.zeros((R, S), int)
    cpa0 = np.full((R, S), 1e9)
    budget = np.zeros((R, S))
    spent, got = np.zeros((R, S)), np.zeros((R, S))
    ew_s, ew_o = np.zeros((R, S)), np.zeros((R, S))
    age = np.zeros((R, S))
    stock = np.zeros((R, S))
    stopped = np.full(R, cases[0].unit.contribution <= 0)      # nobody starts a plan that loses on paper
    stop_day = np.where(stopped, 0, days)
    insolvent = np.zeros(R, bool)
    winners, tests, crunch, peak, total_ads, total_orders, unfilled = (np.zeros(R) for _ in range(7))
    held = np.zeros(R)
    recent = np.zeros((R, 30))
    decay = 0.5 ** (1 / 5)
    curve = np.zeros((days, R)) if keep_curve else None
    if stopped.any():   # a model with no margin still costs the set-up before anyone notices
        cash[stopped] -= fixed[stopped] + test_cost[stopped]

    # trigger_day lets a caller give each run its own day; a day past the horizon means the shock never comes
    trig = (rng.integers(trigger[0], trigger[1] + 1, R) if trigger_day is None else trigger_day[:R]) if shocks else None

    for t in range(days):
        m_cpa, m_up, m_in, m_goods = np.ones(R), np.ones(R), np.ones(R), np.ones(R)
        ads_on, hold_share, runaway = np.ones(R, bool), np.zeros(R), np.zeros(R)
        ship_ok = np.ones(R, bool)
        for sh in shocks or []:
            on = (t >= trig + sh.offset) & (t < trig + sh.offset + sh.days)
            first = t == trig + sh.offset
            if not on.any():
                continue
            if sh.kind == "cpa":
                m_cpa[on] *= sh.size
            elif sh.kind == "viral":
                m_cpa[on] /= sh.size
            elif sh.kind == "ads_off":
                ads_on &= ~on
            elif sh.kind == "hold":
                hold_share[on] = np.maximum(hold_share[on], sh.size * (1 - policy.second_gateway))
            elif sh.kind == "goods":        # with stock the next lots cost more, without it every order does
                if stock_model:
                    m_goods[on] *= sh.size
                else:
                    m_up[on] *= sh.size
            elif sh.kind == "refuse":
                m_in[on] *= 1 - sh.size
            elif sh.kind == "refund_wave":
                cash -= np.where(first & ~insolvent, sh.size * recent.sum(1), 0)
            elif sh.kind == "runaway":
                runaway[on] = sh.size
            elif sh.kind == "stockout":
                ship_ok &= ~on
            elif sh.kind == "bill":
                cash -= np.where(first & ~insolvent, sh.size, 0)
            else:
                raise ValueError(f"unknown shock kind {sh.kind}")

        # money in and out that was already scheduled
        arriving = due_in[:, t].copy()
        keep = arriving * hold_share
        held += keep
        release = np.where(hold_share == 0, held, 0)
        held -= release
        cash += arriving - keep + release - due_out[:, t]
        owed_in -= arriving
        owed_out -= due_out[:, t]
        due_in[:, t] = due_out[:, t] = 0
        if stock_model:
            came = ring[:, :, t % L].copy()
            stock += came
            pend -= came
            ring[:, :, t % L] = 0

        live = ~stopped
        if t % 30 == 0:
            cash[live] -= fixed[live]

        goods = (stock + pend).sum(1) * landed if stock_model else np.zeros(R)
        ahead = cash + owed_in + held - owed_out + goods > capital      # a business in profit may keep testing

        # start new tests where there is money for one
        free = (state == IDLE) & live[:, None]
        need = test_total + test_cost + (test_bill if stock_model else 0)
        room = np.floor(np.maximum(cash - floor_cash, 0) / need)
        order_in_line = np.cumsum(free, 1)
        # and never one whose loss would go past the limit: goods come back at the clearance price
        risk = test_total + test_cost + (test_bill * (1 - SALVAGE) if stock_model else 0)
        left = cash + owed_in + held - owed_out + (goods * SALVAGE if stock_model else 0) - capital * (1 - policy.max_loss)
        room = np.minimum(room, np.floor(np.maximum(left, 0) / risk))
        go = free & (order_in_line <= np.minimum(room, policy.max_tests - tests + 1e6 * ahead)[:, None])
        if go.any():
            cnt = go.sum(1)
            cash -= cnt * test_cost
            tests += cnt
            state[go] = TEST
            cpa0 = np.where(go, new_cpa((R, S)), cpa0)
            for a in (spent, got, ew_s, ew_o, age):
                a[go] = 0
            budget = np.where(go, test_daily[:, None], budget)
            if stock_model:
                cash -= cnt * test_bill * m_goods
                quick = np.minimum(lead, 12)        # test lots come by air or from a local wholesaler
                r, s = np.nonzero(go)
                ring[r, s, (t + quick[r]) % L] += test_lot[r]
                pend[r, s] += test_lot[r]
        # nobody testing, nobody scaling, no money for another test
        waiting = owed_in + held
        dead = live & (state == IDLE).all(1) & ((cash - floor_cash + waiting < need) | ((tests >= policy.max_tests) & ~ahead))
        stopped |= dead
        stop_day = np.where(dead, np.minimum(stop_day, t), stop_day)

        on = (state != IDLE) & ~stopped[:, None] & ads_on[:, None]
        want = np.where(on, budget, 0.0)
        tot = want.sum(1)
        want *= np.minimum(1, policy.spend_cap / np.maximum(tot, 1e-9))[:, None]
        cpa = (cpa0 * 2 ** (age / fatigue[:, None]) * m_cpa[:, None]
               * (np.maximum(want, ref[:, None]) / ref[:, None]) ** beta[:, None]
               * ((1 - organic[:, None] * np.minimum(age / RANK_DAYS, 1)) / (1 - organic[:, None])))        # until it ranks every order is paid for
        if stock_model:
            can = stock / np.maximum(units_net, 1e-6)[:, None]
            want = np.where(can >= 1, np.minimum(want, can * cpa), 0)    # never advertise an empty shelf
        exp_orders = np.where(want > 0, want / cpa, 0)
        up = upfront * m_up
        cost = want.sum(1) + exp_orders.sum(1) * np.maximum(up, 0)
        avail = np.maximum(cash - (0.0 if capital < 300 else floor_cash) - (np.maximum(owed_out, 0) if policy.set_aside else 0), 0)
        f = np.minimum(1, avail / np.maximum(cost, 1e-9))
        crunch += (f < 0.5) & (state == SCALE).any(1) & ~stopped
        spend = want * f[:, None]
        lam = np.minimum(np.where(spend > 0, spend / cpa, 0), order_cap[:, None])      # a market only buys so much
        orders = rng.poisson(lam) if luck else lam
        demand = orders         # what the ads proved, even when the shelf ran out
        if stock_model:
            orders = np.minimum(orders, np.floor(can) if luck else can)
        day_spend = spend.sum(1)
        extra = day_spend * runaway
        day_orders = orders.sum(1)
        # an order the seller cannot pay the supplier for is cancelled, not a debt
        can_pay = np.where(up > 0, np.floor(np.maximum(cash - day_spend - extra, 0) / np.maximum(up, 1e-9)), np.inf)
        lost = np.maximum(day_orders - can_pay, 0) if luck else np.zeros(R)
        unfilled += lost
        day_orders = day_orders - lost
        shipped = np.where(ship_ok, day_orders, 0)      # a supplier failure cancels the orders and refunds them
        cash -= day_spend + extra + shipped * up
        cash -= np.where(day_spend > 300, overhead * day_spend, 0)
        gross = shipped * inflow * m_in
        kept = gross * policy.rolling_reserve
        due_in[rows, t + payout] += gross - kept
        due_in[rows, t + payout + RESERVE_DAYS] += kept
        due_out[rows, t + payout + 14] += shipped * later
        owed_in += gross
        owed_out += shipped * later
        recent[:, t % 30] = gross
        if stock_model:
            stock -= orders * units_net[:, None]
            stock = np.maximum(stock, 0)
        total_ads += day_spend + extra
        total_orders += day_orders
        peak = np.maximum(peak, day_spend)

        ran = spend > 0
        age += ran | ((state != IDLE) & ~ads_on[:, None])       # the trend moves on while the account is banned
        budget = np.where(~ads_on[:, None] & (state == SCALE), np.minimum(budget, test_daily[:, None]), budget)     # learning is lost
        spent += spend
        got += demand
        ew_s = ew_s * decay + spend
        ew_o = ew_o * decay + demand
        est = ew_s / np.maximum(ew_o, 0.3)
        known = total_orders >= LEARN_ORDERS
        B = np.where(known, np.maximum(be, 0.01), plan)[:, None]
        rule = np.where(known, idx, n)[:, None]
        ruined = known & (be <= 0) & ~stopped       # the first settled orders show that the product cannot work
        stopped |= ruined
        stop_day = np.where(ruined, np.minimum(stop_day, t), stop_day)

        if policy.sequential:
            at = np.clip(np.floor(spent / np.maximum(B, 0.01) * 10 + 1e-6).astype(int), 0, last)
            good = (state == TEST) & (got >= keep_at[rule, at])
            bad = (state == TEST) & ~good & ((got <= drop_at[rule, at]) | (spent >= policy.max_mult * B * 0.999))
        else:
            judged = (state == TEST) & (spent >= test_total[:, None] * 0.999)
            good = judged & (spent <= policy.keep_below * B * np.maximum(got, 0)) & (got > 0)
            bad = judged & ~good
        winners += good.sum(1)
        state[good] = SCALE
        budget = np.where(good & (got >= policy.raise_from), budget * policy.scale_up, budget)

        scaling = (state == SCALE) & ran & ~good
        if t % 3 == 0:
            budget = np.where(scaling & (got >= policy.raise_from) & (est <= policy.scale_when * B) & (f[:, None] > 0.95), budget * policy.scale_up, budget)
            budget = np.where(scaling & (est > policy.trim_when * B), budget * policy.scale_down, budget)
        bad |= scaling & (ew_s > 3 * B) & (est > 1.3 * B)
        bad |= scaling & (budget < 0.4 * test_daily[:, None])
        if bad.any():
            if stock_model:
                cash += np.where(bad, (stock + pend) * SALVAGE * landed[:, None], 0).sum(1)
                stock[bad] = 0
                pend[bad] = 0
                ring[bad] = 0
            state[bad] = IDLE
            budget[bad] = 0
        if stock_model and t % 7 == 0:
            rate = np.where(state == SCALE, ew_o * (1 - decay), 0) * units_net[:, None]
            short = (lead[:, None] + 30) * rate - stock - pend
            low = (stock + pend < (lead[:, None] + 14) * rate) & (short > 0) & (got >= policy.stock_evidence) & (est <= 0.9 * B)
            for s in range(S):      # one product at a time, factory minimum or nothing
                lot_price = landed * m_goods
                afford = np.floor(0.6 * np.maximum(cash - floor_cash, 0) / lot_price)
                held_goods = (stock + pend).sum(1) * landed
                can_lose = cash + owed_in + held - owed_out + held_goods * SALVAGE - capital * (1 - policy.max_loss)
                afford = np.minimum(afford, np.floor(np.maximum(can_lose, 0) / ((1 - SALVAGE) * lot_price)))      # a lot that sits unsold must not break the limit
                qty = np.where(low[:, s], np.maximum(short[:, s], moq), 0)
                qty = np.where(qty > afford, np.where(afford >= moq, afford, 0), qty)
                cash -= qty * lot_price
                pend[:, s] += qty
                ring[rows, s, (t + lead) % L] += qty

        goods = (stock + pend).sum(1) * landed if stock_model else 0
        wealth = cash + owed_in + held - owed_out + goods
        broke = (cash < 0) & ~insolvent & ~stopped
        insolvent |= broke
        out = (broke | (wealth < capital * (1 - policy.max_loss))) & ~stopped
        stopped |= out
        stop_day = np.where(out, np.minimum(stop_day, t), stop_day)
        if keep_curve:
            curve[t] = wealth

    final = cash + due_in[:, days:].sum(1) + held - due_out[:, days:].sum(1)
    if stock_model:
        # stock of a product that still sells is worth more than a clearance lot
        worth = np.where((state == SCALE) & ~stopped[:, None], 0.8, SALVAGE)
        final += ((stock + pend) * worth).sum(1) * landed
    return Result(capital, final, insolvent, stop_day, winners, tests, peak, total_ads, total_orders, unfilled, crunch, curve, n)


def run(market: str, model: str, capital: float, *, policy: Policy | None = None, runs: int = 2000, draws: int = 200,
        seed: int = 7, days: int = 365, shocks: list[Shock] | None = None, override: dict | None = None,
        uncertain: bool = True, **kw) -> Result:
    cases = draw_cases(market, model, draws if uncertain else 1, None, override, shared_seed=seed)
    return simulate(cases, capital, policy or Policy.for_capital(capital), days, runs, seed + 1, shocks, **kw)


def with_policy(p: Policy, **kw) -> Policy:
    return dataclasses.replace(p, **kw)
