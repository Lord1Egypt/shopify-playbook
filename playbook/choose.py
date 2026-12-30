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


def expand(codes: list[str]) -> list[str]:
    out = []
    for c in codes:
        out += EU if c == "EU" else list(scenario.tables()["markets"]) if c in ("worldwide", "home country") else [c]
    return list(dict.fromkeys(out))


def feasibility() -> dict:
    with open(ROOT / "results" / "feasibility.csv", encoding="utf-8") as fh:
        return {(r["market"], r["model"], int(r["capital"])): r for r in csv.DictReader(fh)}


def first_test(c: scenario.Case, money: float, monthly_limit: float) -> dict:
    """What the first products may cost and when to stop, in dollars."""
    be = c.unit.contribution
    if be <= 0:
        return {"breakeven_cpa": round(be, 2), "products_affordable_now": 0, "note": "loses money before any advertising"}
    per = 3 * be + c.test_cost + (c.test_moq * c.unit_landed * c.test_markup if c.stock else 0)
    cap = min(0.35 * money, monthly_limit)
    n = int(cap // per) if per > 0 else 0
    return {"breakeven_cpa": round(be, 2), "median_new_store_cpa": round(c.median_cpa, 2),
            "ad_budget_per_product": round(3 * be, 2), "all_in_cost_per_product": round(per, 2),
            "products_affordable_now": min(n, 10), "stop_after_products": 10, "stop_loss_usd": round(cap, 2)}


def choose(intake: dict, top: int = 8) -> dict:
    home = intake["residence"].upper()
    capital = float(intake["capital_usd"])
    limit = float(intake.get("monthly_loss_limit_usd", capital * 0.3))
    want = {m.upper() for m in intake.get("markets", [])}
    refuse = set(intake.get("exclude_models", []))
    routes = {r["id"]: r for r in _toml("data/routes.toml")["route"]}
    plats = {p["id"]: p for p in _toml("data/platforms.toml")["platform"]}
    feas = feasibility()
    budgets = sorted({k[2] for k in feas})
    rows, dropped = [], []
    for path in _toml("data/model/paths.toml")["path"]:
        r = routes[path["route"]]
        if r["residence"] != (home if home in KNOWN else "other"):
            continue
        owned = r.get("company_in") in set(intake.get("has_company_in", []))       # its yearly cost is paid anyway
        fixed = 0 if owned else r["yearly_cost_usd"] + r.get("upfront_cost_usd", 0)
        if fixed > MAX_FIXED_SHARE * capital:
            dropped.append({"route": r["id"], "why": f"fixed cost {fixed:.0f} USD is over {MAX_FIXED_SHARE:.0%} of the capital",
                            "needs_capital_usd": round(fixed / MAX_FIXED_SHARE)})
            continue
        money = capital - fixed
        for market in expand(r["sells_to"]):
            if want and market not in want:
                continue
            for model in path["models"]:
                if model in refuse:
                    continue
                try:
                    c = scenario.build(market, model)
                except scenario.NotApplicable:
                    continue
                tier = max([b for b in budgets if b <= money], default=None)
                f = feas.get((market, model, tier)) if tier else None
                if f is None:
                    dropped.append({"route": r["id"], "model": model, "market": market, "why": "capital below the smallest simulated budget"})
                    continue
                verdict = f["verdict"]
                if not intake.get("ad_money", True) and path["evidence"] == "simulated":
                    verdict = "do not start"        # the simulated result needs paid traffic; see results/organic.csv
                rows.append({"route": r["id"], "model": model, "market": market, "platforms": path["platforms"],
                             "verdict": verdict if path["evidence"] == "simulated" else "bounded test only",
                             "evidence": path["evidence"], "model_confidence": scenario.tables()["models"][model]["confidence"],
                             "money_after_fixed_costs": round(money, 2),
                             "p_loss_1y": float(f["p_loss"]) if path["evidence"] == "simulated" else None,
                             "beat_share": round(c.beat_share, 3),
                             "profit_p50_1y": float(f["profit_p50"]) if path["evidence"] == "simulated" else None,
                             "profit_p95_1y": float(f["profit_p95"]) if path["evidence"] == "simulated" else None,
                             "unsourced_inputs": f["unsourced_inputs"].split(), "fx_loss_pct": r["fx_loss_pct"],
                             "first_test": first_test(c, money, limit) if path["evidence"] == "simulated"
                             else listings.first_test(c.order.price, c.order.goods + c.order.inbound, home, money),
                             "seller_access": {p: plats[p]["seller_access"].get(home, plats[p]["seller_access"].get("other", "unknown"))
                                               for p in path["platforms"]},
                             "check_first": r["unverified"][:3]})
    best: dict[tuple, dict] = {}
    for x in rows:      # the same market and model can be reached by several routes: keep the cheapest
        k = (x["model"], x["market"], x["evidence"])
        if k not in best or x["money_after_fixed_costs"] > best[k]["money_after_fixed_costs"]:
            best[k] = x
    ranked = sorted(best.values(), key=lambda x: (ORDER[x["verdict"]], x["model"] in LAST, x["p_loss_1y"] if x["p_loss_1y"] is not None else 0.8, -x["beat_share"]))
    good = [x for x in ranked if ORDER[x["verdict"]] <= 2 and (x["evidence"] == "unit" or x["first_test"]["products_affordable_now"] >= 1)]
    for x in good[:top]:
        if x["evidence"] == "simulated":
            f = x["first_test"]
            f["keep_kill_table"] = adtest.table(f["breakeven_cpa"], f["median_new_store_cpa"], multiples=(1, 2, 3, 5))
    unlock = min((d["needs_capital_usd"] for d in dropped if "needs_capital_usd" in d), default=None)
    if not good:
        answer = "do not start with this capital and these limits" + (f"; the next route opens at about {unlock} USD" if unlock else "")
    elif all(x["evidence"] == "unit" for x in good):
        answer = "test listings only: fees and samples, no ads, stop by the visit rule in first_test"
    elif good[0]["verdict"] == "start with limits":
        answer = "start, with the limits in first_test"
    else:
        answer = "test only: spend no more than first_test.stop_loss_usd, then decide from measured numbers"
    return {"answer": answer, "options": good[:top], "rejected_routes": dropped,
            "baseline": "Doing nothing keeps the capital. Every option above has to beat that after tax and the owner's hours; neither is in the simulation.",
            "next": ["read the route card in data/routes.toml", "read the country card in data/countries.toml",
                     "check blockers with the owner", "run python3 -m playbook sim for the chosen case with the owner's own numbers"]}


def load_intake(path: str | Path) -> dict:
    return tomllib.loads(Path(path).read_text(encoding="utf-8"))
