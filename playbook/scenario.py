"""Turns market + channel + model tables into an Order and a CPA. Standard library only."""

from __future__ import annotations

import csv
import functools
import math
from dataclasses import dataclass

from . import ROOT, params
from .economics import Order, Unit, share_of_stores_profitable, unit


@functools.cache
def tables() -> dict[str, dict]:
    return {n: params.values(params.load_raw(n)) for n in ("markets", "channels", "models")}


@functools.cache
def fact_confidence() -> dict[str, str]:
    from . import facts
    return {i: f["confidence"] for i, f in facts.load().facts.items()}


@functools.cache
def online_population() -> dict[str, float]:
    vals: dict[tuple[str, str], float] = {}
    with open(ROOT / "data" / "markets" / "worldbank.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            vals[r["iso2"], r["indicator"]] = float(r["value"])
    return {c: v * vals[c, "IT.NET.USER.ZS"] / 100 for (c, i), v in vals.items() if i == "SP.POP.TOTL"}


@dataclass(frozen=True)
class Case:
    market: str
    model: str
    order: Order
    unit: Unit
    median_cpa: float       # what a median new store pays for one placed order
    sigma: float
    operator_share: float
    fixed_month: float
    test_cost: float
    payout_days: int
    stock: bool
    moq: int
    lead_days: int
    test_moq: int
    test_markup: float
    unit_landed: float      # cash per stocked unit
    scale_beta: float
    scale_ref: float        # USD/day per product before CPA rises
    fatigue_days: float
    overhead_share: float
    gmv_cap: float          # most one product can sell a day in this market, USD
    organic_share: float = 0.0      # orders that cost no ad money once the listing ranks: already inside median_cpa
    click: float = 0.0              # USD a click behind median_cpa, Google Shopping only
    ad_tax: float = 0.0        # tax, platform fee and card markup on top of the spend the ad manager shows, already inside median_cpa
    goods_hold_vat: bool = False    # the goods cost is what the seller pays with VAT, because no VAT comes back
    repeat: float = 0.0        # orders a new buyer adds later; their goods are bought later too, not out of the test lot

    @property
    def beat_share(self) -> float:
        """Share of stores whose CPA is below break-even."""
        return share_of_stores_profitable(self.unit.contribution, self.median_cpa, self.sigma)


class NotApplicable(ValueError):
    pass


# Markets whose carrier prices in markets.toml are read before VAT, or had it taken out. Elsewhere the lists show what a small seller pays, or do not say.
# Not here on purpose: Austrian Post is free of VAT to 10 kg, and Belgium, Sweden and Ireland hold prices for private senders.
CARRIER_BEFORE_VAT = {"DE", "FR", "IT", "ES", "NL", "PL", "GB", "RO", "GR", "PT", "CZ", "DK", "HU", "BG", "JO"}


def one_name(override: dict | None) -> dict:
    """The ad channel is written `channel=meta`; `model.channel=meta` means the same."""
    return {"channel" if k == "model.channel" else k: v for k, v in (override or {}).items()}


def model_terms(market: str, model: str, override: dict | None) -> dict:
    """An owner knows money, not shares: price_usd = what the buyer pays, goods_usd = what one order's goods cost. Both become the names of the tables here."""
    ov = one_name(override)
    if not {"price_usd", "goods_usd"} & set(ov):
        return ov
    if market not in tables()["markets"] or model not in tables()["models"]:
        return {k: v for k, v in ov.items() if k not in ("price_usd", "goods_usd")}
    m, b = tables()["markets"][market], tables()["models"][model]
    if (p := ov.pop("price_usd", None)) is not None:
        ov["model.base_price"] = p / ov.get("market.price_level", m["price_level"])
    if (g := ov.pop("goods_usd", None)) is not None:
        price = ov.get("model.base_price", b["base_price"]) * ov.get("market.price_level", m["price_level"])
        if not isinstance(g, (int, float)) or not 0 <= g < price:
            raise ValueError(f"goods_usd = {g}: goods of one order have to cost less than its price, {price:.2f} USD")
        tax = 1 + ov.get("common.cost_vat", 0.0)
        ov |= {"model.goods": g / tax} if b["goods_mode"] == "abs" else {"model.goods_share": g * (1 + ov.get("market.vat", m["vat"])) / price}
    return ov


def build(market: str, model: str, override: dict | None = None, t: dict | None = None) -> Case:
    """override: {"market.cpm": 9, "model.goods": 5, "common.entrant": 1.0, "channel": "meta", "channel.cpa_ref": 30}
    In money, for every model: {"price_usd": 38, "goods_usd": 9}, see `model_terms`.
    Three that are in no table: model.repeat_orders_90d = orders a new buyer places again within 90 days without an ad, 0 unless given: the unit is then
    one NEW BUYER, later orders included (money of day 90 counted on day 1); common.ad_markup = what a reseller or card adds to ad money; common.cost_vat = VAT rate a seller who is not registered
    pays on costs that the tables hold before VAT and never gets back (use it with market.vat = 0)."""
    t = t or tables()
    if market not in t["markets"]:
        raise NotApplicable(f"no parameters for market {market}")
    if market not in t["models"][model]["markets"]:
        raise NotApplicable(f"{model} is not offered in {market}")
    m, b = dict(t["markets"][market]), {"repeat_orders_90d": 0.0, **t["models"][model]}
    ov = model_terms(market, model, override)
    ch_name = ov.pop("channel", b["channel"])
    if ch_name == "common" or ch_name not in t["channels"]:
        raise KeyError(f"channel {ch_name}: no such channel. Channels: {', '.join(c for c in t['channels'] if c != 'common')}")
    ch, common = dict(t["channels"][ch_name]), {"ad_markup": 0.0, "cost_vat": 0.0, **t["channels"]["common"]}
    target = {"market": m, "model": b, "channel": ch, "common": common}
    if "market.google_click_usd" in ov:       # a click price as Keyword Planner shows it; the table holds the ratio to the average behind cpa_ref
        ov["market.google_click"] = ov.pop("market.google_click_usd") / t["channels"]["google_shopping"]["click_ref"]
        m.setdefault("google_click", 0.0)
    for key, val in ov.items():
        scope, _, name = key.partition(".")
        if name not in target.get(scope, {}):
            right = {"model.goods": "model.goods_share", "model.goods_share": "model.goods"}.get(key, "")
            raise KeyError(f"override {key}: no such parameter" + (f" in {model}: it takes {right}, or goods_usd=<USD> for any model" if right and right.split(".")[1] in b else ""))
        target[scope][name] = val

    if not 0 <= (repeat := b["repeat_orders_90d"]) <= 3:
        raise ValueError(f"model.repeat_orders_90d = {repeat}: orders a buyer adds in 90 days, 0 to 3. 30 of 100 buyers coming back once = 0.3")
    price = b["base_price"] * m["price_level"]
    net = price / (1 + m["vat"])
    goods = b["goods"] if b["goods_mode"] == "abs" else b["goods_share"] * net
    inbound = duty_pct = duty_fixed = delivery = 0.0
    pay_pct, pay_fixed = m["pay_pct"] + m["ext_gateway_fee"], m["pay_fixed"]
    platform_pct = b.get("commission", 0.0)
    if b["supply"] == "china":
        inbound, duty_pct, duty_fixed = m["china_ship"], m["china_duty_pct"], m["china_duty_fixed"]
    elif b["supply"] == "domestic":
        delivery = m["local_delivery"] if ch_name != "google_search_furniture" else 0.0   # freight sits in goods_share
    elif b["supply"] == "pod":
        inbound = b["pod_ship"]
    elif b["supply"] == "stock":
        inbound, duty_pct = b["freight"], m["bulk_duty_pct"]
        delivery = b["fulfil_fee"] * m["local_delivery"] / t["markets"]["US"]["local_delivery"] if "fulfil_fee" in b else m["local_delivery"]
        if "fulfil_fee" in b:
            pay_pct = pay_fixed = 0.0           # marketplace commission covers payment
    listed = b.get("listed", False)             # own goods on a local marketplace that takes the money, prints the label and brings most visitors
    if listed:
        platform_pct, pay_pct, pay_fixed, delivery = m["mkt_commission"], 0.0, 0.0, m.get("mkt_delivery", delivery)
    tax_in = 1 + common["cost_vat"]             # goods priced as a share of the shop price already hold it: the share is taken from the whole price then
    carrier = tax_in if market in CARRIER_BEFORE_VAT else 1.0
    if b["goods_mode"] == "abs":
        goods, inbound, duty_fixed = goods * tax_in, inbound * tax_in, duty_fixed * tax_in
    cod = 0.0 if b["supply"] in ("none", "china", "pod") else m["cod_share"]
    if b.get("force_cod"):
        cod = 1.0
    if m["cod_share"] < 0.03 and not b.get("force_cod"):
        cod = 0.0
    o = Order(
        price=price, vat=m["vat"], goods=goods, inbound=inbound, duty_pct=duty_pct, duty_fixed=duty_fixed,
        delivery=delivery * carrier, pay_pct=pay_pct, pay_fixed=pay_fixed, platform_pct=platform_pct,
        return_rate=b["return_rate"], return_cost=b["return_cost"], resale=b["resale"],
        platform_fixed=m["mkt_order_fee"] if listed else 0.0, cod_share=cod, cod_confirm=m["cod_confirm"] if cod and not listed else 1.0, cod_refuse=m["cod_refuse"] if cod else 0.0,
        cod_fee=0.0 if listed else m["cod_fee"] * carrier, rto_cost=m["rto_cost"] * carrier, rto_resale=b.get("rto_resale", 0.0),
        dispute_rate=b["dispute_rate"], dispute_fee=m["dispute_fee"], handling=b["handling"], fx_pct=common["fx_loss"],
    )
    local = m["google_click"] if ch_name == "google_shopping" and "google_click" in m else m["cpm"] / ch["cpm_ref"]
    cpa = (ch["cpa_ref"] * local
           * (price / m["price_level"] / ch["aov_ref"]) ** ch.get("elasticity", common["elasticity"])
           * (1 + (m.get("ad_tax", 0.0) if m["vat"] == 0 else 0.0)) * common["entrant"] * b["cpa_adj"] * m["cpa_market_adj"] * (1 - b.get("organic_share", 0.0)))
    # What the ad platforms add for digital taxes. It comes back to nobody, registered or not.
    on_top = 1 + m.get("google_fee" if ch_name.startswith("google") else "meta_fee" if ch_name == "meta" else "", 0.0)
    if ch_name != "marketplace_ads":
        on_top *= 1 + common["ad_markup"]
    cpa *= on_top
    # A cash lead costs less than a card purchase, so the discount counts only for the orders that really are cash.
    cpa *= 1 - o.cod_share * (1 - b.get("cod_lead_adj", 1.0))
    # ad_tax: a seller registered for VAT gets it back, one under the limit pays it and keeps the VAT of the price. Never both.
    if cod == 0 and not listed:
        cpa *= m["prepaid_adj"]
    pop = online_population()
    size = math.sqrt(pop[market] / pop["US"]) if market in pop else 0.3
    # Ad money buys less reach in a small market, and CPM level scales how much a given budget buys.
    scale_ref = common["scale_ref_us"] * size * m["cpm"] / 16.08
    transit = m["china_days"] if b["supply"] == "china" else 3
    payout = m["mkt_payout"] if listed else m["payout_days"] + (transit if cod > 0.5 else 0)
    landed = goods + inbound + goods * duty_pct + duty_fixed
    u = unit(o)
    if repeat:
        u = Unit(**{k: v * (1 + repeat) for k, v in vars(u).items()})
    return Case(market, model, o, u, cpa, common["sigma"], common["operator_share"], b["fixed_month"],
                b["test_cost"], round(payout), b["stock"], int(b.get("moq", 0)), int(b.get("lead_days", 0)),
                int(b.get("test_moq", 0)), b.get("test_markup", 1.0), landed,
                common["scale_beta"], scale_ref, common["fatigue_days"] * b.get("life_mult", 1.0), common["overhead_share"],
                common["gmv_cap_us"] * size ** 2 * m["price_level"] / (1 + repeat), b.get("organic_share", 0.0),
                local * ch["click_ref"] * on_top if ch_name == "google_shopping" else 0.0,
                (1 + (m.get("ad_tax", 0.0) if m["vat"] == 0 else 0.0)) * on_top - 1, common["cost_vat"] > 0, repeat)


def all_cases(override: dict | None = None):
    t = tables()
    for model, b in t["models"].items():
        for market in t["markets"]:
            if market in b["markets"]:
                yield build(market, model, override)
