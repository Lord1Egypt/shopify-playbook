"""Owner intake -> ranked paths, or "do not start". Standard library only; reads results/feasibility.csv."""

from __future__ import annotations

import csv
import tomllib
from pathlib import Path

from . import ROOT, adtest, listings, scenario

EU = ["DE", "FR", "IT", "ES", "NL", "PL"]
KNOWN = {"EG", "TR", "SA", "AE"}
ORDER = {"start with limits": 0, "measure first": 1, "bounded test only": 2, "do not start": 3,
         "too little capital": 4, "no margin": 5}
LAST = {"digital", "high_ticket"}      # ranked after the rest: their inputs are the weakest in the repo
MAX_FIXED_SHARE = 0.25      # legal and platform set-up may not eat more than this share of the capital


def _toml(rel: str) -> dict:
    return tomllib.loads((ROOT / rel).read_text(encoding="utf-8"))


def expand(codes: list[str], home: str) -> list[str]:
    out = []
    for c in codes:
        out += EU if c == "EU" else list(scenario.tables()["markets"]) if c == "worldwide" else [home] if c == "home country" else [c]
    return list(dict.fromkeys(out))


def feasibility() -> dict:
    with open(ROOT / "results" / "feasibility.csv", encoding="utf-8") as fh:
        return {(r["market"], r["model"], int(r["capital"])): r for r in csv.DictReader(fh)}


def first_test(c: scenario.Case, stop: float) -> dict:
    """What one product test costs and how many fit under the stop."""
    be = c.unit.contribution
    if be <= 0:
        return {"breakeven_cpa": round(be, 2), "products_affordable_now": 0, "note": "loses money before any advertising"}
    per = 3 * be + c.test_cost + (c.test_moq * c.unit_landed * c.test_markup if c.stock else 0)
    n = int(stop // per) if per > 0 else 0
    return {"breakeven_cpa": round(be, 2), "median_new_store_cpa": round(c.median_cpa, 2), "ads_per_product_usd": round(3 * be, 2),
            "all_in_per_product_usd": round(per, 2), "products_affordable_now": min(n, 10), "give_up_after_products": 10}


def product_bar(market: str, model: str, ratio: float = 0.8) -> dict | None:
    """The average product of a model usually fails. This is what a product needs so that break-even CPA >= ratio x expected CPA."""
    raw = scenario.tables()["models"][model]
    key = "goods" if raw["goods_mode"] == "abs" else "goods_share"
    base, out = raw["base_price"], []
    for mult in (1.0, 1.5, 2.0):
        lo, hi = 0.0, (base * mult if key == "goods" else 0.95)
        ok = lambda g: (c := scenario.build(market, model, {"model.base_price": base * mult, f"model.{key}": g})).unit.contribution >= ratio * c.median_cpa
        price = scenario.build(market, model, {"model.base_price": base * mult}).order.price
        if not ok(0.0):
            out.append({"price_usd": round(price, 2), "max_goods_usd": None})
            continue
        for _ in range(30):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if ok(mid) else (lo, mid)
        goods = scenario.build(market, model, {"model.base_price": base * mult, f"model.{key}": lo}).order.goods
        out.append({"price_usd": round(price, 2), "max_goods_usd": round(goods, 2)})
    return {"rule": f"goods cost at most this, so that an average ad result pays {ratio:.0%} of itself; None = no goods cost is low enough at this price", "by_price": out}


def choose(intake: dict, top: int = 6) -> dict:
    home = intake["residence"].upper()
    capital = float(intake["capital_usd"])
    monthly = float(intake.get("monthly_loss_limit_usd", capital * 0.3))
    ads = intake.get("ad_money", True)
    want = {m.upper() for m in intake.get("markets", [])}
    refuse = set(intake.get("exclude_models", []))
    routes = {r["id"]: r for r in _toml("data/routes.toml")["route"]}
    plats = {p["id"]: p for p in _toml("data/platforms.toml")["platform"]}
    feas = feasibility()
    budgets = sorted({k[2] for k in feas})
    rows, blocked = [], {}
    for path in _toml("data/model/paths.toml")["path"]:
        r, simulated = routes[path["route"]], path["evidence"] == "simulated"
        if r["residence"] != (home if home in KNOWN else "other"):
            continue
        if simulated and not ads:
            blocked[r["id"]] = "needs ad money, and the owner has none"
            continue
        owned = r.get("company_in") in set(intake.get("has_company_in", []))       # its yearly cost is paid anyway
        fixed = 0 if owned else r["yearly_cost_usd"] + r.get("upfront_cost_usd", 0)
        if fixed > MAX_FIXED_SHARE * capital:
            blocked[r["id"]] = f"fixed cost {fixed:.0f} USD a year is over {MAX_FIXED_SHARE:.0%} of the capital: opens at {fixed / MAX_FIXED_SHARE:.0f} USD"
            continue
        money = capital - fixed
        bet = money / 4 if money >= 25_000 else money       # with more money the plan is several bets: judge each at its own size
        tier = max([b for b in budgets if b <= bet], default=None)
        if simulated and tier is None:
            blocked[r["id"]] = f"{money:.0f} USD is under the smallest simulated budget of {budgets[0]}"
            continue
        stop = min(0.35 * bet, monthly)
        for market in expand(r["sells_to"], home):
            if want and market not in want:
                continue
            for model in path["models"]:
                if model in refuse:
                    continue
                try:
                    c = scenario.build(market, model)
                except scenario.NotApplicable:
                    continue
                f = feas[market, model, tier] if simulated else None
                row = {"route": r["id"], "model": model, "market": market, "platforms": path["platforms"], "money_for_this_bet_usd": round(bet, 2),
                       "stop_this_bet_after_losing_usd": round(stop, 2), "model_confidence": scenario.tables()["models"][model]["confidence"]}
                if simulated:
                    row |= {"verdict": f["verdict"], "p_loss_1y": float(f["p_loss"]), "profit_p50_1y": float(f["profit_p50"]), "profit_p95_1y": float(f["profit_p95"]),
                            "beat_share": round(c.beat_share, 3), "unsourced_inputs": f["unsourced_inputs"].split(), "first_test": first_test(c, stop)}
                else:
                    row |= {"verdict": "listing test", "first_test": listings.first_test(c.order.price, c.order.goods + c.order.inbound, home, money)}
                rows.append(row | {"fx_loss_pct": r["fx_loss_pct"], "_route": r})
    best: dict[tuple, dict] = {}
    for x in rows:      # the same market and model can be reached by several routes: keep the one that leaves most money
        k = (x["model"], x["market"], x["verdict"] == "listing test")
        if k not in best or x["money_for_this_bet_usd"] > best[k]["money_for_this_bet_usd"]:
            best[k] = x
    sims = [x for x in best.values() if x["verdict"] != "listing test"]
    for x in sims:
        if ORDER[x["verdict"]] > 2:
            blocked.setdefault(f"{x['model']} {x['verdict']}", []).append(x["market"])
        elif x["first_test"]["products_affordable_now"] < 1:
            blocked.setdefault(f"{x['model']}: one product test is over the stop", []).append(x["market"])
    good = sorted((x for x in sims if ORDER[x["verdict"]] <= 2 and x["first_test"]["products_affordable_now"] >= 1),
                  key=lambda x: (ORDER[x["verdict"]], x["model"] in LAST, x["p_loss_1y"], -x["beat_share"]))[:top]
    shops: dict[tuple, dict] = {}
    for x in (x for x in best.values() if x["verdict"] == "listing test"):       # one row per route and model, markets together
        y = shops.setdefault((x["route"], x["model"]), {**x, "market": []})
        y["market"].append(x["market"])
    for x in [*good, *shops.values()]:
        r = x.pop("_route")
        if x in good:
            f = x["first_test"]
            f["keep_kill_table"] = [f"spent {k['spend_usd']}: drop under {k['min_orders_to_continue']} orders, keep and raise from {k['min_orders_to_scale']}"
                                    for k in adtest.table(f["breakeven_cpa"], f["median_new_store_cpa"], multiples=(1, 2, 3, 5))]
            x["product_must"] = product_bar(x["market"], x["model"])
        x["seller_access"] = {p: plats[p]["seller_access"].get(home, plats[p]["seller_access"].get("other", "unknown")) for p in x["platforms"]}
        x["not_verified"] = r["unverified"][:3]
        x["automation"] = ("the daily loop can read and guard it if the store is on Shopify and the ads on Meta" if "shopify" in x["platforms"]
                           else "no code here runs this platform: work by its panel, connector or export")
    goods = float(intake.get("goods_on_hand_usd", 0))
    if good and good[0]["verdict"] == "start with limits":
        answer = "start, with the stop on each option"
    elif good:
        answer = "test only: the average case loses. Spend no more than the stop of one option, then decide from measured numbers"
    elif shops:
        answer = "no paid test is justified. Listing tests only: fees and samples, no ads, stop by the visit rule"
    else:
        answer = "do not start a store with this capital and these limits. Read `blocked` for what would open a way"
    notes = ["Doing nothing keeps the capital. Every option has to beat that after tax and the owner's hours; neither is in the simulation.",
             "Read the route card and the country card of the option (`show <id>`), then rerun `sim` with the owner's own numbers."]
    if capital < 100:
        notes.append("No capital: first earn it with paid-in-advance work or orders for local goods, `find zero --kind channel` and docs/capital.md, plan 0.")
    if goods > 0:
        notes.insert(0, f"The owner already holds goods worth {goods:.0f} USD: that decision comes first and does not need this list. docs/capital.md, section on goods, then `stock`.")
    if float(intake.get("hours_per_week", 15)) < 10:
        notes.append("Under 10 hours a week: no cash on delivery (daily confirmation calls) and one product at a time.")
    if len(good) > 1:
        notes.append("The options are alternatives. Their stops do not add up: the owner's monthly limit covers all of them together.")
    return {"answer": answer, "total_stop_usd": round(0.35 * capital, 2), "monthly_loss_limit_usd": monthly, "options": good, "listing_tests": list(shops.values()),
            "blocked": blocked, "notes": notes}


def load_intake(path: str | Path) -> dict:
    return tomllib.loads(Path(path).read_text(encoding="utf-8"))
