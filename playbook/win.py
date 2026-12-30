"""What has to be true before a case stops being a losing bet: one lever at a time, solved with the same simulation as `sim`.

    python3 -m playbook win TR cod_stock 5000 --target 0.4

A solved value counts as KNOWN: the simulation no longer draws it from its range. So it answers "with this in writing or measured, how often does the year end under zero",
which is what a supplier quote or 100 own orders give.
"""

from __future__ import annotations

from . import choose, params, scenario, sim, studies

RUNS, DRAWS, STEPS = 1600, 160, 7
WALK = 6         # steps tried on the way when the far end of a lever fails: there one product test can cost more than the stop, so a middle value may pass
LEVERS = ("goods", "price", "ads", "repeat", "goods_and_ads")
SAY = {"goods": "goods cost per unit, price unchanged", "price": "shop price, the same goods at the same cost", "ads": "ad cost per order of a typical new store there",
       "repeat": "orders a new buyer places again within 90 days without an ad", "goods_and_ads": "both together, each cut by the same share"}


def _loss(job) -> float:
    """job: market, model, capital, override and, when the owner has other limits than 35% of the capital: (stop in USD, most USD of ads a day), either may be None."""
    market, model, capital, ov, *limits = job
    pol = None
    if limits and limits[0]:
        stop, cap = limits[0]
        pol = sim.with_policy(sim.Policy.for_capital(capital), **({"max_loss": min(max(stop / capital, 0.02), 1.0)} if stop else {}), **({"spend_cap": cap} if cap else {}))
    return sim.run(market, model, capital, policy=pol, runs=RUNS, draws=DRAWS, override=ov).summary()["p_loss"]


def _goods(model: str) -> tuple[str, dict]:
    b = params.load_raw("models")[model]
    key = "goods" if b["goods_mode"] == "abs" else "goods_share"
    return f"model.{key}", b[key]


def override(market: str, model: str, lever: str, x: float, ov: dict) -> dict:
    """x: goods and ads as a share of today's value (1 = as it is), price as a multiple, repeat as orders."""
    t = scenario.tables()["models"][model]
    key, _ = _goods(model)
    cost, adj, price = ov.get(key, t[key.split(".")[1]]), ov.get("model.cpa_adj", t["cpa_adj"]), ov.get("model.base_price", t["base_price"])
    if lever == "goods":
        return ov | {key: cost * x}
    if lever == "ads":
        return ov | {"model.cpa_adj": adj * x}
    if lever == "goods_and_ads":
        return ov | {key: cost * x, "model.cpa_adj": adj * x}
    if lever == "repeat":
        return ov | {"model.repeat_orders_90d": x}
    return ov | {"model.base_price": price * x, key: cost if key == "model.goods" else cost / x}      # price: the goods keep their cost in money


ENDS = {"goods": (1.0, 0.1), "ads": (1.0, 0.1), "goods_and_ads": (1.0, 0.1), "price": (1.0, 3.0), "repeat": (0.0, 1.5)}


def solve(job) -> dict | None:
    """A move of one lever, as small as the search finds, that brings the share of losing years down to the target. None = no value on the way does.
    More margin makes a product test dearer (3 break-evens of ads), so the odds can fall again far out: then the values between are tried too."""
    market, model, capital, lever, target, ov, *limits = job
    here, there = ENDS[lever]
    ok = lambda x: _loss((market, model, capital, override(market, model, lever, x, ov), *limits)) <= target      # noqa: E731
    steps = STEPS
    if not ok(there):
        stop = (limits[0][0] if limits and limits[0] else None) or 0.35 * capital
        fits = choose.first_test(scenario.build(market, model, override(market, model, lever, there, ov)), stop)["products_affordable_now"]
        if lever == "ads" or fits >= 10:        # no test falls away there, so nothing on the way is better
            return None
        grid = [here + (there - here) * i / WALK for i in range(1, WALK)]
        found = next((i for i, x in enumerate(grid) if ok(x)), None)
        if found is None:
            return None
        here, there, steps = grid[found - 1] if found else here, grid[found], STEPS - 3
    for _ in range(steps):
        mid = (here + there) / 2
        here, there = (here, mid) if ok(mid) else (mid, there)
    return {"x": there}


SOURCE = {"F": "range read on pages", "D": "range derived from facts"}


def describe(market: str, model: str, lever: str, x: float, ov: dict, stop: float | None = None) -> dict:
    """The move in money, whether the value lies inside the range behind the parameter, and who gave that range: most of them are this repo's guess, not somebody's report."""
    was, now = scenario.build(market, model, ov), scenario.build(market, model, override(market, model, lever, x, ov))
    key, p = _goods(model)
    a = params.load_raw("models")[model]["cpa_adj"]
    seen = lambda v, q: q["lo"] <= v <= q["hi"] if params.is_param(q) and "lo" in q else None      # noqa: E731
    who = lambda q: f"{q['lo']} to {q['hi']}, {SOURCE.get(q['src'][0], 'guessed by this repo, nobody reported it')}" if params.is_param(q) and "lo" in q else "no range"      # noqa: E731
    t = scenario.tables()["models"][model]
    cost, adj = ov.get(key, t[key.split(".")[1]]) * x, ov.get("model.cpa_adj", t["cpa_adj"]) * x
    out = {"lever": SAY[lever]}
    if lever in ("goods", "goods_and_ads"):
        out |= {"goods_usd_now": round(was.order.goods, 2), "goods_usd_needed": round(now.order.goods, 2), "goods_share_of_net_price_needed": round(now.order.goods / (now.order.price / (1 + now.order.vat)), 3),
                "goods_cost_in_range": seen(cost, p), "goods_range": f"{key}: {who(p)}"}
    if lever in ("ads", "goods_and_ads"):
        out |= {"ad_cost_per_order_now": round(was.median_cpa, 2), "ad_cost_per_order_needed": round(now.median_cpa, 2), "ad_cost_in_range": seen(adj, a), "ad_cost_range": f"model.cpa_adj: {who(a)}"}
    if lever == "price":
        q = params.load_raw("models")[model]["base_price"]
        out |= {"price_usd_now": round(was.order.price, 2), "price_usd_needed": round(now.order.price, 2), "price_in_range": seen(ov.get("model.base_price", t["base_price"]) * x, q), "price_range": f"model.base_price before the country's price level: {who(q)}",
                "ad_cost_per_order_at_that_price": round(now.median_cpa, 2)}
    if lever == "repeat":
        out |= {"repeat_orders_per_new_buyer": round(x, 2)}
    out |= {"break_even_per_order": round(now.unit.contribution, 2), "break_even_over_ad_cost": round(now.unit.contribution / now.median_cpa, 2)}
    if stop:
        test = choose.first_test(now, stop)
        out |= {"test_money_per_product": test.get("all_in_per_product_usd"), "products_that_fit_your_stop": test["products_affordable_now"]}
        if test["products_affordable_now"] < 3:
            out["test_too_dear"] = "fewer than 3 such products fit under the stop: one failure more and the money is gone. A bigger order only helps with a bigger stop"
    return out


def reachable(d: dict) -> bool:
    """Every value the move needs lies inside the range of its parameter, a guess for most of them. A repeat rate has no range here: under 0.3 is common for goods that run out."""
    marks = [v for k, v in d.items() if k.endswith("_in_range")]
    return all(marks) if marks else d.get("repeat_orders_per_new_buyer", 9) <= 0.3


def conditions(market: str, model: str, capital: float, target: float = 0.5, ov: dict | None = None, parallel: bool = True, stop: float | None = None, ads_per_day: float | None = None) -> dict:
    if not 0 < target < 1:
        raise ValueError(f"target {target:g}: the share of losing years, between 0 and 1. 40% is 0.4")
    if stop is not None and not 0 < stop <= capital:
        raise ValueError(f"stop {stop:g}: USD, over 0 and at most the capital")
    market = market.upper()
    ov = scenario.model_terms(market, model, ov)
    limits = ((stop, ads_per_day),) if stop or ads_per_day else ()
    under = stop or 0.35 * capital
    c = scenario.build(market, model, ov)
    now = _loss((market, model, capital, ov, *limits))
    test = choose.first_test(c, under)
    head = {"market": market, "model": model, "capital": capital, "loss_now": round(now, 3), "target": target, "break_even_per_order_now": round(c.unit.contribution, 2), "ad_cost_per_order_now": round(c.median_cpa, 2),
            "stop_usd": round(under, 2), "test_money_per_product_now": test.get("all_in_per_product_usd"), "products_that_fit_your_stop_now": test["products_affordable_now"], "goods_figures": choose.goods_are(c)}
    if now <= target:
        return head | {"answer": "already at the target with today's figures"}
    jobs = [(market, model, capital, lever, target, ov, *limits) for lever in LEVERS]
    got = studies.pmap(solve, jobs) if parallel else [solve(j) for j in jobs]
    ways, none = {}, []
    for lever, r in zip(LEVERS, got):
        if r is None:
            none.append(SAY[lever])
        else:
            d = describe(market, model, lever, r["x"], ov, under)
            ways[lever] = d | {"reachable": reachable(d)}
    good = [k for k in ("goods", "price", "ads", "repeat", "goods_and_ads") if ways.get(k, {}).get("reachable")]
    return head | {"answer": (f"possible with one move that stays inside the ranges of this repo: {', '.join(good)}. Those ranges are mostly guesses (`*_range` says whose), so nothing here is shown to exist. Get it in writing (goods), test it (price) or measure it on 100 clicks (ads) BEFORE the store" if good and good != ["goods_and_ads"]
                              else "only with cheaper goods and cheaper ads together: two things have to come true" if good else "no single move inside the ranges of this repo gets there: pick another market or model"),
                   "ways": ways, "not_enough_alone": none,
                   "note": f"{RUNS} simulated years a point, about 2 points of noise. The solved value counts as known, the other inputs stay uncertain. "
                           "`products_that_fit_your_stop` counts the products you can test at that value: before money moves, rerun `choose` with the new price and goods cost under [overrides." + model + "]"}


def _row(job) -> dict:
    market, model, capital = job
    r = conditions(market, model, capital, parallel=False)
    w = r.get("ways", {})
    need = lambda lever, key: w.get(lever, {}).get(key, "")      # noqa: E731
    return {"market": market, "model": model, "capital": capital, "p_loss": r["loss_now"], "break_even": r["break_even_per_order_now"], "ad_cost": r["ad_cost_per_order_now"],
            "goods_now": w.get("goods", w.get("goods_and_ads", {})).get("goods_usd_now", ""), "goods_needed": need("goods", "goods_usd_needed"), "price_needed": need("price", "price_usd_needed"), "price_tests": need("price", "products_that_fit_your_stop"), "ad_cost_needed": need("ads", "ad_cost_per_order_needed"),
            "repeat_needed": need("repeat", "repeat_orders_per_new_buyer"), "both_goods": need("goods_and_ads", "goods_usd_needed"), "both_ad_cost": need("goods_and_ads", "ad_cost_per_order_needed"),
            "reachable": " ".join(k for k in LEVERS if w.get(k, {}).get("reachable")), "already": "yes" if "ways" not in r else ""}


def study(capital: int = 5000, worst: float = 0.985) -> str:
    """results/win.csv: every case of results/feasibility.csv that loses in fewer than `worst` of the years. The others have no way that one lever opens."""
    import csv
    with open(studies.OUT / "feasibility.csv", encoding="utf-8") as fh:
        jobs = [(r["market"], r["model"], capital) for r in csv.DictReader(fh) if int(r["capital"]) == capital and float(r["p_loss"]) < worst]
    return studies.write("win", sorted(studies.pmap(_row, jobs), key=lambda r: r["p_loss"]))
