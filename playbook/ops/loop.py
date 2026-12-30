"""One pass of the daily loop: read, check for trouble, decide, act inside the limits, ask for the rest.

The loop talks to a World. FakeWorld (fake.py) is for rehearsal; LiveWorld (live.py) wraps the real clients.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Protocol

from .. import adtest
from .guard import Action, Guard, Refused


@dataclass
class Ad:
    id: str
    product: str
    active: bool
    daily_budget: float
    spend_today: float
    spend_yesterday: float
    spend_recent: float     # last 7 days
    orders_recent: int      # last 7 days, counted in the store, not by the ad platform
    spend_total: float
    orders_total: int


@dataclass
class Product:
    id: str
    price: float
    landed_cost: float
    breakeven_cpa: float
    median_cpa: float       # prior from the scenario table until the store has its own
    stock: float            # float("inf") when the store does not track it (dropshipping)
    sells_per_day: float
    active: bool
    orders_30d: int = 0
    refunds_30d: int = 0


@dataclass
class Snapshot:
    at: dt.datetime
    ads: list[Ad]
    products: list[Product]
    store_orders: int           # orders the store shows since the start
    processed_orders: int       # orders the agent has handled
    spend_month: float
    net_result: float           # contribution so far minus ad spend and fixed costs
    prepaid_orders_30d: int = 0
    disputes_30d: int = 0
    payout_days_late: int = 0


class World(Protocol):
    def read(self) -> Snapshot: ...
    def pause_ad(self, ad_id: str) -> None: ...
    def set_budget(self, ad_id: str, usd: float) -> None: ...
    def unpublish(self, product_id: str) -> None: ...
    def ad_state(self, ad_id: str) -> tuple[bool, float]: ...
    def product_active(self, product_id: str) -> bool: ...


@dataclass
class Report:
    trips: list[str] = field(default_factory=list)
    done: list[str] = field(default_factory=list)
    asks: list[dict] = field(default_factory=list)
    refused: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def run(world: World, guard: Guard, prices: dict[str, float], dry_run: bool = True) -> Report:
    """prices: last approved price per product. The caller stores it after each approved change_price."""
    rep = Report()
    s = world.read()
    pol, caps, trips = guard.policy, guard.policy["caps_usd"], guard.policy["trips"]
    live = {"read_at": s.at, "ads_daily_budget_total": sum(a.daily_budget for a in s.ads if a.active),
            "ads_spent_today": sum(a.spend_today for a in s.ads), "ads_spent_month": s.spend_month, "net_result_total": s.net_result}

    def act(a: Action, do, verify):
        try:
            guard.execute(a, do, verify, live, dry_run)
            rep.done.append(f"{a.kind} {a.target}: {a.reason}")
        except Refused as exc:
            text = str(exc)
            if "needs the owner" in text:
                rep.asks.append({"id": a.id, "kind": a.kind, "target": a.target, "cost_usd": a.cost_usd, "reason": a.reason, "undo": a.undo})
            else:
                rep.refused.append(f"{a.kind} {a.target}: {text}")

    def pause(ad: Ad, why: str):
        try:
            act(Action("pause_ad", f"ad:{ad.id}", {}, 0, why, "activate_ad"), lambda: world.pause_ad(ad.id), lambda: not world.ad_state(ad.id)[0])
        except Exception as exc:        # one ad that will not pause must not keep the others running
            rep.trips.append(f"ad {ad.id} could NOT be paused ({exc!r:.120}): pause it by hand now")
            if not dry_run:
                guard.stop(f"pausing ad {ad.id} failed")
        ad.active = False

    def hide(p: Product, why: str):
        try:
            act(Action("unpublish_product", f"product:{p.id}", {}, 0, why, "publish_product"), lambda: world.unpublish(p.id), lambda: not world.product_active(p.id))
        except Exception as exc:
            rep.trips.append(f"product {p.id} could NOT be unpublished ({exc!r:.120}): do it by hand now")

    # 1. trouble first: a trip acts before any decision that rests on the same data
    age = (guard.clock() - s.at).total_seconds() / 3600
    if age > trips["data_age_hours"]:
        rep.trips.append(f"data is {age:.1f} hours old: no decisions today")
        return rep
    stop_all, wrong_price = [], []
    yesterday, today = sum(a.spend_yesterday for a in s.ads), live["ads_spent_today"]
    if max(yesterday, today) > caps["ads_per_day"] * trips["spend_over_cap"]:
        stop_all.append(f"ad spend {max(yesterday, today):.2f} USD against a cap of {caps['ads_per_day']}")
    if s.net_result <= -caps["total_loss_limit"]:
        stop_all.append(f"total loss {s.net_result:.2f} USD reached the limit")
    if s.prepaid_orders_30d >= 100 and s.disputes_30d / s.prepaid_orders_30d > trips["dispute_rate"]:
        stop_all.append(f"dispute rate {s.disputes_30d / s.prepaid_orders_30d:.2%}")
    for p in s.products:
        old = prices.get(p.id)
        if old and abs(p.price / old - 1) * 100 > trips["price_change_pct"]:
            stop_all.append(f"price of {p.id} is {p.price} but the approved price is {old}")
            wrong_price.append(p)
    if stop_all:
        rep.trips += stop_all
        if not dry_run:
            guard.stop("; ".join(stop_all))     # first, so a crash below still leaves the switch on
        for ad in s.ads:
            if ad.active:
                pause(ad, "stop everything")
        for p in wrong_price:
            if p.active:
                hide(p, "selling at a price nobody approved")
        return rep
    if s.store_orders - s.processed_orders >= trips["orders_missing"]:
        rep.trips.append(f"{s.store_orders - s.processed_orders} orders in the store were never processed: backfill before anything else")
    if s.payout_days_late >= trips["payout_late_days"]:
        rep.trips.append(f"payout {s.payout_days_late} business days late: no budget increases until it lands")

    products = {p.id: p for p in s.products}
    for p in s.products:
        cover = p.stock / p.sells_per_day if p.sells_per_day > 0 else float("inf")
        bad_refunds = p.orders_30d >= 10 and p.refunds_30d / p.orders_30d > trips["refund_rate"]
        if (cover < trips["stock_cover_days"] or bad_refunds) and p.active:
            why = f"stock covers {cover:.1f} days" if cover < trips["stock_cover_days"] else f"refund rate {p.refunds_30d / p.orders_30d:.0%}"
            for ad in s.ads:
                if ad.product == p.id and ad.active:
                    pause(ad, why)
            if bad_refunds:
                hide(p, why)

    # 2. ads: keep, kill, trim or ask for more
    for ad in s.ads:
        if not ad.active:
            continue
        p = products[ad.product]
        be = p.breakeven_cpa
        if be <= 0:
            pause(ad, "the product loses money before advertising")
            continue
        if ad.spend_total < be:
            rep.notes.append(f"{ad.id}: {ad.spend_total:.2f} USD spent, too early to judge")
            continue
        d = adtest.decide(ad.spend_total, ad.orders_total, be, p.median_cpa)
        recent_cpa = ad.spend_recent / ad.orders_recent if ad.orders_recent else float("inf")
        proven = ad.orders_total >= 10
        if not proven and d["decision"] == "kill":
            pause(ad, f"{ad.orders_total} orders for {ad.spend_total:.2f} USD; chance of a winner {d['p_profitable']:.0%}")
        elif proven and ad.spend_recent > 3 * be and recent_cpa > 1.3 * be:
            pause(ad, f"last 7 days cost {recent_cpa:.2f} an order, break-even is {be:.2f}")
        elif proven and recent_cpa > 0.8 * be:
            new = round(ad.daily_budget * 0.7, 2)
            act(Action("lower_budget", f"ad:{ad.id}", {"to": new}, 0, f"order cost {recent_cpa:.2f} is over 80% of break-even {be:.2f}", f"back to {ad.daily_budget}"),
                lambda ad=ad, new=new: world.set_budget(ad.id, new), lambda ad=ad, new=new: abs(world.ad_state(ad.id)[1] - new) < 0.01)
        elif d["decision"] == "scale" and recent_cpa <= 0.7 * be and s.payout_days_late < trips["payout_late_days"]:
            new = round(ad.daily_budget * 1.3, 2)
            act(Action("raise_budget", f"ad:{ad.id}", {"to": new}, round(new - ad.daily_budget, 2),
                       f"{ad.orders_recent} orders in 7 days at {recent_cpa:.2f}, break-even {be:.2f}", f"back to {ad.daily_budget}"),
                lambda ad=ad, new=new: world.set_budget(ad.id, new), lambda ad=ad, new=new: abs(world.ad_state(ad.id)[1] - new) < 0.01)
        else:
            rep.notes.append(f"{ad.id}: keep testing, chance of a winner {d['p_profitable']:.0%}")
    return rep


AR = {"pause_ad": "وقفت إعلان", "lower_budget": "قللت ميزانية", "raise_budget": "زوّد ميزانية", "unpublish_product": "خفيت منتج",
      "activate_ad": "شغّل إعلان", "refund": "رجّع فلوس", "place_supplier_order": "اطلب من المورد", "change_price": "غيّر سعر"}


def owner_text(rep: Report) -> str:
    """The daily message to the owner, in Egyptian Arabic: trouble, then decisions, then what was done."""
    out = []
    if rep.trips:
        out.append("فيه مشكلة ووقفت اللي لازم يقف:\n" + "\n".join(f"- {x}" for x in rep.trips))
    if rep.asks:
        out.append(f"{len(rep.asks)} قرار مستني موافقتك:")
        out += [f"{i}. {AR.get(a['kind'], a['kind'])} {a['target']}: أقصى تكلفة {a['cost_usd']:.2f}$ في اليوم. السبب: {a['reason']}. للتراجع: {a['undo']}. رقم الطلب {a['id']}"
                for i, a in enumerate(rep.asks, 1)]
    if rep.done:
        out.append("اللي عملته لوحدي:\n" + "\n".join(f"- {x}" for x in rep.done))
    return "\n\n".join(out) or "كله ماشي، ومفيش حاجة محتاجة منك النهارده."
