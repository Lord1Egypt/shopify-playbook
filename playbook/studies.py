"""Batch experiments that write results/. Each is reproducible: fixed seeds, inputs only from data/. Needs numpy.

  python3 -m playbook study policy|feasibility|sensitivity|stress|portfolio|organic|robust|caps
"""

from __future__ import annotations

import csv
import itertools
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import numpy as np

from . import ROOT, params, scenario, sim

OUT = ROOT / "results"
KEY_CASES = [("US", "china_dropship"), ("AE", "china_dropship"), ("EG", "cod_dropship"), ("EG", "cod_stock"),
             ("US", "marketplace_stock"), ("DE", "private_label"), ("US", "print_on_demand"), ("GB", "dealer_dropship")]


def write(name: str, rows: list[dict]) -> str:
    OUT.mkdir(exist_ok=True)
    path = OUT / f"{name}.csv"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.4g}" if isinstance(v, float) else v) for k, v in r.items()})
    return str(path.relative_to(ROOT))


def pmap(fn, jobs):
    with ProcessPoolExecutor(max_workers=os.cpu_count() or 1) as ex:
        return list(ex.map(fn, jobs, chunksize=max(1, len(jobs) // 64)))


# --- policy: how much to test, how strictly to keep, when to give up -------------------------------------------------

RULES = {"daily check, kill under 5%": dict(kill_p=0.05), "daily check, kill under 10%": dict(kill_p=0.10), "daily check, kill under 15%": dict(kill_p=0.15), "kill under 10%, no raise before 10 orders": dict(raise_from=10), "kill under 10%, no raise before 20 orders": dict(raise_from=20),
         "one look at 3 break-evens, keep at 70%": dict(sequential=False, keep_below=0.7), "one look at 3 break-evens, keep at 100%": dict(sequential=False, keep_below=1.0),
         "one look at 5 break-evens, keep at 70%": dict(sequential=False, test_mult=5.0, keep_below=0.7)}


def _policy(job):
    (mk, md), (name, kw), loss, mt = job
    pol = replace(sim.Policy.for_capital(5000), max_loss=loss, max_tests=mt, **kw)
    s = sim.run(mk, md, 5000, policy=pol, runs=4000, draws=400).summary()
    return dict(market=mk, model=md, rule=name, max_loss=loss, max_tests=mt,
                **{k: s[k] for k in ("p_loss", "p_winner", "profit_p5", "profit_p50", "profit_p95", "profit_mean", "profit_mean_se", "tests_mean")})


def policy():
    jobs = list(itertools.product(KEY_CASES, RULES.items(), (0.2, 0.35, 0.6), (10, 25)))
    return write("policy_study", pmap(_policy, jobs))


# --- feasibility: every market x model x budget ----------------------------------------------------------------------

BUDGETS = (100, 300, 500, 1000, 2500, 5000, 10000, 25000, 50000, 100000, 1_000_000)


def verdict(c: scenario.Case, s: dict, weak: list[str] = ()) -> str:
    """Rules, in order. They are thresholds chosen for this repo, not laws."""
    if c.unit.contribution <= 0:
        return "no margin"
    if s["p_started"] < 0.5:
        return "too little capital"
    if s["p_loss"] >= 0.995:
        return "do not start"
    if s["profit_mean"] <= 1.64 * s["profit_mean_se"] or c.beat_share < 0.10:      # a mean inside its own noise is not a gain
        return "do not start"
    if s["p_loss"] >= 0.6:
        return "bounded test only"
    if {"cpm", "google_click", "model", "goods_share"} & set(weak):
        return "measure first"      # looks good only because unsourced numbers say so
    return "start with limits"


def weak_inputs(mk: str, md: str) -> list[str]:
    """Market inputs this cell leans on that nobody has sourced: measure them before believing the verdict."""
    raw = params.load_raw("markets")[mk]
    c = scenario.build(mk, md)
    google = scenario.tables()["models"][md]["channel"] == "google_shopping" and "google_click" in raw
    use = (["google_click"] if google else ["cpm"]) + (["cod_refuse"] if c.order.cod_share > 0.1 else []) + (["local_delivery"] if c.order.delivery > 0 else [])
    conf = scenario.fact_confidence()
    weak = lambda p: p["src"] in ("K", "H") or conf.get(p["src"].removeprefix("F:")) == "low"       # a blog's number with a link is still a blog's number
    low = ["model"] if scenario.tables()["models"][md]["confidence"] == "low" else []
    margin = ["goods_share"] if md == "dealer_dropship" else []       # the whole case hangs on a brand saying yes, at a price only its letter shows
    return [k for k in use if weak(raw[k])] + low + margin


def _feas(job):
    mk, md, cap = job
    c = scenario.build(mk, md)
    s = sim.run(mk, md, cap, runs=4000, draws=400).summary()
    mid = sim.run(mk, md, cap, runs=600, uncertain=False).summary()
    row = dict(market=mk, model=md, capital=cap, verdict=verdict(c, s, weak_inputs(mk, md)), unsourced_inputs=" ".join(weak_inputs(mk, md)), price=c.order.price,
               contribution_per_order=c.unit.contribution, breakeven_roas=(c.order.price / c.unit.contribution) if c.unit.contribution > 0 else "",
               median_cpa=c.median_cpa, beat_share=c.beat_share)
    row.update({k: s[k] for k in ("p_started", "p_loss", "p_lose_half", "p_insolvent", "p_double", "profit_p5", "profit_p50",
                                  "profit_p95", "profit_mean", "profit_mean_se", "profit_mean_without_best_5pct", "tests_mean", "ad_spend_p50", "peak_spend_p95")})
    row |= {"p_loss_if_every_guess_is_right": mid["p_loss"], "profit_p50_if_every_guess_is_right": mid["profit_p50"]}
    return row


def feasibility(only: set[str] = frozenset()):
    """only: market codes to redo after their parameters changed; every other row is kept as it is."""
    jobs = [(c.market, c.model, b) for c in scenario.all_cases() for b in BUDGETS if not only or c.market in only]
    rows = pmap(_feas, jobs)
    if only:
        with open(OUT / "feasibility.csv", encoding="utf-8") as fh:
            rows += [r for r in csv.DictReader(fh) if r["market"] not in only]
        order = {(c.market, c.model): i for i, c in enumerate(scenario.all_cases())}
        rows = sorted((r for r in rows if (r["market"], r["model"]) in order), key=lambda r: (order[r["market"], r["model"]], int(r["capital"])))
    return write("feasibility", rows)


# --- sensitivity: which assumption moves profit ----------------------------------------------------------------------

def _sens(job):
    mk, md, key, val, side = job
    ov = {} if key is None else {key: val}
    s = sim.run(mk, md, 10000, runs=3000, draws=1, uncertain=False, override=ov).summary()
    c = scenario.build(mk, md, ov)
    return mk, md, key, side, val, s["profit_mean"], s["p_loss"], c.beat_share


def sensitivity():
    jobs = []
    raw = {n: params.load_raw(n) for n in ("markets", "channels", "models")}
    for mk, md in KEY_CASES:
        jobs.append((mk, md, None, None, "base"))
        ch = raw["models"][md]["channel"]
        for scope, pool in (("market", raw["markets"][mk]), ("model", raw["models"][md]), ("channel", raw["channels"][ch]),
                            ("common", raw["channels"]["common"])):
            for name, p in pool.items():
                if params.is_param(p) and p.get("lo", 0) < p.get("hi", 0):
                    jobs += [(mk, md, f"{scope}.{name}", p["lo"], "lo"), (mk, md, f"{scope}.{name}", p["hi"], "hi")]
    got = pmap(_sens, jobs)
    base = {(m, d): (pm, pl, bs) for m, d, k, _, _, pm, pl, bs in got if k is None}
    by = {}
    for m, d, k, side, val, pm, pl, bs in got:
        if k:
            by.setdefault((m, d, k), {})[side] = (val, pm, pl, bs)
    rows = []
    for (m, d, k), v in by.items():
        lo, hi = v["lo"], v["hi"]
        rows.append(dict(market=m, model=d, parameter=k, lo=lo[0], hi=hi[0], beat_share_base=base[m, d][2], beat_share_lo=lo[3],
                         beat_share_hi=hi[3], beat_share_swing=abs(hi[3] - lo[3]), profit_mean_base=base[m, d][0],
                         profit_mean_lo=lo[1], profit_mean_hi=hi[1]))
    rows.sort(key=lambda r: (r["market"], r["model"], -r["beat_share_swing"], -abs(r["profit_mean_hi"] - r["profit_mean_lo"])))
    return write("sensitivity", rows)


# --- robustness: does the verdict survive when one guess is wrong? ----------------------------------------------------

ROBUST_CASES = [("US", "china_dropship", 5000), ("EG", "cod_dropship", 1000), ("EG", "cod_stock", 5000), ("NL", "dealer_dropship", 5000),
                ("DE", "print_on_demand", 5000), ("AE", "marketplace_stock", 25000), ("AE", "cod_stock", 5000), ("TR", "cod_stock", 5000),
                ("TR", "marketplace_local", 5000), ("EG", "marketplace_local", 5000)]
GUESSES = ("market.cpm", "market.cpa_market_adj", "model.base_price", "market.price_level", "model.cpa_adj", "common.entrant", "model.goods", "model.goods_share", "model.return_rate", "model.test_cost",
           "market.prepaid_adj", "market.cod_refuse", "model.cod_lead_adj", "market.mkt_commission", "market.local_delivery", "model.organic_share", "common.fatigue_days", "common.operator_share", "common.scale_ref_us", "common.sigma")


def _robust(job):
    mk, md, cap, label, ov = job
    s, c = sim.run(mk, md, cap, runs=2400, draws=400, override=ov).summary(), scenario.build(mk, md, ov)
    return dict(market=mk, model=md, capital=cap, move=label, verdict=verdict(c, s, weak_inputs(mk, md)), p_loss=s["p_loss"], profit_p50=s["profit_p50"],
                profit_mean=s["profit_mean"], profit_mean_se=s["profit_mean_se"], breakeven_cpa=c.unit.contribution, expected_cpa=c.median_cpa)


def robust():
    raw, jobs = {n: params.load_raw(n) for n in ("markets", "models", "channels")}, []
    for mk, md, cap in ROBUST_CASES:
        base = scenario.build(mk, md)
        jobs.append((mk, md, cap, "as it is", {}))
        bad, good = {}, {}
        for key in GUESSES:
            scope, name = key.split(".")
            p = {"model": raw["models"][md], "market": raw["markets"][mk], "common": raw["channels"]["common"]}[scope].get(name)
            if not params.is_param(p) or not p.get("lo", 0) < p.get("hi", 0) or (name.startswith("cod_") and base.order.cod_share < 0.1):
                continue
            jobs += [(mk, md, cap, f"{key} low {p['lo']}", {key: p["lo"]}), (mk, md, cap, f"{key} high {p['hi']}", {key: p["hi"]})]
            margin = lambda v: (c := scenario.build(mk, md, {key: v})).unit.contribution / c.median_cpa        # noqa: E731
            better, worse = ("hi", "lo") if margin(p["hi"]) >= margin(p["lo"]) else ("lo", "hi")
            if abs(margin(p["hi"]) - margin(p["lo"])) > 1e-9:
                good[key], bad[key] = (p["v"] + p[better]) / 2, (p["v"] + p[worse]) / 2
        jobs += [(mk, md, cap, "every guess half way to its bad end", bad), (mk, md, cap, "every guess half way to its good end", good)]
    return write("robust", pmap(_robust, jobs))


# --- caps: what a daily limit on ads does to the year -----------------------------------------------------------------

def _cap(job):
    (mk, md, capital), cap = job
    s = sim.run(mk, md, capital, runs=4000, draws=400, policy=replace(sim.Policy.for_capital(capital), spend_cap=float(cap))).summary()
    return dict(market=mk, model=md, capital=capital, ads_per_day_cap=cap, **{k: s[k] for k in ("p_loss", "profit_p5", "profit_p50", "profit_p95", "profit_mean", "profit_mean_se", "profit_mean_without_best_5pct", "peak_spend_p95")})


def caps():
    return write("caps", pmap(_cap, [(c, x) for c in ROBUST_CASES for x in ("20", "50", "100", "300", "inf")]))


# --- stress: failure chains against a store that already works --------------------------------------------------------

def load_chains() -> dict:
    import tomllib
    return tomllib.loads((ROOT / "data" / "chains.toml").read_text(encoding="utf-8"))


WORKING = 0.55      # the stressed store buys orders at 55% of break-even CPA: there is something to lose


def _stress(job):
    mk, md, cap, chain, fix = job
    c = scenario.build(mk, md)
    c = replace(c, median_cpa=c.unit.contribution * WORKING, sigma=0.35)
    pol = dict(fix.get("policy", {}))
    share = pol.pop("spend_cap_share", None)
    base = sim.Policy.for_capital(cap, **pol)
    if share:
        base = replace(base, spend_cap=max(20.0, share * cap))
    soft, swap = fix.get("soften", {}), fix.get("swap", {})
    shocks = [sim.Shock(swap.get(k, k), int(o), int(d), z * soft.get(k, 1)) for k, o, d, z in chain["shocks"]] if chain else None
    s = sim.simulate([c], cap, base, runs=1200, seed=21, shocks=shocks, trigger=(90, 150)).summary()
    return dict(market=mk, model=md, capital=cap, chain=chain["id"] if chain else "no_shock", fix=fix["id"],
                p_insolvent=s["p_insolvent"], p_loss=s["p_loss"], p_lose_half=s["p_lose_half"],
                profit_p5=s["profit_p5"], profit_p50=s["profit_p50"], profit_mean=s["profit_mean"])


def stress():
    doc = load_chains()
    cases = [("US", "china_dropship"), ("EG", "cod_stock"), ("DE", "private_label")]
    jobs = [(mk, md, cap, ch, fx) for mk, md in cases for cap in (2000, 10000, 50000, 250000)
            for ch in [None, *doc["chain"]] for fx in doc["fix"]
            if not (ch and ch["id"] == "refusal_spike" and mk != "EG")]
    return write("stress", pmap(_stress, jobs))


# --- portfolio: one store or five ------------------------------------------------------------------------------------

BAN_PER_YEAR = 0.15     # H: chance a store loses its ad account or processor in a year


def _portfolio(job):
    """Stores share what is unknown: the same market, channel and model numbers are drawn once and used by every store.
    Drawing them per store would make copies look diversified against the model's own guesses."""
    name, legs, cap, seeds = job
    runs, pool, mids = 1200, [], []
    for sd in seeds:
        rng = np.random.default_rng(1000 + sd)
        z = rng.normal(0, 1, runs)
        total = np.zeros(runs)
        for i, (mk, md) in enumerate(legs):
            part = cap / len(legs)
            cases = sim.draw_cases(mk, md, 120, None, shared_seed=sd)
            when = np.where(rng.random(runs) < BAN_PER_YEAR, rng.integers(30, 365, runs), 10_000)
            r = sim.simulate(cases, part, sim.Policy.for_capital(part), runs=runs, seed=200 + 50 * sd + i, skill_z=z,
                             shocks=[sim.Shock("ads_off", 0, 45), sim.Shock("hold", 0, 60, 1.0)], trigger_day=when)
            total += r.final - part
        pool.append(total)
        mids.append(float(np.median(total)))
    total = np.concatenate(pool)
    q = np.percentile(total, [5, 50, 95])
    return dict(setup=name, stores=len(legs), capital=cap, p_loss=float(np.mean(total < 0)),
                p_lose_half=float(np.mean(total < -cap / 2)), profit_p5=float(q[0]), profit_p50=float(q[1]), profit_p95=float(q[2]),
                profit_mean=float(total.mean()), p50_lowest_seed=min(mids), p50_highest_seed=max(mids))


SETUPS = {
    "1 Shopify store, US dropship": [("US", "china_dropship")],
    "5 Shopify stores, US dropship": [("US", "china_dropship")] * 5,
    "5 Shopify stores, 5 countries": [(m, "china_dropship") for m in ("US", "GB", "AU", "CA", "AE")],
    "1 store, EG cash on delivery": [("EG", "cod_dropship")],
    "5 stores, EG cash on delivery": [("EG", "cod_dropship")] * 5,
    "1 store, NL approved dealer": [("NL", "dealer_dropship")],
    "4 stores, NL approved dealer": [("NL", "dealer_dropship")] * 4,
    "5 different models and platforms": [("NL", "dealer_dropship"), ("EG", "cod_dropship"), ("US", "print_on_demand"),
                                         ("US", "marketplace_stock"), ("US", "digital")],
    "4 European bets, one company": [("NL", "dealer_dropship"), ("DE", "dealer_dropship"), ("NL", "print_on_demand"), ("DE", "private_label")],
    "3 models that share one skill (US, GB, CA print on demand)": [(m, "print_on_demand") for m in ("US", "GB", "CA")],
}


def portfolio():
    jobs = [(n, legs, cap, tuple(range(5))) for n, legs in SETUPS.items() for cap in (1000, 5000, 25000, 100000, 1_000_000)]
    return write("portfolio", pmap(_portfolio, jobs))


# --- organic ---------------------------------------------------------------------------------------------------------

def _organic(job):
    from . import organic as og
    mk, md, ppw, fixed = job
    return dict(posts_per_week=ppw, **og.simulate(mk, md, ppw, 6, fixed))


def organic():
    jobs = [(mk, md, ppw, fx) for mk, md in (("US", "china_dropship"), ("US", "print_on_demand"), ("US", "digital"),
            ("EG", "cod_dropship"), ("AE", "cod_dropship"), ("GB", "dealer_dropship")) for ppw in (3, 7, 21) for fx in (0.0, None)]
    return write("organic", pmap(_organic, jobs))


# --- scaling: when to raise and when to cut a winner's budget ---------------------------------------------------------

def _scaling(job):
    (mk, md), up, trim, step = job
    c = scenario.build(mk, md)
    c = replace(c, median_cpa=c.unit.contribution * WORKING, sigma=0.35)
    r = sim.simulate([c], 20000, replace(sim.Policy.for_capital(20000), scale_when=up, trim_when=trim, scale_up=step), runs=2000, seed=5)
    s = r.summary()
    return dict(market=mk, model=md, scale_when=up, trim_when=trim, scale_up=step, profit_mean=s["profit_mean"],
                profit_mean_se=s["profit_mean_se"], profit_p50=s["profit_p50"], p_loss=s["p_loss"])


def scaling():
    jobs = list(itertools.product([("US", "china_dropship"), ("EG", "cod_dropship"), ("GB", "dealer_dropship"), ("DE", "private_label")],
                                  (0.6, 0.7), (0.75, 0.8, 0.9, 1.0), (1.15, 1.3, 1.6)))
    return write("scaling", pmap(_scaling, jobs))


def win():
    from . import win as w
    return w.study()


STUDIES = {"scaling": scaling, "policy": policy, "feasibility": feasibility, "sensitivity": sensitivity, "stress": stress,
           "portfolio": portfolio, "organic": organic, "robust": robust, "caps": caps, "win": win}
