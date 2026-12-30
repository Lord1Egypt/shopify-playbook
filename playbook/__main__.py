"""python3 -m playbook <command>. Every command prints JSON or one line per record, for a model to read."""

from __future__ import annotations

import argparse
import contextlib
import csv
import datetime as dt
import json
import os
import re
import sys
import tomllib
from pathlib import Path

from . import ROOT
from .ops.guard import Refused

STATE = ROOT / "state"


def show(x) -> None:
    print(json.dumps(x, ensure_ascii=False, indent=1, default=str))


def pairs(items) -> dict:
    out = {}
    for s in (x for group in items or [] for x in group):
        k, _, v = s.partition("=")
        if not v:
            raise SystemExit(f"--set wants scope.name=value, got {s}")
        try:
            out[k] = float(v)
        except ValueError:
            out[k] = v
    from .scenario import one_name
    return one_name(out)


def c_init(a):
    """Creates the owner's working files once; never overwrites."""
    STATE.mkdir(exist_ok=True)
    today = __import__("datetime").date.today().isoformat()
    for name, text in (("intake.toml", (ROOT / "data" / "intake.example.toml").read_text(encoding="utf-8")),
                       ("log.md", f"# Log\n\nOne line per decision, test or incident: date, what, numbers, why, next.\n\n- {today}: files created.\n"),
                       ("costs.csv", "date,usd,what\n"), ("other_ads.csv", "date,usd,product,platform,orders\n"),
                       ("products.toml", "# One table per live product, read by `ops live`. Fields: docs/runbooks.md rb.secrets\n")):
        f = STATE / name
        if f.exists():
            print(f"kept    state/{name}")
        else:
            f.write_text(text, encoding="utf-8")
            print(f"created state/{name}")


def c_check(a):
    from . import facts, params, quotes, records
    reg = facts.load()
    errs = reg.errors + params.lint(reg) + records.lint() + records.lint_candidates() + records.lint_cards(set(reg.facts), records.record_ids()) + facts.check_citations(reg) + quotes.check(a.fix_quotes)
    for e in errs:
        print(e)
    print(f"{len(reg.facts)} facts, {len(reg.gaps)} open gaps, {len(facts.stale(reg))} older than {facts.STALE_DAYS} days, {len(errs)} errors")
    return 1 if errs else 0


def c_suppliers(a):
    from . import search
    into = (a.into or "").upper()
    found, parcels, lots = search.closed_to_parcels(into, search.suppliers(a.into, a.ships_from, a.kind, a.max_share))
    if parcels or lots:
        print(f"{into} is closed to parcels from abroad: no duty-free value to plan on, `show {into}` under import. Only cards with stock in {into} are listed.\n")
    priced, ask = [r for r in found if r.get("goods_share")], [r for r in found if not r.get("goods_share")]
    for r in priced:
        print(f"{r['id']} [{r['subkind']}] from {','.join(r['ships_from']) or '?'} | goods share {'-'.join(f'{x:.2f}' for x in dict.fromkeys(r['goods_share']))} | use when: {r['use_when']}")
    if ask:
        print(f"\nNo price published, so {f'nobody knows whether they are under {a.max_share:g}' if a.max_share else 'ask first'}:")
    for r in ask:
        print(f"{r['id']} [{r['subkind']}] from {','.join(r['ships_from']) or '?'} | use when: {r['use_when']}")
    print(f"\n{len(priced)} cards with a price, {len(ask)} without. Whole card: `show <id>`. A share under 0.65 only gets a supplier on the list. Whether ads can be paid is decided by `product_must` for your shop price and click price (`unit <country> <model>`).")
    if parcels:
        print(f"Left out, they send parcels from outside {into}: {', '.join(r['id'] for r in parcels)}")
    if lots:
        print(f"Only for a lot that you import yourself, with duty and papers first: {', '.join(r['id'] for r in lots)}")
    if a.into:
        print(search.dealer_recipe(a.into.upper()))
    return 0 if found else 1


def c_find(a):
    from . import search
    rows = search.find(" ".join(a.words), a.kind, a.market, a.limit)
    for r in rows:
        print(search.line(r))
    if not rows:
        print("nothing found: try fewer or other words, then `gaps`, then look it up and add it (docs/research/PROTOCOL.md)")


def c_show(a):
    from . import search
    if a.id.startswith("rb."):        # a runbook: its own section and nothing else
        text = (ROOT / "docs" / "runbooks.md").read_text(encoding="utf-8")
        part = next((x for x in text.split("\n## ") if x.split(None, 1)[0] == a.id), None)
        print("## " + part if part else f"no runbook {a.id}: " + ", ".join(x.split(None, 1)[0] for x in text.split("\n## ")[1:] if x.startswith("rb.")))
        return 0 if part else 1
    r = search.get(a.id)
    if r and r["kind"] == "country":
        r = {**r, "first_test": search.country_test(r)}
    if r and r["kind"] == "candidate":
        r = {**r, "now": search.candidate_now(r)}
    show(r if r else {"error": f"no record {a.id}"})
    return 0 if r else 1


def c_gaps(a):
    from . import facts
    hit = [json.dumps(g, ensure_ascii=False, default=str) for g in facts.load().gaps]
    hit = [x for x in hit if not a.word or a.word.lower() in x.lower()]
    print("\n".join(hit + [f"{len(hit)} open gaps"]))


def c_stale(a):
    from . import facts
    rows = sorted(facts.stale(facts.load(), days=a.days), key=lambda f: f["accessed"])
    for f in rows:
        print(f"{f['accessed']} {f['id']} <{f['source_url']}>")
    print(f"{len(rows)} facts older than {a.days} days")


def c_sources(a):
    from . import facts, sources
    items = [f for f in facts.load().facts.values() if a.match in f["id"] or a.match == f["file"].removesuffix(".toml")]
    rows = sources.verify(items[: a.limit], pause=a.pause)
    for r in rows:
        if r["state"] != "found":
            print(f"{r['state']:10} {r['status']} {r['id']} <{r['url']}>")
    count = {s: sum(r["state"] == s for r in rows) for s in ("found", "changed", "missing", "unreadable")}
    print(json.dumps(count))


def _case(a):
    """One line instead of a traceback for a wrong market, model or name."""
    from . import scenario
    try:
        a.set = [[f"{k}={v}" for k, v in scenario.model_terms(a.market.upper(), a.model, pairs(a.set)).items()]]       # price_usd and goods_usd in the table's own names from here on
        return scenario.build(a.market.upper(), a.model, pairs(a.set))
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    except (KeyError, scenario.NotApplicable) as exc:
        ids = ", ".join(scenario.tables()["models"])
        raise SystemExit(f"{exc.args[0] if exc.args else exc}. Money for any model: price_usd=38 goods_usd=9. Other names come from data/model/*.toml as market.X, model.X, common.X or channel.X; models: {ids}")


def c_unit(a):
    from . import adtest, choose, economics
    c = _case(a)
    o = c.order
    show({"market": c.market, "model": c.model, "per_placed_order": economics.as_dict(c.unit), "inputs": vars(o),
          "landed_cost": round(o.goods * (1 + o.duty_pct) + o.duty_fixed + o.inbound + o.delivery, 2),      # one piece in the buyer's hands, without ads: the landed_cost of launch files and state/products.toml
          "breakeven_cpa": round(c.unit.contribution, 2),
          "breakeven_per": {"placed": round(c.unit.contribution, 2), "confirmed": round(c.unit.contribution / max(c.unit.shipped, 1e-9), 2),
                            "delivered": round(c.unit.contribution / max(c.unit.delivered, 1e-9), 2),
                            "use": "placed for ad platforms, confirmed for state/products.toml, delivered for the monthly check"}, "breakeven_roas": round(economics.breakeven_roas(c.order, c.unit), 2) if c.unit.contribution > 0 else None,
          "median_new_store_cpa": round(c.median_cpa, 2), "share_of_stores_that_beat_breakeven": round(c.beat_share, 3),
          "goods_figures": choose.goods_are(c), "product_must": choose.product_bar(c.market, c.model, override=pairs(a.set)), "keep_kill": adtest.table(c.unit.contribution, c.median_cpa, c.sigma) if c.unit.contribution > 0 else "no margin before advertising: change price, goods or route"})


def c_floor(a):
    """Below which price fees, delivery and ads eat the order."""
    from . import choose, scenario
    c, ov = _case(a), pairs(a.set)
    top = 600 if a.model == "dealer_dropship" else 150          # a brand's goods sell above 150 too, and a dear click needs it
    if "model.goods_share" not in ov and "goods_share" in scenario.tables()["models"][a.model]:
        by = {f"{g:.2f}": choose.price_floor(c.market, a.model, g, override=ov, top=top) for g in (0.3, 0.4, 0.5, 0.6, 0.7)}
    else:
        by = {"as given": choose.price_floor(c.market, a.model, override=ov, top=top)}
    show({"market": c.market, "model": a.model, "lowest_price_usd_by_goods_share": by, "none_means": f"no price up to {top} USD works", **({"click_usd": round(c.click, 2)} if c.click else {}),
          "goods_share": "goods cost / shop price before tax", "fees": {"percent": round(c.order.platform_pct + c.order.pay_pct, 4), "fixed_usd": round(c.order.platform_fixed + c.order.pay_fixed, 2), "delivery_usd": round(c.order.delivery, 2)},
          "weakest_input": "the click price: read it in Keyword Planner and give it as --set market.google_click_usd=<USD>" if c.click else "ad cost per order: replace it with your own through --set model.cpa_adj after 100 clicks"})


def c_win(a):
    """What has to be true before this case stops losing in most years."""
    from . import win
    c = _case(a)
    try:
        show(win.conditions(c.market, a.model, a.capital, a.target, pairs(a.set), stop=a.stop, ads_per_day=a.ads_per_day))
    except ValueError as exc:
        raise SystemExit(str(exc)) from None


def c_sim(a):
    from . import sim
    _case(a)
    if a.stop and a.stop <= 1:
        raise SystemExit(f"--stop is money in USD, not a share: for {a.stop:.0%} of the capital write --stop {a.stop * a.capital:.0f}")
    pol = sim.with_policy(sim.Policy.for_capital(a.capital), **({"max_loss": min(a.stop / a.capital, 1.0)} if a.stop else {}), **({"spend_cap": a.ads_per_day} if a.ads_per_day else {})) if a.stop or a.ads_per_day else None
    r = sim.run(a.market.upper(), a.model, a.capital, policy=pol, override=pairs(a.set) or None, runs=a.runs, days=a.days, seed=a.seed)
    show({k: round(v, 3) if isinstance(v, float) else v for k, v in r.summary().items()})


def c_bets(a):
    from . import scenario, studies
    legs = []
    for b in a.bet:
        market, _, model = b.partition(":")
        try:
            scenario.build(market.upper(), model)
        except (KeyError, scenario.NotApplicable) as exc:
            raise SystemExit(f"{b}: {exc}") from None
        legs.append((market.upper(), model))
    r = studies.pmap(studies._portfolio, [("bets", legs, a.capital, (s,)) for s in range(5)])
    mids = [x["profit_p50"] for x in r]
    show({"stores": len(legs), "money_each": round(a.capital / len(legs), 2), "p_loss": round(sum(x["p_loss"] for x in r) / 5, 3), "profit_mean": round(sum(x["profit_mean"] for x in r) / 5),
          "median_result": round(sorted(mids)[2]), "median_result_by_seed": [round(x) for x in mids], "worst_5_percent": round(sum(x["profit_p5"] for x in r) / 5),
          "note": "Stops at 35% of each store's money. If the seeds disagree about the sign of the median, the simulation cannot tell these plans apart."})


def c_landed(a):
    from . import landed
    d = tomllib.loads(Path(a.file).read_text(encoding="utf-8"))
    show(landed.compare([landed.Route(**r) for r in d["route"]]))


def c_adtest(a):
    from . import adtest
    spend = a.spend * (1 + a.ad_tax)
    out = adtest.decide(spend, a.orders, a.breakeven, a.median)
    if a.ad_tax:
        out["spend_with_tax"] = round(spend, 2)
    if a.orders < 10 and out["decision"] == "scale":
        out["note"] = "a winner so far. Raise by 30% only when the last 7 days cost 70% of break-even or less (`rb.scale`); the loop asks for it by itself"
    show(out)


def c_abtest(a):
    from . import adtest
    n = adtest.ab_sample(a.base, a.lift)
    show({"per_arm": n, "total": 2 * n, "days": round(2 * n / a.per_day, 1) if a.per_day else None})


def c_fx(a):
    from . import facts
    codes = [x.upper() for x in (a.code, a.to)]
    if bad := [x for x in codes if not facts.rate(x)]:
        raise SystemExit(f"no rate for {bad[0]} in the facts or data/fx.csv: read the central bank's page")
    said = lambda got: f"{a.amount * got[0] / got[1]:.4g} {codes[1]}"      # noqa: E731
    out = {"amount": f"{a.amount:g} {codes[0]}", "is": said([facts.rate(x)[0] for x in codes]), "source": list(dict.fromkeys(s for x in codes if (s := facts.rate(x)[1])))}
    if street := [x for x in codes if facts.parallel(x)]:
        out |= {"at_the_parallel_rate": said([(facts.parallel(x) or facts.rate(x))[0] for x in codes]), "parallel_source": [facts.parallel(x)[1] for x in street],
                "use_which": f"`is` holds only for who gets dollars at the official rate in {', '.join(street)}. Savings, ads and goods paid by a private person: the parallel figure. It judges prices; changing money there may be illegal"}
    show(out | {"use": "sums only, never for settling" + ("" if street else ". Official rates: where a black market exists a private person pays more")})


def c_cash(a):
    from . import cash
    try:
        show(cash.compare(tomllib.loads(Path(a.file).read_text(encoding="utf-8"))))
    except ValueError as exc:
        raise SystemExit(f"{a.file}: {exc}. Example: data/cash.example.toml") from None


def c_legal(a):
    """Duties before the first order, each with the facts behind it."""
    from . import facts, goods
    lists = tomllib.loads((ROOT / "data" / "legal.toml").read_text(encoding="utf-8"))["legal"]
    cc = (a.country or "").upper()
    if not cc:
        return print(f"Lists, one per country the store sells into: {', '.join(c for c in lists if c != 'EU')}. EU = what holds in every member state.\n"
                     "`legal DE` prints one; `legal DE --goods \"face cream\" --seller MA` the papers for these goods and for a seller from there.")
    if a.seller and not (len(a.seller) == 2 and a.seller.isascii() and a.seller.isalpha()):
        raise SystemExit(f"--seller {a.seller}: give the two-letter ISO code of the country the seller sits in, for example DE, MA or GB")
    if (a.seller or "").upper() == "UK":
        a.seller = "GB"
    if a.goods:
        kinds = goods.classes(a.goods)
        print(f"Papers for \"{a.goods}\" in {cc}" + (f", read as: {', '.join(kinds).replace('_', ' ')}" if kinds else "") + ". They come on top of the general list: `legal " + cc + "`.\n")
        if cc not in lists and cc not in goods.EU:
            raise SystemExit(f"no list for {cc}. Lists: {', '.join(lists)}")
        abroad = goods.from_abroad(cc, (a.seller or "").upper() or "outside")
        lines = goods.papers(a.goods, cc) + abroad
        print("\n".join(f"{i}. {x}" for i, x in enumerate(lines, 1)))
        return print(("" if a.seller or not abroad else "\nNo --seller given: lines for a seller abroad are printed, leave them out when the seller sits there.") + "\n[K] and [L] = know-how without a source. `show <fact id>` for the source. This is a work list, not legal advice.")
    if cc not in lists:
        raise SystemExit(f"no list for {cc}. Lists: {', '.join(lists)}. For others read `show {cc}` (consumer_law, tax, import, blockers) and ask a local adviser")
    reg = facts.load().facts
    eu = [*lists["EU"]] if cc in goods.EU and cc not in ("DE", "PL") else []        # those two carry the EU duties in their own words
    if eu:
        print(f"{len(lists[cc])} duties of {cc}, then {len(eu)} that hold in the whole EU.\n")
    for i, d in enumerate([*lists[cc], *eu], 1):
        print(f"{i}. {d['duty']}\n   who: {d['who']}\n   when: {d['when']}" + (f"\n   fine: {d['fine']}" if d.get("fine") else ""))
        for f in d["facts"]:
            r = reg[f]
            print(f"   - {f} = {r['value']} {r.get('unit', '')} ({r['confidence']}, read {r['accessed']})")
    print(f"\nPapers that hang on the goods (cosmetics, toys, electrics, food contact, textiles, supplements and others) are not all above: `legal {cc} --goods \"<what you sell>\" --seller <country the seller sits in>`."
          "\n[L] and [K] = know-how without a source. This is a work list, not legal advice.")


def c_choose(a):
    from . import choose
    try:
        r = choose.choose(choose.load_intake(a.intake), a.top, not a.table)
        show(choose.short(r) if a.short else r)
    except (KeyError, ValueError) as exc:
        raise SystemExit(f"{a.intake}: {exc.args[0] if exc.args else exc}") from None


def c_product(a):
    from . import product
    show(product.main_product(a.file))


def c_etsy(a):
    from . import listings
    show(listings.first_test(a.price, a.cost, a.home, a.money, a.cvr, a.vat))


def c_organic(a):
    from . import organic
    show(organic.simulate(a.market.upper(), a.model, a.posts, a.months, override=pairs(a.set) or None))


def c_stock(a):
    from . import stock
    show(stock.compare_offer(a.units, a.price, a.weekly, a.elasticity, a.weeks, cost_per_sale=a.cost_per_sale, fee_pct=a.fees, ad_pct=a.ads, vat=a.vat,
                             holding_week=a.holding, offer=a.offer, later=a.later, one_product=a.one_product))


def c_reprice(a):
    from . import stock
    show(stock.reprice(a.units_left, a.price, [int(x) for x in a.sold.split(",")], a.elasticity, a.weeks_left, a.planned_weekly, cost_per_sale=a.cost_per_sale, fee_pct=a.fees, ad_pct=a.ads, vat=a.vat, salvage=a.later))


def c_buy(a):
    from . import buy
    guessed = [f"--{k.replace('_', '-')} {getattr(a, k)}" for k in ("hours", "hour_value", "trend", "haircut", "one_off") if f"--{k.replace('_', '-')}" not in " ".join(sys.argv)]
    if guessed:
        print("Not given, so assumed: " + ", ".join(guessed) + ". A hired operator costs 160 hours a month at their full wage: over 250,000 USD always give --hours, --hour-value and --one-off.", file=sys.stderr)
    show(buy.deal(a.price, a.monthly_profit, yearly_change=a.trend, haircut=a.haircut, stock_to_buy=a.stock, one_off=a.one_off, owner_hours_month=a.hours, hour_value=a.hour_value,
                  months=a.months, resale_multiple_monthly=a.resale, stock_resale=a.stock_resale))


def c_calibrate(a):
    from . import calibrate
    try:
        if a.counts:
            orders, ads = calibrate.from_counts(a.counts)
        elif not a.orders:
            raise ValueError("give the Shopify order export, or --counts placed=40,delivered=22,average=850,ads=3200 for a store without one")
        else:
            orders, ads = calibrate.read_orders(a.orders, tax_included=not a.tax_on_top), calibrate.read_ads(a.ads) if a.ads else None
        if a.other_spend:
            ads = {**(ads or {"currency": None, "impressions": 0, "cpm": None, "spend": 0.0})}
            ads["spend"] = round(ads["spend"] + a.other_spend, 2)
        show({"orders": orders, "ads": ads, **calibrate.override(a.market.upper(), a.model, orders, ads, a.fx, a.goods, a.vat_registered)})
    except (ValueError, KeyError) as exc:
        raise SystemExit(f"calibrate: {exc}") from None


def c_shop(a):
    """A settlement or order file of a marketplace or a local builder: money per item and the next step."""
    from . import shop
    try:
        r = shop.main(a.file, a.costs, a.map, a.vat, a.decimal or "", a.dry, STATE)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"shop: {exc}") from None
    print(shop.owner_text(r, a.owner)) if a.owner else show({k: v for k, v in r.items() if k != "sha"})


def c_study(a):
    from . import studies
    only = {m.upper() for m in (a.markets or "").split(",") if m}
    if only and a.name != "feasibility":
        raise SystemExit("--markets works with feasibility only")
    print(studies.feasibility(only) if only else studies.STUDIES[a.name]())


def c_coverage(a):
    from . import coverage
    print(coverage.write())


_PRACTICE = None        # the made-up store, when PRACTICE=1


def _has_products() -> bool:
    """`init` leaves an empty products.toml: only one with a product in it says that a real store is run from here."""
    f = STATE / "products.toml"
    try:
        return f.exists() and bool(tomllib.loads(f.read_text(encoding="utf-8")).get("product"))
    except ValueError:
        return True


def _practice(what: str):
    """PRACTICE=1: the same commands on a made-up store. Its folder, clock and environment replace the real ones, so nothing real can be read or changed."""
    global STATE, _PRACTICE
    import os
    from .ops.practice import SHOP, Practice
    if os.environ["PRACTICE"] != "1":
        raise SystemExit("PRACTICE is either 1 or not set at all: `unset PRACTICE` for the real store")
    p = Practice(STATE / "practice")
    if p.w is None:
        raise SystemExit("PRACTICE=1 but there is no practice store yet: `python3 -m playbook ops practice new`")
    if what in ("stop", "pause-all") and (_has_products() or (STATE / "secrets.path").exists() or os.environ.get("SHOPIFY_SHOP", SHOP) != SHOP):
        raise SystemExit("PRACTICE=1 is set, so this would stop the made-up store only, and a real one is set up here. `unset PRACTICE`, then run it again: NOTHING IS STOPPED YET")
    for k in [k for k in os.environ if k.startswith(("SHOPIFY_", "META_", "TIKTOK_", "GOOGLE_", "OWNER_", "OTHER_", "ACCOUNT_", "STORE_", "AD_TAX", "PLATFORM_"))]:
        del os.environ[k]
    os.environ.update(x.split("=", 1) for x in (p.dir / "practice.env").read_text(encoding="utf-8").splitlines() if "=" in x and not x.startswith("#"))
    STATE, _PRACTICE = p.dir, p
    print(f"PRACTICE, made-up store, day {p.w['day']} ({p.clock():%Y-%m-%d}). Nothing real is read, paused or stopped.")


def _guard():
    from .ops.guard import Guard
    import os
    from .ops.practice import SHOP
    if _PRACTICE is None and os.environ.get("SHOPIFY_SHOP") == SHOP:
        raise SystemExit("this environment belongs to the practice store: set PRACTICE=1, or load the real store's variables")
    return Guard(STATE / "ops", clock=_PRACTICE.clock) if _PRACTICE else Guard(STATE / "ops")


def _money_rows(name: str) -> list[tuple]:
    try:
        return _money_table(name)
    except (OSError, ValueError, csv.Error) as exc:        # another encoding, a picture under this name
        raise SystemExit(f"state/{name} cannot be used: {exc!s:.160}. Save it as CSV UTF-8") from None


def _money_table(name: str) -> list[tuple]:
    """state/<name> with date,usd and maybe product, platform, orders: (day, product, USD, platform, orders or None). Stops with one clear line on anything unclear."""
    import csv
    import datetime as dt
    import math
    path, out = STATE / name, []
    if not path.exists():
        return out
    with open(path, encoding="utf-8-sig") as fh:
        rows = csv.DictReader(fh)
        if not {"date", "usd"} <= set(rows.fieldnames or []):
            raise SystemExit(f"state/{name} needs the columns date,usd: amounts in US dollars, converted before you write them")
        for n, r in enumerate(rows, 2):
            if None in r:
                raise SystemExit(f"state/{name} line {n} has more columns than the first line: {','.join(rows.fieldnames)}. A number without a column would be lost in silence")
            try:
                if not math.isfinite(float(r["usd"])):
                    raise ValueError
                out.append((dt.date.fromisoformat(r["date"].strip()), (r.get("product") or "").strip(), float(r["usd"]),
                            (r.get("platform") or "other").strip().lower(), int(r["orders"]) if (r.get("orders") or "").strip() else None))
            except (ValueError, AttributeError):
                raise SystemExit(f"state/{name} line {n}: date as 2026-12-30, usd as 1234.50 without a thousands comma or a currency sign, orders empty or a whole number") from None
    return out


def _repair(exc: BaseException) -> str:
    """Which file or setting of this machine an error is about, for the owner's line. "" = none is named."""
    import re
    m = re.search(r"(?:state|data)/[\w./-]+\.(?:csv|toml|txt|json)|\b(?:GOOGLE_ADS_KEY_FILE|OWNER_PUBLIC_KEY|AD_TAX|OTHER_ADS|STORE_STARTED_AT|PLATFORM_LIMITS_SET|[A-Z]+_TO_USD)\b", str(exc))
    return m[0] if m else ""


def _num(name: str, default: float, least: float = 0.0, most: float = float("inf")) -> float:
    """A number from the environment, or one clear line."""
    import os
    x = os.environ.get(name) or default
    try:
        if not least <= float(x) < most:
            raise ValueError
    except ValueError:
        raise SystemExit(f"{name}={x}: a number written as 0.14, from {least:g}" + (f" and under {most:g}" if most < float("inf") else "")) from None
    return float(x)


def _num_or(name: str, default: float) -> float:
    """The same for the emergency path: a typing error there must not end it."""
    try:
        return _num(name, default)
    except SystemExit:
        return default


def _ad_names() -> set[str]:
    import os
    return {x.strip() for x in os.environ.get("OTHER_ADS", "").split(",") if x.strip()}


def _clients() -> tuple:
    """(Meta or NoMeta, the other platforms) from the environment alone, before any file is read: whatever is damaged here, the stop switch keeps every ad platform it can reach. A missing token shows at the first call, and then that platform is named."""
    import os

    from .ops import google
    from .ops.live import NoMeta
    from .ops.meta import Meta
    from .ops.tiktok import TikTok
    e, names, wire, out = os.environ, _ad_names(), _wire(), []
    meta = Meta(e["META_AD_ACCOUNT_ID"], e.get("META_SYSTEM_USER_TOKEN", ""), clock=_clock(), **wire) if e.get("META_AD_ACCOUNT_ID") else NoMeta()
    odd = names - {"none", "no-ads", "csv", "tiktok", "google"}      # a typing error in OTHER_ADS: take what has keys
    if "tiktok" in names or (odd and e.get("TIKTOK_ADVERTISER_ID")):
        out.append(TikTok(e.get("TIKTOK_ADVERTISER_ID", ""), e.get("TIKTOK_ACCESS_TOKEN", ""), **wire))
    if "google" in names or (odd and e.get("GOOGLE_ADS_CUSTOMER_ID")):
        def token():
            try:
                key = json.loads(Path(e.get("GOOGLE_ADS_KEY_FILE", "")).read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise google.GoogleAdsError(f"GOOGLE_ADS_KEY_FILE cannot be read ({exc!r:.120})") from None
            return google.service_account_token(key, **({"transport": wire["transport"]} if wire else {}))
        out.append(google.GoogleAds(e.get("GOOGLE_ADS_CUSTOMER_ID", ""), token, e.get("GOOGLE_ADS_LOGIN_CUSTOMER_ID"), **wire))
    return meta, out


def _wire() -> dict:
    return {"transport": _PRACTICE.http, "sleep": lambda s: None} if _PRACTICE else {}


def _clock():
    import datetime as dt
    return _PRACTICE.clock if _PRACTICE else lambda: dt.datetime.now(dt.timezone.utc)


def _parts(mode: str = "write", clients: tuple | None = None) -> dict:
    """Environment and state files, checked. Opens nothing yet."""
    import math
    import os
    need = ["SHOPIFY_SHOP", "SHOPIFY_CLIENT_ID", "SHOPIFY_CLIENT_SECRET", "STORE_STARTED_AT"]
    if os.environ.get("OTHER_ADS", "none") == "none" or os.environ.get("META_AD_ACCOUNT_ID"):       # no Meta at all is fine when another platform is named
        need += ["META_AD_ACCOUNT_ID", "META_SYSTEM_USER_TOKEN"]
    if miss := [k for k in need if not os.environ.get(k)]:
        raise SystemExit(f"missing environment variables: {', '.join(miss)}. See docs/runbooks.md rb.secrets")
    if not (STATE / "products.toml").exists():
        raise SystemExit("state/products.toml is missing. See docs/runbooks.md rb.secrets")
    e = os.environ
    conf = _products()
    for pid, p in conf.get("product", {}).items():
        if not str(pid).isdigit() or not isinstance(p, dict):
            raise SystemExit(f"state/products.toml: [product.{pid}] must be the digits of the Shopify product id")
        if odd := [k for k in ("landed_cost", "breakeven_cpa", "median_cpa") if not isinstance(p.get(k), (int, float)) or not math.isfinite(p[k])]:
            raise SystemExit(f"state/products.toml, product {pid}: {', '.join(odd)} must be a number in USD")
    costs = [(d, x) for d, _, x, *_ in _money_rows("costs.csv")]
    names = _ad_names()
    if not names or names - {"none", "no-ads", "csv", "tiktok", "google"} or (names & {"none", "no-ads"} and len(names) > 1) or ("no-ads" in names and e.get("META_AD_ACCOUNT_ID")):
        raise SystemExit("OTHER_ADS=none if Meta is the only ad platform, no-ads if nothing is advertised anywhere. Else a list of tiktok (TIKTOK_ADVERTISER_ID, TIKTOK_ACCESS_TOKEN), google (GOOGLE_ADS_CUSTOMER_ID, GOOGLE_ADS_KEY_FILE) "
                         "and csv (every other platform, daily rows in state/other_ads.csv: date,usd,product,platform, and orders if you can count them by link or code), for example OTHER_ADS=tiktok,csv. "
                         "No Meta at all: leave META_AD_ACCOUNT_ID out. Without this their orders would be credited to Meta and budgets raised on false numbers")
    for name, keys in (("tiktok", ("TIKTOK_ADVERTISER_ID", "TIKTOK_ACCESS_TOKEN")), ("google", ("GOOGLE_ADS_CUSTOMER_ID", "GOOGLE_ADS_KEY_FILE"))):
        if name in names and not all(e.get(k) for k in keys):
            raise SystemExit(f"OTHER_ADS={name} needs {' and '.join(keys)}" + (", the path of the service account's JSON key" if name == "google" else ""))
    other = _money_rows("other_ads.csv") if "csv" in names else None
    meta, others = clients or _clients()
    if mode == "write" and "no-ads" not in names and e.get("PLATFORM_LIMITS_SET", "") != "yes":
        raise SystemExit("set a spending limit on the ad account and on the card first, then PLATFORM_LIMITS_SET=yes. The loop sees an overspend only after it happened")
    for x in ("ACCOUNT_TO_USD", *(f"{c.name.upper()}_TO_USD" for c in others)):
        _num(x, 1, 1e-9)
    return {"env": e, "conf": conf, "processed": _processed(), "costs": costs, "other": other,
            "wire": _wire(), "clock": _clock(), "meta": meta, "others": others, "tax": 1 + _num("AD_TAX", 0, most=1)}


def _products() -> dict:
    """state/products.toml, or one line that names the file."""
    f = STATE / "products.toml"
    try:
        d = tomllib.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        if not all(isinstance(d.get(k, {}), dict) for k in ("product", "store", "names", "manual")):
            raise ValueError("product, store, names and manual are blocks in [ ]")
        return d
    except (OSError, ValueError) as exc:
        raise SystemExit(f"state/products.toml cannot be used: {exc}") from None


def _processed() -> set[str]:
    try:
        return set((STATE / "processed.txt").read_text(encoding="utf-8").split()) if (STATE / "processed.txt").exists() else set()
    except (OSError, ValueError) as exc:
        raise SystemExit(f"state/processed.txt cannot be used: {exc}") from None


def _waits_for_a_reason(processed: set[str], day) -> set[str]:
    """Orders that hand-off holds or has in its file: the daily run does not call them forgotten."""
    from .ops import handoff
    folder = STATE / "handoff"
    return set(handoff.held_now(folder, day)) | handoff.in_fresh_file(folder, processed, day) | _HELD


_HELD: set[str] = set()     # what the hand-off of this very command sorted, so that `ops day dry` knows it without writing


def _caps_differ(g) -> list[str]:
    """The owner's numbers in state/intake.toml against the ones the guard holds: a cap that was never copied protects nobody."""
    f = STATE / "intake.toml"
    if _PRACTICE and not f.exists():        # the rehearsal runs on the real policy file
        f = STATE.parent / "intake.toml"
    try:
        d = tomllib.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except (OSError, ValueError):
        return ["state/intake.toml cannot be read, so its limits could not be compared with data/ops/policy.toml"]
    caps, out = g.policy["caps_usd"], []
    for mine, theirs in (("total_loss_limit_usd", "total_loss_limit"), ("monthly_loss_limit_usd", "month_loss_limit"), ("ads_per_day_usd", "ads_per_day")):
        if isinstance(d.get(mine), (int, float)) and abs(d[mine] - caps[theirs]) > 0.01:
            out.append(f"the owner said {mine} = {d[mine]} in state/intake.toml, data/ops/policy.toml holds {theirs} = {caps[theirs]}, and only that one counts: show the owner both, then make them equal (rb.intake step 6)")
    return out


def _promises(today, shop) -> list[str]:
    """Promises due today that the store does not show as kept, each with what the store shows now. shop: a function, called only when something is due."""
    from .ops import desk
    out, seen = [], {}
    for r in desk.open_promises(STATE / "desk", today):
        name = r["order"]
        if name not in seen:
            try:
                seen[name] = shop().find_order(name)
            except Exception:       # unknown: it stays on the list
                seen[name] = None
        if not (seen[name] and desk.kept(r["what"], seen[name])):
            out.append(f"{r['due']} {name}: {r['what']}" + (f" [the store: {desk.state(seen[name])}]" if seen[name] else " [the store was not read: look at the order first]"))
    return out


def _open(p: dict):
    """The store and the ad platforms as one world. Raises when a token or a currency is wrong."""
    from .ops import handoff
    from .ops.live import LiveWorld
    from .ops.shopify import Shopify
    e, conf, tax = p["env"], p["conf"], p["tax"]
    shop = Shopify(e["SHOPIFY_SHOP"], e["SHOPIFY_CLIENT_ID"], e["SHOPIFY_CLIENT_SECRET"], **p["wire"])
    paid_in = []
    for c in p["others"]:
        if (cur := c.currency()) != "USD" and not e.get(f"{c.name.upper()}_TO_USD"):
            raise SystemExit(f"{c.name.upper()}_TO_USD: the {c.name} account runs in {cur}: set {c.name.upper()}_TO_USD, the USD value of one unit")
        paid_in.append((c, float(e.get(f"{c.name.upper()}_TO_USD") or 1) * tax))
    shop.token()
    store = dict(conf.get("store", {}))
    if store.get("count_test_orders") and not shop.info()["plan"]["partnerDevelopment"]:
        raise SystemExit("state/products.toml: [store] count_test_orders is for a development store only: in a real store test orders are not sales")
    world = LiveWorld(shop, p["meta"], conf.get("product", {}), p["processed"], e["STORE_STARTED_AT"], float(e["ACCOUNT_TO_USD"]) if e.get("ACCOUNT_TO_USD") else None,
                      p["costs"], "read_all_orders" in shop.scopes, conf.get("manual"), p["other"], paid_in, store, p["clock"], _waits_for_a_reason(p["processed"], p["clock"]().date()), handoff.damaged(STATE / "handoff"))
    world.fx *= tax         # all money in the loop includes the tax the platform adds
    return world


def _guard_to_stop():
    """(guard, what is broken). The stop switch works without the policy file and without a readable key."""
    from .ops.guard import STOP_ONLY, Guard
    try:
        return _guard(), ""
    except Exception as exc:
        what = "OWNER_PUBLIC_KEY" if "OWNER_PUBLIC_KEY" in str(exc) else "data/ops/policy.toml"
        return Guard(STATE / "ops", key=b"", policy=STOP_ONLY, public_key="", clock=_clock()), f"{what} cannot be used: {exc!s:.200}"


def _last_run() -> dict:
    """What the last live run wrote. Anything else than that counts as nothing."""
    try:
        d = json.loads((STATE / "ops" / "last.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _judge(mode: str):
    """(report, world or None). The ad platforms come first and from the environment alone: whatever file, number or key is damaged, the spend is still watched, a PAUSE ALL is still carried out, and a second blind run pauses everything."""
    import datetime as dt
    import os

    from .ops import loop
    from .ops.live import LiveWorld, NoMeta, pause_reachable
    lang, dry = os.environ.get("OWNER_LANG", "ar-EG"), mode != "write"
    (guard, broken), clients = _guard_to_stop(), _clients()

    class Half:
        """What is left without the store: the ad platforms."""
        def emergency(self):
            return pause_reachable(clients[0], *clients[1])

        def spend_only(self):
            w, tax = LiveWorld.__new__(LiveWorld), 1 + _num_or("AD_TAX", 0)
            try:
                w.other = _money_rows("other_ads.csv") if "csv" in _ad_names() else None
            except SystemExit:
                w.other = None
            w.meta, w.zone, w.clock = clients[0], dt.timezone.utc, _clock()
            w.fx, w.platforms = _num_or("ACCOUNT_TO_USD", 1) * tax, [(c, _num_or(f"{c.name.upper()}_TO_USD", 1) * tax) for c in clients[1]]
            return w.spend_only()
    try:
        if broken:
            raise SystemExit(broken)
        p = _parts(mode, clients)
        world = _open(p)
    except (Exception, SystemExit) as exc:      # an expired token, a comma in a number, a key file that is gone: said, and what can be stopped is still stopped
        if str(exc).startswith("missing environment") and isinstance(clients[0], NoMeta) and not clients[1]:
            raise       # nothing is set up here at all
        return loop.blind(guard, loop.Report(dry_run=dry), str(exc) if isinstance(exc, SystemExit) else repr(exc), Half(), dry_run=dry, file=_repair(exc) if isinstance(exc, SystemExit) else ""), None
    if mode == "read":
        return None, world
    last, prices = _last_run(), {k: v["approved_price"] for k, v in p["conf"].get("product", {}).items() if "approved_price" in v}
    before = last.get("budgets")
    before = {k: float(v) for k, v in before.items() if isinstance(v, (int, float))} if isinstance(before, dict) else None
    rep = loop.run(world, guard, prices, dry_run=dry, before=before, lang=lang, last=last)
    _by_hand_over(guard, lambda since: world._elsewhere(since, guard.clock().date()), rep, world, not dry, lang)
    rep.names |= {f"ad:{k}": str(v) for k, v in p["conf"].get("names", {}).items()}
    if rep.numbers and not dry:     # a dry run looks, and writes nothing
        def note():
            tmp = STATE / "ops" / "last.json.tmp"
            tmp.write_text(json.dumps({**rep.numbers, "ads_running": rep.running}), encoding="utf-8")
            os.replace(tmp, STATE / "ops" / "last.json")
        loop.safely(rep, note, "write state/ops/last.json")
    return rep, world


def _connect(what: str, where: str | None):
    """new: the secrets file. check: a read-only look at every platform, exit code 1 while something stops the first day. tiktok: the owner trades TikTok's code for a token."""
    import os
    import time

    from .ops import connect
    from .ops.shopify import Shopify, http
    if what in ("new", "tiktok") and _PRACTICE:
        raise SystemExit("PRACTICE=1 is set, and this is about real accounts: `unset PRACTICE`")
    if what == "new":
        return print(connect.create(STATE, ROOT, where))
    if what == "tiktok":
        if not sys.stdin.isatty():
            raise SystemExit("the owner runs this in a terminal: the address holds a code that opens the ad account, so it goes into no chat")
        return print(connect.tiktok_token(STATE, os.environ, http, input("Paste the whole address TikTok sent you to: ")))
    if what != "check":
        raise SystemExit("ops connect new [path] | check | tiktok")
    e, (meta, others) = os.environ, _clients()
    client = lambda: Shopify(e["SHOPIFY_SHOP"], e["SHOPIFY_CLIENT_ID"], e["SHOPIFY_CLIENT_SECRET"], **(_wire() or {"sleep": quick}))      # noqa: E731
    quick = lambda s: time.sleep(min(s, 1))        # a look must not wait minutes for a platform that is down  # noqa: E731
    for c in (meta, *others):
        if hasattr(c, "sleep") and not _PRACTICE:
            c.sleep = quick
    k = connect.check(e, STATE, ROOT, _products().get("product", {}), client, meta, others, _clock()())
    print(k.text())
    return 1 if k.stops else 0


def _live(mode: str):
    """read: print what the platforms say. dry: decide, touch nothing. write: act inside data/ops/policy.toml."""
    import os

    from .ops import loop
    if mode not in ("read", "dry", "write"):
        raise SystemExit("ops live read | dry | write")
    rep, world = _judge(mode)
    if rep is None:
        return show(json.loads(json.dumps(world.read(), default=lambda x: getattr(x, "__dict__", str(x)))))
    text, notes = _text(rep, world)
    print(text, *notes, sep="\n")
    return 1 if world is None else 0


def _text(rep, world, more: list[str] = ()) -> tuple[str, list[str]]:
    """(the owner's message, lines for the model). What was done is said, whatever else here cannot be read."""
    from .ops import loop
    guard, lang, money = _guard_to_stop()[0], os.environ.get("OWNER_LANG", "ar-EG"), None
    cur, _, rate = os.environ.get("OWNER_CURRENCY", "").partition(":")
    try:
        money = (cur, float(rate)) if rate and 0 < float(rate) < float("inf") else None
        odd = bool(cur) and not money
    except ValueError:
        odd = True
    if odd:
        rep.notes.append(f"OWNER_CURRENCY={os.environ['OWNER_CURRENCY']}: write it as SAR:3.75. The message shows USD only")
    notes = [*(f"(refused) {x}" for x in rep.refused), *(f"(note) {x}" for x in rep.notes)]
    if world is not None:
        for what, get in (("state/intake.toml", lambda: [f"(note) {x}" for x in _caps_differ(guard)]), ("state/desk/promises.csv", lambda: [f"(customer) promised, due {x}" for x in _promises(guard.clock().date(), lambda: world.shop)])):
            try:
                notes += get()
            except Exception as exc:
                notes.append(f"(note) {what} cannot be read, repair it: {exc!s:.200}")
    try:
        left = (dt.date.fromisoformat((os.environ.get("META_TOKEN_ENDS") or "never").replace("never", "9999-12-31")) - _clock()().date()).days
        notes += [f"(note) the Meta token ends in {left} days: a new one now (rb.token), or the ads go unwatched"] if left <= 10 else []
    except ValueError:
        notes.append("(note) META_TOKEN_ENDS: write the day as 2027-03-01")
    if rep.dry_run and rep.asks:
        notes.append("(note) dry run: nothing was written, so there is no request to sign yet. `ops live write` makes it")
    todo = any(x.startswith("(customer) promised") or "cannot be read, repair it" in x for x in notes)       # the model's, and still no day on which nothing waits
    return loop.owner_text(rep, lang, None, money, more, todo), notes


def _plain(exc: Exception) -> str:
    """One line for a person instead of a class name."""
    from .ops.google import GoogleAdsError
    from .ops.meta import MetaError
    from .ops.shopify import ShopifyError
    from .ops.tiktok import TikTokError
    name = {ShopifyError: "Shopify", MetaError: "Meta", GoogleAdsError: "Google", TikTokError: "TikTok"}.get(type(exc))
    if ident := getattr(exc, "open_write", None):       # it was sent, and no answer came back
        return f"{name or 'the platform'}: {exc!s:.300}. NOBODY KNOWS WHETHER IT HAPPENED: look there first, then `ops resolve {ident},happened` or `ops resolve {ident},not-happened`. Until then the same step is refused, and doing it by hand could do it twice"
    return f"{name} does not answer as it should: {exc!s:.300}. Nothing was changed there by this step. A refused token: rb.token" if name else f"{exc!r:.300}"


def _day(mode: str):
    """The whole day in one command, for a person's model or a scheduler: ads and money, new orders to who ships, promises. One part failing never hides the others.
    First what the owner gets, then what is for the model. Exit code 1: something failed, read it."""
    import contextlib
    import io
    import os

    from .ops.words import for_owner
    if mode not in ("dry", "write"):
        raise SystemExit("ops day dry | write")
    lang, bad, mine, more = os.environ.get("OWNER_LANG", "ar-EG"), 0, [], []
    # What is in a file or held for a reason is no problem of the ads and must not hold back a raise: the orders are sorted first, and nothing is written.
    # Then the ads are judged, and only then the file is written: goods of a product that this very run takes off sale as a bad batch stay here.
    with contextlib.suppress(Exception, SystemExit):
        _sorted_orders(_guard(), {})
    rep = world = None
    try:
        rep, world = _judge(mode)
        bad |= world is None
    except (Exception, SystemExit) as exc:
        mine.append(f"(ads and money{'' if isinstance(exc, SystemExit) else ' FAILED'}: {exc if isinstance(exc, SystemExit) else _plain(exc)})")
        more.append(for_owner(lang, ar="فحص الإعلانات ماتعملش النهارده: محتاج بصة منك على حساب الإعلانات دلوقتي.", en="The ads were not checked today: please look at the ad account now.", de="Die Anzeigen wurden heute nicht geprüft: Bitte schauen Sie jetzt ins Werbekonto.", tr="Reklamlar bugün kontrol edilemedi: lütfen reklam hesabına şimdi bakın."))
        bad = 1
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            more += _handoff(mode == "dry", rep.hold if rep else {})
    except (Exception, SystemExit) as exc:        # nobody may be at the screen: said, and the owner hears that paid orders wait
        out.write(f"\n(orders to who ships{'' if isinstance(exc, SystemExit) else ' FAILED'}: {exc if isinstance(exc, SystemExit) else _plain(exc)})")
        more += getattr(exc, "owner", None) or [for_owner(lang, ar="الأوردرات الجديدة ماراحتش للمورد النهارده، لأن قرايتها من المتجر فشلت. اللي دفعوا مستنيين لحد ما ده يتصلح.", en="New orders did not go to the supplier today, because they could not be read. People who paid wait until that is repaired.",
                                                          de="Neue Bestellungen sind heute nicht zum Lieferanten gegangen, weil sie sich nicht lesen ließen. Wer bezahlt hat, wartet, bis das behoben ist.", tr="Yeni siparişler okunamadığı için bugün tedarikçiye gitmedi. Ödeme yapanlar bu giderilene kadar bekliyor.")]
        bad = 1
    owner = "\n".join(more)
    if rep:
        owner, notes = _text(rep, world, more)
        mine += notes
    print("--- to the owner" + (" (dry run: not to be sent)" if mode == "dry" else ""), *owner.splitlines(), "", "--- for you", *mine, *out.getvalue().strip().splitlines(), sep="\n")
    print("Still by hand: customer mail (`rb.support`), notices of the platforms, money that should have arrived at the bank or from the courier, parcels with a number and no scan for 3 days, a test checkout once a week.")
    return int(bad)


def _shop():
    """The store alone, for steps that touch no ads: a broken ad token must not keep a parcel number from a customer."""
    import os

    from .ops.shopify import Shopify
    if miss := [k for k in ("SHOPIFY_SHOP", "SHOPIFY_CLIENT_ID", "SHOPIFY_CLIENT_SECRET") if not os.environ.get(k)]:
        raise SystemExit(f"missing environment variables: {', '.join(miss)}. See docs/runbooks.md rb.secrets")
    e = os.environ
    shop = Shopify(e["SHOPIFY_SHOP"], e["SHOPIFY_CLIENT_ID"], e["SHOPIFY_CLIENT_SECRET"], **({"transport": _PRACTICE.http, "sleep": lambda s: None} if _PRACTICE else {}))
    shop.token()
    return shop


def _launch(file: str | None, step: str, dry: bool):
    import os

    from .ops import loop
    from .ops.guard import Refused
    from .ops.launch import STEPS, Launch
    if not file or step not in STEPS:
        raise SystemExit(f"ops launch <file> {' | '.join(STEPS)}. The file is a copy of data/launch.example.toml")
    if not Path(file).is_file():
        raise SystemExit(f"{file} is not there. Copy data/launch.example.toml to state/launch/<id>.toml")
    g = _guard()
    try:
        x = Launch(Path(file), g.clock().date(), os.environ.get("SHOPIFY_SHOP", ""), os.environ.get("OWNER_LANG", "ar-EG"))
    except tomllib.TOMLDecodeError as exc:
        raise SystemExit(f"{file} is not valid TOML: {exc}") from None
    bad, say = x.problems(g.policy["caps_usd"], g.policy["platform"]["overspend_factor"])
    if step == "check" or bad:
        print(*(f"STOPS IT: {b}" for b in bad), *(f"note: {s}" for s in say), sep="\n")
        if x.made:
            print("made so far: " + json.dumps(x.made))
        if not bad:
            print("nothing in the file stands against a launch. Next: draft, publish, ads, start")
        return 1 if bad else 0
    try:
        if step == "draft":
            out = x.draft(_shop(), g, STATE / "products.toml", dry)
        elif step == "publish":
            out = x.publish(_shop(), g, dry)
        else:
            p = _parts("write" if step == "start" and not dry else "read")
            if not x.d.get("ads") or not p["env"].get("META_AD_ACCOUNT_ID"):
                raise SystemExit("no [ads] in the file, or no META_AD_ACCOUNT_ID: this step works on Meta only. Google Shopping: rb.google")
            world = _open(p)
            if step == "ads":
                out = x.ads(world.shop, world.meta, g, world.fx, dry)
            else:
                snap = world.read()
                mine = next((a for a in snap.ads if a.id == x.made.get("adset")), None)
                out = x.start(world.shop, world.meta, g, loop.numbers(snap), p["conf"].get("product", {}), mine.spend_total if mine else 0.0, mine.orders_total if mine else 0, world.fx, dry)
    except Refused as exc:
        if "needs the owner" not in str(exc):
            raise
        return _waits(g, str(exc).rsplit(" ", 1)[-1])
    print(out)
    return 0


def _sorted_orders(g, hold: dict):
    """(open orders sorted, files nobody confirmed, orders of theirs that may not leave any more). hold: products whose goods wait, from the run of this moment; the ones taken off sale for such a reason earlier are added here."""
    from .ops import handoff
    from .ops.live import ON_SALE
    conf, folder, done, shop = _products(), STATE / "handoff", _processed(), _shop()
    eco, wait = conf.get("product", {}), dict(hold)
    for pid in eco:
        why = g.last_reason("unpublish_product", f"product:{pid}")
        kind = "batch" if "refund rate" in why else "price" if "nobody approved" in why else ""
        if kind and pid not in wait and (p := shop.product(f"gid://shopify/Product/{pid}")) and p["status"] not in ON_SALE:       # back on sale is the owner's signature that it is repaired
            wait[pid] = kind
    s = handoff.sort(shop, eco, conf.get("store", {}), done, g.policy["caps_usd"]["supplier_per_day"], handoff.today(g), wait, handoff.marks(folder), g.clock().date(), handoff.gone_out(g))
    old, back = handoff.waiting(folder, done), {}
    for f in old:
        with contextlib.suppress(Refused, OSError):
            if found := handoff.gone(shop, handoff.orders_in(f) - done, s):
                back[f] = found
    _HELD.clear()
    _HELD.update({r["order"] for r in s.rows} | {name for _, name, _ in s.held})
    return s, old, back


def _handoff(dry: bool, hold: dict | None = None) -> list[str]:
    """New paid orders into one file for who ships them. Suspicious ones stay out and are named. Returns the lines for the owner, in their language."""
    from .ops import handoff
    from .ops.words import best, for_owner, many, sales
    g, folder, lang, owner = _guard(), STATE / "handoff", os.environ.get("OWNER_LANG", "ar-EG"), []
    with contextlib.nullcontext() if dry else g.lock("handoff.lock"):       # two runs at once would write the same orders twice
        s, old, back = _sorted_orders(g, hold or {})
        n, day, cap, cost = len({r["order"] for r in s.rows}), g.clock().date(), g.policy["caps_usd"]["supplier_per_day"], s.cost
        in_file = {i: f for f, found in back.items() for i in found}
        if not dry:
            handoff.keep_held(folder, s.lines(), day)
        if g.stopped:
            print(f"note: everything is stopped ({g.stopped[:120]}). People who paid still get their goods, unless the reason is the goods, the price or fraud")
        for f, found in back.items():       # first: these goods may leave at any moment
            print(f"TAKE OUT of {f} before it goes to the supplier: " + "; ".join(f"{i} ({why})" for i, why in found.items()) + ". The supplier has the file already: cancel these there in writing today")
        print(f"{n} orders ready, goods about {cost:.2f} USD")
        for i, name, why in s.held:
            next_ = [f"take it out of {in_file[i]}, or cancel it at the supplier"] if i in in_file else list(dict.fromkeys(filter(None, map(handoff.advice, why))))
            print(f"look first: {name}: {'; '.join(why)}" + (f". Next: {'. And: '.join(next_)}" if next_ else ""))
        for name in s.changed:
            print(f"changed after the hand-over: {name}. Pieces or address are not what the supplier has: tell them in writing today. The order is not sent a second time, and this line ends with the parcel number")
        if s.over:
            k, sum_ = len(s.over), sum(s.over.values())
            never = any(x > cap for x in s.over.values())
            owner.append(for_owner(lang, ar=f"محتاج منك: {sales(k)} {many(k, 'مدفوع وواقف', 'مدفوعين وواقفين', 'مدفوعة وواقفة', 'مدفوع وواقف', count=False)} عشان البضاعة ({sum_:.2f} دولار) فوق حد بضاعة اليوم ({cap:.0f} دولار). " + ("فيهم اللي مش هيطلع خالص غير لو رفعت الحد." if never else "ترفع الحد، أو يطلعوا على أيام."),
                                   en=f"For you: {k} paid order{'s wait' if k > 1 else ' waits'}, because the goods ({sum_:.2f} USD) are over your limit of {cap:.0f} USD a day. " + ("With this limit not all of them can ever leave: raise it, or give the money back." if never else "Raise the limit, or they leave over the next days."),
                                   de=f"Für Sie: {best(k)}, schon bezahlt, {'warten' if k > 1 else 'wartet'}, weil die Ware ({sum_:.2f} USD) über Ihrem Tageslimit von {cap:.0f} USD liegt. " + ("Mit diesem Limit geht mindestens eine davon nie raus: Limit erhöhen oder Geld zurückgeben." if never else "Limit erhöhen, oder sie gehen an den nächsten Tagen raus."),
                                   tr=f"Sizden: ödenmiş {k} sipariş bekliyor, çünkü mal bedeli ({sum_:.2f} USD) günlük {cap:.0f} USD sınırınızın üzerinde. " + ("Bu sınırla bazıları hiç gönderilemez: sınırı yükseltin ya da parayı iade edin." if never else "Sınırı yükseltin, yoksa sonraki günlere kalırlar.")))
        if s.old:
            k, names = len(s.old), ", ".join(s.old[:8])
            owner.append(for_owner(lang, ar=f"{sales(k)} {many(k, 'مدفوع ومستني', 'مدفوعين ومستنيين', 'مدفوعة ومستنية', 'مدفوع ومستني', count=False)} قرار من أكتر من المدة اللي وعدنا بيها ({names}): محتاجين قرار النهارده.", en=f"{k} paid order{'s have' if k > 1 else ' has'} waited for a decision longer than the promised dispatch time ({names}): decide today.",
                                   de=f"{best(k)}, schon bezahlt, {'warten' if k > 1 else 'wartet'} länger als die versprochene Versandzeit auf eine Entscheidung ({names}): bitte heute entscheiden.", tr=f"Ödenmiş {k} sipariş, söz verilen gönderim süresinden uzun süredir karar bekliyor ({names}): bugün karar verin."))
        if old:
            since = Path(old[0]).name[:10]
            owner.append(for_owner(lang, ar=f"ملف أوردرات {since} لسه محدش أكد إنه وصل للمورد: المورد استلمه؟" + (" لحد الرد مفيش أوردرات جديدة بتطلع." if n else ""), en=f"Nobody has confirmed that the supplier has the order file of {since}: did they get it?" + (" Until then no new order leaves." if n else ""),
                                   de=f"Niemand hat bestätigt, dass der Lieferant die Bestelldatei vom {since} hat: Ist sie angekommen?" + (" Bis dahin geht keine neue Bestellung raus." if n else ""), tr=f"{since} tarihli sipariş dosyasının tedarikçiye ulaştığını kimse onaylamadı: aldılar mı?" + (" O zamana kadar yeni sipariş çıkmıyor." if n else "")))
        if n and old:
            exc = SystemExit(f"NOT WRITTEN. {', '.join(old)} was written before and nobody said that the supplier has it. It has it: `ops handed {old[0]}`. Nobody has it: delete the file. Then run this again, or the same orders go out twice")
            exc.owner = owner
            raise exc
        if old:
            print(f"not confirmed yet: {', '.join(old)}. The supplier has it: `ops handed <file>`")
        if dry:
            return owner
        handoff.tidy(folder, g.clock(), _processed())
        if n:
            out = handoff.write(s.rows, folder, g.clock(), cost, s.marks)
            print(f"written: {out}. Next: 1. the file to who ships, with every column read as text (a spreadsheet eats the zero of a postcode). It holds addresses: to nobody else. 2. `ops handed {out}` at once. 3. the owner pays the supplier: that line is in the owner's part")
            owner.insert(0, for_owner(lang, ar=f"محتاج منك: تدفع للمورد بضاعة {sales(n)}، حوالي {cost:.2f} دولار.", en=f"For you: pay the supplier for the goods of {n} order{'s' * (n > 1)}, about {cost:.2f} USD.",
                                      de=f"Für Sie: Bitte bezahlen Sie beim Lieferanten die Ware für {best(n)}, etwa {cost:.2f} USD.", tr=f"Sizden: {n} siparişin malı için tedarikçiye yaklaşık {cost:.2f} USD ödeme."))
    return owner


def _handed(file: str | None, dry: bool, anyway: bool):
    from .ops import handoff
    if not file or not Path(file).is_file():
        raise SystemExit("ops handed <the file that `ops handoff` wrote>, after the supplier has it")
    f, back = Path(file), {}
    if not anyway:
        try:
            shop = _shop()
            back = handoff.gone(shop, handoff.orders_in(f) - _processed())
        except Refused:
            raise
        except (Exception, SystemExit) as exc:      # the supplier has it whether the store answers or not
            print(f"NOT CHECKED against the store ({_plain(exc)[:160]}): look there for a refund or a cancellation of these orders")
    print(f"{handoff.handed(f, STATE / 'processed.txt', _guard(), dry, back)} orders {'would be' if dry else ''} noted as handed over".replace("  ", " "))


def _refund(what: str | None, why: str | None, dry: bool):
    """Needs the store alone: money that is owed waits for no ad token."""
    from .ops import handoff
    order, _, amount = (what or "").partition(",")
    if not order or not amount or not why:
        raise SystemExit('ops refund <Shopify order id>,<all or amount in the store\'s currency> "<why, in the owner\'s language>"')
    g, there = _guard(), _processed()
    for f in handoff.files(STATE / "handoff"):
        with contextlib.suppress(Refused, OSError):
            there |= handoff.orders_in(f)
    try:
        print(handoff.refund(_shop(), g, order, amount, why, os.environ.get("OWNER_LANG", "ar-EG"), dry, there))
    except Refused as exc:
        if "needs the owner" not in str(exc):
            raise
        for x in getattr(exc, "__notes__", []):
            print(f"FIRST: {x}")
        return _waits(g, str(exc).rsplit(" ", 1)[-1])
    return 0


def _answer(a):
    """One customer question. Prints the facts and the macros that are true today, or one macro filled in. Sends nothing."""
    from .ops import desk, handoff
    f = STATE / "desk.toml"
    try:
        conf = tomllib.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except (OSError, ValueError) as exc:
        raise SystemExit(f"state/desk.toml cannot be used: {exc}. Repair it before you answer: every date and address in a text comes from it") from None
    folder, today = STATE / "desk", _guard().clock().astimezone(desk.zone(conf.get("time_zone", "UTC"))).date()
    if a.sent and a.sent != "today":
        today = dt.date.fromisoformat(a.sent)       # the dates in the text were counted from that day
    if a.arg == "due":
        late = _promises(today, _shop)
        return print(*(late or ["no promise to a customer is due"]), sep="\n")
    who, _, sender = (a.arg or "").partition(",")
    if who == "done" and sender:
        return print(f"{desk.done(folder, sender, today)} promises closed for {sender}")
    if not who or not sender:
        raise SystemExit("ops answer <order number>,<the address or phone the message came from> [macro] [--set slot=text] [--sent] | ops answer due | ops answer done,<order number>")
    o = _shop().find_order(who, lambda o: desk.same_person(o, sender))
    if not o:       # for you, not for the writer: the text below stays the same for both
        print(f"for you only: the store has no single order `{who}`. Write the number as the store does, with its zeros or prefix, and try again before you answer")
    if not o or not desk.same_person(o, sender):        # the same words for both: a stranger must not learn which orders exist
        text, open_, _ = desk.fill("other_address", desk.NOBODY, desk.facts(desk.NOBODY, conf, today), conf, desk.language({"customerLocale": None}, a.lang), {})
        print(("STOP: this order was placed from another address. " if o else "STOP: no such order. ") + "Tell the writer nothing about an order, not even that it exists. Answer in their language (--lang en, de, fr, nl, ro, tr, ar-EG or ar-SA):\n", text, *(f"open: {{{{{x}}}}} is missing in state/desk.toml" for x in open_), sep="\n")
        return 1
    given = dict(x.partition("=")[::2] for x in a.set or [])
    facts, lang = desk.facts(o, conf, today, _processed(), handoff.held_now(STATE / "handoff", today)), desk.language(o, a.lang)
    facts["supplier_said"] = given.pop("supplier", None) == "not-sent"
    if not a.more:
        fits = {k: desk.why_not(k, facts) for k in desk.keys(lang)}
        print(json.dumps({k: str(v) if isinstance(v, dt.date) else {x: str(y) for x, y in v.items()} if isinstance(v, dict) else v for k, v in facts.items()}, ensure_ascii=False, indent=1))
        if missing := sorted(set(desk.PUBLISHED.values()) - set(conf)):
            print(f"state/desk.toml lacks {', '.join(missing)}: the dates above rest on a built-in guess, and a text that promises one says NOT READY")
        return print("true today: " + ", ".join(k for k, v in fits.items() if not v and k != "other_address"), *(f"before {k}: {n[1]}: --set {n[0]}=yes" for k, v in fits.items() if not v and (n := desk.needs(k, facts))), *(f"not {k}: {v}" for k, v in fits.items() if v), f"language: {lang}", sep="\n")
    if a.more not in desk.keys(lang):
        raise SystemExit(f"no macro `{a.more}`: {', '.join(desk.keys(lang))}")
    why = desk.why_not(a.more, facts)
    known = given.pop("known", None) == "yes" and a.more in ("late_before_shipping", "address_missing") and not facts["shipped"] and not str(why).startswith("held") and (not facts["with_supplier"] or facts["supplier_said"])
    if why and not known and a.more != "review_reply_negative":
        raise SystemExit(f"`{a.more}` does not fit {facts['order']}: {why}")
    if (first := desk.needs(a.more, facts)) and given.pop(first[0], None) != "yes":
        raise SystemExit(f"NOT READY: {first[1]}. When that is so: --set {first[0]}=yes")
    text, open_, promises = desk.fill(a.more, o, facts, conf, lang, given)
    if open_:
        print(text)
        raise SystemExit("NOT READY: " + ", ".join(open_) + ". What you know: --set slot=text. What belongs to the store: state/desk.toml. Never guess one")
    if a.sent:
        for day, what in promises:
            if a.more == "address_missing" and not facts.get("address_lacks"):
                what += desk.COURIER
            desk.keep(folder, day, facts["order"], what)
    print(text)
    if promises:
        print(f"\n({'kept' if a.sent else f'after it went out run this again with --sent {today}, so that this is kept'}: " + "; ".join(f"{day} {what}" for day, what in promises) + ")")
    return 0


def _on_sale(what: str, arg: str | None, dry: bool = False):
    """Put the approved price back into the store, a product back on sale (both signed), or take one off sale (allowed alone, during a stop too). None takes a number that is not in state/products.toml."""
    from .ops.guard import Action
    from .ops.live import approved
    from .ops.words import for_owner
    lang, g, gid = os.environ.get("OWNER_LANG", "ar-EG"), _guard(), f"gid://shopify/Product/{arg}"
    if what == "unpublish":     # needs no file: taking a product off sale is protection
        if not (arg or "").isdigit():
            raise SystemExit("ops unpublish <product id>: the digits of the Shopify id")
        e = {}
    else:
        e = _products().get("product", {}).get(arg or "")
        if e is None or not (e.get("approved_price") or e.get("approved_prices")):
            raise SystemExit(f"ops {what} <product id>: the digits of a block in state/products.toml that has approved_price or approved_prices")
    shop = _shop()
    p = shop.product(gid)
    if not p:
        raise SystemExit(f"the store has no product {arg}")
    nodes = p["variants"]["nodes"]
    many = len(nodes) > 1
    shown = lambda prices: ", ".join(f"{v['title']} {prices[v['id']]:.2f}" for v in nodes) if len(set(prices.values())) > 1 else f"{next(iter(prices.values())):.2f}"       # noqa: E731
    now, want = {v["id"]: float(v["price"]) for v in nodes}, {v["id"]: approved(e, v.get("title")) for v in nodes}
    right = all(abs(now[i] - want[i]) < 0.005 for i in now)
    try:
        if what == "unpublish":
            if p["status"] not in ("ACTIVE", "UNLISTED"):
                return print(f"{p['title']} is off sale already")
            if dry:
                return print(f"would take {p['title']} off sale: no signature needed")
            g.execute(Action("unpublish_product", f"product:{arg}", {}, 0, for_owner(lang, ar="اتشال من البيع بأمر", en="taken off sale by command", de="per Befehl aus dem Verkauf genommen", tr="komutla satıştan kaldırıldı"), "publish_product"),
                      lambda _: shop.set_status(gid, "DRAFT"), lambda: shop.product(gid)["status"] == "DRAFT", dry_run=False)
            return print(f"{p['title']} is off sale. The next `ops live write` pauses an ad that still leads to it. Orders already in are shipped or refunded. Back: `ops publish {arg}`, signed")
        if p["variants"]["pageInfo"]["hasNextPage"]:
            raise SystemExit("it has more than 100 variants: a person does this in the admin")
        if many and not e.get("approved_prices") and len(set(now.values())) > 1:
            block = ", ".join(f"{json.dumps(v['title'], ensure_ascii=False)} = {max(now[v['id']], want[v['id']])}" for v in nodes)      # a price under the approved one is the trouble, never the proposal
            raise SystemExit(f"its variants stand at {shown(now)} and state/products.toml holds one price for all. Write approved_prices = {{ {block} }} with the prices the owner approved, then run this again")
        if what == "price":
            if right:
                return print(f"{p['title']} costs {shown(want)} already")
            if dry:
                return print(f"would ask the owner to sign: {p['title']}, {shown(now)} -> {shown(want)}")
            g.execute(Action("change_price", f"product:{arg}", {"title": p["title"], "price": f"{shown(now)} -> {shown(want)}"}, 0,
                             for_owner(lang, ar=f"السعر في المتجر {shown(now)} ويرجع للسعر المتفق عليه {shown(want)}", en=f"the store says {shown(now)}, back to the approved {shown(want)}", de=f"Im Shop stehen {shown(now)}, freigegeben sind {shown(want)}", tr=f"mağazada {shown(now)} yazıyor, onaylanan fiyat {shown(want)}"),
                             for_owner(lang, ar=f"مش محتاج: {shown(want)} هو السعر المتفق عليه", en=f"not needed: {shown(want)} is the approved price", de=f"nicht nötig: {shown(want)} ist der freigegebene Preis", tr=f"gerek yok: onaylanan fiyat {shown(want)}")),
                      lambda _: shop.set_prices(gid, {k: f"{x:.2f}" for k, x in want.items()}),
                      lambda: all(abs(float(v["price"]) - want[v["id"]]) < 0.005 for v in shop.product(gid)["variants"]["nodes"]), dry_run=False)
            return print(f"{p['title']}: {shown(want)} in the store again")
        if not right:
            raise SystemExit(f"it stands at {shown(now)}, approved is {shown(want)}: `ops price {arg}` first")
        if p["status"] == "ACTIVE":
            return print(f"{p['title']} is on sale already")
        if (web := _web_shop(shop)) and not shop.page(gid, web)["publishedOnPublication"]:
            raise SystemExit(f"{p['title']} was never published in the web shop, so this would put nothing on sale: `ops launch <its file> publish`, or in the admin")
        if dry:
            return print(f"would ask the owner to sign: {p['title']} back on sale at {shown(want)}")
        g.execute(Action("publish_product", f"product:{arg}", {"title": p["title"], "price": shown(want)}, 0, for_owner(lang, ar="يرجع للبيع بعد ما المشكلة اتحلت", en="back on sale, the trouble is repaired", de="wieder in den Verkauf, das Problem ist behoben", tr="sorun giderildi, yeniden satışa açılıyor"),
                         for_owner(lang, ar="يتشال من البيع في أي وقت", en="off sale again at any time", de="Jederzeit wieder aus dem Verkauf nehmen, dafür ist keine Freigabe nötig", tr="İstendiğinde onaysız satıştan kaldırılır")),
                  lambda _: shop.set_status(gid, "ACTIVE"), lambda: shop.product(gid)["status"] == "ACTIVE", dry_run=False)
        print(f"{p['title']} is on sale again. Open its page logged out; its ads stay off until they are started (rb.restart step 4)")
    except Refused as exc:
        if "needs the owner" not in str(exc):
            raise
        return _waits(g, str(exc).rsplit(" ", 1)[-1])
    return 0


def _web_shop(shop) -> str | None:
    """The publication of the web shop, or None when this app may not read it: then a person opens the page, as the last line asks."""
    try:
        return shop.online_store()
    except Exception:
        return None


def _waits(g, ident: str) -> int:
    how = f"code for the owner's approval page: {g.code_for(ident)}\nWith the answer: `ops accept <answer>`" if g.public else f"The owner types `ops approve {ident}` in a terminal"
    print(f"waits for the owner, nothing was done yet (request {ident}).\n{how}, then the same command again within {g.policy['platform']['approval_hours']} hours")
    return 1


def _no_store() -> bool:
    """OTHER_ADS=csv and no key of a shop or of Meta: the owner sells on another platform, and the files in state/ are all there is to read."""
    import os
    return os.environ.get("OTHER_ADS") == "csv" and not any(os.environ.get(k) for k in ("SHOPIFY_CLIENT_ID", "SHOPIFY_CLIENT_SECRET", "META_AD_ACCOUNT_ID"))


def _by_hand_signed(g, zone=dt.timezone.utc) -> dict[str, dict]:
    """Ads a person switched on, the newest signature of each: {"google: NL shopping": {"day", "to", "most_total", "until"}}. zone: the ad account's, because its spend is booked by its own day."""
    out = {}
    for e in g.entries():
        if e["event"] == "done" and e["kind"] == "activate_ad" and str(e.get("result")).startswith("{"):
            out[e["target"]] = {"day": dt.datetime.fromisoformat(e["at"]).astimezone(zone).date(), "to": float(e["to"]), **json.loads(e["result"])}
        elif e["event"] == "by_hand_done":
            out.pop(e["target"], None)
    return out


def _by_hand_spent(name: str, ad: dict, rows: list[tuple], today: dt.date, pid: str = "") -> tuple[float, bool]:
    """(USD its platform spent since the signature, does it still spend). pid: its product, when that is certain; else two tests on one platform at a time share the sum."""
    mine = [r for r in rows if r[3].removesuffix(" (file)") == name.partition(":")[0].strip().lower() and r[0] >= ad["day"] and (not pid or r[1] == pid)]
    return sum(r[2] for r in mine), any(r[2] > 0 and (today - r[0]).days <= 1 for r in mine)


def _by_hand_fits(name: str, world) -> list[str]:
    """Rows running on the ad platform that this signed name fits: by the product tag in it, or by the campaign's or the product's own name."""
    import re
    platform, _, rest = name.partition(":")
    head, title = f"other:{platform.strip().lower()}:", " ".join(rest.split()).lower()
    keys = {k: rows for k, (_, rows) in getattr(world, "tagged", {}).items() if k.startswith(head)}
    if m := re.search(r"\[pb:(\d+)\]", name):
        return [head + m[1]] * (head + m[1] in keys)
    own = lambda rows: {re.sub(r"\[pb:\d+\]", "", x.get("adgroup_name") or x.get("name") or "").strip().lower() for x in rows}      # noqa: E731
    names = getattr(world, "titles", {})
    return [k for k, rows in keys.items() if title and (title in own(rows) or title == names.get(k.rsplit(":", 1)[1], "").lower())]


def _by_hand_key(name: str, world, signed: dict | None = None, today: dt.date | None = None) -> str | None:
    """Which running row a signed name means, when that is certain. No name fits: the only thing that runs on that platform, unless another signature explains it or this one ended days ago. Then it may be a newer campaign, and pausing it would be wrong."""
    platform = name.partition(":")[0].strip().lower()
    if hit := _by_hand_fits(name, world):
        return hit[0] if len(hit) == 1 else None
    if "[pb:" in name:
        return None
    keys, on = [k for k in getattr(world, "tagged", {}) if k.startswith(f"other:{platform}:")], {k for k in getattr(world, "there", {}) if k[0] == platform}
    others = [n for n in signed or {} if n != name and n.partition(":")[0].strip().lower() == platform]
    until = dt_day((signed or {}).get(name, {}).get("until"))
    return keys[0] if len(keys) == 1 and len(on) == 1 and not others and not (until and today and (today - until).days > 1) else None


def _by_hand_over(g, read, rep=None, world=None, write: bool = False, lang: str = "ar-EG") -> list[str]:
    """Ads a person switched on, against the end the owner signed. A day before the last day and from 80% of the sum it is said; at the end a campaign the code can
    reach is paused by `live write` (needs no signature), any other one is the owner's to switch off. read(since) gives the rows of the other platforms.
    The last day ends for the code at 18:00 of the account's clock: the next run may be a day away."""
    from .ops import loop
    from .ops.guard import Action
    from .ops.words import for_owner
    rep, today = rep or loop.Report(), g.clock().date()
    if world is not None:
        now = g.clock().astimezone(world.zone)
        today, evening = now.date(), now.hour >= 18
    else:
        evening = False
    try:
        every = _by_hand_signed(g, world.zone if world is not None else dt.timezone.utc)
        ads = {n: x for n, x in every.items() if x.get("most_total") or x.get("until")}
        rows = read(min(x["day"] for x in ads.values())) if ads else []
    except Exception as exc:        # what the daily run decided is said in any case
        rep.trips.append(f"ads switched on by hand could not be compared with their signed end: {exc!r:.160}")
        return rep.trips
    seen, there = getattr(world, "seen_there", set()), getattr(world, "there", {})
    for name, x in ads.items():
        platform = name.partition(":")[0].strip().lower()
        key = _by_hand_key(name, world, every, today)
        spent, runs = _by_hand_spent(name, x, rows, today, key.rsplit(":", 1)[1] if key and key in _by_hand_fits(name, world) else "")
        if platform in seen:        # the platform itself says what is on: yesterday's money is no proof. What another signed name fits is that one's
            theirs = {k.split(":", 2)[2] for n in every if n != name for k in _by_hand_fits(n, world)}
            runs = bool(key) or any(p == platform and pid not in theirs for p, pid in there)
        most, until = x.get("most_total"), dt_day(x.get("until"))
        full, late = bool(most) and spent >= most, bool(until) and (today > until or (today == until and evening))
        if not runs:
            continue
        en = f"{spent:.2f} of {most:.2f} USD spent" if full else f"last day {until}"
        end = {"ar": f"صرف {spent:.2f} دولار من {most:.2f}" if full else f"آخر يوم {until}", "en": en,
               "de": f"{spent:.2f} von {most:.2f} USD ausgegeben" if full else f"letzter Tag {until}", "tr": f"{most:.2f} USD tutarının {spent:.2f} USD kadarı harcandı" if full else f"son gün {until}"}
        if full or late:
            if key and world is not None:
                a = Action("pause_ad", f"ad:{key}", {}, 0, f"it reached the end the owner signed ({en})", "activate_ad")
                try:
                    if write:
                        g.execute(a, lambda _, k=key: world.pause_ad(k), lambda k=key: not world.ad_state(k)[0], dry_run=False)
                        rep.running = max(rep.running - 1, 0)
                        g.withdraw("raise_budget", f"ad:{key}", keep="")
                    # over is over: no raise of the same ad in the same message
                    rep.asks = [d for d in rep.asks if d["target"] != f"ad:{key}"]
                    rep.refused, rep.by_hand = [r for r in rep.refused if f" ad:{key}:" not in r], [r for r in rep.by_hand if r.split(": ")[0].split(" ", 1)[1].replace(" / ", ":") != key.removeprefix("other:")]
                    rep.done.append(f"pause_ad ad:{key}: " + for_owner(lang, ar=f"وصل للنهاية اللي وقّعت عليها ({end['ar']})", en=f"it reached the end you signed ({end['en']})",
                                                                      de=f"das von Ihnen unterschriebene Ende ist erreicht ({end['de']})", tr=f"imzaladığınız sona ulaştı ({end['tr']})") + _verdict(world, key, lang))
                    continue
                except Exception as exc:
                    rep.notes.append(f"{name} could not be paused: {exc!r:.200}")
            rep.trips.append(for_owner(lang, ar=f"{name}: وصل للنهاية اللي وقّعت عليها ({end['ar']}) ولسه بيصرف. وقفه دلوقتي من التطبيق بتاعه.",
                                       en=f"{name}: it reached the end you signed ({end['en']}) and still spends. Switch it off in its app now.",
                                       de=f"{name}: Das von Ihnen unterschriebene Ende ist erreicht ({end['de']}), und sie gibt weiter Geld aus. Bitte jetzt in der App ausschalten.",
                                       tr=f"{name}: imzaladığınız sona ulaştı ({end['tr']}) ve hâlâ harcıyor. Lütfen şimdi kendi uygulamasından kapatın."))
        elif (most and spent >= 0.8 * most) or (until and (until - today).days <= 1):
            who = {"ar": "الكود هيوقفه في معاده.", "en": "I switch it off then.", "de": "Dann schalte ich sie aus.", "tr": "O zaman ben kapatacağım."} if key else \
                  {"ar": "وقفه انت من التطبيق بتاعه في المعاد ده.", "en": "Please switch it off in its app then.", "de": "Bitte schalten Sie sie dann in der App aus.", "tr": "O zaman lütfen kendi uygulamasından kapatın."}
            m = most or 0.0
            facts = {"ar": [f"صرف {spent:.2f} دولار من {m:.2f}"] * bool(most) + [f"آخر يوم {until}"] * bool(until), "en": [f"{spent:.2f} of {m:.2f} USD spent"] * bool(most) + [f"last day {until}"] * bool(until),
                     "de": [f"{spent:.2f} von {m:.2f} USD ausgegeben"] * bool(most) + [f"letzter Tag {until}"] * bool(until), "tr": [f"{m:.2f} USD içinden {spent:.2f} harcandı"] * bool(most) + [f"son gün {until}"] * bool(until)}
            rep.ahead.append(for_owner(lang, ar=f"{name}: قرب يخلص ({'، '.join(facts['ar'])}). {who['ar']}", en=f"{name}: it ends soon ({', '.join(facts['en'])}). {who['en']}",
                                       de=f"{name}: endet bald ({', '.join(facts['de'])}). {who['de']}", tr=f"{name}: yakında bitiyor ({', '.join(facts['tr'])}). {who['tr']}"))
    return rep.trips + rep.ahead


def _verdict(world, key: str, lang: str) -> str:
    """What the ended test brought, and the one thing to decide."""
    from .ops.words import best, for_owner, sales
    ad = next((a for a in getattr(world, "last_ads", []) if a.id == key), None)
    be = float((getattr(world, "eco", {}).get(key.rsplit(":", 1)[1]) or {}).get("breakeven_cpa") or 0)
    if ad is None or not be or not ad.spend_total:
        return ""
    n = ad.orders_total
    if not n:
        return for_owner(lang, ar=f". ماجابش ولا أوردر بصرف {ad.spend_total:.2f} دولار: يفضل واقف", en=f". No order for {ad.spend_total:.2f} USD: it stays off", de=f". Keine Bestellung bei {ad.spend_total:.2f} USD Werbung: Sie bleibt aus", tr=f". {ad.spend_total:.2f} USD harcandı, sipariş gelmedi: kapalı kalıyor")
    each, pays = ad.spend_total / n, ad.spend_total / n <= be
    return for_owner(lang, ar=f". جاب {sales(n)} بتكلفة {each:.2f} دولار للأوردر والتعادل {be:.2f}: " + ("بيكسب، تحب يكمل بنهاية جديدة توقّع عليها؟" if pays else "مابيكسبش، يفضل واقف"),
                     en=f". {n} order{'s' * (n > 1)} at {each:.2f} USD each, break-even {be:.2f}: " + ("it pays. Shall it go on, with a new end that you sign?" if pays else "it does not pay and stays off"),
                     de=f". {best(n)} zu je {each:.2f} USD, tragbar sind {be:.2f}: " + ("Sie lohnt sich. Soll sie weiterlaufen, mit einem neuen Ende, das Sie unterschreiben?" if pays else "Sie lohnt sich nicht und bleibt aus"),
                     tr=f". {n} sipariş, tanesi {each:.2f} USD, başa baş noktası {be:.2f}: " + ("kazandırıyor. İmzalayacağınız yeni bir sonla devam etsin mi?" if pays else "kazandırmıyor, kapalı kalıyor"))


def dt_day(x: str | None):
    return dt.date.fromisoformat(x) if x else None


def _numbers_without_store(g) -> dict:
    """What the guard wants to see before spending, from state/other_ads.csv and state/costs.csv alone. Orders count with the break-even of their product in state/products.toml, others as nothing: the result errs on the low side."""
    import os
    if os.environ.get("PLATFORM_LIMITS_SET", "") != "yes":
        raise SystemExit("set a spending limit on the ad account and on the card first, then PLATFORM_LIMITS_SET=yes")
    f, today, rows, last, budgets = STATE / "products.toml", g.clock().date(), _money_rows("other_ads.csv"), {}, {}
    eco = (tomllib.loads(f.read_text(encoding="utf-8")) if f.exists() else {}).get("product", {})
    for r in sorted(rows, key=lambda r: r[0]):
        last[r[3]] = r
        if (today - r[0]).days <= 1:
            budgets.setdefault(r[3], {}).setdefault(r[0], []).append(r[2])
    if late := sorted(n for n, r in last.items() if (today - r[0]).days > 1 and r[2] > 0):
        raise SystemExit(f"state/other_ads.csv has no row for yesterday from {', '.join(late)}: write it first, 0 when it is off")
    day = {n: max(map(sum, x.values())) for n, x in budgets.items()}
    signed = {}
    for name, x in _by_hand_signed(g).items():      # an ad that was signed and has spent little yet counts with its budget
        n = name.partition(":")[0].strip().lower()
        if day.get(n) or (today - x["day"]).days <= 1:
            signed[n] = signed.get(n, 0.0) + x["to"]
    day |= {n: max(day.get(n, 0.0), x) for n, x in signed.items()}
    costs = _money_rows("costs.csv")

    def result(since) -> float:
        return sum((r[4] or 0) * float(eco.get(r[1], {}).get("breakeven_cpa", 0)) - r[2] for r in rows if r[0] >= since) - sum(r[2] for r in costs if r[0] >= since)
    month = today.replace(day=1)
    return {"read_at": g.clock(), "ads_daily_budget_total": sum(day.values()), "ads_google_budget": day.get("google", 0.0), "ads_spent_today": sum(r[2] for r in rows if r[0] == today),
            "ads_spent_month": sum(r[2] for r in rows if r[0] >= month), "net_result_total": result(dt.date.min), "net_result_month": result(month)}


def _by_hand(what: str | None, why: str | None, dry: bool, most: float | None = None, until: str | None = None):
    """The owner's signature for an ad that a person switches on, on a platform this code cannot start: same caps, same log, same code on the phone. Without a name: what runs that way."""
    import math
    import re
    import os

    from .ops import loop
    from .ops.guard import Action, Refused
    from .ops.words import PAUSE, for_owner
    g, lang, names = _guard(), os.environ.get("OWNER_LANG", "ar-EG"), {x.strip() for x in os.environ.get("OTHER_ADS", "").split(",")}
    today = g.clock().date()
    if not os.environ.get("SHOPIFY_CLIENT_ID") and not _no_store():
        raise SystemExit("no store is loaded here. A Shopify store: load its variables (rb.secrets). A shop on another platform: OTHER_ADS=csv and no key of a shop or of Meta, its ad spend in state/other_ads.csv (rb.google)")
    if what == "done":
        if (why or "") not in _by_hand_signed(g):
            raise SystemExit('ops by-hand done "<name>", for an ad that is off for good. Signed and open: ' + (", ".join(_by_hand_signed(g)) or "none"))
        if dry:
            return print(f"would close the signature of {why}")
        g.log("by_hand_done", target=why)
        return print(f"{why}: closed, nobody looks for its end any more. To run it again it needs a new signature")
    if what is None:
        ads = _by_hand_signed(g)
        world = None if _no_store() or not ads else _open(_parts("read"))
        if world:       # what is switched on there, and the products' names
            world.read()
        rows = (_money_rows("other_ads.csv") if world is None else world._elsewhere(min(x["day"] for x in ads.values()), today)) if ads else []
        for name, x in ads.items():
            key = _by_hand_key(name, world, ads, today) if world else None
            spent, runs = _by_hand_spent(name, x, rows, today, key.rsplit(":", 1)[1] if key and key in _by_hand_fits(name, world) else "")
            print(f"{name}: signed {x['day']} for {x['to']:.2f} USD a day; its platform spent {spent:.2f} since, {'some of it yesterday or today' if runs else 'nothing yesterday or today'}"
                  + (f"; signed end {x['most_total']:.2f} USD" if x.get("most_total") else "") + (f"; last day {x['until']}" if x.get("until") else ""))
        if not ads:
            return print("no ad was switched on by hand")
        rep = loop.Report()
        _by_hand_over(g, lambda _: rows, rep, world, lang="en")
        for x in [*rep.trips, *rep.ahead, *(f"`ops live write` pauses {x.removeprefix('pause_ad ')}" for x in rep.done)]:
            print(x)
        return
    name, _, usd = what.rpartition(",")
    try:
        usd = round(float(usd), 2)
    except ValueError:
        usd = 0.0
    if m := re.search(r"[,.]\d+$", name.strip()):        # "NL shopping,6,50"
        raise SystemExit(f"nothing was done: is it {m[0][1:]}.{what.rpartition(',')[2]} USD a day? Write a point, as 6.50, and no comma before it in the name")
    if not name.strip() or not 0 < usd < math.inf or not why:
        raise SystemExit('ops by-hand "google: NL shopping,6" "why, in the owner\'s language" --stop-after <USD in all> --until 2027-02-28')
    name = " ".join(name.split())
    platform = name.partition(":")[0].strip().lower()
    end = {}
    if (most is None or until is None) and not (platform == "meta" and os.environ.get("META_AD_ACCOUNT_ID")):       # on Meta the daily run ends each tagged ad set by its own rule
        raise SystemExit("an ad a person switches on needs an end that the owner signs: --stop-after <USD for the whole test> --until <last day, as 2027-02-28>")
    if most is not None:
        if not usd <= most < math.inf:
            raise SystemExit("--stop-after: USD for the whole test, at least one day's budget")
        if ":" not in name or not {platform, "csv"} & names:
            raise SystemExit(f"--stop-after: nothing here reads what `{platform}` spends. Name the ad \"google: ...\" or as the platform stands in state/other_ads.csv, and list it in OTHER_ADS. On Meta the daily run judges each tagged ad set by itself")
        end["most_total"] = round(most, 2)
    if until is not None:
        try:
            if dt.date.fromisoformat(until) < today or len(until) != 10:
                raise ValueError
        except ValueError:
            raise SystemExit("--until: the last day it may run, today or later, as 2027-02-28") from None
        end["until"] = until
    a = Action("activate_ad", name, {"from": 0.0, "to": usd, "worst_day": round(usd * (g.policy["platform"].get("overspend_factor_google", 2.0) if platform.startswith("google") else g.policy["platform"]["overspend_factor"]), 2), **end,
                                     "who": for_owner(lang, ar="شخص، من تطبيق المنصة", en="a person, in the platform's app", de="eine Person, in der App der Plattform", tr="bir kişi, platformun uygulamasından")},
               usd, why, for_owner(lang, **PAUSE))
    if dry:
        return print(f"would ask the owner to sign: {name}, {usd:.2f} USD a day, up to {a.params['worst_day']:.2f} on one day" + (f", {most:.2f} in all" if most else "") + (f", last day {until}" if until else ""))
    world = None if _no_store() else _open(_parts("write"))
    there_now = 0.0
    if world is not None:
        snap, fits = world.read(), _by_hand_fits(name, world)
        for ad in snap.ads:       # it runs already: its own budget is not on top of itself
            if ad.id in fits and ad.active:
                there_now, ad.active = there_now + ad.daily_budget, False
    live = _numbers_without_store(g) if world is None else loop.numbers(snap)
    try:
        g.execute(a, lambda _: json.dumps(end), None, live, dry_run=False, current=lambda: there_now)
    except Refused as exc:
        if "needs the owner" not in str(exc):
            raise
        g.withdraw("activate_ad", name, keep=a.id)      # one open request an ad: two that differ only in their end look the same in a hurry
        return _waits(g, str(exc).rsplit(" ", 1)[-1])
    there = next((f" = {usd / fx:.2f} {c.currency()}, the currency of that account" for c, fx in (world.platforms if world else []) if c.name.lower() == platform and abs(fx - 1) > 1e-9), "")
    key = _by_hand_key(name, world, _by_hand_signed(g), today) if world else None
    return print(f"signed and logged. {'It runs already: nothing to switch on. Check in' if there_now else 'Now switch it on in'} the platform's app at exactly {usd:.2f} USD a day{there if world else ' (an account in another currency: convert it first, `fx`)'}, and see to it that its spend is read every day (OTHER_ADS)."
                 + (" `ops by-hand` says how much is spent" + ("" if world is None else "; `ops live write` warns the owner a day before the signed end and at 80% of the sum")
                    + (f", and pauses it at the end when its campaign can be told: the name ends in [pb:<product id>], or it is the product's title{'' if key is None else ' (so it is now)'}. Otherwise a person switches it off" if world and platform in {c.name.lower() for c, _ in world.platforms}
                       else ". Nothing here switches it off: a person does, on that day") if end else ""))


def _track(path: Path, dry: bool):
    """Parcel numbers from the supplier or courier into the store: order,company,number,url. The store writes to the customer."""
    from .ops import parcels
    if not path.is_file():
        raise SystemExit(f"{path} is not there. One row a parcel: order,company,number,url with order = the number the buyer sees (#1007) or the long Shopify id")
    done, left = parcels.upload(_shop(), _guard(), parcels.read(path), STATE / "processed.txt", dry)
    print(f"{len(done)} orders {'would get' if dry else 'got'} their parcel number", *(f"left out: {x}" for x in left), sep="\n")
    return 1 if left else 0


def _practice_store(what: str, more: str | None):
    """The made-up world itself: time, trouble, the owner's phone, the truth."""
    import os
    from .ops.practice import SHOP, TROUBLE, Practice
    p = Practice(ROOT / "state" / "practice")
    if what == "new":
        import shutil
        if p.dir.exists():
            shutil.rmtree(p.dir)
        p.new(int(more or 1))
        for f in (ROOT / "state" / "launch").glob(f"*.{SHOP.removesuffix('.myshopify.com')}.json"):      # what launches made in the store that is gone
            f.unlink()
        return print(f"practice store ready in {p.dir.relative_to(ROOT)}: 5 products, 5 ads on Meta, TikTok and Google. Its owner reads {os.environ.get('OWNER_LANG') or 'ar-EG'} (another one: OWNER_LANG=de before this command). Order 0001 is asked about from buyer0001@example.com. Now: export PRACTICE=1, `ops practice next`, `ops live read`")
    if p.w is None:
        raise SystemExit("no practice store yet: `ops practice new`")
    if what == "next":
        p.next(int(more or 1))
        return print(f"day {p.w['day']}, {len(p.w['orders'])} orders so far")
    if what == "ship":
        n = p.ship(all_=False)
        left = [o["id"][-4:] for o in p.w["orders"] if p.held(o) and o["refunded"] < o["total"]]
        return print(f"{n} orders handed to the supplier and written to processed.txt; older ones got their parcel numbers (the short way past `ops handoff` and `ops track`)" + (f". Held, look first: {', '.join(left)} (`practice hand 0005=checked` or `=address`)" if left else ""))
    if what == "hit":
        p.hit(more or "")
        return print(f"done: {TROUBLE[more]}. Run `ops live write` and see what the loop makes of it")
    if what == "mend":
        p.mend()
        return print("tokens, payouts and disputes are back to normal. Budgets, prices, stock and products stay as they are")
    if what == "hand":
        return print(p.hand(more or ""))
    if what == "buy":
        return print(p.buy(more or ""))
    if what == "sign":
        return print(p.owner_signs(more or ""))
    if what == "truth":
        return show(p.truth())
    raise SystemExit("ops practice new [seed] | next [days] | ship | hit <what> | mend | hand <ad>[=<budget>|=on] or <product>=<price> or <product>+<stock> | buy <product> | sign <pbq1 code> | truth")


DRY = {"launch", "by-hand", "track", "handoff", "refund", "handed", "price", "publish", "unpublish"}      # these say what they would do and write nothing


def c_ops(a):
    import os
    _HELD.clear()
    if a.dry and a.what not in DRY and not (a.what in ("live", "day") and a.arg in (None, "dry", "read")) and not (a.what == "answer" and not a.sent):
        raise SystemExit(f"nothing was done: `ops {a.what}` has no --dry" + (f". `ops {a.what} dry` looks and writes nothing on a platform" if a.what in ("live", "day") else ""))
    if a.what == "practice":
        return _practice_store(a.arg or "", a.more)
    if a.more and a.what not in ("launch", "by-hand", "refund", "answer", "connect"):
        raise SystemExit(f"what is `{a.more}`? Lists go in one word with commas, for example raise_budget,10,100,7")
    if os.environ.get("PRACTICE") and a.what not in ("rehearse", "total"):
        _practice(a.what)
    elif a.what not in ("rehearse", "total"):
        from .ops import connect
        from .ops.shopify import permanent
        if bad := connect.load(STATE, os.environ):      # said, and never in the way of a stop
            print(f"(note) {bad}")
        if os.environ.get("SHOPIFY_SHOP"):
            os.environ["SHOPIFY_SHOP"] = permanent(os.environ["SHOPIFY_SHOP"])
    from .ops.google import GoogleAdsError
    from .ops.guard import Refused
    from .ops.meta import MetaError
    from .ops.shopify import NoTrust, ShopifyError
    from .ops.tiktok import TikTokError
    try:
        return _ops(a)
    except NoTrust as exc:
        raise SystemExit(str(exc)) from None
    except Refused as exc:
        raise SystemExit(f"refused: {exc}") from None
    except (ShopifyError, MetaError, GoogleAdsError, TikTokError) as exc:
        raise SystemExit(_plain(exc)) from None
    except Exception as exc:
        if hasattr(exc, "open_write"):
            raise SystemExit(_plain(exc)) from None
        raise


def _ops(a):
    import datetime as dt

    from .ops.guard import Refused
    if a.what == "rehearse":
        from .ops import fake
        r = fake.rehearse(a.days, a.seed, {int(k): v for k, v in (x.split("=") for x in a.incident or [])}, auto_approve=a.sign_all, lang=a.lang or "ar-EG")
        for d in r.pop("days"):
            if d["trips"] or d["asks"] or d["done"] or d["refused"]:
                print(f"--- day {d['day']}, daily budget {d['budget']:.2f} USD\n{d['text']}" + "".join(f"\n(refused) {x}" for x in d["refused"]))
        return show(r)
    if a.what == "day":
        return _day(a.arg or "dry")
    if a.what == "live":
        return _live(a.arg or "read")
    if a.what == "connect":
        return _connect(a.arg or "check", a.more)
    if a.what == "launch":
        return _launch(a.arg, a.more or "check", a.dry)
    if a.what == "handoff":
        return print(*_handoff(a.dry), sep="\n")
    if a.what == "handed":
        return _handed(a.arg, a.dry, a.sent_anyway)
    if a.what == "answer":
        return _answer(a)
    if a.what in ("price", "publish", "unpublish"):
        return _on_sale(a.what, a.arg, a.dry)
    if a.what == "refund":
        return _refund(a.arg, a.more, a.dry)
    if a.what == "by-hand":
        return _by_hand(a.arg, a.more, a.dry, a.stop_after, a.until)
    if a.what == "track":
        return _track(Path(a.arg) if a.arg else STATE / "tracking.csv", a.dry)
    if a.what == "total":
        from .ops import total
        if not a.arg or not a.limit:
            raise SystemExit("ops total <state/ops folder>,<state/ops folder>,... --limit <USD the owner accepts to lose over all stores>")
        return show(total.add_up(a.arg.split(","), a.limit))
    g = _guard_to_stop()[0] if a.what in ("stop", "pause-all") else _guard()
    if a.what == "stop":
        g.stop(a.arg or "owner")
        n = _last_run().get("ads_running")
        return print("stopped. " + ("Every ad is paused at the next `ops live write`: run it now." if g.pause_all else
                                    f"Ads that run KEEP SPENDING ({n if n is not None else 'unknown number'} at the last run). To pause them: `ops pause-all`, then `ops live write`.")
                     + " Only reads, pausing ads, lowering budgets, unpublishing and parcel numbers still run. To restart (rb.restart): " + ("`ops restart` prints a code for the owner's phone." if g.public else "the owner deletes state/ops/STOP."))
    if a.what == "pause-all":
        g.stop("PAUSE ALL: " + (a.arg or "owner"))
        return print("the switch says PAUSE ALL. Run `ops live write` now: it pauses every ad on every platform it can reach and names the rest.")
    if a.what == "requests":
        ask, old = g.waiting()
        for d in ask:
            print(d["id"], json.dumps({k: v for k, v in d.items() if k != "id"}, ensure_ascii=False))
            if g.public:
                try:
                    print(f"  code for the owner's approval page: {g.code_for(d['id'])}")
                except Refused as exc:
                    print(f"  no code: {exc}")
        if old:
            print(f"{len(old)} older ones are void (too old, or there was a stop since): run their step again for a fresh one")
        return None if ask or old else print("nothing waits for the owner")
    if a.what == "accept":
        return print(g.accept(a.arg or ""))
    if a.what == "restart":
        if not g.public:
            raise SystemExit("the owner deletes state/ops/STOP. A code for the phone needs OWNER_PUBLIC_KEY")
        now = _judge("dry")[0]      # looks, writes nothing
        causes = now.numbers.get("stop_causes") if now.numbers else ["the numbers cannot be read now: " + "; ".join(now.trips[:2])]
        if causes:
            print("CAREFUL: the cause is still there, so the next `live write` would stop everything again:\n- " + "\n- ".join(causes) + "\nRepair it, run this again until it is gone (rb.restart), then ask the owner.")
        return print(f"code for the owner's approval page: {g.code_for_restart()}")
    if a.what == "approve" and g.public:
        raise SystemExit("approvals come from the owner's phone here: `ops requests` prints the code, `ops accept <answer>` takes the signature")
    if a.what == "approve":
        if not sys.stdin.isatty():
            raise SystemExit("approve is typed by the owner at a terminal, never by an agent")
        f = g.state / "requests" / f"{a.arg}.json"
        if not f.exists():
            raise SystemExit(f"no request {a.arg}")
        g.requested(a.arg)
        print(f.read_text(encoding="utf-8"))
        if input("Type YES to approve exactly this: ") != "YES":
            raise SystemExit("not approved")
        g.approve(a.arg)
        return print("approved once")
    if a.what == "mandate" and g.public:
        try:
            kind, per_day, total, days = a.arg.split(",")
            return print(f"code for the owner's approval page: {g.code_for_mandate(kind, float(per_day), float(total), int(days))}")
        except (AttributeError, ValueError):
            raise SystemExit("ops mandate <kind>,<USD a day>,<USD in total>,<days>, for example raise_budget,10,100,7") from None
    if a.what == "mandate":
        if not sys.stdin.isatty():
            raise SystemExit("mandate is typed by the owner at a terminal, never by an agent")
        try:
            kind, per_day, total, days = a.arg.split(",")
            float(per_day), float(total), int(days)
        except (AttributeError, ValueError):
            raise SystemExit("ops mandate <kind>,<USD a day>,<USD in total>,<days>, for example raise_budget,10,100,7") from None
        print(f"The agent may do {kind} without asking for {days} days: up to {per_day} USD " + ("of extra daily budget each day" if kind in ("raise_budget", "activate_ad") else "a day")
              + f", and {total} USD of real money in total." + (" After that the last budget keeps running until it is lowered." if kind in ("raise_budget", "activate_ad") else ""))
        if input("Type YES to sign: ") != "YES":
            raise SystemExit("not signed")
        g.mandate(kind, float(per_day), float(total), int(days))
        return print("signed")
    if a.what == "resolve":
        for w in g.open_writes():
            print(f"open: {w['id']} {w['kind']} {w['target']} {w['cost_usd']} USD, started {w['at']}")
        if a.arg:
            ident, _, ans = a.arg.partition(",")
            if ans not in ("happened", "not-happened"):
                raise SystemExit("ops resolve <id>,happened  or  <id>,not-happened  after looking at the platform")
            g.resolve(ident, ans == "happened", "checked on the platform")
            print("resolved")
        return 0
    if a.what == "log" and a.arg == "repair":
        e = g.repair_log()
        print(f"a new log was started. The damaged one is kept as {g.state / e['old_file']} ({e['why']}). {e['kept_lines']} of its lines are readable and count as before"
              + (f", {e['gaps']} gap{'s' * (e['gaps'] > 1)} could not be read" if e["gaps"] else "") + ". Every signature from before is void.")
        for what in ("day", "month"):
            if e[f"{what}_used_up"]:
                print(f"lines of this {what} may be lost: its caps count as used up" + (", so no ad is started or raised by a command before next month" if what == "month" else ", so no goods are ordered and no refund goes out unsigned today"))
        if e["doubt"]:
            print("look on the platform whether these ran, they are refused here: " + ", ".join(f"{k} {o}" for k, o in e["doubt"]))
        return print("The store is stopped. Next: rb.log step 3.")
    if a.what == "log" and a.arg:
        raise SystemExit("ops log [--days n] | repair")
    if a.what == "log":
        since = g.clock() - dt.timedelta(days=a.days)
        for e in (e for e in g.entries() if dt.datetime.fromisoformat(e["at"]) >= since):
            print(json.dumps({k: v for k, v in e.items() if k not in ("prev", "hash")}, ensure_ascii=False))
        return print(f"log intact, stop switch: {g.stopped or 'off'}")


def owner_language(path: Path = ROOT / "state" / "intake.toml") -> str | None:
    """Language of the messages to the owner from the intake, when nobody set OWNER_LANG: the first one there that the messages exist in, else English."""
    try:
        d = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None
    for lang in d.get("languages", []):
        if lang in ("ar", "en", "de", "tr"):
            return "ar-EG" if lang == "ar" and d.get("residence") == "EG" else lang
    return "en"


def main(argv=None) -> int:
    import signal
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)      # `| head` ends the program quietly
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and (stream.encoding or "").lower().replace("-", "") != "utf8":
            stream.reconfigure(encoding="utf-8")            # Windows pipes speak cp1252, which has no Arabic
    p = argparse.ArgumentParser(prog="python3 -m playbook", description=__doc__)
    s = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_):
        q = s.add_parser(name, help=help_)
        q.set_defaults(fn=fn)
        return q

    def case(q):
        q.add_argument("market")
        q.add_argument("model", help="id from data/model/models.toml")
        q.add_argument("--set", action="append", nargs="+", default=[], metavar="scope.name=value", help="e.g. price_usd=38 goods_usd=9 market.cpm=9 common.entrant=1")
        return q

    q = add("fx", c_fx, "amount in another currency, monthly rate: `fx 45 EUR` or `fx 45 EUR EGP`")
    q.add_argument("amount", type=float)
    q.add_argument("code")
    q.add_argument("to", nargs="?", default="USD")
    add("init", c_init, "create state/ with intake, log and product files")
    q = add("suppliers", c_suppliers, "supplier cards that fit, cheapest known goods share first")
    q.add_argument("--into", help="country the customer lives in, e.g. DE")
    q.add_argument("--ships-from", help="country the parcel leaves from")
    q.add_argument("--kind", choices=["agent", "china_marketplace", "pod", "domestic_catalogue", "brand_dealer", "wholesale_marketplace", "wholesaler_market", "cod_platform", "liquidation"])
    q.add_argument("--max-share", type=float, help="leave out goods above this share of the shop price, e.g. 0.65")
    q = add("check", c_check, "lint facts, parameters, cards and citations")
    q.add_argument("--fix-quotes", action="store_true", help="after a study: put moved numbers into the prose, then read those sentences again")
    q = add("find", c_find, "search every record")
    q.add_argument("words", nargs="+")
    q.add_argument("--kind", help="fact, tactic, avoid, experience, failure, platform, country, route, template, candidate, rejected, fix, chain")
    q.add_argument("--market")
    q.add_argument("--limit", type=int, default=12)
    add("show", c_show, "print one record in full").add_argument("id")
    add("gaps", c_gaps, "what nobody could source").add_argument("word", nargs="?")
    add("stale", c_stale, "facts due for a re-read").add_argument("--days", type=int, default=90)
    q = add("sources", c_sources, "re-read source pages and flag lost quotes")
    q.add_argument("match", help="part of a fact id, or a facts file name without .toml")
    q.add_argument("--limit", type=int, default=50)
    q.add_argument("--pause", type=float, default=1.0)
    case(add("unit", c_unit, "unit economics, break-even and keep/kill table"))
    q = add("shop", c_shop, "settlement or order file of Trendyol, Hepsiburada, noon, Amazon, Jumia, Taager, EasyOrders or any other (CSV): money per item, items under zero first, what changed, next step")
    q.add_argument("file")
    q.add_argument("--costs", help="CSV: item,goods,delivery,refused,lost,ads (templates/shop/costs.csv)")
    q.add_argument("--map", help="the file's own column names, from templates/shop/map.toml, when no map knows them")
    q.add_argument("--vat", type=float, default=0.0, help="percent, only for an owner who is registered: 20 in Turkey, 14 in Egypt")
    q.add_argument("--decimal", choices=[",", "."], help="decimal sign, when the file does not prove one")
    q.add_argument("--owner", choices=["ar", "en", "de", "tr"], help="print the short message to the owner instead of the numbers")
    q.add_argument("--dry", action="store_true", help="do not remember this file for the next comparison")
    case(add("floor", c_floor, "lowest shop price that carries fees, delivery and ads, by goods share"))
    q = case(add("win", c_win, "what goods cost, price, ad cost or repeat rate stops a case from losing in most years (numpy)"))
    q.add_argument("capital", type=float)
    q.add_argument("--target", type=float, default=0.5, help="share of losing years to get down to, 0.5 by default")
    q.add_argument("--stop", type=float, help="the owner's stop in USD, as in `choose`; default 35%% of capital")
    q.add_argument("--ads-per-day", type=float, help="never more than this many USD of ads a day")
    q = case(add("sim", c_sim, "first-year cash simulation (numpy)"))
    q.add_argument("capital", type=float)
    q.add_argument("--runs", type=int, default=2000)
    q.add_argument("--stop", type=float, help="stop after losing this many USD; default 35%% of capital")
    q.add_argument("--ads-per-day", type=float, help="never more than this many USD of ads a day, as in `figures_from` of `choose`")
    q.add_argument("--days", type=int, default=365)
    q.add_argument("--seed", type=int, default=7)
    add("landed", c_landed, "compare supply routes from a TOML file of [[route]] tables, fields in playbook/landed.py").add_argument("file")
    q = add("adtest", c_adtest, "keep, kill or scale one product")
    for n, t in (("spend", float), ("orders", int), ("breakeven", float), ("median", float)):
        q.add_argument(n, type=t)
    q.add_argument("--ad-tax", type=float, default=0.0, help="tax and card markup on top of the spend the ad manager shows, 0.14 = 14%%: the break-even and expected cost include it")
    q = add("abtest", c_abtest, "sample size for a split test")
    q.add_argument("base", type=float)
    q.add_argument("lift", type=float, help="relative: 0.2 = +20%%")
    q.add_argument("--per-day", type=float)
    add("cash", c_cash, "bank balance day by day of a running store, format in data/cash.example.toml").add_argument("file")
    q = add("legal", c_legal, "duties before the first order in a country, with sources")
    q.add_argument("country", nargs="?")
    q.add_argument("--goods", help="what is sold, in plain words: prints the papers for that kind of goods")
    q.add_argument("--seller", help="country where the seller sits: adds importer, responsible person and VAT for a seller from abroad")
    q = add("choose", c_choose, "owner intake file -> ranked paths or 'do not start'")
    q.add_argument("intake")
    q.add_argument("--top", type=int, default=6)
    q.add_argument("--table", action="store_true", help="fast: use the table in results/ instead of simulating each option at the owner's own money and stop")
    q.add_argument("--short", action="store_true", help="only what the owner hears first: loss, typical year, stop, release, tests, what stays by hand")
    add("product", c_product, "score product candidates from a TOML file, format in data/product.example.toml").add_argument("file")
    q = add("etsy", c_etsy, "Etsy order economics and listing test")
    q.add_argument("price", type=float)
    q.add_argument("cost", type=float, help="goods plus shipping per order")
    q.add_argument("--home", default="EG")
    q.add_argument("--vat", action="store_true", help="the shop is registered for VAT in the EU and sells to private buyers there")
    q.add_argument("--money", type=float, default=300)
    q.add_argument("--cvr", type=float)
    q = case(add("organic", c_organic, "zero ad budget: short video posts (numpy)"))
    q.add_argument("--posts", type=int, default=7)
    q.add_argument("--months", type=int, default=6)
    q = add("reprice", c_reprice, "weekly: new price from what really sold")
    q.add_argument("units_left", type=float)
    q.add_argument("price", type=float, help="today's price")
    q.add_argument("sold", help="units sold in each of the last weeks: 12,9")
    q.add_argument("elasticity", type=float, help="1.5 to 2.5 when unknown (know-how): run both ends")
    q.add_argument("weeks_left", type=float)
    q.add_argument("planned_weekly", type=float, help="weekly sales the plan expected at this price")
    for n in ("cost-per-sale", "fees", "ads", "later", "vat"):
        q.add_argument(f"--{n}", type=float, default=0.0)
    q = add("stock", c_stock, "price that clears goods already owned, or sell the lot. elasticity unknown: run 1.5 and 2.5")
    q.add_argument("--one-product", action="store_true", help="all units are the same thing; without it, keeping a tenth of the units keeps a tenth of the demand")
    for n in ("units", "price", "weekly", "elasticity", "weeks"):
        q.add_argument(n, type=float)
    for n in ("cost-per-sale", "fees", "ads", "holding", "offer", "later", "vat"):
        q.add_argument(f"--{n}", type=float, default=0.0)
    q = add("buy", c_buy, "price check for buying an existing store")
    q.add_argument("price", type=float)
    q.add_argument("monthly_profit", type=float)
    for n, d in (("trend", -0.3), ("haircut", 0.2), ("stock", 0.0), ("one-off", 0.0), ("hours", 40.0), ("hour-value", 15.0), ("resale", 0.0), ("stock-resale", 0.4)):
        q.add_argument(f"--{n}", type=float, default=d)
    q.add_argument("--months", type=int, default=36)
    q = add("bets", c_bets, "several stores under one owner: total loss and result (numpy)")
    q.add_argument("capital", type=float)
    q.add_argument("bet", nargs="+", help="MARKET:model, one per store, equal money each")
    q = case(add("calibrate", c_calibrate, "replace assumptions with the owner's Shopify and Meta exports"))
    q.add_argument("orders", nargs="?", help="Shopify order export")
    q.add_argument("--ads", help="Meta export")
    q.add_argument("--other-spend", type=float, default=0.0, help="spend on Google, TikTok and others in the same days and currency; without it their orders flatter Meta")
    q.add_argument("--counts", help="no export: placed=40,delivered=22,average=850,ads=3200,refunded=300 in store currency; prepaid=5, or prepaid=all where a marketplace takes the money")
    q.add_argument("--fx", type=float, default=1.0, help="USD for one unit of store currency")
    q.add_argument("--goods", type=float, help="everything per order until the goods are ready to go out, USD: price, freight, duty; for dropshipping from China also the parcel")
    q.add_argument("--vat-registered", action="store_true", help="Egypt: the ad tax comes back and VAT leaves the price")
    q.add_argument("--tax-on-top", action="store_true", help="tax is added at checkout (US, Canada), not inside the price")
    q = add("study", c_study, "re-run a study into results/")
    q.add_argument("name", choices=["scaling", "policy", "feasibility", "sensitivity", "stress", "portfolio", "organic", "robust", "caps", "win"])
    q.add_argument("--markets", help="feasibility only: redo these markets, for example TR,JO, and keep the rest")
    add("coverage", c_coverage, "rebuild docs/coverage.md")
    q = add("ops", c_ops, "rehearse on fake data; live loop; owner's stop, requests, approve, mandate, resolve, log (`log repair` after damage)")
    q.add_argument("what", choices=["rehearse", "practice", "connect", "day", "live", "stop", "pause-all", "requests", "approve", "accept", "restart", "mandate", "resolve", "log", "total", "launch", "track", "by-hand", "handoff", "handed", "refund", "answer", "price", "publish", "unpublish"])
    q.add_argument("--limit", type=float, help="ops total: the loss over all stores that stops them all")
    q.add_argument("arg", nargs="?", help="new/check/tiktok for connect, read/dry/write for live, request id, stop reason, kind,per_day,total,days, or new/next/ship/hit/mend/hand/buy/sign/truth for practice")
    q.add_argument("more", nargs="?", help="ops practice: seed, days, trouble or pbq1 code; ops launch: check, draft, publish, ads or start")
    q.add_argument("--dry", action="store_true", help="ops launch, by-hand, track, handoff, handed, refund, price, publish, unpublish: say what would happen, write nothing. Refused where there is no dry run")
    q.add_argument("--stop-after", type=float, help="ops by-hand, required: USD for the whole test, signed with it")
    q.add_argument("--sent-anyway", action="store_true", help="ops handed: the goods have left although an order in the file was refunded or cancelled since")
    q.add_argument("--until", metavar="DAY", help="ops by-hand, required: last day the ad may run, signed with it")
    q.add_argument("--days", type=int, default=21)
    q.add_argument("--seed", type=int, default=1)
    q.add_argument("--incident", action="append", metavar="DAY=KIND", help="runaway, wrong_price, stockout, refunds, lost_webhook, stale")
    q.add_argument("--sign-all", action="store_true", help="play an owner who approves everything")
    q.add_argument("--lang", help="rehearse: language of the owner message (ar-EG, ar, en, de, tr). answer: en, ar-EG, ar-SA, tr, de, fr, nl or ro instead of the buyer's own")
    q.add_argument("--set", action="append", metavar="SLOT=TEXT", help="ops answer: what the store cannot know, for example new_date=2027-01-14")
    q.add_argument("--sent", nargs="?", const="today", metavar="DAY", help="ops answer: the text went out (that day), keep its promises")
    a = p.parse_args(argv)
    if a.cmd == "ops" and (lang := owner_language()):
        import os
        os.environ.setdefault("OWNER_LANG", lang)
    return a.fn(a) or 0


if __name__ == "__main__":
    sys.exit(main())
