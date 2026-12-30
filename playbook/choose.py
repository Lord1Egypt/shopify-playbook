"""Owner intake -> ranked paths, or "do not start". Standard library only; reads results/feasibility.csv."""

from __future__ import annotations

import csv
import math
import tomllib
from pathlib import Path

from . import ROOT, adtest, listings, scenario

EU = ["DE", "FR", "IT", "ES", "NL", "PL", "RO", "GR", "PT", "BE", "SE", "CZ"]
ELSEWHERE = {"amazon_sa": "SA", "amazon_ae": "AE", "amazon_eg": "EG", "amazon_tr": "TR"}      # marketplaces that sell in one country only
CAPS = {"salla": ("withdrawals stop at 5,000 SAR a day (F:salla.payout.daily-cap.sa), and VAT invoices need the Pro plan (F:salla.pro.annual.sa)", 40_000)}
KNOWN = {"EG", "TR", "SA", "AE"}
ORDER = {"start with limits": 0, "measure first": 1, "bounded test only": 2, "do not start": 3,
         "too little capital": 4, "no margin": 5}
LAST = {"digital", "high_ticket"}      # ranked after the rest: their inputs are the weakest in the repo
LANGUAGE = {"US": "en", "GB": "en", "CA": "en", "AU": "en", "NG": "en", "ZA": "en", "PH": "en", "IN": "en", "DE": "de", "FR": "fr", "IT": "it", "ES": "es", "MX": "es", "BR": "pt",
            "NL": "nl", "PL": "pl", "TR": "tr", "PK": "ur", "ID": "id", "VN": "vi", "TH": "th", "MY": "ms", "CO": "es", "CL": "es", "KE": "en", "BD": "bn", "RO": "ro", "GR": "el", "PT": "pt", "BE": "nl", "SE": "sv", "CZ": "cs",
            "AT": "de", "IE": "en", "DK": "da", "HU": "hu", "BG": "bg", "SG": "en", "PE": "es", "AR": "es", "LK": "si", "GH": "en", "NZ": "en", "JP": "ja"}         # the rest of the markets: ar
MEASURE = {"cpm": "the price of 1,000 ad views (20 USD of ads to a page that sells nothing yet, or Meta's own estimate in the ad set)",
           "google_click": "the click price in USD (Keyword Planner, or 20 USD of clicks), as `market.google_click_usd`",
           "cod_refuse": "the share of cash parcels refused (ask the carrier for its rate in this category, in writing)",
           "local_delivery": "the delivery price (a carrier's or the marketplace's written tariff for your weight)",
           "goods_share": "a written price from a brand or wholesaler for the exact product",
           "model": "this model's own guesses: wholesale price of three products, and the first 20 orders' ad cost"}
OVERRUN = 1.4               # bills under way take a loss up to this far past a stop, so the stop sits that much inside the owner's own limits
MAX_FIXED_SHARE = 0.25      # legal and platform set-up may not eat more than this share of the capital


def _toml(rel: str) -> dict:
    return tomllib.loads((ROOT / rel).read_text(encoding="utf-8"))


def expand(codes: list[str], home: str) -> list[str]:
    out = []
    for c in codes:
        out += EU if c == "EU" else list(scenario.tables()["markets"]) if c == "worldwide" else [home] if c == "home country" else [c]
    return list(dict.fromkeys(out))


def _has(market: str, model: str, key: str) -> bool:
    try:
        scenario.build(market, model, {key: 1.0} if key != "channel" else {})
    except KeyError:
        return False
    return True


def goods_papers(note: str, markets: list[str]) -> list[str]:
    """What the law asks for the goods the owner holds, before anyone sells or lists them. Read from the words the owner used."""
    from . import product
    text = f" {note.lower()} "
    flags = [c for c, words in product.config()["hints"].items() if any(w in text for w in words)] + [c for c in product.CLASSES if c.replace("_", " ") in text]
    if not note.strip():
        return ["goods_note is empty: say what the goods are, some may not be sold without a listing or certificate"]
    out = []
    for m in markets:
        docs, unknown = product.documents_needed(sorted(set(flags)), m, True)
        out += [f"Before one unit is sold or listed in {m}: {d['document']}. By: {d['who']} ({', '.join('F:' + f for f in d['facts'])})" for d in docs if d["class"] != "any"]
        out += [f"{m}: the goods look like {u} and this repo has no rule for that there. Ask the authority before selling" for u in unknown]
    return out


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
            "all_in_per_product_usd": round(per, 2), "products_affordable_now": min(n, 10), "give_up_after_products": 10,
            "note": "planned at 3 break-evens a product on average; look every day, a single test may run to 5"}


def product_bar(market: str, model: str, ratio: float = 1.25, override: dict | None = None) -> dict | None:
    """The average product of a model usually fails. This is what a product needs so that break-even CPA >= ratio x expected CPA."""
    raw = scenario.tables()["models"][model]
    key = "goods" if raw["goods_mode"] == "abs" else "goods_share"
    ov = {k: v for k, v in (override or {}).items() if k != f"model.{key}"}
    base, out = ov.pop("model.base_price", raw["base_price"]), []
    for mult in (1.0, 1.5, 2.0):
        lo, hi = 0.0, (base * mult if key == "goods" else 0.95)
        ok = lambda g: (c := scenario.build(market, model, {**ov, "model.base_price": base * mult, f"model.{key}": g})).unit.contribution >= ratio * c.median_cpa
        price = scenario.build(market, model, {**ov, "model.base_price": base * mult}).order.price
        if not ok(0.0):
            out.append({"price_usd": round(price, 2), "max_goods_usd": None})
            continue
        for _ in range(30):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if ok(mid) else (lo, mid)
        goods = scenario.build(market, model, {**ov, "model.base_price": base * mult, f"model.{key}": lo}).order.goods
        out.append({"price_usd": round(price, 2), "max_goods_usd": round(goods, 2)})
    wins = scenario.build(market, model, ov | {"model.base_price": base})
    share = 0.5 * (1 + math.erf(math.log(ratio) / wins.sigma / math.sqrt(2)))
    return {"rule": f"goods cost at most this, so that the break-even cost per order is {ratio:g} times what a typical new store pays: about {share:.0%} of such products then pay for their ads. "
                    "None = no goods cost is low enough at this price", "by_price": out}


def price_floor(market: str, model: str, goods_share: float | None = None, ratio: float = 1.25, override: dict | None = None, top: int = 150) -> int | None:
    """Lowest shop price in whole USD at which break-even is `ratio` times what a typical new store pays per order. None = not up to `top`."""
    level = (override or {}).get("market.price_level", scenario.tables()["markets"][market]["price_level"])
    ov = {**(override or {}), **({"model.goods_share": goods_share} if goods_share is not None else {})}
    for p in range(3, top + 1):
        c = scenario.build(market, model, {**ov, "model.base_price": p / level})
        if c.unit.contribution >= ratio * c.median_cpa:
            return p
    return None


def _own_figures(job) -> dict | None:
    """The simulation at the money, stop and currency loss of this very option, not of the nearest row in the table."""
    from . import sim
    market, model, bet, stop, override, runs, cap = job
    pol = sim.with_policy(sim.Policy.for_capital(bet), max_loss=max(min(stop / bet, 1.0), 0.02), spend_cap=cap)
    return sim.run(market, model, bet, policy=pol, override=override, runs=runs, draws=120).summary()


def _verdicts(rows: list[dict], runs: int, cap: float = float("inf")) -> bool:
    """Replaces table figures by own simulations. False when numpy is not installed."""
    try:
        from . import studies
    except ImportError:
        return False
    got = studies.pmap(_own_figures, [(x["market"], x["model"], x["money_for_this_bet_usd"], x["stop_this_bet_after_losing_usd"], x["_override"], runs, cap) for x in rows])
    for x, s in zip(rows, got):
        c = scenario.build(x["market"], x["model"], x["_override"])
        x |= {"verdict": studies.verdict(c, s, x["unsourced_inputs"]), "p_loss_1y": round(s["p_loss"], 3), "profit_p50_1y": round(s["profit_p50"]), "profit_p95_1y": round(s["profit_p95"]),
              "beat_share": round(c.beat_share, 3), "ads_spent_in_the_typical_year_usd": round(s["ad_spend_p50"]), "products_tested_on_average": round(s["tests_mean"], 1),
              "average_result_without_the_best_twentieth_usd": round(s["profit_mean_without_best_5pct"]), "ads_a_day_in_the_best_twentieth_usd": round(s["peak_spend_p95"]),
              "figures_from": f"{runs} simulated years at this money, this stop and {x['fx_loss_pct']}% lost in currency conversion"
              + (f", never over {cap:g} USD of ads a day" if cap < float("inf") else "")
              + (f", with the owner's {', '.join(k for k in x['_override'] if k != 'common.fx_loss')}" if len(x["_override"]) > 1 else "")}
    return True


def choose(intake: dict, top: int = 6, simulate: bool = True) -> dict:
    home = intake["residence"].upper()
    capital = float(intake["capital_usd"])
    ads = intake.get("ad_money", True)
    total = float(intake.get("total_loss_limit_usd") or 0.35 * capital)
    monthly = min(float(intake.get("monthly_loss_limit_usd") or capital * 0.3), total)
    company = {x.upper() for x in intake.get("has_company_in", [])}
    given = dict(intake.get("overrides", {}))        # the owner's own numbers, same keys as `--set`
    own, per_model = {k: v for k, v in given.items() if not isinstance(v, dict)}, {k: v for k, v in given.items() if isinstance(v, dict)}     # [overrides.dealer_dropship]: that model only
    if odd := set(per_model) - set(scenario.tables()["models"]):
        raise ValueError(f"[overrides.{odd.pop()}]: no such model. Models: {', '.join(scenario.tables()['models'])}")
    want = {m.upper() for m in intake.get("markets", [])}
    known = scenario.tables()["markets"]
    cards = {c["id"]: c for c in _toml("data/countries.toml")["country"]}
    if bad := sorted(m for m in want | {home} if len(m) != 2 or not m.isalpha() or (m in want and m not in known and m not in cards)):
        raise ValueError(f"unknown country code {', '.join(bad)}: use two-letter ISO codes with a card in data/countries.toml or a block in data/model/markets.toml")
    refuse = set(intake.get("exclude_models", []))
    routes = {r["id"]: r for r in _toml("data/routes.toml")["route"]}
    plats = {p["id"]: p for p in _toml("data/platforms.toml")["platform"]}
    feas = feasibility()
    budgets = sorted({k[2] for k in feas})
    rows, blocked = [], {}
    for m in sorted(want - set(known)):
        blocked[f"market {m}"] = f"no parameters in data/model/markets.toml: this is missing data, not a verdict. Read `show {m}`, add the numbers it lists as unknown, then rerun"
    for path in _toml("data/model/paths.toml")["path"]:
        r, simulated = routes[path["route"]], path["evidence"] == "simulated"
        base = home
        if r["residence"] != (home if home in KNOWN else "other"):
            base = next((c for c in sorted(company - {home}) if r["residence"] == "other" and c in r.get("home_in", []) and c not in KNOWN), None)      # through the owner's company abroad
            if base is None:
                continue
        if r.get("person_only") and home in company:
            blocked[r["id"]] = "only for a person without a company"
            continue
        if base not in r.get("home_in", [base]):
            continue
        if simulated and not ads:
            blocked[r["id"]] = "needs ad money, and the owner has none"
            continue
        owned = r.get("company_in") in company       # its yearly cost is paid anyway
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
        stop = min(0.35 * bet, monthly / OVERRUN, total / (4 if money >= 25_000 else 1) / (OVERRUN if intake.get("total_loss_limit_usd") else 1))
        for market in expand(r["sells_to"], base):
            if want and market not in want:
                continue
            for model in path["models"]:
                if model in refuse:
                    continue
                ov = {"common.fx_loss": r["fx_loss_pct"] / 100, **own, **per_model.get(model, {})}
                if intake.get("vat_registered") is False and market == home:       # under the limit: no VAT leaves the price, and none on costs comes back
                    ov["market.vat"] = 0.0
                try:
                    c = scenario.build(market, model, ov)
                except scenario.NotApplicable:
                    continue
                except KeyError:        # an override that this model does not have
                    c = scenario.build(market, model, ov := {k: v for k, v in ov.items() if _has(market, model, k)})
                f = feas.get((market, model, tier)) if simulated else None
                if simulated and f is None:
                    blocked.setdefault(f"{model}: not simulated yet, run `study feasibility`", []).append(market)
                    continue
                row = {"route": r["id"], "model": model, "market": market, "platforms": [p for p in path["platforms"] if p not in ELSEWHERE or ELSEWHERE[p] == market], "money_for_this_bet_usd": round(bet, 2),
                       "stop_this_bet_after_losing_usd": round(stop, 2), "model_confidence": scenario.tables()["models"][model]["confidence"]}
                if simulated:
                    row |= {"verdict": f["verdict"], "p_loss_1y": float(f["p_loss"]), "profit_p50_1y": float(f["profit_p50"]), "profit_p95_1y": float(f["profit_p95"]),
                            "beat_share": round(c.beat_share, 3), "figures_from": f"results/feasibility.csv, row of {tier} USD with a stop at 35%", "ad_channel": scenario.tables()["models"][model]["channel"], "unsourced_inputs": f["unsourced_inputs"].split(), "first_test": first_test(c, stop)}
                else:
                    row |= {"verdict": "listing test", "first_test": listings.first_test(c.order.price, c.order.goods + c.order.inbound, home, money)}
                if base != home:
                    row["through_company_in"] = f"{base}: that company is the seller. Its owner lives in {home}: have the bank, the payment provider and a tax adviser in both countries confirm it in writing first"
                rows.append(row | {"fx_loss_pct": r["fx_loss_pct"], "_route": r, "_override": ov})
    best: dict[tuple, dict] = {}
    for x in rows:      # the same market and model can be reached by several routes: keep the one that leaves most money
        k = (x["model"], x["market"], x["verdict"] == "listing test")
        if k not in best or x["money_for_this_bet_usd"] > best[k]["money_for_this_bet_usd"]:
            best[k] = x
    sims = [x for x in best.values() if x["verdict"] != "listing test"]
    if simulate:
        near = sorted((x for x in sims if ORDER[x["verdict"]] <= 3 and x["first_test"]["products_affordable_now"] >= 1),
                      key=lambda x: (ORDER[x["verdict"]], x["model"] in LAST, x["p_loss_1y"], -x["beat_share"]))[:max(12, top)]
        if near and _verdicts(near, 1200, float(intake.get("ads_per_day_usd") or "inf")):
            sims = [x for x in sims if x in near or ORDER[x["verdict"]] > 2 or x["first_test"]["products_affordable_now"] < 1]       # everything shown was simulated with the owner's own figures
    for x in sims:
        if ORDER[x["verdict"]] > 2:
            blocked.setdefault(f"{x['model']} {x['verdict']}", []).append(x["market"])
        elif x["first_test"]["breakeven_cpa"] <= 0:
            blocked.setdefault(f"{x['model']}: loses money on every order before any ad, with these numbers", []).append(x["market"])
        elif x["first_test"]["products_affordable_now"] < 1:
            blocked.setdefault(f"{x['model']}: one product test is over the stop", []).append(x["market"])
    good = sorted((x for x in sims if ORDER[x["verdict"]] <= 2 and x["first_test"]["products_affordable_now"] >= 1),
                  key=lambda x: (ORDER[x["verdict"]], x["model"] in LAST, x["p_loss_1y"], -x["beat_share"]))[:top]
    legal = _toml("data/legal.toml")["legal"]
    shops: dict[tuple, dict] = {}
    for x in (x for x in best.values() if x["verdict"] == "listing test"):       # one row per route and model, markets together
        y = shops.setdefault((x["route"], x["model"]), {**x, "market": []})
        y["market"].append(x["market"])
    for x in [*good, *shops.values()]:
        r = x.pop("_route")
        ov = x.pop("_override", None) or {}
        if x in good:
            f = x["first_test"]
            f["keep_kill_table"] = [f"spent {k['spend_usd']}: " + (f"drop under {k['min_orders_to_continue']} orders, " if k['min_orders_to_continue'] else "too early to drop, ") + f"a winner so far from {k['min_orders_to_scale']}, raise by 30% while the last 7 days cost 70% of break-even or less"
                                    for k in adtest.table(f["breakeven_cpa"], f["median_new_store_cpa"], multiples=(1, 2, 3, 5))]
            x["product_must"] = product_bar(x["market"], x["model"], override=ov)
            n = f["products_affordable_now"]
            x["release_first_usd"] = min(round(n * f["all_in_per_product_usd"]), x["stop_this_bet_after_losing_usd"])
            x["release_rule"] = f"{n} product tests at {f['all_in_per_product_usd']:.0f} USD. The rest of the money stays where it is until one passes; the stop is a ceiling, not a budget"
        x["seller_access"] = {p: plats[p]["seller_access"].get(home, plats[p]["seller_access"].get("other", "unknown")) for p in x["platforms"]}
        x["not_verified"] = r["unverified"][:3]
        channel = scenario.tables()["models"][x["model"]]["channel"]
        x["automation"] = ("no code here runs this platform: work by its panel, connector or export" if "shopify" not in x["platforms"]
                           else "the daily loop can read and guard it if the store is on Shopify and the ads on Meta" if channel == "meta"
                           else f"this option is priced on {channel}: the loop reads the store, takes those ads from state/other_ads.csv (`OTHER_ADS=csv`, one row a day), judges them and says what to pause by hand. "
                                f"On Meta the numbers are worse: `unit {x['market'] if isinstance(x['market'], str) else x['market'][0]} {x['model']} --set channel=meta`")
        markets = [x["market"]] if isinstance(x["market"], str) else x["market"]
        lang = sorted({LANGUAGE.get(m, "ar") for m in markets} - set(intake.get("languages", [])))
        if lang:
            x["languages_the_owner_cannot_check"] = lang
        x["before_the_first_order"] = r["risks"][:3] + [f"{m}: {b}" for m in markets[:2] for b in cards.get(m, {}).get("blockers", [])[:2]]
        x["legal_list"] = [f"legal {m}" if m in legal else f"{m}: no list in this repo. That is missing work, not permission: `show {m}`, then its ministry's site" for m in markets[:3]]
        x["money_limits"] = [f"{p}: {CAPS[p][0]}" for p in x["platforms"] if p in CAPS and x["money_for_this_bet_usd"] > CAPS[p][1]]
    goods = float(intake.get("goods_on_hand_usd", 0))
    if good and good[0]["verdict"] == "start with limits":
        answer = "start, with the stop on each option"
    elif good and good[0]["verdict"] == "measure first":
        weak = good[0]["unsourced_inputs"]
        answer = ("measure first: it looks good only because figures nobody has sourced say so. Before stock or a real test, get these for the first option, then rerun with `overrides`: "
                  + "; ".join(MEASURE.get(k, k) for k in weak))
    elif good:
        answer = "test only: the average case loses. Release `release_first_usd` of one option, never more than its stop, then decide from measured numbers"
    elif shops:
        answer = "no paid test is justified. Listing tests only: fees and samples, no ads, stop by the visit rule"
    else:
        answer = "do not start a store with this capital and these limits. Read `blocked` for what would open a way"
    notes = ["A stop is a trigger, not a floor: bills already under way usually take the loss 10 to 40% past it. The stops printed here already sit that far inside the limits the owner gave.",
             "Doing nothing keeps the capital. Every option has to beat that after tax and the owner's hours; neither is in the simulation.",
             "Read the route card and the country card of the option (`show <id>`), then rerun `sim` with the owner's own numbers."]
    if capital < 100:
        notes.append("No capital: first earn it with paid-in-advance work or orders for local goods, `find zero --kind channel` and docs/capital.md, plan 0.")
    if any(k.startswith("model.") for k in own) and len({x["model"] for x in best.values()}) > 1:
        notes.append(f"{', '.join(k for k in own if k.startswith('model.'))} in `overrides` was used for every model below. A goods cost belongs to one product: put the models it does not describe in `exclude_models`")
    if monthly < total and monthly / OVERRUN < 0.35 * (capital / 4 if capital >= 25_000 else capital):
        notes.append(f"The simulated year stops for good at the monthly loss limit ({monthly:.0f} USD, taken with room for bills under way). With a pause to the next month instead, up to {total:.0f} USD can go in the year: both limits are the owner's, so ask which one ends the project")
    if not intake.get("monthly_loss_limit_usd"):
        notes.insert(0, f"Nobody gave a monthly loss limit: {monthly:.0f} USD was assumed. It decides which options are open, so ask the owner")
    used = {r.get("company_in") for r in routes.values()} | {x["through_company_in"][:2] for x in rows if "through_company_in" in x}
    if idle := sorted(company - {home} - used):
        notes.append(f"No route here uses the owner's company in {', '.join(idle)}. That is a gap in data/routes.toml, not a verdict: write the route (payments, bank, tax) before relying on this list")
    if goods > 0:
        notes[:0] = goods_papers(str(intake.get("goods_note", "")), sorted(want | {home}))
        notes.insert(0, f"The owner already holds goods worth {goods:.0f} USD: that decision comes first and does not need this list. docs/capital.md, section on goods, then `stock`.")
    if float(intake.get("hours_per_week", 15)) < 10:
        notes.append("Under 10 hours a week: no cash on delivery (daily confirmation calls) and one product at a time.")
    if len(good) > 1:
        notes.append("The options are alternatives. Their stops do not add up: the owner's monthly limit covers all of them together.")
    hidden = len([x for x in sims if ORDER[x["verdict"]] <= 2 and x["first_test"]["products_affordable_now"] >= 1]) - len(good)
    if hidden > 0:
        notes.append(f"{hidden} more options passed and are not shown: --top {top + hidden}")
    if intake.get("vat_registered") is None and home in known:
        notes.append(f"VAT was taken out of every price as if the owner were registered. If the owner is under the limit in {home}, set vat_registered = false: the break-even rises by about the VAT.")
    return {"answer": answer, "total_stop_usd": round(min(total, 0.35 * capital), 2), "monthly_loss_limit_usd": monthly, "options": good, "listing_tests": list(shops.values()),
            "blocked": blocked, "notes": notes}


def load_intake(path: str | Path) -> dict:
    return tomllib.loads(Path(path).read_text(encoding="utf-8"))
