"""First test when traffic comes from a marketplace's own search (Etsy), not from bought ads. Standard library only.

The only money at risk is listing fees, samples and time, so the stop rule counts visits, not dollars.
"""

from __future__ import annotations

import functools
import math

from . import facts

load = functools.cache(facts.load)
EURO = {"DE", "FR", "IT", "ES", "NL", "PL", "AT", "BE", "IE", "PT", "FI", "GR"}


def visits_to_judge(cvr: float, miss: float = 0.05) -> int:
    """Visits after which zero orders would happen by bad luck only `miss` of the time if the listing really sold at cvr."""
    return math.ceil(math.log(miss) / math.log(1 - cvr))


def visit_rule(cvr: float | None = None) -> tuple[int, int]:
    """One stop rule for every listing without paid visits: (visits to one listing with no order, visits over all with fewer than 2 orders)."""
    n = visits_to_judge(cvr or load().facts["store.cvr.shopify.median.2026"]["value"] / 100)
    return n, 3 * n


def etsy_unit(price: float, goods_and_shipping: float, home: str, buyer_currency_differs: bool = True, offsite_ad: bool = False, vat: bool = False) -> dict:
    """Money left from one Etsy order. price includes the shipping the buyer pays; Etsy charges its fee on both.
    vat: an EU seller who is registered for VAT and sells to private buyers in the EU owes it out of the price."""
    reg = load()
    v = lambda k, d=None: reg.facts[k]["value"] / 100 if k in reg.facts else d
    euro = home.upper() in EURO
    proc = v(f"etsy.processing.{home.lower()}", v("etsy.processing.de") if euro else 0.065)
    pct = v("etsy.transaction.fee") + proc + v(f"etsy.regulatory-fee.{home.lower()}", 0.0)
    pct += v("etsy.currency-conversion.fee") if buyer_currency_differs else 0
    pct += v("etsy.offsite-ads.fee.standard") if offsite_ad else 0
    due = price - price / (1 + v(f"{home.lower()}.vat.standard", 0.21)) if vat and euro else 0.0
    fixed = 0.30 + reg.facts["etsy.listing.fee"]["value"]       # 0.30 is the USD part of processing: F:etsy.processing.eg
    return {"price": round(price, 2), "fees": round(price * pct + fixed, 2), "fee_pct": round(pct, 4),
            "vat_due": round(due, 2), "contribution": round(price * (1 - pct) - fixed - goods_and_shipping - due, 2),
            "assumed": [] if f"etsy.processing.{home.lower()}" in reg.facts else [f"processing fee for {home} not in the registry, {proc:.1%} used"]}


def no_ads_test(c, platform: str) -> dict:
    """A product put where buyers already look, with no paid click: files on Gumroad, or a small lot on a local marketplace. c: scenario.Case"""
    o, (need, over_all) = c.order, visit_rule()
    more = {}
    if platform == "gumroad":
        fee = load().facts["gumroad.direct_fee"]["value"] / 100
        home_money = lambda x: x * (1 - o.fx_pct)       # noqa: E731  what is left after the payout is changed into home currency
        # Polar: 5% + 0.50 and 1.5% more on a card from outside the US. Its payout fees (2 USD a month, 0.25% + 0.25, conversion) are in the note
        more = {"left_before_currency_loss_usd": round(o.price * (1 - fee - o.return_rate) - 0.50, 2), "currency_loss_pct": round(100 * o.fx_pct, 1),
                "same_sale_on_polar_usd": round(home_money(o.price * (1 - 0.05 - 0.015 - o.return_rate) - 0.50), 2),
                "polar": "5% + 0.50, 1.5% more on cards from outside the US [F:polar.fee.free], before 2 USD a month and small payout fees. Pays Egypt, Tunisia, Algeria, Jordan, Turkey and the Gulf states, not Morocco, Iraq, Libya or Lebanon [F:polar.payout.countries]. "
                         "No platform card here: `show path.scripts_templates_mor`"}
        left, first, note = home_money(o.price * (1 - fee - o.return_rate) - 0.50), 0.0, "10% + 0.50 a direct sale, 30% when Gumroad's own Discover brings the buyer [F:gumroad.direct_fee] [F:gumroad.discover_fee]. Nobody comes by themselves: visits are your posts and profile"
    else:
        left, first = c.unit.contribution, c.test_moq * c.unit_landed * c.test_markup + c.test_cost
        note = "marketplace commission and delivery are taken out; no paid placement. New listings rank slowly"
    return {"price_usd": round(o.price, 2), "left_per_order_before_your_time_usd": round(left, 2), "money_needed_first_usd": round(first, 2),
            "stop_rule": f"{need} visits to one listing and no order: replace it. {over_all} visits over all and fewer than 2 orders: another offer", "note": note, **more}


def first_test(price: float, goods_and_shipping: float, home: str, money: float, cvr: float | None = None, vat: bool = False) -> dict:
    cvr = cvr or load().facts["store.cvr.shopify.median.2026"]["value"] / 100     # stand-in: no public Etsy figure was found
    u = etsy_unit(price, goods_and_shipping, home, vat=vat)
    euro = home.upper() in EURO
    n = 30
    need = visits_to_judge(cvr)
    first = 100
    after = {"payoneer_yearly_usd": 0 if euro else load().facts["payoneer.annual.fee"]["value"], "renewals_usd_per_4_months": round(n * 0.20, 2),
             "etsy_setup_fee": "one-time, amount shown only while opening the shop [F:etsy.setup.fee]"}
    return {"unit": u, "not_in_unit": {**after, "note": f"spread over the first {first} orders the yearly fee takes {after['payoneer_yearly_usd'] / first:.2f} USD from each; "
                                       "withdrawal to a bank costs extra, `find payoneer withdraw`. Sellers outside Payoneer countries: leave it out"}, "with_offsite_ad": etsy_unit(price, goods_and_shipping, home, offsite_ad=True, vat=vat)["contribution"],
            "listings": n, "listing_fees_usd": round(n * 0.20, 2), "stop_loss_usd": round(n * 0.20 + min(3 * goods_and_shipping, 0.1 * money), 2), "samples_usd": round(min(3 * goods_and_shipping, 0.1 * money), 2),
            "max_click_price_usd_if_you_buy_etsy_ads": round(max(u["contribution"], 0) * cvr, 2),
            "stop_rule": f"A listing with {need} visits and no order is replaced. A shop with {need * 3} visits and fewer than 2 orders has the wrong offer: "
                         "change the product, not the title. Under that many visits after 60 days the problem is search terms and photos.",
            "note": "Conversion of 1.5% is the store median used as a stand-in (hypothesis). Replace it after the first 500 visits. "
                    "Etsy takes only what the seller made, designed, handpicked or sourced; resale and dropshipping are refused."}
