"""Owner intake -> ranked paths, or "do not start". Standard library only; reads results/feasibility.csv."""

from __future__ import annotations

import csv
import functools
import math
import re
import tomllib
from pathlib import Path

from . import ROOT, adtest, facts, goods, listings, scenario

EU = ["DE", "FR", "IT", "ES", "NL", "PL", "RO", "GR", "PT", "BE", "SE", "CZ", "AT", "IE", "DK", "HU", "BG"]
ELSEWHERE = {"amazon_us": "US", "amazon_sa": "SA", "amazon_ae": "AE", "amazon_eg": "EG", "amazon_tr": "TR"}      # marketplaces that sell in one country only
NOT_FOR = {("other-us-llc", "DZ"): "whether a resident of Algeria may own a company abroad and leave its money there without the central bank's permission is not in this repo. Get the bank's written answer first"}
CAPS = {"salla": ("withdrawals stop at 5,000 SAR a day (F:salla.payout.daily-cap.sa), and VAT invoices need the Pro plan (F:salla.pro.annual.sa)", 40_000)}
KNOWN = {"EG", "TR", "SA", "AE"}
ORDER = {"start with limits": 0, "measure first": 1, "bounded test only": 2, "do not start": 3,
         "too little capital": 4, "no margin": 5}
CORE = {"cpm", "google_click", "model", "goods_share"}      # inputs that carry a verdict (studies.verdict). See `guessed`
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
ONE_BET = 6_250             # USD. More money than this does not make one untested store better: the rest waits for a winner, until a quarter of the money is more (four bets, from 25,000)
BLIND_DAYS = 7              # H: days of ads that are gone before payouts, refunds and a weekly review show that a scaled product stopped selling
START_CAP = 20              # USD of ads a day that the runbooks start with (data/ops/policy.toml). A card allowance under it changes every verdict
ONE_PERSON = 300            # USD of ads a day up to which the model counts no staff (common.overhead_share in data/model/channels.toml)
CLICKS = 150                # on Google Shopping a page is judged on this many clicks without an order (rb.google)
MAX_FIXED_SHARE = 0.25      # legal and platform set-up may not eat more than this share of the capital


@functools.cache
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


def bet_size(money: float) -> float:
    return max(money / 4, min(money, ONE_BET))


def ads_ceiling(stop: float) -> float:
    """Most USD of ads a day in a simulated year when the owner named no limit. Without one a lucky year of the simulation buys more ads in a month than the whole bet.
    One blind week must not cost more than the stop; up to ONE_PERSON a day is open to every winner, because by then it pays for itself."""
    return max(ONE_PERSON, stop / BLIND_DAYS)


def allowance(home: str, company: bool) -> dict | None:
    """What a resident may pay to foreign ad platforms by card, from data/ad_allowance.toml, with the yearly and daily sum in USD where a law sets one."""
    rows = [a for a in _toml("data/ad_allowance.toml")["allowance"] if a["home"] == home and a["who"] in ("any", "company" if company else "person")]
    if not rows:
        return None
    a = rows[0]
    if a["kind"] != "law":
        return {"kind": a["kind"], "text": a["text"], "lawful_way_out": a["lift"]}
    f = listings.load().facts[a["fact"]]
    year = f["value"] * a["times"] * facts.usd_per(f["unit"][:3])
    return {"kind": "law", "text": f"{f['claim']}: {f['value']:,} {f['unit'][:3]} [F:{f['id']}] = {year:,.0f} USD a year = {year / 365:.2f} a day at the official rate", "usd_a_year": round(year), "usd_a_day": round(year / 365, 2), "lawful_way_out": a["lift"]}


def guessed(x: dict, home: str) -> bool:
    """Leans on an unsourced core input that the owner cannot replace cheaply. In the home market a few dozen dollars of ads, one wholesaler and one courier give the real numbers, so goods sold there are not held back."""
    return bool(CORE & set(x["unsourced_inputs"])) and (x["market"] != home or x["model"] in LAST)


def rank(x: dict, home: str, wanted: list[str] = ()) -> tuple:
    """Order of the options: the owner's own wish, then guesses that are hard to check behind the rest, then verdict, chance of a loss, share of stores that win."""
    return (x["model"] not in wanted, guessed(x, home), ORDER[x["verdict"]], x["model"] in LAST, x["p_loss_1y"], -x["beat_share"])


def turning_refusals(market: str, model: str, ov: dict, c: scenario.Case) -> str | None:
    """The share of refused cash parcels at which an order is worth no more than a typical new store pays for it."""
    p = scenario.params.load_raw("markets")[market].get("cod_refuse")
    if c.order.cod_share < 0.1 or c.order.cod_refuse <= 0 or p is None:
        return None
    left = lambda r: (x := scenario.build(market, model, {**ov, "market.cod_refuse": r})).unit.contribution - x.median_cpa      # noqa: E731
    lo, hi = p.get("lo", p["v"]), p.get("hi", p["v"])
    says = f"{c.order.cod_refuse:.0%} of cash parcels refused is assumed" + (f", {lo:.0%} to {hi:.0%} is possible" if lo < hi else "")
    if left(0.0) <= 0:
        return says + ": the typical store pays more for an order than it is worth at any refusal rate"
    if left(0.95) > 0:
        return None
    a, b = 0.0, 0.95
    for _ in range(40):
        a, b = ((a + b) / 2, b) if left((a + b) / 2) > 0 else (a, (a + b) / 2)
    return says + f". From {a:.0%} on an order is worth less than the typical store pays for it" + (": that lies inside the possible range, so get the courier's own rate for this category in writing before stock or ads" if lo <= a <= hi else "")


def to_the_door(market: str, model: str, ov: dict, c: scenario.Case) -> str | None:
    """Where the delivery price in the numbers is a locker, the same order brought to an address."""
    home = scenario.tables()["markets"][market].get("home_delivery")
    if home is None or c.order.delivery <= 0 or "market.local_delivery" in ov or scenario.tables()["models"][model].get("fulfil_fee"):
        return None
    h = scenario.build(market, model, {**ov, "market.local_delivery": home})
    return (f"the numbers hold for a parcel to a locker or pick-up point, {c.order.delivery:.2f} USD. To the buyer's door it costs {h.order.delivery:.2f}: break-even {h.unit.contribution:.2f} instead of {c.unit.contribution:.2f}, "
            f"{h.beat_share:.0%} of stores win instead of {c.beat_share:.0%}. Offer the locker first, or charge the difference for the door")


LEGAL = re.compile(r"GPSR|VAT|[Rr]egist|[Ll]icen|[Pp]ermit|[Rr]epresentative|[Cc]ertificat|[Pp]ackag|authori[sz]|declar|\bban|LUCID")


def ad_markup(home: str) -> float:
    """What a resident pays on top of ad money because the home cards are refused: the middle of the reseller's range, 0 where no fact says so."""
    f = listings.load().facts.get(f"{home.lower()}.ads.reseller_markup")
    return sum(map(float, f["value"].split("-"))) / 200 if f else 0.0


ABOUT_MONEY = re.compile(r"Stripe|Shopify Payments|PayPal|[Pp]ayout|Based there:|Fixed cost|\b(cards?|dollars?)\b")        # what follows a seller abroad: how to pay for ads and be paid
ABOUT_GOODS = re.compile(r"GPSR|China|\b([Pp]arcels?|[Pp]ackaging|[Cc]ouriers?|[Rr]efus\w+|[Dd]uty|[Dd]ropship\w*|[Ww]holesale\w*|[Cc]osmetics|[Tt]oys|[Aa]pparel|[Gg]oods|stock|deliver\w*|cash)\b")


def blockers(card: dict, resident: bool, digital: bool = False, record: bool = False, duties_first: bool = True) -> list[str]:
    """Lines of a country card that concern this owner. A card marks some lines for people who live there, some for people who do not.
    record: a merchant of record sells in its own name, so the owner needs no payment account, VAT number or company in the buyer's country."""
    skip = "From abroad:" if resident else "Based there:"
    out = [b for b in card.get("blockers", []) if not b.startswith(skip) and not (digital and ABOUT_GOODS.search(b)) and not (record and b.startswith("From abroad:") and re.search("VAT|Stripe|company", b))]
    return sorted(out, key=lambda b: not LEGAL.search(b)) if duties_first else out


def seller_access(platform: dict, home: str) -> str:
    """The platform card names a few homes. For any other, a fact about payments in that very country beats the general line."""
    if home in platform["seller_access"]:
        return platform["seller_access"][home]
    f = listings.load().facts.get(i := f"{platform['id']}.payments.{home.lower()}.supported")
    return f"{f['claim']}: {f['value']} [F:{i}]" if f else platform["seller_access"].get("other", "unknown")


def google_instead(market: str, model: str, ov: dict, c: scenario.Case) -> str | None:
    """A model priced on Meta can be cheaper on Google Shopping. Said only where the click price of the market was read, and from 10% less."""
    raw = scenario.tables()["models"][model]
    if ov.get("channel", raw["channel"]) != "meta" or raw["supply"] == "none" or "google_click" not in scenario.tables()["markets"][market]:
        return None
    g = scenario.build(market, model, {**ov, "channel": "google_shopping"})
    if g.median_cpa > 0.9 * c.median_cpa:
        return None
    return (f"{model} in {market}: priced on Meta at {c.median_cpa:.2f} USD an order ({c.beat_share:.0%} of stores win); on Google Shopping {g.median_cpa:.2f} ({g.beat_share:.0%}), for goods people already search for by name or type. "
            f"Read the click price in Keyword Planner, then rerun with [overrides.{model}] channel = \"google_shopping\"")


def feasibility() -> dict:
    with open(ROOT / "results" / "feasibility.csv", encoding="utf-8") as fh:
        return {(r["market"], r["model"], int(r["capital"])): r for r in csv.DictReader(fh)}


def first_test(c: scenario.Case, stop: float) -> dict:
    """What one product test costs and how many fit under the stop, the store's monthly bills included."""
    be = c.unit.contribution
    if be <= 0:
        return {"breakeven_cpa": round(be, 2), "products_affordable_now": 0, "note": "loses money before any advertising"}
    ads = max(3 * be, min(5 * be, CLICKS * c.click))       # Google: enough for the clicks that judge a page, unless the hard stop comes first
    per = ads + c.test_cost + (c.test_moq * c.unit_landed * c.test_markup if c.stock else 0)
    months = lambda n: math.ceil(n * ads / (0.6 * be) / 30)       # noqa: E731  tests one after another, 0.6 break-evens a day
    n = max((n for n in range(1, 11) if n * per + months(n) * c.fixed_month <= stop), default=0)
    return {"breakeven_cpa": round(be, 2), "median_new_store_cpa": round(c.median_cpa, 2), "ads_per_product_usd": round(ads, 2),
            **({"ads_per_product_as_the_ads_manager_shows_it_usd": round(ads / (1 + c.ad_tax), 2), "ad_tax_and_fees": round(c.ad_tax, 4),
                "ad_tax_note": f"tax and platform fees put {c.ad_tax:.1%} on top of the spend on the screen, and break-even holds them: `adtest ... --ad-tax {c.ad_tax:.4g}`. A card's own currency markup is not in it: add it there"} if c.ad_tax > 0.001 else {}),
            "all_in_per_product_usd": round(per, 2), "products_affordable_now": n, "monthly_bills_usd": round(c.fixed_month, 2), "months_of_bills": months(n), "give_up_after_products": 10,
            "note": ("planned at 3 break-evens a product on average; look every day, a single test may run to 5" if ads == 3 * be else
                     f"planned at {ads / c.click:.0f} clicks a product: {CLICKS} without an order end a test, and 5 break-evens end it whatever happens")}


def goods_are(c: scenario.Case) -> str:
    """Wholesalers quote either way, and the two differ by the whole VAT."""
    if c.goods_hold_vat:
        return "every goods cost here is what you pay WITH VAT inside: this owner is not registered and gets none back"
    if c.order.vat:
        return f"every goods cost here is BEFORE VAT ({c.order.vat:.0%}), which a registered seller gets back: divide a quote that holds VAT by {1 + c.order.vat:g}"
    return "no VAT leaves the price in these figures: a goods cost here is what you pay"


def product_bar(market: str, model: str, ratio: float = 1.25, override: dict | None = None, stop: float | None = None) -> dict | None:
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
        there = scenario.build(market, model, {**ov, "model.base_price": base * mult, f"model.{key}": lo})
        test = first_test(there, stop) if stop else {}
        out.append({"price_usd": round(price, 2), "max_goods_usd": round(there.order.goods, 2),
                    **({"test_money_per_product_usd": test["all_in_per_product_usd"], "products_that_fit_your_stop": test["products_affordable_now"]} if test else {})})
    wins = scenario.build(market, model, ov | {"model.base_price": base})
    share = 0.5 * (1 + math.erf(math.log(ratio) / wins.sigma / math.sqrt(2)))
    return {"rule": f"goods cost at most this, so that the break-even cost per order is {ratio:g} times what a typical new store pays: about {share:.0%} of such products then pay for their ads. "
                    "None = no goods cost is low enough at this price", "goods_are": goods_are(wins), "by_price": out,
            **({"click_usd": round(wins.click, 2), "click_note": "the limits hold at this click price only. Read the real one in Keyword Planner and give it as market.google_click_usd before you write to a dealer"} if wins.click else {})}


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


def _verdicts(rows: list[dict], runs: int, caps: list[tuple[float, str]]) -> bool:
    """Replaces table figures by own simulations. caps: most USD of ads a day for each row, and whose limit that is. False when numpy is not installed."""
    try:
        from . import studies
    except ImportError:
        return False
    got = studies.pmap(_own_figures, [(x["market"], x["model"], x["money_for_this_bet_usd"], x["stop_this_bet_after_losing_usd"], x["_override"], runs, cap) for x, (cap, _) in zip(rows, caps)])
    for x, s, (cap, whose) in zip(rows, got, caps):
        c = scenario.build(x["market"], x["model"], x["_override"])
        x |= {"verdict": studies.verdict(c, s, x["unsourced_inputs"]), "p_loss_1y": round(s["p_loss"], 3), "profit_p50_1y": round(s["profit_p50"]), "profit_p95_1y": round(s["profit_p95"]),
              "beat_share": round(c.beat_share, 3), "ads_spent_in_the_typical_year_usd": round(s["ad_spend_p50"]), "products_tested_on_average": round(s["tests_mean"], 1),
              "average_result_without_the_best_twentieth_usd": round(s["profit_mean_without_best_5pct"]), "ads_a_day_in_the_best_twentieth_usd": round(s["peak_spend_p95"]),
              "figures_from": f"{runs} simulated years at this money, this stop and {x['fx_loss_pct']}% lost in currency conversion, never over {cap:,.5g} USD of ads a day ({whose})"
              + (f", with {', '.join(f'{k} = {v}' for k, v in x['_override'].items() if k != 'common.fx_loss')}" if len(x["_override"]) > 1 else "")}
    return True


def income_paths(intake: dict) -> list[dict] | None:
    """For an owner who can write software: ways to earn the first money that need no ad budget, soonest money first."""
    if not any(re.search(r"develop|program|software|code|coding|engineer", str(x), re.I) for x in intake.get("skills", [])):
        return None
    return [{k: x[k] for k in ("id", "name", "start_cost_usd", "fee", "payout_mena", "first_step", "stop_rule")} for x in _toml("data/dev_paths.toml")["path"][:3]]


def running_store(intake: dict) -> dict | None:
    """The owner already sells: that store is the first path, a new one is compared with it."""
    sales, profit, shops = _number(intake, "store_sales_month_usd", 0.0), _number(intake, "store_profit_month_usd", None, below_zero=True), intake.get("store_and_ads_accounts", [])
    if not sales and not profit and not shops:
        return None
    named = {str(x).lower() for x in shops}
    elsewhere = sorted(named & {p["id"] for p in _toml("data/platforms.toml")["platform"]} - {"shopify"})
    if elsewhere and "shopify" not in named:        # the loop and `calibrate`'s export reader know Shopify only
        steps = [f"No code here reads {', '.join(elsewhere)}. Each week by hand from its settlement file, one row an order: day, item, price, commission, delivery, other fees, refund, ad spend, paid on. `rb.next`, table for a shop outside Shopify",
                 "`calibrate <market> <model> --counts placed=..,delivered=..,average=..,ads=..,refunded=.. --fx .. --goods ..` with one closed month (`prepaid=all` where the marketplace takes the money): its own cost per order beats every number in this repo from about 100 orders on"]
    else:
        steps = ["`rb.go-live` step 1b: connect it read-only, all caps from its own last 30 days",
                 "`calibrate` its order and ad exports: its own cost per order and refusals beat every number in this repo from about 100 orders on"]
    out = {"what": f"a store that sells {sales:,.0f} USD a month" if sales else f"accounts at {', '.join(shops)}. Ask whether that store sells, how much a month and what stays after all costs (`store_sales_month_usd`, `store_profit_month_usd`). If it does, this path comes before every option below; if it is empty, skip it",
           "steps": steps + ["`cash state/cash.toml`: 90 days of bank balance before one more dollar goes into ads",
                     "Raise what works there: ads by 30% steps while the last 7 days cost 70% of break-even or less (`adtest`), then a second product, then a second country of the same store",
                     "Then `show rb.next`: new country, marketplace, own store, second store or purchase, each with its test and the number that decides"]}
    if profit is not None and profit <= 0 and (sales or profit):
        out["loses"] = f"it loses {-profit:,.0f} USD a month: repair or close it first (`find <problem> --kind failure`, `rb.month-close`, `rb.close`). No new store, country or budget before three months over zero" if profit else "it earns nothing: find the leak first (`rb.month-close`), before a new store, country or budget"
    elif profit:
        out["compare"] = f"it earns about {profit * 12:,.0f} USD a year. An option below has to beat what the same money and hours add there"
    return out


def _number(intake: dict, key: str, default, below_zero: bool = False):
    """An amount from the intake. 0 is an answer, not a blank; a negative or endless sum is a slip of the pen that would earn money on paper."""
    v = intake.get(key)
    if v is None or v == "":
        return default
    try:
        x = float(v)
    except (TypeError, ValueError):
        x = math.nan
    if not math.isfinite(x) or (x < 0 and not below_zero):
        raise ValueError(f"{key} = {v!r}: give an amount in USD, 0 or more" if not below_zero else f"{key} = {v!r}: give an amount in USD")
    return x


def by_hand(x: dict, c: scenario.Case) -> list[str]:
    """What stays with people. Hours are not known here: write them down in the first two weeks."""
    shopify = "shopify" in x["platforms"]
    out = ["every day: read orders, ad spend and stops in the panel, pause ads yourself" if not shopify else "on Shopify the loop reads and pauses each day; on another platform of this option you do"]
    if c.order.cod_share >= 0.1 and scenario.tables()["models"][c.model].get("listed") is not True:
        out.append("every day: confirm each cash order by message or call before it ships")
    if c.stock:
        out.append("each week: count, reorder and pack stock, or pay somebody who does")
    elif scenario.tables()["models"][c.model]["supply"] != "none":
        out.append("every day: hand new orders to the supplier" + (" (`ops handoff` writes the file)" if shopify else ""))
    return out + ["customer mail, supplier payments, every signature for money, monthly tax papers"]


def short(r: dict) -> dict:
    """The ten numbers an owner hears first. The whole answer stays in `choose` without --short."""
    keep = ("route", "model", "market", "platforms", "verdict", "p_loss_1y", "profit_p50_1y", "money_for_this_bet_usd", "stop_this_bet_after_losing_usd", "release_first_usd", "unsourced_inputs", "stays_by_hand", "win")
    out = {k: r[k] for k in ("answer", "gate", "running_store", "total_stop_usd", "monthly_loss_limit_usd") if k in r}
    out["options"] = [{k: x[k] for k in keep if k in x} | {"products_to_test": x["first_test"]["products_affordable_now"], "product_must": x["product_must"]["by_price"] if x.get("product_must") else None} for x in r["options"]]
    out["listing_tests"] = [{k: x[k] for k in ("route", "model", "market", "platforms") if k in x} for x in r["listing_tests"]]
    return out | {"blocked": len(r["blocked"]), "notes": r["notes"], "rest": "seller access, blockers, papers and reasons: the same command without --short"}


def choose(intake: dict, top: int = 6, simulate: bool = True) -> dict:
    home = intake["residence"].upper()
    capital = _number(intake, "capital_usd", None)
    if capital is None:
        raise ValueError("capital_usd is missing: the money the owner puts in, in USD")
    ads = intake.get("ad_money", True) and _number(intake, "ads_per_day_usd", 1.0) > 0       # 0 USD of ads a day is an owner without ad money
    if intake.get("total_loss_limit_usd") is None:
        raise ValueError("total_loss_limit_usd is missing. Ask the owner for two numbers: the money they put in (capital_usd) and the most of it they accept to lose for good")
    total = min(_number(intake, "total_loss_limit_usd", 0.0), capital)
    monthly = min(_number(intake, "monthly_loss_limit_usd", capital * 0.3), total)
    company = {x.upper() for x in intake.get("has_company_in", [])}
    given = scenario.one_name(intake.get("overrides"))        # the owner's own numbers, same keys as `--set`
    own, per_model = {k: v for k, v in given.items() if not isinstance(v, dict)}, {k: scenario.one_name(v) for k, v in given.items() if isinstance(v, dict)}     # [overrides.dealer_dropship]: that model only
    if odd := set(per_model) - set(scenario.tables()["models"]):
        raise ValueError(f"[overrides.{odd.pop()}]: no such model. Models: {', '.join(scenario.tables()['models'])}")
    want = {m.upper() for m in intake.get("markets", [])}
    wanted = list(intake.get("want_models", []))
    if odd := set(wanted) - set(scenario.tables()["models"]):
        raise ValueError(f"want_models: no model {odd.pop()}. Models: {', '.join(scenario.tables()['models'])}")
    known = scenario.tables()["markets"]
    cards = {c["id"]: c for c in _toml("data/countries.toml")["country"]}
    if bad := sorted(m for m in want | {home} if len(m) != 2 or not m.isalpha() or (m in want and m not in known and m not in cards)):
        raise ValueError(f"unknown country code {', '.join(bad)}: use two-letter ISO codes with a card in data/countries.toml or a block in data/model/markets.toml")
    if intake.get("goal", "") not in ("", "income", "growth"):
        raise ValueError(f"goal = {intake['goal']!r}: use income (money to live on within months), growth (build a business) or leave it empty")
    refuse = set(intake.get("exclude_models", []))
    routes = {r["id"]: r for r in _toml("data/routes.toml")["route"]}
    plats = {p["id"]: p for p in _toml("data/platforms.toml")["platform"]}
    feas = feasibility()
    budgets = sorted({k[2] for k in feas})
    rows, blocked, reached = [], {}, set()
    paths = _toml("data/model/paths.toml")
    markup = ad_markup(home)
    limit = allowance(home, home in company) if ads else None
    per_day = _number(intake, "ads_per_day_usd", 0.0)
    # An EU trader under the VAT limit owes the home VAT on ads billed from another member state and never gets it back, F:eu.vat.exempt_buys_services
    vat_on_ads = known[home]["vat"] if intake.get("vat_registered") is False and home in goods.EU and home in known else 0.0
    refused = listings.load().facts.get(f"{home.lower()}.ads.card_refused")
    if refuse:
        blocked["exclude_models"] = f"left out at the owner's wish: {', '.join(sorted(refuse))}"
    for m in sorted(want - set(known)):
        blocked[f"market {m}"] = f"no parameters in data/model/markets.toml: this is missing data, not a verdict. Read `show {m}`, add the numbers it lists as unknown, then rerun"
    for path in paths["path"]:
        r, simulated = routes[path["route"]], path["evidence"] == "simulated"
        base = home
        if r["residence"] != (home if home in KNOWN else "other"):
            base = next((c for c in sorted(company - {home}) if r["residence"] == "other" and c in r.get("home_in", []) and c not in KNOWN), None)      # through the owner's company abroad
            if base is None:        # a card for residents of another country
                continue
        if r.get("person_only") and home in company:
            blocked[r["id"]] = "only for a person without a company"
            continue
        if base not in r.get("home_in", [base]):
            blocked[r["id"]] = f"not open to a resident of {base}: {r['title']}"
            continue
        reached |= {(m, model) for m in expand(r["sells_to"], base) for model in path["models"]}
        if (r["id"], home) in NOT_FOR and r.get("company_in") not in company:
            blocked[r["id"]] = NOT_FOR[r["id"], home]
            continue
        models = path["models"]
        if simulated and not ads:
            if not (models := path.get("without_ads", [])):
                blocked[r["id"]] = "needs ad money, and the owner has none"
                continue
            simulated = False
        owned = r.get("company_in") in company       # its yearly cost is paid anyway
        fixed = 0 if owned else r["yearly_cost_usd"] + r.get("upfront_cost_usd", 0)
        if fixed > MAX_FIXED_SHARE * capital:
            blocked[r["id"]] = f"fixed cost {fixed:.0f} USD a year is over {MAX_FIXED_SHARE:.0%} of the capital: opens at {fixed / MAX_FIXED_SHARE:.0f} USD"
            continue
        money = capital - fixed
        bet = bet_size(money)
        tier = max([b for b in budgets if b <= bet], default=None)
        if simulated and tier is None:
            blocked[r["id"]] = f"{money:.0f} USD is under the smallest simulated budget of {budgets[0]}"
            continue
        stop = min(0.35 * bet, monthly / OVERRUN, total * bet / (money or 1) / OVERRUN)
        for market in expand(r["sells_to"], base):
            if want and market not in want:
                continue
            for model in models:
                if model in refuse:
                    continue
                ov = {"common.fx_loss": r["fx_loss_pct"] / 100, **own, **per_model.get(model, {})}
                if intake.get("vat_registered") is False and market == home:       # under the limit: no VAT leaves the price, and none on costs comes back
                    ov = {"common.cost_vat": known[home]["vat"], **ov, "market.vat": 0.0}
                if vat_on_ads:
                    ov = {"common.ad_markup": vat_on_ads, **ov}
                if markup and market != home and base == home:       # the home market's own ad price holds it already
                    ov = {"common.ad_markup": markup, **ov}
                ov = scenario.model_terms(market, model, ov)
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
                shops_there, gap = [p for p in path["platforms"] if p not in ELSEWHERE or ELSEWHERE[p] == market], None
                if model == "marketplace_local" and r["residence"] == "other":       # the numbers are a marketplace's fees: a web shop is not the place
                    place = paths["marketplaces"][market]
                    shops_there = place["cards"]
                    if not shops_there:
                        gap = (f"the numbers are the fees of {place['fees']}, and this repo has no card for it: who may sell, how it pays out and which papers it wants are not known here. "
                               f"Read its own seller page first; `show {market}` holds the fees that were read")
                        if market != base:
                            blocked.setdefault(f"marketplace_local: no platform card for {place['fees']}, so nobody here can say whether a seller from {base} may list there. Missing work, not a verdict", []).append(market)
                            continue
                    if market != base and base not in place.get("also", []) and (place.get("open_to") == "residents" or place.get("open_to") == "EU" and base not in goods.EU):       # as far as anybody read
                        blocked.setdefault(f"marketplace_local: {place['fees']} is read as open to {'local residents' if place['open_to'] == 'residents' else 'firms from the EU'} only, nothing found for a seller from {base}. Ask it in writing first", []).append(market)
                        continue
                row = {"route": r["id"], "model": model, "market": market, "platforms": shops_there, **({"platform_missing": gap} if gap else {}), "money_for_this_bet_usd": round(bet, 2),
                       "stop_this_bet_after_losing_usd": round(stop, 2), "model_confidence": scenario.tables()["models"][model]["confidence"]}
                if simulated:
                    row |= {"bet": (f"one of 4 bets: {bet:.0f} of {money:.0f} USD" if money >= 4 * ONE_BET else f"{bet:.0f} of {money:.0f} USD: more does not raise the odds of one untested store, the rest waits for a winner" if bet < money else "all the money in one store")}
                    row |= {"verdict": f["verdict"], "p_loss_1y": float(f["p_loss"]), "profit_p50_1y": float(f["profit_p50"]), "profit_p95_1y": float(f["profit_p95"]),
                            "beat_share": round(c.beat_share, 3), "figures_from": f"results/feasibility.csv, row of {tier} USD with a stop at 35%", "ad_channel": ov.get("channel", scenario.tables()["models"][model]["channel"]), "unsourced_inputs": f["unsourced_inputs"].split(), "first_test": first_test(c, stop)}
                elif path["evidence"] == "simulated":
                    test = listings.no_ads_test(c, path["platforms"][0])
                    if test["left_per_order_before_your_time_usd"] <= 0:
                        blocked.setdefault(f"{model} without ads: loses money on every order, with these numbers", []).append(market)
                        continue
                    if test["money_needed_first_usd"] > stop:
                        blocked.setdefault(f"{model} without ads: the first lot and its photos cost {test['money_needed_first_usd']:.0f} USD, over the stop", []).append(market)
                        continue
                    row |= {"verdict": "listing test", "first_test": test}
                else:
                    row |= {"verdict": "listing test", "first_test": listings.first_test(c.order.price, c.order.goods + c.order.inbound, home, money)}
                if base != home:
                    row["through_company_in"] = f"{base}: that company is the seller. Its owner lives in {home}: have the bank, the payment provider and a tax adviser in both countries confirm it in writing first"
                abroad_card = base != home or (r.get("company_in") in company and r.get("company_in") != home)      # ads paid by the card of a company the owner already has elsewhere
                at_home = market == home and c.order.platform_pct > 0 and scenario.tables()["models"][model]["channel"] == "marketplace_ads"       # marketplace ads are paid in home currency [K]
                rows.append(row | {"fx_loss_pct": r["fx_loss_pct"], "_route": r, "_override": ov, "_rank": (fixed, r["fx_loss_pct"]), "_card": not (abroad_card or at_home)})
    for m, model in sorted({(m, model) for m, model, _ in feas if m in (want or {home})} - reached):
        blocked.setdefault(f"{model}: simulated, but no route card says how a resident of {home} gets paid for it there", []).append(m)
    best: dict[tuple, dict] = {}
    for x in rows:      # the same market and model can be reached by several routes: keep the cheapest to hold, then the one that loses least in currency. The size of a bet says nothing about the route
        k = (x["model"], x["market"], x["route"] if x["verdict"] == "listing test" else "")
        if k not in best or x["_rank"] < best[k]["_rank"]:
            best[k] = x
    for x in rows:
        del x["_rank"]
    sims = [x for x in best.values() if x["verdict"] != "listing test"]
    capped = limit if limit and limit["kind"] == "law" and not per_day else None
    near, without, modelled = [], [], False
    if simulate:
        near = sorted((x for x in sims if ORDER[x["verdict"]] <= 3 and x["first_test"]["products_affordable_now"] >= 1), key=lambda x: (ORDER[x["verdict"]] > 2, rank(x, home, wanted)))[:max(12, top)]
        free = [(per_day, "the owner's limit") if per_day else (ads_ceiling(x["stop_this_bet_after_losing_usd"]), "no limit given: this model's ceiling, `ads_ceiling` in playbook/choose.py") for x in near]
        told = [(min(cap, capped["usd_a_day"]), f"the yearly card allowance of {home}") if capped and x["_card"] and capped["usd_a_day"] < cap else (cap, whose) for x, (cap, whose) in zip(near, free)]
        if near and told != free:
            without = [dict(x) for x in near]
            _verdicts(without, 1200, free)
        if near and (modelled := _verdicts(near, 1200, told)):
            sims = [x for x in sims if x in near or ORDER[x["verdict"]] > 2 or x["first_test"]["products_affordable_now"] < 1]       # everything shown was simulated with the owner's own figures
        if capped and without:
            brief = lambda x: {k: x[k] for k in ("model", "market", "verdict", "p_loss_1y", "profit_p50_1y", "profit_p95_1y")}       # noqa: E731
            capped["result_with_and_without_it"] = [{"with": brief(x), "without": brief(y)} for x, y, (cap, _), (more, _) in zip(near, without, told, free) if cap != more and min(ORDER[x["verdict"]], ORDER[y["verdict"]]) <= 2]
    if capped and not modelled and capped["usd_a_day"] < START_CAP:        # the table knows no card allowance: a pass there says nothing about a store that may spend this little
        without = [x for x in sims if x["_card"] and ORDER[x["verdict"]] <= 2]
        sims = [x for x in sims if x not in without]
        for x in without:
            blocked.setdefault(f"{x['model']}: the table holds no figure for ads inside the yearly card allowance of {home}, {capped['usd_a_day']:.2f} USD a day. Rerun without --table, with numpy installed", []).append(x["market"])
    for x in sims:
        if ORDER[x["verdict"]] > 2:
            blocked.setdefault(f"{x['model']} {x['verdict']}", []).append(x["market"])
        elif x["first_test"]["breakeven_cpa"] <= 0:
            blocked.setdefault(f"{x['model']}: loses money on every order before any ad, with these numbers", []).append(x["market"])
        elif x["first_test"]["products_affordable_now"] < 1:
            blocked.setdefault(f"{x['model']}: one product test and a month of bills are over the stop", []).append(x["market"])
    good = sorted((x for x in sims if ORDER[x["verdict"]] <= 2 and x["first_test"]["products_affordable_now"] >= 1),
                  key=lambda x: rank(x, home, wanted))[:top]
    legal = _toml("data/legal.toml")["legal"]
    shops: dict[tuple, dict] = {}
    for x in (x for x in best.values() if x["verdict"] == "listing test"):       # one row per route and model, markets together
        y = shops.setdefault((x["route"], x["model"]), {**x, "market": []})
        y["market"].append(x["market"])
    for x in [*good, *shops.values()]:
        r = x.pop("_route")
        on_card = x.pop("_card", False)
        ov = x.pop("_override", None) or {}
        if x in good:
            f, case = x["first_test"], scenario.build(x["market"], x["model"], ov)
            if told := to_the_door(x["market"], x["model"], ov, case):
                x["delivery_assumed"] = told
            if told := turning_refusals(x["market"], x["model"], ov, case):
                x["refusals_assumed"] = told
            f["keep_kill_table"] = [f"spent {k['spend_usd']}: " + (f"drop under {k['min_orders_to_continue']} orders, " if k['min_orders_to_continue'] else "too early to drop, ") + f"a winner so far from {k['min_orders_to_scale']}, raise by 30% while the last 7 days cost 70% of break-even or less"
                                    for k in adtest.table(f["breakeven_cpa"], f["median_new_store_cpa"], multiples=(1, 2, 3, 5))]
            x["product_must"] = product_bar(x["market"], x["model"], override=ov, stop=x["stop_this_bet_after_losing_usd"])
            cap = per_day or (capped["usd_a_day"] if capped and on_card else 0)
            x["win"] = f"win {x['market']} {x['model']} {x['money_for_this_bet_usd']:g} --stop {x['stop_this_bet_after_losing_usd']:g}" + (f" --ads-per-day {cap:g}" if cap else "") + (" --set " + " ".join(f"{k}={v}" for k, v in ov.items()) if ov else "")
            if f["monthly_bills_usd"] > 0 and "model.fixed_month" not in ov and x["platforms"] and plats[x["platforms"][0]].get("monthly_cost_usd") == 0:
                x["monthly_bills_are"] = (f"a guess of {f['monthly_bills_usd']:.0f} USD a month for {scenario.params.load_raw('models')[x['model']]['fixed_month']['why']}. The plan of {x['platforms'][0]} itself costs 0: if nothing else is paid, "
                                          f"set \"model.fixed_month\" = 0 under [overrides.{x['model']}] and rerun, more tests fit then")
            n = f["products_affordable_now"]
            tests, bills = n * f["all_in_per_product_usd"], f["months_of_bills"] * f["monthly_bills_usd"]
            x["release_first_usd"] = min(round(tests + bills), x["stop_this_bet_after_losing_usd"])
            x["release_rule"] = (f"{n} product tests at {f['all_in_per_product_usd']:.0f} = {tests:.0f} USD, plus {f['months_of_bills']} month(s) of store plan and apps at {f['monthly_bills_usd']:.0f} = {bills:.0f}. "
                                 f"The typical year of this option ends at {x['profit_p50_1y']:.0f}. The rest of the money stays where it is until a product passes; the stop is a ceiling, not a budget. "
                                 f"The count is for the average product at {case.order.price:.2f} USD, which usually fails. The product that `product_must` or `win` asks for costs more to test: `products_that_fit_your_stop` there, and rerun with its price_usd and goods_usd under [overrides.{x['model']}] before money is released")
            if other := google_instead(x["market"], x["model"], ov, case):
                x["cheaper_channel"] = other
        x["seller_access"] = {p: seller_access(plats[p], home) for p in x["platforms"]}
        x["not_verified"] = r["unverified"][:3]
        channel = ov.get("channel", scenario.tables()["models"][x["model"]]["channel"])
        x["stays_by_hand"] = by_hand(x, scenario.build(x["market"] if isinstance(x["market"], str) else x["market"][0], x["model"], ov))
        x["automation"] = ("no code here runs this platform: work by its panel, connector or export" if "shopify" not in x["platforms"]
                           else "the daily loop can read and guard it if the store is on Shopify and the ads on Meta" if channel == "meta"
                           else f"this option is priced on {channel}: the loop reads the store, takes those ads from state/other_ads.csv (`OTHER_ADS=csv`, one row a day), judges them and says what to pause by hand. "
                                f"On Meta the numbers are worse: `unit {x['market'] if isinstance(x['market'], str) else x['market'][0]} {x['model']} --set channel=meta`")
        markets = [x["market"]] if isinstance(x["market"], str) else x["market"]
        lang = sorted({LANGUAGE.get(m, "ar") for m in markets} - set(intake.get("languages", [])))
        if lang:
            x["languages_the_owner_cannot_check"] = lang
        digital = scenario.tables()["models"][x["model"]]["supply"] == "none"
        record = digital and set(x["platforms"]) <= {"gumroad", "lemonsqueezy", "polar"}
        seats = company | {home}
        abroad = [] if home in markets else [f"{home}, where the owner lives: {b}" for b in blockers(cards.get(home, {}), True, digital, duties_first=False) if ABOUT_MONEY.search(b)]
        x["before_the_first_order"] = ([x["platform_missing"]] if "platform_missing" in x else []) + abroad + r["risks"][:3] + [f"{m}: {b}" for m in markets[:2] for b in blockers(cards.get(m, {}), m in seats, digital, record)]
        if not digital:
            x["before_the_first_order"] += [line for m in markets[:2] for line in goods.from_abroad(m, home, company)]
        if len(markets) > 2:
            x["before_the_first_order"].append(f"the same for each other country before it opens: {', '.join(f'`show {m}`' for m in markets[2:5])}" + (f" and {len(markets) - 5} more" if len(markets) > 5 else ""))
        x["legal_list"] = [f"legal {m}" if m in legal else f"{m}: no list in this repo. That is missing work, not permission: `show {m}`, then its ministry's site" for m in dict.fromkeys([*markets[:3], home])]
        x["money_limits"] = [f"{p}: {CAPS[p][0]}" for p in x["platforms"] if p in CAPS and x["money_for_this_bet_usd"] > CAPS[p][1]]
    held = float(intake.get("goods_on_hand_usd", 0))
    words = " ".join(str(intake.get(k, "")) for k in ("goods_note", "goods_plan")).strip()
    own_goods = None
    if words:
        carry = [x for x in [*good, *shops.values()] if x["model"] in goods.OWN]
        shown = sorted({x["model"] for x in carry})
        own_goods = {"goods": words, "read_as": goods.classes(words), "papers": [line for m in sorted(want | {home}) for line in goods.papers(words, m) + goods.from_abroad(m, home, company)],
                     "options_that_sell_them": shown or "none: every option here sells somebody else's goods or files",
                     "why_not": {k: v for k, v in blocked.items() if k.split()[0].strip(":") in goods.OWN},
                     **({"road": "own goods from outside the EU into it: `show rb.export`, trade buyers before papers, papers before ads"} if goods.outside(home, company) and want & goods.EU else {})}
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
    if capped and not good and (open_ := [x for x in without if ORDER[x["verdict"]] <= 2]):
        named = ", ".join(f"{x['model']} in {x['market']}" for x in open_[:4])
        answer = (f"no store with bought ads inside the yearly card allowance of {home} ({capped['usd_a_day']:.2f} USD a day). Without that limit {len(open_)} option(s) pass as a bounded test ({named}). "
                  "First get the lawful way past it in writing (`ad_allowance`), then rerun with `ads_per_day_usd` set to what it allows. " + ("Until then listing tests only: no ads" if shops else "Until then: no start"))
    if good and "inside the possible range" in good[0].get("refusals_assumed", ""):
        answer += ". Before stock or ads get the refusal rate from two couriers in writing: `refusals_assumed` of the first option says from which rate on it loses"
    if own_goods and not isinstance(own_goods["options_that_sell_them"], list):
        answer = f"no option below sells the owner's own goods ({words}): see `own_goods` for what closed those models and the papers to get first" + (", and `show rb.export` for the road into the EU" if "road" in own_goods else "") + ". For the rest: " + answer
    if weak := [x for x in good if CORE & set(x["unsourced_inputs"]) and ORDER[x["verdict"]] < ORDER[good[0]["verdict"]]]:
        answer += f". {len(weak)} option(s) further down look better only on figures nobody has sourced ({weak[0]['model']} in {weak[0]['market']}): measure those before you believe them"
    if (income := income_paths(intake)) and (not good or intake.get("goal") == "income"):
        answer = f"paid work as a developer first: `income_paths`, {income[0]['id']} before the others. " + ("The typical year of every store below ends under zero, so none is an income. " if good else "") + "For a store: " + answer
    store = running_store(intake)
    if store:
        answer = ("the running store first, see `running_store`; a new one is a side bet to compare with it. " if intake.get("store_sales_month_usd") or intake.get("store_profit_month_usd")
                  else f"first ask whether the store at {', '.join(intake['store_and_ads_accounts'])} already sells: if so, `running_store` comes before everything below. ") + "For a new store: " + answer
    if wanted:
        missed = [w for w in wanted if not any(x["model"] == w for x in [*good, *shops.values()])]
        better = next((x for x in sorted(good, key=lambda x: rank(x, home)) if x["model"] not in wanted), None)
        mine = next((x for x in good if x["model"] in wanted), None)
    gate = f"Cards of {home} are refused by the ad platforms [F:{refused['id']}]. No paid test before the owner has a legal way to pay for ads, its markup in writing, and knows who owns the ad account" if refused and good else None
    if gate:
        answer = "not yet: settle `gate` first. Then: " + answer
    notes = ["A stop is a trigger, not a floor: bills already under way usually take the loss 10 to 40% past it. The stops printed here already sit that far inside the limits the owner gave.",
             "Doing nothing keeps the capital. Every option has to beat that after tax and the owner's hours; neither is in the simulation.",
             "What would make the first option pay in most years, in goods cost, price and ad cost: the line under `win` of each option (`python3 -m playbook win ...`, it carries this owner's stop and VAT). Take that goods cost to three suppliers before money moves.",
             "Read the route card and the country card of the option (`show <id>`), then rerun `sim` with the owner's own numbers."]
    if income:
        notes.append("`income_paths` holds the first 3 of 12: `find developer --kind path` for all. Counts of app and plugin stores say most products there never sell, so paid jobs come first")
    if intake.get("goal") == "income" and good:
        notes.append("Goal is income: a new store pays nobody in the typical first year (`profit_p50_1y`). Keep the job or the paid work until 3 months in a row stay above zero after all costs")
    if capital < 100:
        free = [c["id"] for c in _toml("data/channels.toml")["channel"] if c["min_test_usd"] == 0]
        notes.append(f"No capital: first earn it with paid-in-advance work or orders for local goods, docs/capital.md, plan 0. Channels that cost nothing to try (`show <id>`): {', '.join(free)}")
    if not good and (near := [t for x in sorted(sims, key=lambda x: -x["beat_share"]) if x["market"] in (want or {home}) and (t := google_instead(x["market"], x["model"], x["_override"], scenario.build(x["market"], x["model"], x["_override"])))]):
        notes.append(near[0])
    if any(k.startswith("model.") for k in own) and len({x["model"] for x in best.values()}) > 1:
        notes.append(f"{', '.join(k for k in own if k.startswith('model.'))} in `overrides` was used for every model below. A goods cost belongs to one product: put the models it does not describe in `exclude_models`")
    search = min(total, 0.35 * capital)
    if monthly < search and monthly / OVERRUN < 0.35 * bet_size(capital):
        notes.append(f"The simulated year stops for good at the monthly loss limit ({monthly:.0f} USD, taken with room for bills under way). With a pause to the next month instead, up to {search:.0f} USD can go in the year: both limits are the owner's, so ask which one ends the project")
    if capped and good and (shut := [f"{y['model']} in {y['market']}" for x, y in zip(near, without) if ORDER[y["verdict"]] <= 2 < ORDER[x["verdict"]]]):
        notes.append(f"Closed only by the card allowance of {home}: {', '.join(shut)}. The figures without it stand in `ad_allowance`, with the lawful way past it")
    if wanted and missed:
        notes.append(f"Wished and not among the options: {', '.join(missed)}. The reason stands in `blocked`, in the line that begins with the model")
    if wanted and mine and better and rank(better, home) < rank(mine, home):
        notes.append(f"The owner's wish stands first. {better['model']} in {better['market']} looks better by the numbers: {better['p_loss_1y']:.0%} of years lose against {mine['p_loss_1y']:.0%} for {mine['model']}, typical year {better['profit_p50_1y']:.0f} against {mine['profit_p50_1y']:.0f}"
                     + (", and it rests on sourced inputs" if CORE & set(mine["unsourced_inputs"]) and not CORE & set(better["unsourced_inputs"]) else ""))
    if any("model.repeat_orders_90d" in v for v in (own, *per_model.values())):
        notes.append("model.repeat_orders_90d is in the numbers: break-even is per new buyer with the orders of the next 90 days, money of day 90 counted on day 1. Only a rate measured on at least 50 own buyers, 90 days after their first order, counts. A hope here turns a losing ad into a winner on paper")
    if intake.get("wants_hands_off"):
        mine = next((i for i, x in enumerate(good, 1) if "shopify" in x["platforms"]), None)
        notes.insert(0, "The owner wants it to run mostly by itself. Nothing here does: the loop reads and guards a Shopify store and pauses its ads, everything under `stays_by_hand` stays with a person. "
                     + (f"Option {mine} can live on Shopify" + ("" if mine == 1 else f"; option 1 ({good[0]['model']} on {good[0]['platforms'][0]}) cannot, so say that before the owner chooses it") if mine else "No option above lives on Shopify, so all of its daily work is by hand"))
    if intake.get("monthly_loss_limit_usd") is None:
        notes.insert(0, f"Nobody gave a monthly loss limit: {monthly:.0f} USD was assumed. It decides which options are open, so ask the owner")
    used = {r.get("company_in") for r in routes.values()} | {x["through_company_in"][:2] for x in rows if "through_company_in" in x}
    if idle := sorted(company - {home} - used):
        notes.append(f"No route here uses the owner's company in {', '.join(idle)}. That is a gap in data/routes.toml, not a verdict: write the route (payments, bank, tax) before relying on this list")
    if held > 0:
        if not words:
            notes.insert(0, "goods_note is empty: say what the goods are, some may not be sold without a listing or certificate")
        notes.insert(0, f"The owner already holds goods worth {held:.0f} USD: that decision comes first and does not need this list. docs/capital.md, section on goods, then `stock`.")
    if float(intake.get("hours_per_week", 15)) < 10:
        notes.append("Under 10 hours a week: no cash on delivery (daily confirmation calls) and one product at a time.")
    if len(good) > 1:
        notes.append("The options are alternatives. Their stops do not add up: the owner's monthly limit covers all of them together.")
    hidden = len([x for x in sims if ORDER[x["verdict"]] <= 2 and x["first_test"]["products_affordable_now"] >= 1]) - len(good)
    if hidden > 0:
        notes.append(f"{hidden} more options passed and are not shown: --top {top + hidden}")
    if intake.get("vat_registered") is None and known.get(home, {}).get("vat") and any(home in x["market"] for x in [*good, *shops.values()]):       # the setting changes the home market only
        notes.append(f"VAT was taken out of every price as if the owner were registered. If the owner is under the limit in {home}, set vat_registered = false: the break-even rises, but by less than the VAT, because VAT on goods, parcels and couriers then stays a cost")
    if intake.get("vat_registered") is False and known.get(home, {}).get("vat"):
        notes.append("vat_registered = false: VAT stays in the price, and VAT on goods, imports and couriers counts as a cost"
                     + (f". Ads bought from Meta, Google or TikTok carry {vat_on_ads:.0%} on top: the bill comes without VAT from another country, the buyer owes the home rate on it and gets nothing back (reverse charge) [F:eu.vat.reverse_charge_ads] [F:eu.vat.exempt_buys_services]. It needs a VAT number and a return before the first ad: ask the accountant" if vat_on_ads else "")
                     + ". Not added: VAT on commissions, payment fees and apps. The same rule can hold for them: ask the platform and the accountant")
    if limit and limit["kind"] == "law" and per_day > limit["usd_a_day"]:
        notes.append(f"ads_per_day_usd = {per_day:g} is over the yearly card allowance of {home}, {limit['usd_a_day']:.2f} a day. It holds only with the lawful way past it in `ad_allowance`, in writing")
    return {"answer": answer, **({"gate": gate} if gate else {}), **({"running_store": store} if store else {}), **({"income_paths": income} if income else {}), **({"own_goods": own_goods} if own_goods else {}), **({"ad_allowance": limit} if limit else {}), "capital_row_usd": round(min(capital, 3 * total)), "total_stop_usd": round(search, 2), "monthly_loss_limit_usd": monthly, "options": good, "listing_tests": list(shops.values()),
            "blocked": blocked, "notes": notes}


def load_intake(path: str | Path) -> dict:
    return tomllib.loads(Path(path).read_text(encoding="utf-8"))
