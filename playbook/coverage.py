"""Builds docs/coverage.md: what the repo can answer, and how well, for each market, seller country and capital."""

from __future__ import annotations

import collections
import datetime as dt
import re
import tomllib

from . import ROOT, choose, facts, params, scenario, search

SHORT = {"start with limits": "START", "measure first": "measure", "bounded test only": "test", "do not start": "no", "too little capital": "small", "no margin": "loss"}
RANK = ["START", "measure", "test", "no", "small", "loss"]


def _md(head: list[str], rows: list[list]) -> str:
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def _load(rel):
    return tomllib.loads((ROOT / rel).read_text(encoding="utf-8"))


def build() -> str:
    reg = facts.load()
    feas = search.results("feasibility")
    caps = sorted({int(r["capital"]) for r in feas})
    markets = list(scenario.tables()["markets"])
    raw = params.load_raw("markets")
    cards = {c["id"]: c for c in _load("data/countries.toml")["country"]}
    models = list(scenario.tables()["models"])

    grid = []
    for m in markets:
        row = [m]
        for c in caps:
            v = [(RANK.index(SHORT[r["verdict"]]), r["model"]) for r in feas if r["market"] == m and int(r["capital"]) == c]
            if not v:
                row.append("not run")
                continue
            best = min(v)
            row.append(RANK[best[0]] + (f" ({best[1]})" if best[0] <= 1 else ""))
        grid.append(row)

    listed = []
    for m in scenario.tables()["models"]["marketplace_local"]["markets"]:
        d = scenario.build(m, "marketplace_local")
        listed.append([m, *(choose.price_floor(m, "marketplace_local", g) or "none to 150" for g in (0.3, 0.4, 0.5, 0.6)), f"{d.order.platform_pct:.0%} + {d.order.platform_fixed:.2f}", f"{d.order.delivery:.2f}", d.payout_days])

    fit = []
    for md in models:
        row = [md, scenario.tables()["models"][md]["confidence"]]
        for c in (1000, 5000, 50000, 1000000):
            n = collections.Counter(SHORT[r["verdict"]] for r in feas if r["model"] == md and int(r["capital"]) == c)
            row.append(", ".join(f"{n[k]} {k}" for k in RANK if n[k]))
        fit.append(row)

    share = []
    for m in markets:
        row = [m]
        for md in models:
            try:
                c = scenario.build(m, md)
                row.append(f"{c.beat_share:.0%} ({c.unit.contribution:.1f} / {c.median_cpa:.1f})")
            except scenario.NotApplicable:
                row.append("-")
        share.append(row)

    dealer = []
    for m in (x for x in ("NL", "DE", "FR", "IT", "ES", "PL", "GB", "US", "CA", "AU", "TR") if x in scenario.tables()["models"]["dealer_dropship"]["markets"]):
        for price in (85, 130, 200):
            got = [scenario.build(m, "dealer_dropship", {"model.base_price": price, "model.goods_share": g}) for g in (0.5, 0.55, 0.6, 0.65, 0.7, 0.8)]
            dealer.append([m, f"{got[0].order.price:.0f}", *(f"{c.beat_share:.0%}" for c in got)])

    per_market = collections.Counter(f["market"] for f in reg.facts.values())
    data = []
    for m in dict.fromkeys(markets + list(cards)):
        cpm = raw.get(m, {}).get("cpm")
        src = "no model" if cpm is None else ("sourced" if isinstance(cpm, dict) and str(cpm["src"]).startswith("F:") else "GUESS")
        data.append([m, "yes" if m in cards else "no", per_market[m], src, "yes" if m in raw else "no", len(cards[m]["unverified"]) if m in cards else "-"])

    homes = ["EG", "TR", "SA", "AE", "other"]
    access = []
    for p in _load("data/platforms.toml")["platform"]:
        s = p["seller_access"]
        first = lambda h: str(s.get(h, s.get("other", "?"))).split()[0].strip(",.;:").lower() if s.get(h, s.get("other")) else "?"
        api = str(p["connect"].get("api", "?"))
        access.append([p["id"], p["kind"], *[first(h) for h in homes], p["dropshipping"]["allowed"], "none" if api.lower().startswith(("none", "no ")) else "yes"])

    stage = [
        ["choose market, model, platform", "`choose`, `unit`, data/routes.toml, data/countries.toml, data/platforms.toml", "good"],
        ["find and vet a product", "docs/product.md, `find`, tactics stage=product", "scoring is know-how"],
        ["find and vet a supplier", "data/facts/suppliers.toml, `landed`, templates/supplier", "good"],
        ["open the store and accounts", "docs/runbooks.md, data/platforms.toml", "account opening is the owner's"],
        ["test an offer with ads", "`adtest`, results/policy_study.csv, docs/runbooks.md", "good; Meta costs are benchmarks"],
        ["sell wholesale goods on a local marketplace", "`floor`, docs/runbooks.md rb.local-listing", "fees sourced, ad cost per order carried over from Amazon"],
        ["sell with no ad money", "`organic`, `etsy`, results/organic.csv", "views sourced, conversion guessed"],
        ["scale", "results/scaling.csv, docs/capital.md", "model only"],
        ["cash cycle", "`sim`, docs/results.md", "good"],
        ["deliver, support, refund", "templates/support, data/facts/logistics.toml, data/tactics/cod.toml", "good"],
        ["tax and law", "data/facts/law_*.toml, data/countries.toml", "sourced rules, not advice; owner's accountant decides"],
        ["run it automatically", "playbook/ops, docs/runbooks.md", "tested on fakes, never on a live store"],
        ["survive failures", "docs/failures.md, data/failures.toml, docs/results.md", "good"],
        ["owner already holds goods", "`stock`, docs/capital.md", "needs the owner's sales numbers"],
        ["large capital, buying stores", "docs/capital.md, data/facts/acquisitions.toml", "structure sourced, returns not simulated above 1M"],
    ]
    return "\n\n".join([
        "# Coverage\n\nGenerated by `python3 -m playbook coverage` on " + dt.date.today().isoformat() + ". Do not edit by hand.",
        f"{len(reg.facts)} facts, {len(reg.gaps)} open gaps, {len(feas)} simulated cells.",
        "## Work stage", _md(["stage", "use", "state"], stage),
        "## Best verdict by market and capital (USD)\n\nSTART = the model says start with limits. measure = looks good only because key inputs are guesses: measure them with a small test first. "
        "test = a bounded test can be justified, expect to lose it. no = do not start. small = capital below the first order or setup. loss = no margin before advertising. "
        "Cells rest on benchmark ad costs, not on this owner's results.",
        _md(["market"] + [f"{c:,}" for c in caps], grid),
        "## Verdicts by model, number of markets", _md(["model", "confidence of inputs", "1,000", "5,000", "50,000", "1,000,000"], fit),
        "## Share of new stores that get an order for less than break-even (break-even CPA / median new-store CPA, USD)\n\n"
        "Default product of each model. Under 10%: no ads. 10% to 30%: a bounded test. `unit <market> <model>` shows what a product needs to do better.",
        _md(["market", *models], share),
        "## Selling a brand's goods from its own warehouse: what the dealer price must be\n\n"
        "Share of new stores that win, by order value (USD, tax included) and dealer price as a share of the shop price before tax. Open catalogues ask 0.80 to 0.95, approved dealers get about 0.50 to 0.65.",
        _md(["market", "order", "0.50", "0.55", "0.60", "0.65", "0.70", "0.80"], dealer),
        "## Wholesale goods on a local marketplace: the lowest shop price that carries the fees\n\n"
        "USD, tax included, by wholesale price as a share of the shop price before tax. At this price the break-even cost per order is 1.25 times what a typical new listing pays for ads (that ad figure is the weak part: read it off the first 100 clicks). "
        "Measured shares: 0.40 in Turkey and 0.39 in Egypt against the middle offer, 0.61 and 0.45 against the lowest [F:tr.wholesale.share.middle] [F:eg.wholesale.share.middle] [F:tr.wholesale.share.lowest] [F:eg.wholesale.share.lowest]. Not worth starting under the floor.",
        _md(["market", "0.30", "0.40", "0.50", "0.60", "marketplace fee", "delivery", "payout days"], listed),
        "## Data behind each market", _md(["market", "country card", "facts", "ad price (CPM)", "simulated", "open checks on the card"], data),
        "## Who can sell on what\n\nFirst word of `seller_access` on the platform card; read the card before relying on it.",
        _md(["platform", "kind", *homes, "dropshipping", "API"], access),
    ]) + "\n"


def _p(x) -> str:
    return f"{100 * float(x):.0f}%"


def _usd(x) -> str:
    v = float(x)
    return f"{v:,.0f}"


def results() -> str:
    """docs/results.md: the simulation output that decisions rest on, small enough to read."""
    out = ["# Simulation results\n\nGenerated by `python3 -m playbook coverage` from `results/*.csv`. Do not edit by hand. Built on published ad and conversion averages plus labelled guesses: "
           "use it to rank choices and to size a loss, not as a forecast. All USD, first year, owner's time and income tax not counted, stop at 35% of capital lost."]

    chains = {c["id"]: c for c in _load("data/chains.toml")["chain"]}
    rows = []
    for cap in ("2000", "10000"):
        for mk, md in (("US", "china_dropship"), ("EG", "cod_stock"), ("DE", "private_label")):
            if (mk, cap) == ("DE", "2000"):
                continue        # too little for own-brand stock: it loses in every run even with no shock
            table = search.results("stress", market=mk, model=md, capital=cap)
            base = next(r for r in table if r["chain"] == "no_shock" and r["fix"] == "none")
            for cid in chains:
                fixes = [r for r in table if r["chain"] == cid]
                if not fixes:
                    continue
                none = next(r for r in fixes if r["fix"] == "none")
                best = min((r for r in fixes if r["fix"] != "none"), key=lambda r: (float(r["p_loss"]), -float(r["profit_p50"])))
                rows.append([cid, mk, cap, _p(base["p_loss"]), f"{_p(none['p_insolvent'])} / {_p(none['p_loss'])} / {_usd(none['profit_p50'])}",
                             best["fix"], f"{_p(best['p_insolvent'])} / {_p(best['p_loss'])} / {_usd(best['profit_p50'])}"])
    rows.sort(key=lambda r: (r[0], r[2], r[1]))
    out.append("## Failure chains on a store that already works\n\nCells: out of cash / ends the year with a loss / median result. Shock sizes are assumptions (`data/chains.toml`): compare rows, do not read odds. "
               "Models: US china_dropship, EG cod_stock, DE private_label.\n\n"
               + _md(["chain", "market", "capital", "loss with no shock", "shock, no fix", "best fix", "with that fix"], rows))

    rows = [[r["setup"], f"{int(r['capital']):,}", _p(r["p_loss"]), _p(r["p_lose_half"]), _usd(r["profit_p50"]), _usd(r["profit_p95"]), _usd(r["profit_mean"])]
            for r in search.results("portfolio") if int(r["capital"]) <= 100000]
    out.append("## One store or several\n\nEach store also has a 15% yearly chance of a 45-day ad ban with a 60-day payout hold (assumption), so a single store looks slightly worse here than in the feasibility table. "
               "More stores means more product tests: that, not the extra shop, explains most of the difference.\n\n"
               + _md(["setup", "capital", "loss", "loses over half", "median", "best 5% above", "mean"], rows))

    rows = []
    for mk, md in dict.fromkeys((r["market"], r["model"]) for r in search.results("sensitivity")):
        top = [r for r in search.results("sensitivity", market=mk, model=md)][:4]
        rows.append([mk, md, _p(top[0]["beat_share_base"])] + [f"{r['parameter'].split('.')[1]} {float(r['lo']):g} to {float(r['hi']):g}: {_p(r['beat_share_lo'])} to {_p(r['beat_share_hi'])}" for r in top])
    out.append("## What decides whether a store can work\n\nShare of stores that get an order for less than break-even, when one input moves over its range and the rest stay. "
               "`base_price` moves the price with goods cost fixed: that is a better product, not a higher tag on the same one.\n\n" + _md(["market", "model", "now", "1st", "2nd", "3rd", "4th"], rows))

    rows, shut = [], 0
    for r in search.results("win"):
        ok = set(r["reachable"].split())
        if r["already"] or not ok:
            shut += not r["already"]
            continue
        cell = lambda lever, text: text if lever in ok else f"({text})" if text else "-"      # noqa: E731,B023
        num = lambda x: f"{float(x):.2f}" if x else ""      # noqa: E731
        rows.append([r["market"], r["model"], _p(r["p_loss"]), f"{num(r['break_even'])} / {num(r['ad_cost'])}", f"{num(r['goods_now'])} to {cell('goods', num(r['goods_needed']))}" if r["goods_needed"] else "-",
                     cell("price", num(r["price_needed"])), r.get("price_tests") or "-", cell("ads", num(r["ad_cost_needed"])), cell("repeat", num(r["repeat_needed"])),
                     cell("goods_and_ads", f"{num(r['both_goods'])} and {num(r['both_ad_cost'])}" if r["both_goods"] and float(r["both_goods"]) else "")])
    out.append("## What has to be true for an even chance at 5,000\n\nOne lever at a time, solved until half of the simulated years end above zero; the solved figure counts as known (a written quote, a tested price, 100 clicks). USD per order. "
               "In brackets: outside the range this repo holds for the parameter, mostly its own guess, so do not plan on it. Tests: products of that price that fit under a stop of 1,750. `win <market> <model> <capital>` for your own case with `--stop` and `--set`.\n\n"
               + _md(["market", "model", "loss now", "break-even / ad cost now", "goods cost, now to needed", "price needed, same goods", "tests at that price", "ad cost needed", "repeat orders per buyer in 90 days", "goods and ads together"], rows)
               + f"\n\nThe other {shut} cases that were tried have no such move inside the ranges, and cases that lose in 98% of years or more were not tried: another market or model, not a better product.")

    table = search.results("caps")
    rows = []
    for r in table:
        if not rows or rows[-1][:3] != [r["market"], r["model"], _usd(r["capital"])]:
            rows.append([r["market"], r["model"], _usd(r["capital"])])
        rows[-1].append(f"{_usd(r['profit_mean'])} ± {_usd(2 * float(r['profit_mean_se']))}")
    out.append("## What a daily limit on ads does to the average year\n\nMean result ± error at a limit of so many USD a day. The chance of a loss hardly moves: a limit costs only the winners, and near 20 a day they no longer pay for the losers. "
               "Where 300 beats no limit, the budget outran the product: the last dollars cost more than they brought.\n\n" + _md(["market", "model", "capital", *(r["ads_per_day_cap"].replace("inf", "no limit") for r in table[:5])], rows))

    table = search.results("robust")
    cases = list(dict.fromkeys((r["market"], r["model"], r["capital"]) for r in table))
    cell, base = {}, {}
    for r in table:
        name, k = re.sub(r"(low|high) \S+$", r"\1", r["move"]), (r["market"], r["model"], r["capital"])
        cell[name, k] = f"{_p(r['p_loss'])} {SHORT[r['verdict']]}"
        base[k] = base.get(k, r["verdict"])
        if r["verdict"] != base[k]:
            cell[name, k] = f"**{cell[name, k]}**"
    out.append("## Does the verdict survive a wrong guess?\n\nEach guess alone moved to the end of its range, then all of them half way. Cell: chance of a losing year, verdict; bold = the verdict changes. "
               "The rows with the biggest swings are what to measure in the first weeks: real price and goods cost, cost per order, refusals.\n\n"
               + _md(["guess", *(f"{m} {d} {int(c):,}" for m, d, c in cases)], [[n, *(cell.get((n, k), "-") for k in cases)] for n in dict.fromkeys(n for n, _ in cell)]))

    rows = [[r["market"], r["model"], r["rule"], _p(r["p_loss"]), _p(r["p_winner"]), _usd(r["profit_p50"]), f"{_usd(r['profit_mean'])} ± {_usd(2 * float(r['profit_mean_se']))}"]
            for r in search.results("policy_study", max_loss="0.35", max_tests="10") if (r["market"], r["model"]) in (("US", "china_dropship"), ("EG", "cod_dropship"), ("GB", "dealer_dropship"))]
    out.append("## Rules for ending a product test, 5,000 USD\n\nThe means differ less than their error: no rule wins clearly. The daily check loses less in the typical run.\n\n"
               + _md(["market", "model", "rule", "loss", "found a winner", "median", "mean ± error"], rows))

    rows = []
    for mk in ("US", "EG", "GB", "DE"):
        for tr in ("0.75", "0.8", "0.9", "1"):
            r = search.results("scaling", market=mk, scale_when="0.7", scale_up="1.3", trim_when=tr)[0]
            rows.append([mk, r["model"], f"{float(tr):.0%}", _usd(r["profit_mean"]), _usd(r["profit_p50"]), _p(r["p_loss"])])
    out.append("## When to cut a winner's budget\n\nA store whose orders cost 55% of break-even at the start; budget raised 30% at a time while the cost is under 70%.\n\n"
               + _md(["market", "model", "cut when an order costs over this share of break-even", "mean", "median", "loss"], rows))

    rows = [[r["market"], r["model"], r["posts_per_week"], _usd(r["views_p50"]), f"{float(r['orders_p50']):.0f}", f"{float(r['orders_p90']):.0f}", _p(r["p_zero_orders"]), _usd(r["profit_p50"]), r["fixed_month"]]
            for r in search.results("organic") if r["posts_per_week"] in ("7", "21")]
    out.append("## No ad money: six months of short videos\n\nViews per post are sourced; new-account level, buyers per view and in-country share are guesses.\n\n"
               + _md(["market", "model", "posts a week", "views", "orders, median", "orders, best 10%", "no order at all", "median result", "fixed cost a month"], rows))
    return "\n\n".join(out) + "\n"


def write() -> str:
    (ROOT / "docs" / "coverage.md").write_text(build(), encoding="utf-8")
    (ROOT / "docs" / "results.md").write_text(results(), encoding="utf-8")
    return "docs/coverage.md docs/results.md"
