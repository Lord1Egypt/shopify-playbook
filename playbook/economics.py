"""Unit economics per PLACED order, in USD. Standard library only.

Ads buy placed orders, not delivered ones, so everything is averaged over placed orders. That is the step that
cash-on-delivery sellers usually skip: a 12 USD order that is confirmed 75% and accepted 70% of the time is worth 53% of it.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Order:
    price: float                    # what the customer pays, tax and shipping included
    vat: float = 0.0                # VAT/GST rate included in price that the seller must hand over
    goods: float = 0.0              # supplier price
    inbound: float = 0.0            # supplier shipping to the customer (dropship) or freight per unit (stock)
    duty_pct: float = 0.0           # on goods
    duty_fixed: float = 0.0         # per order: flat duties, entry and handling fees
    delivery: float = 0.0           # local last-mile and pick/pack paid by the seller
    pay_pct: float = 0.0            # card gateway, share of price
    pay_fixed: float = 0.0
    platform_pct: float = 0.0       # Shopify third-party fee, marketplace commission, sales royalty
    platform_fixed: float = 0.0
    return_rate: float = 0.0        # share of delivered orders refunded in full
    return_cost: float = 0.0        # return shipping and handling the seller pays
    resale: float = 0.0             # share of goods value recovered on a return
    cod_share: float = 0.0
    cod_confirm: float = 1.0        # share of COD orders confirmed by phone/WhatsApp
    cod_refuse: float = 0.0         # share of shipped COD parcels refused (RTO)
    cod_fee: float = 0.0            # collection fee per delivered COD order
    cod_fee_pct: float = 0.0
    rto_cost: float = 0.0           # extra carrier charge for a refused parcel
    rto_resale: float = 0.0         # share of goods value recovered on refusal
    dispute_rate: float = 0.0       # chargebacks as a share of prepaid orders, assumed lost
    dispute_fee: float = 0.0
    handling: float = 0.0           # support, confirmation calls, packaging per placed order
    fx_pct: float = 0.0             # lost when payouts are converted to the owner's currency; supplier bills are assumed paid before converting


@dataclass(frozen=True)
class Unit:
    delivered: float        # delivered orders per placed order
    shipped: float
    net_sales: float        # after VAT and refunds, per placed order
    goods_cost: float
    delivery_cost: float
    fees: float
    losses: float           # returns handling, refused parcels, disputes
    contribution: float     # before advertising = break-even CPA per placed order
    upfront: float          # cash that leaves on order day
    inflow: float           # cash that arrives with the payout
    later: float            # refunds, return and dispute costs that leave after the payout
    recovered: float        # goods value that came back from refusals and returns (already inside contribution)

    @property
    def breakeven_cpa(self) -> float:
        return self.contribution


def unit(o: Order) -> Unit:
    s = o.cod_share
    prepaid = 1 - s
    cod_shipped = s * o.cod_confirm
    refused = cod_shipped * o.cod_refuse
    cod_delivered = cod_shipped - refused
    delivered = prepaid + cod_delivered
    shipped = prepaid + cod_shipped

    net_price = o.price / (1 + o.vat)
    returned = delivered * o.return_rate
    disputed = prepaid * o.dispute_rate
    vat_part = o.price - net_price

    landed = o.goods + o.inbound + o.goods * o.duty_pct + o.duty_fixed
    goods_recovered = refused * o.rto_resale * o.goods + returned * o.resale * o.goods
    goods_cost = shipped * landed - goods_recovered
    delivery_cost = shipped * o.delivery
    pay_fees = prepaid * (o.pay_pct * o.price + o.pay_fixed)
    cod_fees = cod_delivered * (o.cod_fee + o.cod_fee_pct * o.price)
    platform = delivered * (o.platform_pct * o.price + o.platform_fixed)
    fees = pay_fees + cod_fees + platform
    upfront = shipped * landed + delivery_cost + o.handling
    fees += o.fx_pct * max(delivered * o.price - fees - upfront, 0.0)
    losses = refused * o.rto_cost + returned * o.return_cost + disputed * (o.price + o.dispute_fee)
    net_sales = delivered * net_price - returned * net_price
    # VAT on refunded sales is reclaimed, so returns cancel net price and VAT alike.
    contribution = net_sales - goods_cost - delivery_cost - fees - losses - o.handling

    inflow = delivered * o.price - fees
    later = contribution - inflow + upfront      # negative number: VAT due, refunds, losses, minus goods recovered
    assert math.isclose(inflow - upfront + later, contribution, abs_tol=1e-9)
    assert vat_part >= 0
    return Unit(delivered, shipped, net_sales, goods_cost, delivery_cost, fees, losses, contribution,
                upfront, inflow, -later, goods_recovered)


def breakeven_roas(o: Order, u: Unit | None = None) -> float:
    """Reported ROAS (placed order value / ad spend) needed to break even before fixed costs."""
    u = u or unit(o)
    return math.inf if u.contribution <= 0 else o.price / u.contribution


def norm_cdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def share_of_stores_profitable(breakeven_cpa: float, median_cpa: float, sigma: float) -> float:
    """Share of stores whose CPA beats break-even, if store CPAs are lognormal around the median."""
    if breakeven_cpa <= 0:
        return 0.0
    return norm_cdf(math.log(breakeven_cpa / median_cpa) / sigma)


def as_dict(u: Unit) -> dict:
    return {k: round(v, 4) for k, v in asdict(u).items()}
