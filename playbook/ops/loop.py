"""One pass of the daily loop: read, check for trouble, decide, act inside the limits, ask for the rest.

The loop talks to a World. FakeWorld (fake.py) is for rehearsal; LiveWorld (live.py) wraps the real clients.
"""

from __future__ import annotations

import datetime as dt
import math
import re
from dataclasses import dataclass, field
from typing import Protocol

from .. import adtest
from .guard import Action, Guard, Refused
from .words import WORDS, comma, count, say


@dataclass
class Ad:
    id: str
    product: str            # "" when the ad set carries no known product tag
    active: bool            # may spend now or soon; anything not clearly paused counts
    daily_budget: float
    spend_today: float
    spend_yesterday: float
    spend_recent: float     # last 7 days
    orders_recent: int      # last 7 days, counted in the store, not by the ad platform
    spend_total: float
    orders_total: int
    by_hand: bool = False   # on a platform this code cannot control: judged like the rest, paused by a person
    budget_known: bool = True       # False when the budget sits on the campaign
    can_lower: bool = False         # TikTok and Google: its daily budget may be lowered by code
    budget_guess: bool = False      # daily_budget is only what it spent: nobody told us the budget


@dataclass
class Product:
    id: str
    price: float
    landed_cost: float
    breakeven_cpa: float    # per order that is not cancelled: `unit` prints it as breakeven_per.confirmed
    median_cpa: float       # prior from the scenario table until the store has its own
    stock: float            # float("inf") when the store does not track it (dropshipping)
    sells_per_day: float
    active: bool
    orders_30d: int = 0
    refunds_30d: float = 0  # by value: a full refund counts 1, a tenth of the price back 0.1
    planned_refunds: float = 0.05
    early_refunds: int = 0  # of 30 days, refunded in full before they left: in neither number above
    refunded: str = ""      # what went back in 30 days, "98.00 EUR"
    prices: dict = field(default_factory=dict)      # {"Black": (in the store, approved)} when variants have prices of their own
    draft: bool = False     # never on sale and never advertised yet: nothing to report about it


@dataclass
class Snapshot:
    at: dt.datetime
    ads: list[Ad]
    products: list[Product]
    store_orders: int           # orders the store shows since the start
    processed_orders: int       # orders the agent has handled, or that are too new or held for a named reason
    spend_month: float
    net_result: float           # contribution so far minus ad spend and recorded costs
    prepaid_orders_30d: int = 0
    disputes_30d: int = 0
    payout_days_late: int = 0
    net_result_month: float = 0.0
    spend_today: float | None = None        # the whole ad account, untagged ads included
    spend_yesterday: float | None = None
    problems: list[str] = field(default_factory=list)       # what the reader could not make sense of
    remarks: list[str] = field(default_factory=list)        # worth saying, changes no decision
    seen: dict = field(default_factory=dict)        # how many orders and how much spend this read holds, for `shrunk` on the next run
    parts: dict = field(default_factory=dict)       # what the result is made of: orders, refunds, ads, costs
    disputed_usd: float = 0.0               # money in open disputes: not lost yet, not safe either
    names: dict = field(default_factory=dict)       # {"ad:1": "travel mat test 2"}: what the owner calls things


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
    done: list[str] = field(default_factory=list)          # on its own authority
    approved: list[str] = field(default_factory=list)      # signed by the owner, one by one or by mandate
    asks: list[dict] = field(default_factory=list)
    refused: list[str] = field(default_factory=list)
    by_hand: list[str] = field(default_factory=list)      # steps on platforms the code cannot touch
    notes: list[str] = field(default_factory=list)
    stopped: str | None = None
    off: list[tuple] = field(default_factory=list)       # (product, why this loop took it off sale, or "")
    paid_back: list[tuple] = field(default_factory=list)       # (order, sum) refunded since the last run
    dry_run: bool = False
    running: int = 0        # ads that may still spend after this pass
    running_usd: float = 0.0        # what they may cost on their worst day, not the budgets
    lift: bool = False      # the owner lifts a stop by a code on the phone
    ahead: list[str] = field(default_factory=list)      # in the owner's language already: what ends soon
    numbers: dict = field(default_factory=dict)     # what `ops total` adds up over several stores
    names: dict = field(default_factory=dict)
    restock: list[dict] = field(default_factory=list)    # ads paused because the goods ran out: nothing starts them again by itself
    waiting: list[dict] = field(default_factory=list)    # requests of other commands that still wait for a signature
    hold: dict[str, str] = field(default_factory=dict)      # {product id: "batch" or "price"}: its open orders wait for a person
    moved: tuple | None = None      # (USD since the last message, biggest cause, its USD), when it is worth a word
    quiet: list[str] = field(default_factory=list)  # products that sell nothing now although nothing is wrong today: off sale or out of stock


def refunds_too_many(orders: int, refunds: float, limit: float, planned: float, sure: float = 0.9) -> bool:
    """Is the true refund share over the limit, as far as these orders can tell? The plan weighs as much as 20 orders, so two refunds in ten do not close a product."""
    a, b = 20 * planned + refunds, 20 * (1 - planned) + orders - refunds
    if min(a, b) <= 0:
        return refunds > 0
    pts = [(k + 0.5) / 2000 for k in range(2000)]
    logs = [(a - 1) * math.log(x) + (b - 1) * math.log(1 - x) for x in pts]
    top = max(logs)
    mass = [math.exp(v - top) for v in logs]
    return sum(m for x, m in zip(pts, mass) if x > limit) / sum(mass) >= sure


MAX_BLIND = 2       # live runs in a row that could not read the numbers: then everything is paused
BLIND_APART = 3     # hours: tries closer together count once


def shrunk(before: dict | None, now: dict) -> str | None:
    """An empty but valid answer is no answer. Orders and spend of days that the last run saw as well cannot get fewer by much: then the platform left something out."""
    if not isinstance(before, dict) or not isinstance(before.get("orders"), dict) or not isinstance(before.get("spend"), dict):
        return None
    out = []
    if before.get("store") == now.get("store"):
        had = before["orders"]
        was = sum(n for d, n in had.items() if d >= now["orders_from"])
        got = sum(n for d, n in now["orders"].items() if d <= max(had, default=""))
        if was - got >= 3 and got < 0.8 * was:
            out.append(f"Shopify shows {got} orders for the days on which the last run saw {was}")
    for k, was in before["spend"].items():
        if k in now["spend"] and was - now["spend"][k] >= 2 and now["spend"][k] < 0.8 * was:
            out.append(f"{k.split('|')[0]} shows {now['spend'][k]:.2f} USD spent where the last run saw {was:.2f}")
    return "; ".join(dict.fromkeys(out)) or None


def blind(guard: Guard, rep: Report, why: str, world, dry_run: bool, file: str = "") -> Report:
    """The numbers cannot be read. That must not switch the protection off: look at the spend alone, and never stay blind for long. file: what a person has to repair here, when that is the reason."""
    rep.trips.append((f"cannot use {file} ({why:.240})" if file else f"cannot read the platforms ({why:.240})") + ": nothing was judged, look at the ad account by hand now")
    rep.notes.append(f"unread: {why:.400}")
    note, stop = guard.state / "blind", []
    if hasattr(world, "spend_only"):
        try:
            s = world.spend_only()
            rep.trips += [f"spend unknown: {x}" for x in s["blind"]]
            caps = {"ads_per_day": math.inf, "ads_per_month": math.inf, **guard.policy["caps_usd"]}
            if not max(s["today"], s["yesterday"]) <= caps["ads_per_day"] * guard.policy["trips"].get("spend_over_cap", 1.1):       # "not <=" so that nan stops too
                stop.append(f"ad spend {max(s['today'], s['yesterday']):.2f} USD in a day against a cap of {caps['ads_per_day']}")
            if not s["this_month"] < caps["ads_per_month"]:
                stop.append(f"ad spend this month {s['this_month']:.2f} USD reached the cap of {caps['ads_per_month']}")
        except Exception as exc:
            rep.trips.append(f"the ad spend cannot be read either ({exc!r:.160})")
    if not dry_run:
        now = guard.clock()
        try:        # "2 2027-01-05T09:00:00+00:00": runs in a row, and when the last one counted. A second try a minute later is the same run
            n, _, last = note.read_text().partition(" ") if note.exists() else ("0", "", "")
            again = bool(last) and dt.timedelta(0) <= now - dt.datetime.fromisoformat(last) < dt.timedelta(hours=BLIND_APART)       # a day in the future comes from a wrong clock: a new run
            n = int(n) + (not again)
        except (OSError, ValueError, TypeError):
            n, again = MAX_BLIND, False
        if not again:
            safely(rep, lambda: note.write_text(f"{n} {now.isoformat()}"), "count this blind run")
        if n < MAX_BLIND:
            rep.trips.append("repair this before the next daily run: if that one cannot read the numbers either, every ad that can be reached is paused")
        if n >= MAX_BLIND:
            stop.append(f"{n} runs in a row could not read the numbers")
        if stop and not guard.pause_all:
            safely(rep, lambda: guard.stop("PAUSE ALL: " + "; ".join(stop)), "write the stop switch")
        if (stop or guard.money_stop) and hasattr(world, "emergency"):
            done, failed = world.emergency()
            guard._log_safe("emergency_pause", done=done, failed=failed)
            rep.done, rep.trips = rep.done + done, rep.trips + failed
    rep.trips += stop
    rep.stopped = guard.stopped
    return rep


def safely(rep: Report, do, what: str):
    """A full disk or a broken file must never keep an ad running."""
    try:
        return do()
    except Exception as exc:
        rep.trips.append(f"could not {what} ({exc!r:.160})")
        rep.notes += [x for x in [f"could not {what}: {exc!s:.300}"] if x not in rep.notes]      # the owner's line leaves the cause out
        return None


NEXT_DAY = "other:tiktok:"      # a daily budget there changes at the next midnight of the account only: F:tiktokapi.budget.next_day
NEXT_DAY_SAID = "; it counts from midnight, the next check looks if it does"
PACE = 0.6          # break-evens a day: how fast a test spends
MAX_TEST = 5        # break-evens: a product still undecided here is dropped


def numbers(s: Snapshot) -> dict:
    """What the guard wants to see before any spending."""
    return {"read_at": s.at, "ads_daily_budget_total": sum(a.daily_budget for a in s.ads if a.active),
            "ads_google_budget": sum(a.daily_budget for a in s.ads if a.active and a.id.startswith("other:google:")),
            "ads_spent_today": s.spend_today if s.spend_today is not None else sum(a.spend_today for a in s.ads), "ads_spent_month": s.spend_month,
            "net_result_total": s.net_result, "net_result_month": s.net_result_month}


def run(world: World, guard: Guard, prices: dict[str, float], dry_run: bool = True, before: dict | None = None, lang: str = "en", last: dict | None = None) -> Report:
    """One daily run. An error inside it is a run that judged nothing, and is handled like one that could not read the numbers: said, and everything paused at the second."""
    note, old = guard.state / "blind", None
    try:
        old = note.read_bytes() if note.exists() else None
        return _run(world, guard, prices, dry_run, before, lang, last or {})
    except Exception as exc:
        if old and not dry_run:
            safely(Report(), lambda: note.write_bytes(old), "keep the count of blind runs")
        return blind(guard, Report(dry_run=dry_run), f"the daily check itself failed: {exc!r}", world, dry_run)


def worst_day(live: dict, policy: dict) -> float:
    """What the running budgets may cost on their worst day: platforms go over a daily budget and even it out over the week."""
    f = policy["platform"]
    return live["ads_daily_budget_total"] * f["overspend_factor"] + live.get("ads_google_budget", 0.0) * (f.get("overspend_factor_google", f["overspend_factor"]) - f["overspend_factor"])


def _run(world: World, guard: Guard, prices: dict[str, float], dry_run: bool, before: dict | None, lang: str, last: dict) -> Report:
    """prices: last approved price per product. The caller stores it after each approved change_price.
    before: {ad id: daily budget} at the end of the last run, so that a budget somebody raised elsewhere is seen before it is spent. last: what that run left in last.json.

    Order: stop what burns money, drop losers, cut, and only then ask for more. One failing platform call never ends the run.
    """
    rep = Report(dry_run=dry_run)
    try:
        s = world.read()
        if odd := [k for k in ("net_result", "net_result_month", "spend_month", "spend_today", "spend_yesterday") if (x := getattr(s, k)) is not None and not math.isfinite(x)]:
            raise ValueError(f"{', '.join(odd)} is not a number: check state/costs.csv, state/other_ads.csv and state/products.toml")
    except Exception as exc:
        return blind(guard, rep, repr(exc), world, dry_run)
    if s.seen and (less := shrunk(last.get("seen"), s.seen)):
        return blind(guard, rep, f"{less}. Orders were really deleted or the spend corrected: delete state/ops/last.json, then run again", world, dry_run)
    if not dry_run:
        safely(rep, lambda: (guard.state / "blind").unlink(missing_ok=True), "clear the blind counter")
        safely(rep, guard.see_stop, "read the audit log")
    for w in safely(rep, guard.open_writes, "read the audit log") or []:
        rep.trips.append(f"{w['kind']} {w['target']} was started on {w['at'][:16]} and nobody knows if it happened: look at the platform, then `ops resolve {w['id']},happened` or `not-happened`")
    rep.notes += s.remarks
    rep.numbers = {"read_at": s.at.isoformat(), "net_result_total": round(s.net_result, 2), "net_result_month": round(s.net_result_month, 2), "spend_month": round(s.spend_month, 2)}
    rep.numbers |= {"seen": s.seen, "parts": s.parts}
    if s.parts and isinstance(was := last.get("parts"), dict) and isinstance(last.get("net_result_total"), (int, float)) and abs(by := s.net_result - last["net_result_total"]) > 50:
        cause, usd = max(((k, x - was.get(k, 0.0)) for k, x in s.parts.items()), key=lambda c: c[1] * math.copysign(1, by))
        rep.moved = (by, cause, usd)
    rep.names = dict(s.names)
    caps, trips = guard.policy["caps_usd"], guard.policy["trips"]
    yesterday = s.spend_yesterday if s.spend_yesterday is not None else sum(a.spend_yesterday for a in s.ads)
    live = numbers(s)
    today = live["ads_spent_today"]
    rep.numbers |= {"spend_today": round(today, 2), "spend_yesterday": round(yesterday, 2), "loss_limit": caps["total_loss_limit"], "disputed_usd": round(s.disputed_usd, 2)}
    def pace(p: Product) -> float:
        """Sales a day to plan stock on: what it sold, and at least what its running ads should bring at break-even."""
        ads = sum(a.daily_budget for a in s.ads if a.active and a.product == p.id)
        return max(p.sells_per_day, ads / p.breakeven_cpa if p.breakeven_cpa > 0 else 0.0)
    cover = {p.id: p.stock / pace(p) if pace(p) > 0 else (float("inf") if p.stock >= 1 else 0.0) for p in s.products}
    rep.quiet = [f"product:{p.id}" for p in s.products if not p.draft and p.active and cover[p.id] < trips["stock_cover_days"]]
    rep.off = [(f"product:{p.id}", safely(rep, lambda p=p: guard.last_reason("unpublish_product", f"product:{p.id}"), "read the audit log") or "") for p in s.products if not p.active]
    rep.off = [(t, why) for (t, why), p in zip(rep.off, [p for p in s.products if not p.active]) if why or not p.draft]
    rep.paid_back = safely(rep, guard.refunds_since_run, "read the audit log") or []

    def act(a: Action, do, verify, current=None) -> bool:
        """True when it was done, or would have been in a dry run."""
        try:
            by = guard.execute(a, do, verify, live, dry_run, current).get("by")
        except Refused as exc:
            if "needs the owner" in str(exc):
                rep.asks.append({"id": a.id, "kind": a.kind, "target": a.target, "cost_usd": a.cost_usd, "params": a.params, "reason": a.reason, "undo": a.undo})
            elif a.kind in ("pause_ad", "unpublish_product", "lower_budget"):
                rep.trips.append(f"{a.kind} {a.target} FAILED ({exc}): do it by hand now")
            else:
                rep.refused.append(f"{a.kind} {a.target}: {exc}")
            return False
        except Exception as exc:
            rep.trips.append(f"{a.kind} {a.target} FAILED ({exc!r:.160}): " + ("do it by hand now" if a.kind in ("pause_ad", "unpublish_product", "lower_budget") else "look at the platform before trying again"))
            return False
        (rep.approved if by in ("approval", "mandate") else rep.done).append(f"{a.kind} {a.target}: " + (f"from {a.params['from']:.2f} to {a.params['to']:.2f} USD a day. " if "to" in a.params else "") + a.reason)
        return True

    unpaused: set[str] = set()

    def end() -> Report:
        rep.stopped = guard.stopped
        for d in (safely(rep, guard.waiting, "read the requests") or ([], []))[0]:      # asked by another command, like a launch: the owner sees it every day until it is void
            if d["kind"] not in ("raise_budget", "lower_budget") and not d["signed"] and d["id"] not in {a["id"] for a in rep.asks}:
                rep.waiting.append({k: d[k] for k in ("id", "kind", "target", "cost_usd", "params", "reason", "undo")})
        for target, since in (safely(rep, guard.off_for_stock, "read the audit log") or {}).items():
            ad = next((a for a in s.ads if f"ad:{a.id}" == target and not a.active), None)
            p = next((p for p in s.products if ad and p.id == ad.product and p.active), None)
            if p and p.stock != float("inf"):
                rep.restock.append({"ad": target, "product": f"product:{p.id}", "since": since.date().isoformat(), "stock": int(p.stock)})
        if not dry_run:
            guard._log_safe("run", spend_today=rep.numbers.get("spend_today"), net_result_total=rep.numbers.get("net_result_total"), trips=len(rep.trips), asks=len(rep.asks) + len(rep.waiting), done=len(rep.done) + len(rep.approved))
        on = [ad for ad in s.ads if ad.active or ad.id in unpaused]
        rep.numbers["budgets"] = {ad.id: ad.daily_budget for ad in s.ads}
        rep.running, rep.lift = len(on), bool(guard.public)
        rep.running_usd = worst_day({"ads_daily_budget_total": sum(ad.daily_budget for ad in on), "ads_google_budget": sum(ad.daily_budget for ad in on if ad.id.startswith("other:google:"))}, guard.policy)
        return rep

    def by_hand(ad: Ad, verb: str, why: str):
        platform, _, pid = ad.id.removeprefix("other:").partition(":")
        rep.by_hand.append(f"{verb} {platform} / {pid}: {why}")

    def pause(ad: Ad, why: str):
        if dry_run:
            unpaused.add(ad.id)         # still running: this only says what a live run would do
        if ad.by_hand:
            by_hand(ad, "pause_ad", why)
            unpaused.add(ad.id)
            ad.active = False
            return
        if not act(Action("pause_ad", f"ad:{ad.id}", {}, 0, why, "activate_ad"), lambda p: world.pause_ad(ad.id), lambda: not world.ad_state(ad.id)[0]) and not dry_run:
            unpaused.add(ad.id)
            safely(rep, lambda: guard.stop(f"ad {ad.id} could not be paused"), "write the stop switch")
        elif not dry_run:
            live["ads_daily_budget_total"] -= ad.daily_budget       # read back as off: the room it leaves is real
        ad.active = False

    def hide(p: Product, why: str):
        act(Action("unpublish_product", f"product:{p.id}", {}, 0, why, "publish_product"), lambda _: world.unpublish(p.id), lambda: not world.product_active(p.id))

    def budget(ad: Ad, kind: str, new: float, why: str) -> bool:
        if ad.by_hand or (ad.id.startswith("other:") and not (kind == "lower_budget" and ad.can_lower)):       # a raise there is a person's
            if kind == "lower_budget":
                by_hand(ad, kind, f"30% less than now ({ad.daily_budget:.2f} spent a day). {why}" if abs(new - 0.7 * ad.daily_budget) < 0.02 else f"from {ad.daily_budget:.2f} to {new:.2f} USD a day. {why}")
                return True
            # Same signature, caps and waiting time as any raise; only the hand that does it is a person's.
            a = Action(kind, f"ad:{ad.id}", {"from": ad.daily_budget, "to": new}, round(new - ad.daily_budget, 2), why, say(f"back to {ad.daily_budget:.2f}", lang))
            if act(a, lambda p: "done by a person", None, lambda: ad.daily_budget):
                rep.approved = [x for x in rep.approved if not x.startswith(f"{kind} ad:{ad.id}:")]     # signed, not done yet: it stands under what a person does
                by_hand(ad, kind, f"from {ad.daily_budget:.2f} to {new:.2f} USD a day, approved. {why}")
            return True
        try:
            on, there = world.ad_state(ad.id)
        except Exception as exc:
            rep.trips.append(f"cannot read {ad.id} back before changing its budget ({exc!r:.120})")
            return kind != "lower_budget"       # False makes the caller pause it
        if not on or abs(there - ad.daily_budget) > 0.02:
            rep.notes.append(f"{ad.id}: its budget is {there:.2f} now and was {ad.daily_budget:.2f} when the numbers were read, somebody changed it: left alone today")
            return True
        a = Action(kind, f"ad:{ad.id}", {"from": ad.daily_budget, "to": new, **({"worst_day": round(new * guard.policy["platform"]["overspend_factor"], 2)} if kind == "raise_budget" else {})}, max(round(new - ad.daily_budget, 2), 0), why + NEXT_DAY_SAID * ad.id.startswith(NEXT_DAY), say(f"back to {ad.daily_budget:.2f}", lang))
        if ad.id.startswith(NEXT_DAY):      # accepted is all that can be known today: step 1 of the next run reads it back
            return act(a, lambda p: world.set_budget(ad.id, p["to"]), None, lambda: world.ad_state(ad.id)[1])
        held = (lambda: world.ad_state(ad.id)[1] < new + 0.02) if ad.id.startswith("other:") else lambda: abs(world.ad_state(ad.id)[1] - new) < 0.02       # Google: rounded down to whole coins
        return act(a, lambda p: world.set_budget(ad.id, p["to"]), held, lambda: world.ad_state(ad.id)[1])

    # 1. trouble first: a trip acts before any decision that rests on the same data
    age = (guard.clock() - s.at).total_seconds() / 3600
    if age > trips["data_age_hours"]:
        rep.trips.append(f"data is {age:.1f} hours old: no decisions today")
        rep.stopped = guard.stopped
        return rep
    stop_all, wrong_price = [], []

    def off_price(p: Product) -> list[str]:
        """Every variant against its own signed price: the dearest one may fall to half while the cheapest stays right."""
        pairs = {f" ({t})": x for t, x in p.prices.items()} or ({"": (p.price, prices[p.id])} if prices.get(p.id) else {})
        return [f"price of {p.id}{t} is {now:.2f} but the approved price is {old:.2f}" for t, (now, old) in pairs.items() if old and abs(now / old - 1) * 100 > trips["price_change_pct"]]
    if max(yesterday, today) > caps["ads_per_day"] * trips["spend_over_cap"]:
        top = max((a for a in s.ads if a.active or a.spend_today or a.spend_yesterday), key=lambda a: max(a.spend_today, a.spend_yesterday), default=None)
        stop_all.append(f"ad spend {max(yesterday, today):.2f} USD in a day against a cap of {caps['ads_per_day']}"
                        + (f"; most of it ad:{top.id}, {max(top.spend_today, top.spend_yesterday):.2f}, {'' if top.budget_guess else f'budget now {top.daily_budget:.2f}: '}set it back before it runs again" if top else ""))
    if s.spend_month >= caps["ads_per_month"]:
        stop_all.append(f"ad spend this month {s.spend_month:.2f} USD reached the cap of {caps['ads_per_month']}")
    if s.net_result <= -caps["total_loss_limit"]:
        stop_all.append(f"total loss {s.net_result:.2f} USD reached the limit")
    if s.net_result_month <= -caps.get("month_loss_limit", float("inf")):
        stop_all.append(f"this month's loss {s.net_result_month:.2f} USD reached the limit")
    disputes, risk = s.disputes_30d / max(s.prepaid_orders_30d, 1), f", {s.disputed_usd:.0f} USD in them" if s.disputed_usd else ""
    if disputes > trips["dispute_rate"] and s.disputes_30d >= 10:       # ten are no accident, whatever the number of orders
        stop_all.append(f"dispute rate {disputes:.2%}: {s.disputes_30d} disputes on {s.prepaid_orders_30d} card orders in 30 days{risk}")
    elif disputes > trips.get("dispute_warn", 0.005) and s.prepaid_orders_30d >= 100:
        s.problems.append(f"dispute rate {disputes:.2%} ({s.disputes_30d} in 30 days): `rb.dispute` today, no budget increases; from 0.9% pause the products that cause them")
    elif s.prepaid_orders_30d < 100 and s.disputes_30d >= 3:       # too few orders for a rate, and still a bad sign
        s.problems.append(f"{s.disputes_30d} disputes on {s.prepaid_orders_30d} card orders in 30 days{risk}: `rb.dispute` today, no budget increases")
    for p in s.products:
        if p.active and (odd := off_price(p)):
            stop_all += odd
            wrong_price.append(p)
            rep.hold[p.id] = "price"
    if guard.pause_all:      # the owner or `ops total` wants no spending, not only no new spending
        stop_all.append("the stop switch says PAUSE ALL")
    if s.store_orders - s.processed_orders >= trips["orders_missing"]:
        s.problems.append(f"{s.store_orders - s.processed_orders} orders in the store were never processed: backfill before anything else")
    if s.payout_days_late >= trips["payout_late_days"]:
        s.problems.append(f"payout {s.payout_days_late} business days late: no budget increases until it lands")
        rep.notes.append("payout late: `rb.payout-hold`")
    rep.numbers["stop_causes"] = [x for x in stop_all if "PAUSE ALL" not in x] + [f"{x} (off sale since)" for p in s.products if not p.active for x in off_price(p)]
    if stop_all:
        rep.trips += stop_all + s.problems
        if not dry_run:
            safely(rep, lambda: guard.stop("; ".join(stop_all)), "write the stop switch")     # first, so a crash below still leaves the switch on
        if not dry_run and hasattr(world, "pause_elsewhere"):
            try:
                done, failed = world.pause_elsewhere()
                rep.done, rep.trips = rep.done + done, rep.trips + failed
                for ad in s.ads:        # what the API has paused needs no hand
                    ad.active = ad.active and not any(ad.id.startswith(f"other:{x.split()[1].rstrip(':').lower()}:") for x in done)
            except Exception as exc:
                rep.trips.append(f"the other ad platform could not be paused ({exc!r:.160}): do it by hand now")
        for ad in s.ads:
            if ad.active:
                pause(ad, "stop everything")
        for p in wrong_price:
            if p.active:
                hide(p, "selling at a price nobody approved")
        return end()
    rep.trips += s.problems

    if guard.money_stop:        # the cause may be gone from today's numbers, the stop is not
        for ad in s.ads:
            if ad.active and ad.product:
                pause(ad, "somebody started it while everything is stopped")

    # TikTok: was the budget that an earlier run lowered really lower from midnight on? An hour of patience, as TikTok says "around" midnight
    for ad in s.ads:
        if not (ad.active and ad.can_lower and ad.id.startswith(NEXT_DAY)):
            continue
        cut, want = safely(rep, lambda: guard.last_cut(f"ad:{ad.id}"), "read the audit log"), (safely(rep, guard.signed_budgets, "read the audit log") or {}).get(f"ad:{ad.id}", 0.0)
        if not cut or not want or s.at - cut > dt.timedelta(days=7) or (before and before.get(ad.id, ad.daily_budget) <= want + 0.02):      # never lowered here, or already seen lower
            continue
        zone = getattr(world, "zone", dt.timezone.utc)
        if (s.at - dt.timedelta(hours=1)).astimezone(zone).date() <= cut.astimezone(zone).date():
            rep.notes.append(f"ad:{ad.id}: lowered to {want:.2f} on {cut.date()}, it counts from the next midnight of the ad account: the run after that reads it back")
        elif ad.daily_budget <= want + 0.02:
            rep.notes.append(f"ad:{ad.id}: read back, its budget is {ad.daily_budget:.2f} a day as lowered on {cut.date()}")
        else:
            rep.trips.append(f"ad:{ad.id}: its budget is still {ad.daily_budget:.2f} a day, it was lowered to {want:.2f} on {cut.date()}")
            pause(ad, "the platform did not take the lower budget")

    # budgets that grew since the last run without a signature given here: said the same day, and not after the money is gone
    signed = safely(rep, guard.signed_budgets, "read the audit log") or {}
    raised = {ad.id: max(before[ad.id], signed.get(f"ad:{ad.id}", 0.0)) for ad in s.ads if ad.active and before and ad.id in before
              and ad.daily_budget > 1.2 * max(before[ad.id], signed.get(f"ad:{ad.id}", 0.0)) + 0.5 and not (ad.by_hand and ad.daily_budget <= ad.spend_yesterday + ad.spend_today)}
    for ad in s.ads:
        if ad.id in raised:
            rep.trips.append(f"ad:{ad.id}: its budget is {ad.daily_budget:.2f} a day now and was {raised[ad.id]:.2f} at the last run. Nobody signed that here")
    for ad in s.ads:        # signed, and still for a person to do in that platform's app
        want = signed.get(f"ad:{ad.id}", 0.0)
        if ad.id.startswith("other:") and ad.active and not ad.budget_guess and want > ad.daily_budget + 0.02 and safely(rep, lambda: guard.clock() - guard.last_raise(f"ad:{ad.id}") < dt.timedelta(days=7), "read the audit log"):
            by_hand(ad, "raise_budget", f"from {ad.daily_budget:.2f} to {want:.2f} USD a day, approved. Not done yet")
    worst = worst_day(live, guard.policy)
    if worst > caps["ads_per_day"] * trips["spend_over_cap"]:
        for ad in s.ads:        # first back to what was there, then the largest off until the rest fits even without any overspend
            if ad.id in raised and ad.active and not (budget(ad, "lower_budget", round(raised[ad.id], 2), "back to the last budget that was known here: with this one a day could cost more than your limit") or dry_run):
                pause(ad, "a day could cost more than your limit and its budget could not be lowered")
            elif ad.id in raised and ad.active and (ad.can_lower and not ad.id.startswith(NEXT_DAY) or not ad.id.startswith("other:")):      # on TikTok today still runs on the old one
                live["ads_daily_budget_total"] -= ad.daily_budget - raised[ad.id]
                ad.daily_budget = raised[ad.id]
        while (left := [a for a in s.ads if a.active]) and sum(a.daily_budget for a in left) > caps["ads_per_day"]:
            pause(max(left, key=lambda a: a.daily_budget), f"the running budgets add up to {sum(a.daily_budget for a in left):.2f} a day, your limit is {caps['ads_per_day']}")
        worst = worst_day(numbers(s), guard.policy)
        if worst > caps["ads_per_day"]:
            rep.trips.append(f"the running budgets could cost {worst:.2f} USD on a day when the platforms overspend, your limit is {caps['ads_per_day']}: lower one, or set a new limit")
    doubt = {}
    for p in s.products:
        bad_refunds = p.orders_30d >= 10 and refunds_too_many(p.orders_30d, p.refunds_30d, trips["refund_rate"], p.planned_refunds)
        if (cover[p.id] < trips["stock_cover_days"] or bad_refunds) and p.active:
            why = " and ".join([f"refund rate {p.refunds_30d / max(p.orders_30d, 1):.0%}"] * bad_refunds + [f"stock covers {cover[p.id]:.1f} days"] * (cover[p.id] < trips["stock_cover_days"]))
            if bad_refunds:
                rep.trips.append(f"product:{p.id}: {p.refunds_30d:.0f} of {p.orders_30d} buyers of 30 days got their money back. Maybe a bad batch: `rb.bad-batch` before one more is shipped")
                rep.hold[p.id] = "batch"
            for ad in s.ads:
                if ad.product == p.id and ad.active:
                    pause(ad, why)
            if bad_refunds:
                hide(p, why)
        back, all_ = p.refunds_30d + p.early_refunds, p.orders_30d + p.early_refunds
        if p.active and not bad_refunds and back >= 2 and back / all_ > trips["refund_rate"]:       # not sure enough to stop it, too many to spend more on it
            doubt[p.id] = f"product:{p.id}: {back:.0f} of {all_} buyers of 30 days got their money back" + (f" ({p.refunded})" if p.refunded else "") + ". No budget increase for it until the reason is known"

    for ad in s.ads:
        if ad.active and ad.product and not next(p.active for p in s.products if p.id == ad.product):
            pause(ad, "its product is not on sale")

    # 2. ads: drop, cut, then ask for more
    products, cuts, raises = {p.id: p for p in s.products}, [], []
    for ad in s.ads:
        if not ad.active or ad.product not in products:
            continue
        p = products[ad.product]
        be = p.breakeven_cpa
        if be <= 0:
            pause(ad, "the product loses money before advertising")
            continue
        if ad.spend_total < be:
            pace_ = ad.spend_recent / 7 if ad.spend_recent and ad.spend_total > ad.spend_recent else ad.daily_budget
            rep.notes.append(f"{ad.id}: {ad.spend_total:.2f} USD spent, too early to judge: the first look comes at {be:.2f}" + (f", in about {math.ceil((be - ad.spend_total) / pace_)} days at this pace" if pace_ > 0 else ""))
            continue
        d = adtest.decide(ad.spend_total, ad.orders_total, be, p.median_cpa)
        recent_cpa = ad.spend_recent / ad.orders_recent if ad.orders_recent else float("inf")
        proven = ad.orders_total >= 10
        if not proven and d["decision"] == "kill":
            pause(ad, f"{ad.orders_total} orders for {ad.spend_total:.2f} USD; chance of a winner {d['p_profitable']:.0%}")
        elif not proven and d["decision"] != "scale" and ad.spend_total >= MAX_TEST * be:
            pause(ad, f"still undecided after {MAX_TEST} break-evens ({ad.orders_total} orders for {ad.spend_total:.2f} USD)")
        elif proven and ad.spend_recent > 3 * be and recent_cpa > 1.3 * be:
            pause(ad, f"last 7 days cost {recent_cpa:.2f} an order, break-even is {be:.2f}")
        elif proven and recent_cpa > 0.8 * be and not ad.budget_known:
            rep.notes.append(f"{ad.id}: order cost {recent_cpa:.2f} is over 80% of break-even {be:.2f}. Its budget sits on the campaign: lower it there by hand")
        elif proven and recent_cpa > 0.8 * be:
            cuts.append((ad, round(ad.daily_budget * 0.7, 2), f"order cost {recent_cpa:.2f} is over 80% of break-even {be:.2f}"))
        elif (proven or d["decision"] == "scale") and recent_cpa <= 0.7 * be and ad.budget_known:       # waiting for 10 orders changes nothing measurable: docs/results.md
            raises.append((ad, be, say(f"{ad.orders_recent} orders in 7 days at {recent_cpa:.2f}, break-even {be:.2f}", lang)))
        else:
            rep.notes.append(f"{ad.id}: " + ("a winner so far, a raise waits until the last 7 days cost 70% of break-even or less" if d["decision"] == "scale" else f"keep testing, chance of a winner {d['p_profitable']:.0%}"))
    for ad, new, why in cuts:
        cut = safely(rep, lambda: guard.last_cut(f"ad:{ad.id}"), "read the audit log")
        if cut and guard.clock() - cut < dt.timedelta(days=3) - dt.timedelta(hours=2):
            rep.notes.append(f"{ad.id}: lowered on {cut.date()}, the last 7 days still hold the old budget: next look 3 days after it")
            continue
        if not budget(ad, "lower_budget", new, why) and not dry_run and not guard.stopped:
            pause(ad, "its budget could not be lowered (platform minimum or error)")
    for ad, *_ in raises:
        if ad.product in doubt:
            rep.notes.append(f"{ad.id}: good enough to raise, and it waits: too many refunds of its product")
    raises = [x for x in raises if x[0].product not in doubt]
    if rep.trips and raises:
        rep.notes.append("no budget increases while something above is open")
    elif not guard.stopped:
        wait = guard.policy["platform"].get("days_between_raises", 3)
        room = max(caps["ads_per_day"] - worst_day(numbers(s), guard.policy), 0.0) / guard.policy["platform"]["overspend_factor"] / max(len(raises), 1)
        for ad, be, why in raises:
            # 30% more; an ad far under the pace of a test (0.6 break-evens a day, rb.adtest) goes there in one step, as far as the cap has room for all of them
            # rounded down: a cent over the cap is refused every day anew, and the winner waits for nothing
            new = max(round(ad.daily_budget * 1.3, 2), min(round(PACE * be, 2), math.floor((ad.daily_budget + room) * 100 - 0.01) / 100))
            try:
                last = guard.last_raise(f"ad:{ad.id}")
            except Refused as exc:
                rep.trips.append(f"no raises: {exc}")
                break
            if last and guard.clock() - last < dt.timedelta(days=wait) - dt.timedelta(hours=2):
                rep.notes.append(f"{ad.id}: good enough to raise again, waiting {wait} days after the raise of {last.date()}")
                continue
            budget(ad, "raise_budget", new, why)
    rep.trips += doubt.values()
    return end()


def owner_text(rep: Report, lang: str = "ar-EG", names: dict[str, str] | None = None, currency: tuple[str, float] | None = None, more: list[str] = (), todo: bool = False) -> str:
    """The daily message: how the store stands, trouble, stop state, decisions, what was done. Ready to send in the languages of words.py. names: {"ad:123": "travel mat, UAE"}, on top of what the platforms call things. currency: ("SAR", 3.75), units per USD.
    more: lines of other steps that need the owner, in their language already. todo: something else is still open today, like a promise to a customer: then it does not say that nothing is."""
    w, names, x = WORDS.get(lang) or WORDS.get(lang.split("-")[0], WORDS["en"]), {**rep.names, **(names or {})}, rep.numbers

    def money(usd: float) -> str:
        return comma(f"{usd:.2f} {'دولار' if lang.startswith('ar') else 'USD'}", lang) + (f" ({usd * currency[1]:.0f} {currency[0]})" if currency else "")

    def name(text: str) -> str:
        """Ids the owner never sees become the name of the ad or product, wherever they stand in a sentence."""
        for k in sorted(names, key=len, reverse=True):
            text = re.sub(rf"(?<![\w:]){re.escape(k)}(?!\w)", names[k], text)
        return re.sub(r" ?\[pb:\d+\]", "", text)

    def tell(text: str) -> str:
        return name(say(text, lang))

    def nice(line: str, did: bool) -> str:
        kind, _, rest = line.partition(" ")
        target, _, why = rest.partition(": ")
        return f"- {w.get(kind + '_done' * did, kind)} {name(target)}: {tell(why)}"
    out = []
    if "loss_limit" in x:
        out.append(w["status"].format(today=money(x["spend_today"]), net=money(x["net_result_total"]), used=money(max(-x["net_result_total"], 0) + 0.0), limit=money(x["loss_limit"]), n=rep.running)
                   + (" " + w["disputed"].format(usd=money(x["disputed_usd"])) if x.get("disputed_usd") else ""))
    if rep.moved:
        out[-1] += " " + w["moved"].format(by=("+" if rep.moved[0] > 0 else "") + money(rep.moved[0]), cause=w["cause_" + rep.moved[1]], usd=("+" if rep.moved[2] > 0 else "") + money(rep.moved[2]))
    if rep.trips:
        out.append(w["trouble"] + "\n" + "\n".join(f"- {tell(x)}" for x in dict.fromkeys(rep.trips)))
    if rep.by_hand:
        out.append(w["by_hand"] + "\n" + "\n".join(nice(x, False) for x in rep.by_hand))
    if rep.stopped:
        out.append(w["stopped"].format(why=tell(rep.stopped).strip().rstrip(".")) + (" " + w["lift"] if rep.lift else "") + (" " + count(w["running"], rep.running).format(n=rep.running, usd=money(rep.running_usd)) if rep.running else ""))
    if rep.asks or rep.waiting:
        def cost(a: dict) -> str:
            c = a["params"].get("in_store_currency") or (money(a["cost_usd"]) + w["a_day"] if a["kind"] in ("activate_ad", "raise_budget") else a["params"]["price"] if isinstance(a["params"].get("price"), str) else money(a["cost_usd"]) if a["cost_usd"] else "")
            end = [w["in_all"].format(x=money(a["params"]["most_total"]))] if a["params"].get("most_total") else []
            end += [w["last_day"].format(d=a["params"]["until"])] if a["params"].get("until") else []
            return f" ({', '.join([*[c] * bool(c), *end])})" if c or end else ""
        out.append(count(w["asks"], len(rep.asks) + len(rep.waiting)).format(n=len(rep.asks) + len(rep.waiting)) + "\n" + "\n".join(
            w["ask"].format(i=i, verb=w.get(a["kind"], a["kind"]), target=name(a["target"]), cost=money(a["cost_usd"]), why=tell(a["reason"]), undo=tell(a["undo"]), id=a["id"])
            for i, a in enumerate(rep.asks, 1)) + ("\n" if rep.asks and rep.waiting else "") + "\n".join(
            f"{i}. {w.get(a['kind'], a['kind'])} {name(a['params'].get('product') or a['params'].get('title') or a['target'])}{cost(a)}: {tell(a['reason'])}" for i, a in enumerate(rep.waiting, len(rep.asks) + 1)))
    if more:
        out.append("\n".join(more))
    if rep.ahead:
        out.append(w["ahead"] + "\n" + "\n".join(f"- {name(x)}" for x in rep.ahead))
    if rep.paid_back:
        out.append(w["paid_back"].format(what=", ".join(f"{t} {c}" for t, c in rep.paid_back)))
    if rep.restock:
        out.append("\n".join(w["restock"].format(ad=name(r["ad"]), since=r["since"], n=r["stock"]) for r in rep.restock))
    if rep.approved:
        out.append(w["approved"] + "\n" + "\n".join(nice(x, True) for x in rep.approved))
    if rep.done:
        out.append(w["would" if rep.dry_run else "done"] + "\n" + "\n".join(nice(x, not rep.dry_run) for x in rep.done))
    if rep.refused:
        out.append(w["blocked"] + "\n" + "\n".join(nice(x, False) for x in rep.refused))
    if "loss_limit" in x and not rep.running:
        out.append(w["idle"])
    if rep.off:
        out.append(w["off"] + "\n" + "\n".join(f"- {name(t)}" + (f": {tell(why)}" if why else "") for t, why in rep.off))
    if rep.quiet:
        out.append(w["quiet"].format(what="، ".join(name(q) for q in rep.quiet) if lang.startswith("ar") else ", ".join(name(q) for q in rep.quiet)))
    if not (todo or more or rep.trips or rep.ahead or rep.by_hand or rep.stopped or rep.asks or rep.waiting or rep.restock or rep.refused or rep.quiet or rep.off) and (rep.running or "loss_limit" not in x):
        out.append(w["fine"])
    return "\n\n".join(out)
