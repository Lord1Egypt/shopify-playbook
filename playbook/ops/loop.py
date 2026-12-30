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
    product: str            # "" when the ad set carries no known product tag
    active: bool            # may spend now or soon; anything not clearly paused counts
    daily_budget: float
    spend_today: float
    spend_yesterday: float
    spend_recent: float     # last 7 days
    orders_recent: int      # last 7 days, counted in the store, not by the ad platform
    spend_total: float
    orders_total: int
    by_hand: bool = False   # on a platform this code cannot control: judged like the rest, paused or cut by a person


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
    refunds_30d: int = 0


@dataclass
class Snapshot:
    at: dt.datetime
    ads: list[Ad]
    products: list[Product]
    store_orders: int           # orders the store shows since the start
    processed_orders: int       # orders the agent has handled
    spend_month: float
    net_result: float           # contribution so far minus ad spend and recorded costs
    prepaid_orders_30d: int = 0
    disputes_30d: int = 0
    payout_days_late: int = 0
    net_result_month: float = 0.0
    spend_today: float | None = None        # the whole ad account, untagged ads included
    spend_yesterday: float | None = None
    problems: list[str] = field(default_factory=list)       # what the reader could not make sense of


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
    dry_run: bool = False
    running: int = 0        # ads that may still spend after this pass
    running_usd: float = 0.0
    numbers: dict = field(default_factory=dict)     # what `ops total` adds up over several stores


MAX_TEST = 5        # break-evens: a product still undecided here is dropped


def run(world: World, guard: Guard, prices: dict[str, float], dry_run: bool = True) -> Report:
    """prices: last approved price per product. The caller stores it after each approved change_price.

    Order: stop what burns money, drop losers, cut, and only then ask for more. One failing platform call never ends the run.
    """
    rep = Report(dry_run=dry_run)
    try:
        s = world.read()
    except Exception as exc:
        rep.trips.append(f"cannot read the platforms ({exc!r:.200}): look at the ad account by hand now")
        rep.stopped = guard.stopped
        if "PAUSE ALL" in (rep.stopped or "") and not dry_run and hasattr(world, "emergency"):
            done, failed = world.emergency()
            guard._log_safe("emergency_pause", done=done, failed=failed)
            rep.done, rep.trips = rep.done + done, rep.trips + failed
        return rep
    rep.numbers = {"read_at": s.at.isoformat(), "net_result_total": round(s.net_result, 2), "net_result_month": round(s.net_result_month, 2), "spend_month": round(s.spend_month, 2)}
    caps, trips = guard.policy["caps_usd"], guard.policy["trips"]
    budgets = sum(a.daily_budget for a in s.ads if a.active)
    today = s.spend_today if s.spend_today is not None else sum(a.spend_today for a in s.ads)
    yesterday = s.spend_yesterday if s.spend_yesterday is not None else sum(a.spend_yesterday for a in s.ads)
    live = {"read_at": s.at, "ads_daily_budget_total": budgets, "ads_spent_today": today, "ads_spent_month": s.spend_month,
            "net_result_total": s.net_result, "net_result_month": s.net_result_month}

    def act(a: Action, do, verify) -> bool:
        """True when it was done, or would have been in a dry run."""
        try:
            by = guard.execute(a, do, verify, live, dry_run).get("by")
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
        (rep.approved if by in ("approval", "mandate") else rep.done).append(f"{a.kind} {a.target}: {a.reason}")
        return True

    unpaused: set[str] = set()

    def end() -> Report:
        rep.stopped = guard.stopped
        on = [ad for ad in s.ads if ad.active or ad.id in unpaused]
        rep.running, rep.running_usd = len(on), sum(ad.daily_budget for ad in on)
        return rep

    def by_hand(ad: Ad, verb: str, why: str):
        platform, _, pid = ad.id.removeprefix("other:").partition(":")
        rep.by_hand.append(f"{verb} {platform} / {pid}: {why}")

    def pause(ad: Ad, why: str):
        if ad.by_hand:
            by_hand(ad, "pause_ad", why)
            unpaused.add(ad.id)
            ad.active = False
            return
        if not act(Action("pause_ad", f"ad:{ad.id}", {}, 0, why, "activate_ad"), lambda p: world.pause_ad(ad.id), lambda: not world.ad_state(ad.id)[0]) and not dry_run:
            unpaused.add(ad.id)
            guard.stop(f"ad {ad.id} could not be paused")
        ad.active = False

    def hide(p: Product, why: str):
        act(Action("unpublish_product", f"product:{p.id}", {}, 0, why, "publish_product"), lambda _: world.unpublish(p.id), lambda: not world.product_active(p.id))

    def budget(ad: Ad, kind: str, new: float, why: str) -> bool:
        if ad.by_hand:
            by_hand(ad, kind, why) if kind == "lower_budget" else rep.notes.append(f"{ad.id}: good enough to raise by hand, inside ads_per_day: {why}")
            return True
        a = Action(kind, f"ad:{ad.id}", {"from": ad.daily_budget, "to": new}, max(round(new - ad.daily_budget, 2), 0), why, f"back to {ad.daily_budget:.2f}")
        return act(a, lambda p: world.set_budget(ad.id, p["to"]), lambda: abs(world.ad_state(ad.id)[1] - new) < 0.02)

    # 1. trouble first: a trip acts before any decision that rests on the same data
    age = (guard.clock() - s.at).total_seconds() / 3600
    if age > trips["data_age_hours"]:
        rep.trips.append(f"data is {age:.1f} hours old: no decisions today")
        rep.stopped = guard.stopped
        return rep
    stop_all, wrong_price = [], []
    if max(yesterday, today) > caps["ads_per_day"] * trips["spend_over_cap"]:
        stop_all.append(f"ad spend {max(yesterday, today):.2f} USD in a day against a cap of {caps['ads_per_day']}")
    if s.spend_month >= caps["ads_per_month"]:
        stop_all.append(f"ad spend this month {s.spend_month:.2f} USD reached the cap of {caps['ads_per_month']}")
    if s.net_result <= -caps["total_loss_limit"]:
        stop_all.append(f"total loss {s.net_result:.2f} USD reached the limit")
    if s.net_result_month <= -caps.get("month_loss_limit", float("inf")):
        stop_all.append(f"this month's loss {s.net_result_month:.2f} USD reached the limit")
    if s.prepaid_orders_30d >= 100 and s.disputes_30d / s.prepaid_orders_30d > trips["dispute_rate"]:
        stop_all.append(f"dispute rate {s.disputes_30d / s.prepaid_orders_30d:.2%}")
    for p in s.products:
        old = prices.get(p.id)
        if old and abs(p.price / old - 1) * 100 > trips["price_change_pct"]:
            stop_all.append(f"price of {p.id} is {p.price} but the approved price is {old}")
            wrong_price.append(p)
    if guard.stopped and "PAUSE ALL" in guard.stopped:      # the owner or `ops total` wants no spending, not only no new spending
        stop_all.append("the stop switch says PAUSE ALL")
    if stop_all:
        rep.trips += stop_all
        if not dry_run:
            guard.stop("; ".join(stop_all))     # first, so a crash below still leaves the switch on
        if not dry_run and hasattr(world, "pause_elsewhere"):
            try:
                if n := world.pause_elsewhere():
                    rep.done.append(f"pause_ad other platforms: {n} ad groups, stop everything")
                    for ad in s.ads:
                        ad.active = ad.active and not ad.id.startswith("other:tiktok:")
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
    if s.store_orders - s.processed_orders >= trips["orders_missing"]:
        rep.trips.append(f"{s.store_orders - s.processed_orders} orders in the store were never processed: backfill before anything else")
    if s.payout_days_late >= trips["payout_late_days"]:
        rep.trips.append(f"payout {s.payout_days_late} business days late: no budget increases until it lands")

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
            rep.notes.append(f"{ad.id}: {ad.spend_total:.2f} USD spent, too early to judge")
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
        elif proven and recent_cpa > 0.8 * be:
            cuts.append((ad, round(ad.daily_budget * 0.7, 2), f"order cost {recent_cpa:.2f} is over 80% of break-even {be:.2f}"))
        elif (proven or d["decision"] == "scale") and recent_cpa <= 0.7 * be:
            raises.append((ad, round(ad.daily_budget * 1.3, 2), f"{ad.orders_recent} orders in 7 days at {recent_cpa:.2f}, break-even {be:.2f}"))
        else:
            rep.notes.append(f"{ad.id}: keep testing, chance of a winner {d['p_profitable']:.0%}")
    for ad, new, why in cuts:
        if not budget(ad, "lower_budget", new, why) and not dry_run and not guard.stopped:
            pause(ad, "its budget could not be lowered (platform minimum or error)")
    if rep.trips and raises:
        rep.notes.append("no budget increases while something above is open")
    elif not guard.stopped:
        wait = guard.policy["platform"].get("days_between_raises", 3)
        for ad, new, why in raises:
            last = guard.last_raise(f"ad:{ad.id}")
            if last and guard.clock() - last < dt.timedelta(days=wait) - dt.timedelta(hours=2):
                rep.notes.append(f"{ad.id}: good enough to raise again, waiting {wait} days after the raise of {last.date()}")
                continue
            budget(ad, "raise_budget", new, why)
    return end()


WORDS = {
    "en": {"by_hand": "Do this by hand, I have no access to these ads:", "pause_ad": "Paused ad", "lower_budget": "Lowered the budget of", "raise_budget": "Raise the budget of", "unpublish_product": "Took off sale",
           "trouble": "Something is wrong:", "asks": "{n} decision(s) need you:", "ask": "{i}. {verb} {target}: up to {cost} more a day. Why: {why}. Undo: {undo}. Request {id}",
           "done": "Done without asking:", "approved": "Done with your approval:", "would": "Dry run, this is what would be done:", "stopped": "The agent is stopped until you remove the stop: {why}",
           "running": "Careful: {n} ad(s) still run and may spend {usd} a day. Pause them in the ad account if you want no spending.", "blocked": "{n} increase(s) were held back by your limits.",
           "fine": "All good, nothing needs you today."},
    "ar-EG": {"by_hand": "دي اعملها بإيدك، مليش وصول للإعلانات دي:", "pause_ad": "وقفت إعلان", "lower_budget": "قللت ميزانية", "raise_budget": "زوّد ميزانية", "unpublish_product": "شلت من البيع",
              "trouble": "فيه مشكلة:", "asks": "{n} قرار مستني موافقتك:", "ask": "{i}. {verb} {target}: لحد {cost} زيادة في اليوم. السبب: {why}. للتراجع: {undo}. رقم الطلب {id}",
              "done": "اللي اتعمل من غير ما أسألك:", "approved": "اللي اتعمل بموافقتك:", "would": "تجربة من غير تنفيذ، ده اللي كان هيتعمل:", "stopped": "أنا واقف لحد ما تشيل الإيقاف: {why}",
              "running": "خد بالك: {n} إعلان لسه شغالين وممكن يصرفوا {usd} في اليوم. وقفهم من حساب الإعلانات لو مش عايز أي صرف.", "blocked": "{n} زيادة اتوقفت عند الحدود اللي حطيتها.",
              "fine": "كله ماشي، ومفيش حاجة محتاجة منك النهارده."},
    "ar": {"by_hand": "نفّذ هذا بنفسك، لا أملك وصولًا إلى هذه الإعلانات:", "pause_ad": "أوقفت إعلان", "lower_budget": "خفضت ميزانية", "raise_budget": "رفع ميزانية", "unpublish_product": "أزلت من البيع",
           "trouble": "توجد مشكلة:", "asks": "{n} قرار ينتظر موافقتك:", "ask": "{i}. {verb} {target}: حتى {cost} زيادة في اليوم. السبب: {why}. للتراجع: {undo}. رقم الطلب {id}",
           "done": "تم دون سؤالك:", "approved": "تم بموافقتك:", "would": "تجربة دون تنفيذ، وهذا ما كان سيتم:", "stopped": "أنا متوقف إلى أن تزيل الإيقاف: {why}",
           "running": "انتبه: {n} إعلان ما زال يعمل وقد يصرف {usd} في اليوم. أوقفها من حساب الإعلانات إن أردت وقف الصرف.", "blocked": "{n} زيادة أوقفتها الحدود التي وضعتها.",
           "fine": "كل شيء على ما يرام، ولا شيء يحتاجك اليوم."},
    "de": {"by_hand": "Bitte selbst erledigen, auf diese Anzeigen habe ich keinen Zugriff:", "pause_ad": "Anzeige pausiert:", "lower_budget": "Budget gesenkt:", "raise_budget": "Budget erhöhen:", "unpublish_product": "Aus dem Verkauf genommen:",
           "trouble": "Es gibt ein Problem:", "asks": "{n} Entscheidung(en) für Sie:", "ask": "{i}. {verb} {target}: bis zu {cost} mehr am Tag. Grund: {why}. Zurück: {undo}. Anfrage {id}",
           "done": "Ohne Rückfrage erledigt:", "approved": "Mit Ihrer Freigabe erledigt:", "would": "Probelauf, das wäre passiert:", "stopped": "Der Agent steht still, bis Sie den Stopp entfernen: {why}",
           "running": "Achtung: {n} Anzeige(n) laufen noch und können {usd} am Tag ausgeben. Im Werbekonto pausieren, wenn nichts mehr ausgegeben werden soll.", "blocked": "{n} Erhöhung(en) an Ihren Limits gestoppt.",
           "fine": "Alles in Ordnung, heute ist nichts zu tun."},
    "tr": {"by_hand": "Bunları siz yapın, bu reklamlara erişimim yok:", "pause_ad": "Reklam durduruldu:", "lower_budget": "Bütçe düşürüldü:", "raise_budget": "Bütçeyi artır:", "unpublish_product": "Satıştan kaldırıldı:",
           "trouble": "Bir sorun var:", "asks": "Onayınızı bekleyen {n} karar:", "ask": "{i}. {verb} {target}: günde en fazla {cost} ek harcama. Neden: {why}. Geri alma: {undo}. Talep {id}",
           "done": "Sormadan yapılanlar:", "approved": "Onayınızla yapılanlar:", "would": "Deneme, yapılacak olanlar:", "stopped": "Siz durdurmayı kaldırana kadar işlem yapmıyorum: {why}",
           "running": "Dikkat: {n} reklam hâlâ açık ve günde {usd} harcayabilir. Harcama istemiyorsanız reklam hesabından durdurun.", "blocked": "{n} artış koyduğunuz sınırlara takıldı.",
           "fine": "Her şey yolunda, bugün sizden bir şey gerekmiyor."},
}


def owner_text(rep: Report, lang: str = "ar-EG", names: dict[str, str] | None = None, currency: tuple[str, float] | None = None) -> str:
    """The daily message: trouble, stop state, decisions, what was done. Reasons stay in English: translate them before sending.
    names: {"ad:123": "travel mat, UAE"} so the owner reads names, not ids. currency: ("SAR", 3.75), units per USD, adds the owner's own money."""
    w, names = WORDS.get(lang) or WORDS.get(lang.split("-")[0], WORDS["en"]), names or {}

    def money(usd: float) -> str:
        return f"{usd:.2f} USD" + (f" ({usd * currency[1]:.0f} {currency[0]})" if currency else "")

    def nice(x: str) -> str:
        kind, _, rest = x.partition(" ")
        target, _, why = rest.partition(": ")
        return f"- {w.get(kind, kind)} {names.get(target, target)}: {why}"
    out = []
    if rep.trips:
        out.append(w["trouble"] + "\n" + "\n".join(f"- {x}" for x in rep.trips))
    if rep.by_hand:
        out.append(w["by_hand"] + "\n" + "\n".join(nice(x) for x in rep.by_hand))
    if rep.stopped:
        out.append(w["stopped"].format(why=rep.stopped) + (" " + w["running"].format(n=rep.running, usd=money(rep.running_usd)) if rep.running else ""))
    if rep.asks:
        out.append(w["asks"].format(n=len(rep.asks)) + "\n" + "\n".join(
            w["ask"].format(i=i, verb=w.get(a["kind"], a["kind"]), target=names.get(a["target"], a["target"]), cost=money(a["cost_usd"]), why=a["reason"], undo=a["undo"], id=a["id"])
            for i, a in enumerate(rep.asks, 1)))
    if rep.approved:
        out.append(w["approved"] + "\n" + "\n".join(nice(x) for x in rep.approved))
    if rep.done:
        out.append(w["would" if rep.dry_run else "done"] + "\n" + "\n".join(nice(x) for x in rep.done))
    if rep.refused:
        out.append(w["blocked"].format(n=len(rep.refused)))
    return "\n\n".join(out) or w["fine"]
