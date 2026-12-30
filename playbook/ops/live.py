"""LiveWorld: the World interface on top of the real Shopify, Meta, TikTok and Google Ads clients.

NOT YET RUN AGAINST A REAL STORE. Requests and answers are tested against the platforms' published documentation (tests/contracts).
Before the first live day: run it read-only for a week next to the owner's own numbers (docs/runbooks.md, rb.go-live) and compare every field.

Links an ad set to a product by a tag in the ad set's name: "... [pb:PRODUCT_ID]", PRODUCT_ID being the digits of the Shopify id.
Product economics come from state/products.toml, written by the owner or the agent from supplier quotes:
  [store]
  cash_on_delivery = true   # unpaid orders are normal; without it an order nobody paid is not counted as a sale
  [product.1234567890]
  landed_cost = 18.0
  breakeven_cpa = 14.2      # per order that is not cancelled (`unit`: breakeven_per.confirmed), on the store's own numbers
  median_cpa = 30.0
  approved_price = 39.0
  approved_prices = { "Grey" = 39.0, "Black" = 49.0 }       # instead, when variants differ: each one is watched
  planned_refunds = 0.05    # share of sales the break-even already allows for
  breakeven_from = [["2026-10-01", 15.0], ["2026-12-20", 12.7]]     # optional: old orders keep the break-even of their day
A product that is no longer sold keeps its block, or its old orders count as zero.

Limits, all on purpose loud rather than silent:
- disputes and payouts are read when the store uses Shopify Payments and the scopes are granted. Otherwise pass them in `manual`, or those trips stay off.
- orders are not tied to the ad that brought them. Several ad sets on one product share its orders by spend, and orders that came by themselves are credited to the ads.
- an active ad set with no product tag, or with its budget on the campaign, is counted in the spend caps but nobody judges it: it is reported every day.
- without the read_all_orders scope Shopify returns 60 days (F:shopify.api.orders.window_days): then results cover the last 58 days only, and the report says so.
- the result counts one break-even CPA per order. Orders with several items earn more than that: the total errs on the low side.
  Refunds and returns above the planned share cost the contribution and the goods. An order cancelled after it went to the supplier costs the goods.
  An order whose money went back in full before it left is no sale at all: no income, no lost goods, nothing to hand over.
- a full refund counts for no ad, except inside the planned share of the orders that were kept: the test order before an ad starts is always refunded.
- `costs` (state/costs.csv) holds what break-even does not know: samples, apps, wages, content, stock written off. Goods sold, delivery and the
  planned share of refused parcels are inside breakeven_cpa already: writing them there too counts them twice.
- ads on other platforms come by API (TikTok, Google) or from state/other_ads.csv. They count in caps, result and cost per order, and each platform and
  product is judged like an ad set. TikTok ad groups and Google campaigns whose name carries [pb:PRODUCT_ID] are paused by the API and
  their daily budgets lowered (TikTok: from the next midnight, read back by the next run). A Shopping campaign with many products, a shared or lifetime budget,
  Smart+, a platform from the file and every raise there are a person's: the report says which. When everything stops, the API pauses all.
- STORE_STARTED_AT is the day this loop starts to count, for orders and for ad spend alike. An older store starts it at go-live: orders and spend
  from before that day are left out of every result, so for the first days few ads can be judged. Only the month's ad cap counts from the 1st.
- "today", "this month" and an order's day follow the ad account's time zone, as its spend does.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re

from .loop import Ad, Product, Snapshot
from .meta import QUIET, Meta
from .shopify import Shopify, ShopifyError, unknown_zone, zone

TAG = re.compile(r"\[pb:(\d+)\]")
NEVER_PAID = {"VOIDED", "EXPIRED"}
UNPAID = {"PENDING", "AUTHORIZED"}
ON_SALE = {"ACTIVE", "UNLISTED"}        # UNLISTED still sells to whoever has the link


def overdue(today: dt.date, issued: dt.date) -> bool:
    """Older payouts that never cleared are a matter for a person, not a new alarm every day."""
    return today - dt.timedelta(days=21) <= issued < today


class NoMeta:
    """For a store that does not advertise on Meta: no ad sets, no spend."""

    def account_info(self):
        return {"currency": "USD"}

    def adsets(self):
        return []

    def insights(self, *a, **k):
        return []

    def pause_all(self):
        return 0

    def money(self, amount, currency):
        return round(amount * 100)


def pause_reachable(meta, *others) -> tuple[list[str], list[str]]:
    """The emergency stop. Every platform on its own: one expired token must not keep the others spending. Needs no store and no reading."""
    done, failed = [], []
    for name, client in (("Meta", meta), *((getattr(c, "name", "other platform"), c) for c in others)):
        if client is None or isinstance(client, NoMeta):
            continue
        try:
            if n := client.pause_all():
                done.append(f"pause_ad {name}: {n} paused, all of them off")
        except Exception as exc:
            failed.append(f"{name} could not be paused ({exc!r:.160}): pause it by hand in its own app now")
    return done, failed


def variant(title) -> str:
    """"Grau / L" and "Grau/L" are one variant; a product without options has "Default Title" or none."""
    return re.sub(r"\s*/\s*", "/", str(title or "Default Title")).strip()


def approved(e: dict, title=None) -> float:
    """The signed price of one variant: `approved_prices` by its title, else the one `approved_price`. A title nobody approved gets the lowest one."""
    many = {variant(k): float(v) for k, v in (e.get("approved_prices") or {}).items()}
    return many.get(variant(title), min(many.values())) if many else float(e.get("approved_price") or 0)


HELD_FOR = 2        # days: a hand-off older than this no longer explains why an order waits


def work_days_between(a: dt.date, b: dt.date) -> int:
    return sum((a + dt.timedelta(days=n)).weekday() < 5 for n in range(1, (b - a).days + 1))


class LiveWorld:
    def __init__(self, shop: Shopify, meta: Meta, economics: dict, processed: set[str], started: str, fx_to_usd: float | None = None,
                 costs: list[tuple[dt.date, float]] = (), all_orders_scope: bool = False, manual: dict | None = None,
                 other_ads: list[tuple] | None = None, platforms: list[tuple] = (), store: dict | None = None, clock=lambda: dt.datetime.now(dt.timezone.utc), waits: set[str] = frozenset(), trouble: list[str] = ()):
        """platforms: (client, USD for one unit of its currency) of every other ad platform read by API.
        waits: orders that `ops handoff` has in a fresh file or holds for a named reason, by long id or by name: nobody forgot them.
        trouble: what the caller found wrong in its own files, for the message."""
        self.shop, self.meta, self.eco, self.started = shop, meta, economics, started
        self.trouble = list(trouble)
        self.waits, self.tagged, self.there, self.seen_there = set(waits), {}, {}, set()
        self.titles: dict[str, str] = {}
        self.processed = {x if x.startswith("gid://") or not x.isdigit() else f"gid://shopify/Order/{x}" for x in processed}      # digits or whole id
        self.info = meta.account_info()
        if fx_to_usd is None and self.info["currency"] != "USD":
            raise ValueError(f"the ad account runs in {self.info['currency']}: give the USD value of one unit, or every cap is wrong")
        self.fx, self.costs = fx_to_usd or 1.0, list(costs)
        # (day, product id or "", USD, platform, orders or None) of every other ad platform; None = there is none
        self.other = None if other_ads is None else [(*r, "other", None)[:5] if len(r) == 3 else r for r in other_ads]
        self.platforms = list(platforms)
        self.manual = manual or {}      # {"prepaid_orders_30d": 120, "disputes_30d": 1, "payout_days_late": 0}
        self.store, self.all_orders, self.clock = store or {}, all_orders_scope, clock
        zones = [self.info.get("timezone_name"), *(c.zone() for c, _ in self.platforms if hasattr(c, "zone"))]
        name = self.info.get("timezone_name")
        if isinstance(name, str) and unknown_zone(name):
            self.trouble.append(f"this machine does not know the time zone {name} of the ad account, so days are cut in UTC: `python3 -m pip install tzdata`")
        self.zone = zone(zones[0]) if isinstance(zones[0], str) else next((z for z in zones[1:] if z), dt.timezone.utc)

    def _usd(self, minor) -> float:
        return float(minor) / self.meta.money(1, self.info["currency"]) * self.fx

    @staticmethod
    def _breakeven(e: dict, day: dt.date) -> float:
        """The break-even that was true on the day of the order: a new cost must not rewrite old results."""
        old = [be for since, be in sorted(e.get("breakeven_from", [])) if dt.date.fromisoformat(str(since)) <= day]
        return float(old[-1]) if old else float(e["breakeven_cpa"])

    def _elsewhere(self, since: dt.date, until: dt.date) -> list[tuple]:
        """Rows of all other platforms in USD: the file and every API."""
        api = {c.name.lower() for c, _ in self.platforms}
        # what the file says about a platform that is also read by API is something the API does not see: its own line, never paused by code
        rows = [(d, p, x, f"{n} (file)" if n in api else n, k) for d, p, x, n, k in self.other or []]
        for client, fx in self.platforms:
            for d, name, x in client.daily(since, until):
                m = TAG.search(name)
                rows.append((d, m[1] if m else "", x * fx, client.name.lower(), None))
        return rows

    def _others_spend(self, platform: str, pid: str) -> bool:
        """Does an untagged campaign there spend on this product?"""
        return any(pid in pids for c, _ in self.platforms if c.name.lower() == platform and hasattr(c, "mixed") for pids in c.mixed().values())

    def spend_only(self) -> dict:
        """When the store cannot be read: at least what the ads spend, each platform on its own."""
        today = self.clock().astimezone(self.zone).date()
        out, blind = {"today": 0.0, "yesterday": 0.0, "this_month": 0.0}, []
        try:
            for p in out:
                out[p] += sum(float(r["spend"]) for r in self.meta.insights(p)) * self.fx
        except Exception as exc:
            blind.append(f"Meta: {exc!r:.120}")
        rows = list(self.other or [])
        for client, fx in self.platforms:
            try:
                rows += [(d, "", x * fx) for d, _, x in client.daily(today.replace(day=1), today)]
            except Exception as exc:
                blind.append(f"{client.name}: {exc!r:.120}")
        for d, _, x, *_ in rows:
            out["today"] += x * (d == today)
            out["yesterday"] += x * (d == today - dt.timedelta(days=1))
            out["this_month"] += x * (d >= today.replace(day=1))
        return {**out, "blind": blind}

    def read(self) -> Snapshot:
        now = self.clock()
        today, problems = now.astimezone(self.zone).date(), list(self.trouble)
        started = dt.date.fromisoformat(self.started[:10])
        began, month = started, today.replace(day=1)
        if not self.all_orders and began < today - dt.timedelta(days=58):
            began = today - dt.timedelta(days=58)
            problems.append(f"results count from {began} only: without the read_all_orders scope Shopify hides older orders. Grant it (own app: no review), then READ_ALL_ORDERS=yes")
        listed = self._elsewhere(min(began, month), today)
        others = [x for x in listed if x[0] >= began]

        # Shopify is asked for orders *changed* since the start, so that refunds are seen. Orders placed before it are not this loop's result.
        day = lambda o: dt.datetime.fromisoformat(o["createdAt"].replace("Z", "+00:00")).astimezone(self.zone).date()       # noqa: E731
        seen = {o["id"]: o for o in self.shop.orders_since(began.isoformat())}      # an order changed while we read comes twice: the later one counts
        seen = {i: o for i, o in seen.items() if (not o["test"] or self.store.get("count_test_orders")) and day(o) >= began}
        per_day: dict[str, int] = {}
        for o in seen.values():
            if (today - day(o)).days <= 30:
                per_day[day(o).isoformat()] = per_day.get(day(o).isoformat(), 0) + 1
        when, by_product, back, earned = {}, {}, {}, {}
        remarks: list[str] = []
        unpaid = nobody = cancelled = 0
        lost_goods: dict[str, float] = {}

        def pieces(o: dict, pid: str) -> float:
            return sum(float(li.get("quantity") or 1) for li in o["lineItems"]["nodes"] if (p := (li.get("variant") or {}).get("product") or li.get("product")) and p["id"].rsplit("/", 1)[1] == pid)
        cheap, missing, stop_there = [], {}, []
        early, undone, money_back, coin = {}, 0.0, {}, ""     # refunded before it left: no loss of goods, and still a buyer who did not want it
        for i, o in seen.items():
            pids = {p["id"].rsplit("/", 1)[1] for li in o["lineItems"]["nodes"] if (p := (li.get("variant") or {}).get("product") or li.get("product"))}
            if (o["lineItems"].get("pageInfo") or {}).get("hasNextPage"):
                problems.append(f"order {i} has more than 50 lines: only the first 50 were read")
            known = [p for p in pids if p in self.eco]
            status = o.get("displayFinancialStatus") or ""
            if o["cancelledAt"] or status in NEVER_PAID:
                if i in self.processed and known:       # the supplier was paid, the buyer was not charged
                    lost_goods[i] = sum(float(self.eco[p]["landed_cost"]) * pieces(o, p) for p in known)
                    cancelled += 1
                when[i] = day(o)
                continue
            if status in UNPAID and not self.store.get("cash_on_delivery"):
                unpaid += 1
                continue
            when[i] = day(o)
            total = float((o.get("originalTotalPriceSet") or o["currentTotalPriceSet"])["shopMoney"]["amount"])
            gone = max(float(o["totalRefundedSet"]["shopMoney"]["amount"]), total - float(o["currentTotalPriceSet"]["shopMoney"]["amount"]))      # goods returned with no money back yet count too
            back[i] = min(max(gone / total, 0.0), 1.0) if total > 0 else 1.0
            if 0 < total <= float(o["totalRefundedSet"]["shopMoney"]["amount"]) and o.get("displayFulfillmentStatus") == "UNFULFILLED":
                if i not in self.processed:     # never left and never paid for: as if it had not been there
                    for p in known if (today - when[i]).days < 30 else ():
                        early[p], money_back[p] = early.get(p, 0) + 1, money_back.get(p, 0.0) + total
                    undone += max((self._breakeven(self.eco[p], when[i]) for p in known), default=0.0)
                    continue
                if (today - when[i]).days <= 30:
                    stop_there.append(str(o.get("name") or i))
            nobody += not known
            coin = o["currentTotalPriceSet"]["shopMoney"].get("currencyCode") or coin
            for p in known if (today - when[i]).days < 30 else ():
                money_back[p] = money_back.get(p, 0.0) + float(o["totalRefundedSet"]["shopMoney"]["amount"])
            # Paid far under the approved price: every unit sold like that loses the missing part. Price and shipping are in the store's currency, so the
            # share that is missing is put on what the full price had to cover: goods, delivery and break-even. That errs on the low side.
            full = min((approved(self.eco[p], (li.get("variant") or {}).get("title")) for li in o["lineItems"]["nodes"] if (x := (li.get("variant") or {}).get("product") or li.get("product")) and (p := x["id"].rsplit("/", 1)[1]) in self.eco), default=0.0)
            short = max(0.0, 1 - total / full) if full else 0.0
            if short > 0.2:
                cheap.append(str(o.get("name") or i))
                missing[i] = short * max(float(self.eco[p]["landed_cost"]) + self._breakeven(self.eco[p], when[i]) for p in known)
            earned[i] = max((self._breakeven(self.eco[p], when[i]) for p in known), default=0.0) - missing.get(i, 0.0)
            for pid in pids:
                by_product.setdefault(pid, set()).add(i)
        alive = [i for i in when if i in earned]
        wait = int(self.store.get("dispatch_days", 2)) + 2
        slow = sorted((when[i], str(seen[i].get("name") or i)) for i in alive if i in self.processed and seen[i].get("displayFulfillmentStatus") == "UNFULFILLED" and back.get(i, 0) < 1 and work_days_between(when[i], today) > wait)
        if slow:
            problems.append(f"{len(slow)} orders went to the supplier and have no parcel number after more than {wait} working days (oldest {slow[0][0]}: {', '.join(n for _, n in slow[:8])}): ask the supplier today, then write to the buyers")
        if stop_there:
            remarks.append(f"money went back for {', '.join(stop_there[:8])} and the supplier still has the order: cancel it there in writing. They confirm: take its id out of state/processed.txt. It has left already: ask the buyer to refuse the parcel or to send it back")
        if unpaid:
            problems.append(f"{unpaid} orders are not paid and not counted as sales. If the store sells cash on delivery, say so in state/products.toml: [store] cash_on_delivery = true")
        if open_cheap := [n for n in cheap if n]:
            line = f"{len(open_cheap)} orders were paid far under the approved price ({', '.join(open_cheap[:8])}): hold them, do not ship"
            late = [i for i in missing if (today - when[i]).days <= 3]
            (problems if late else remarks).append(line if late else line.replace(": hold them, do not ship", ": their loss is in the result"))
        if nobody:
            problems.append(f"{nobody} orders hold only products that are not in state/products.toml: they count as zero income. A retired product keeps its block")
        if cancelled:
            problems.append(f"{cancelled} orders were cancelled after they went to the supplier: their goods are booked as lost")

        def refund_loss(ids) -> float:
            """What refunds above the planned share cost: the contribution and the goods, as nothing usable comes back."""
            out = 0.0
            for pid, e in self.eco.items():
                mine = [i for i in ids if i in by_product.get(pid, ())]
                all_ = sum(back[i] for i in mine)
                over = max(all_ - float(e.get("planned_refunds", 0.05)) * len(mine), 0.0)
                if over:
                    out += over * float(e["breakeven_cpa"]) + over / all_ * sum(back[i] * pieces(seen[i], pid) for i in mine) * float(e["landed_cost"])
            return out

        week = max(began, today - dt.timedelta(days=6))         # spend and orders over the same days, or a winner looks like a loser
        from_day = {"last_7d": week, "maximum": began}
        spend = {p: {r["adset_id"]: float(r["spend"]) * self.fx for r in (self.meta.insights(p, since=from_day[p].isoformat()) if p in from_day else self.meta.insights(p))}
                 for p in ("today", "yesterday", "last_7d", "this_month", "maximum")}
        if self.info.get("account_status", 1) != 1:
            problems.append(f"the Meta ad account is not in normal state (account_status {self.info['account_status']}): look at Account Quality and billing")
        if self.other is not None:
            last = {}
            for d, _, x, name, _ in self.other:
                last[name] = max(last.get(name, d), d)
            if late := sorted(n for n, d in last.items() if d < today - dt.timedelta(days=1)) or ([] if last else ["any platform"]):
                problems.append(f"state/other_ads.csv has no row for yesterday from {', '.join(late)}: that cost is unknown, so nothing is raised. A platform that is off gets a row with 0")
        if bad := {p for _, p, *_ in others if p and p not in self.eco}:
            problems.append(f"ads on other platforms name unknown products {sorted(bad)}: use the digits of the Shopify id")

        def elsewhere(pid: str | None, days: int | None = None, own_count: bool = False) -> float:
            """Other platforms' spend on one product, None = all. Rows without a product are shared by orders.
            own_count: leave out rows that state their own orders, their share is known."""
            rows = [(p, x) for d, p, x, _, n in others if (days is None or 0 <= (today - d).days < days) and not (own_count and n is not None)]
            if pid is None:
                return sum(x for _, x in rows)
            loose, n = sum(x for p, x in rows if not p), sum(sold(p, days) for p in self.eco)
            return sum(x for p, x in rows if p == pid) + (loose * sold(pid, days) / n if n else 0.0)

        def count(pid: str, days: float | None = None) -> int:
            return len([i for i in by_product.get(pid, ()) if days is None or (today - when[i]).days < days])

        def sold(pid: str, days: float | None = None) -> int:
            """Orders an ad may be judged by. Break-even allows for the planned share of returns, so that many full refunds still count, and no more."""
            kept = sum(back.get(i, 0) < 1 for i in by_product.get(pid, ()) if days is None or (today - when[i]).days < days)
            plan = min(max(float(self.eco[pid].get("planned_refunds", 0.05)), 0.0), 0.9) if pid in self.eco else 0.0
            return min(count(pid, days), kept + math.floor(kept * plan / (1 - plan) + 1e-9))

        def unclaimed(pid: str, days: int | None = None) -> float:
            """Orders that no platform row has claimed with its own count: these are shared by spend."""
            return max(sold(pid, days) - sum(n for d, p, _, _, n in others if p == pid and n is not None and (days is None or (today - d).days < days)), 0)

        ads, sets = [], self.meta.adsets()
        for s in sets:
            i, active = s["id"], s["effective_status"] not in QUIET
            m = TAG.search(s["name"])
            pid = m[1] if m and m[1] in self.eco else ""
            if active and not pid:
                problems.append(f"active ad set {i} belongs to product {m[1]}, which has no block in state/products.toml: it spends and nobody judges it. Put the block back or pause the ad" if m else
                                f"active ad set {i} has no known product tag: it spends and nobody judges it. Tag it or pause it")
            if active and not s.get("daily_budget"):
                problems.append(f"ad set {i} has its budget on the campaign or for its lifetime: the caps cannot see it. Move it to the ad set")
            mates = [x["id"] for x in sets if (y := TAG.search(x["name"])) and y[1] == pid]

            def share(period: str, i=i, mates=mates, pid=pid) -> float:
                total = sum(spend[period].get(x, 0) for x in mates) + (elsewhere(pid, 7 if period == "last_7d" else None, True) if pid else 0)
                return spend[period].get(i, 0) / total if total else 0.0
            ads.append(Ad(i, pid, active, self._usd(s.get("daily_budget") or 0), spend["today"].get(i, 0), spend["yesterday"].get(i, 0),
                          spend["last_7d"].get(i, 0), round(unclaimed(pid, 7) * share("last_7d")), spend["maximum"].get(i, 0), round(unclaimed(pid) * share("maximum")),
                          budget_known=bool(s.get("daily_budget"))))
        self.tagged, self.seen_there, self.there = {}, set(), {}
        seen_there, there = self.seen_there, self.there     # there: (platform, product) -> what its running rows may spend a day in USD, None = not visible
        for client, fx in self.platforms:        # what can be paused there one by one: the name carries the product, and nothing else spends on it
            try:
                rows = client.running()
                seen_there.add(client.name.lower())
                mixed = client.mixed() if hasattr(client, "mixed") else {}         # campaign -> products its rows name
                for r in rows:
                    m = TAG.search(r.get("adgroup_name") or r.get("name") or "")
                    if m and mixed.get(str(r.get("id")), {m[1]}) <= {m[1]}:
                        self.tagged.setdefault(f"other:{client.name.lower()}:{m[1]}", (client, []))[1].append(r)
                groups: dict[tuple, list] = {}
                for r in rows:
                    m = TAG.search(r.get("adgroup_name") or r.get("name") or "")
                    groups.setdefault((client.name.lower(), m[1] if m else ""), []).append(r)
                for key, mine in groups.items():
                    usd = client.a_day(mine) if hasattr(client, "a_day") else None
                    there[key] = None if usd is None else usd * fx
                for ident, pids in mixed.items():       # another campaign that also spends on this product keeps the key a person's
                    for pid in pids:
                        key = f"other:{client.name.lower()}:{pid}"
                        if key in self.tagged and ident not in {str(r.get("id")) for r in self.tagged[key][1]}:
                            del self.tagged[key]
            except Exception as exc:
                problems.append(f"{client.name} does not list what is running there ({exc!r:.120}): single ads there are paused by hand today")
        for platform, pid in sorted({(r[3], r[1]) for r in others if (today - r[0]).days < 7} | set(there)):
            mine = [r for r in others if (r[3], r[1]) == (platform, pid)]
            spent = lambda days, mine=mine: sum(r[2] for r in mine if days is None or (today - r[0]).days < days)        # noqa: E731

            def got(days, mine=mine, pid=pid) -> int:
                rows = [r for r in mine if days is None or (today - r[0]).days < days]
                period = "last_7d" if days else "maximum"
                pool = elsewhere(pid, days, True) + sum(spend[period].get(x["id"], 0) for x in sets if (y := TAG.search(x["name"])) and y[1] == pid)
                loose = sum(r[2] for r in rows if r[4] is None)
                return round(sum(r[4] or 0 for r in rows) + (unclaimed(pid, days) * loose / pool if pool else 0))
            last = max(sum(r[2] for r in mine if (today - r[0]).days == k) for k in (0, 1))
            known = pid if pid in self.eco else ""
            # Spend of an API platform on a product, and nothing with its tag is on any more: it was paused earlier today.
            off = platform in seen_there and pid and f"other:{platform}:{pid}" not in self.tagged and not self._others_spend(platform, pid)
            plan = there.get((platform, pid))       # an ad that has not spent yet counts with its budget, or the cap would find room that is not there
            ads.append(Ad(f"other:{platform}:{pid or 'no product'}", known, (last > 0 and not off) or (platform, pid) in there, last if plan is None else plan, sum(r[2] for r in mine if r[0] == today), sum(r[2] for r in mine if (today - r[0]).days == 1),
                          spent(7), got(7) if known else 0, spent(None), got(None) if known else 0, budget_guess=plan is None, by_hand=f"other:{platform}:{pid}" not in self.tagged,
                          can_lower=plan is not None and self._can_lower(f"other:{platform}:{pid}")))

        self.last_ads = ads
        products = []
        names = {f"ad:{s['id']}": TAG.sub("", s["name"]).strip() for s in sets if s.get("name")}
        for pid, e in self.eco.items():
            recent = [i for i in by_product.get(pid, ()) if (today - when[i]).days < 30]
            p = self.shop.product(f"gid://shopify/Product/{pid}")
            if p is None:
                if any(a.active and a.product == pid for a in ads):
                    problems.append(f"product {pid} is not in the store any more and still has ads")
                products.append(Product(pid, float(e.get("approved_price", 0)), e["landed_cost"], e["breakeven_cpa"], e["median_cpa"], 0, 0, False, len(recent)))
                continue
            names[f"product:{pid}"] = names[pid] = self.titles[pid] = p.get("title") or pid
            names |= {f"ad:{a.id}": f"{a.id.split(':')[1]}: {names[pid]}" for a in ads if a.product == pid and a.id.startswith("other:")}
            v = p["variants"]["nodes"]
            if (p["variants"].get("pageInfo") or {}).get("hasNextPage"):
                problems.append(f"product {pid} has more than 100 variants: price and stock of the rest were not read")
            tracked = [x for x in v if (x.get("inventoryItem") or {}).get("tracked", True)]
            if "approved_price" not in e and not e.get("approved_prices"):
                problems.append(f"product {pid} has no approved_price in state/products.toml: a wrong price in the store would go unnoticed")
            shown, many = {variant(x.get("title")): float(x["price"]) for x in v}, {variant(k): float(x) for k, x in (e.get("approved_prices") or {}).items()}
            if many and (new := [t for t in shown if t not in many]):
                problems.append(f"product {pid} has variants without an approved price: {', '.join(new)[:120]}. Add them to approved_prices in state/products.toml")
            elif not many and len(set(shown.values())) > 1:
                remarks.append(f"product {pid} has variants at different prices and one approved_price: only the lowest is watched. Write approved_prices = {{ {', '.join(f'{json.dumps(t, ensure_ascii=False)} = {x}' for t, x in list(shown.items())[:4])} }} as the owner approved them")
            products.append(Product(pid, min((float(x["price"]) for x in v), default=0.0), e["landed_cost"], e["breakeven_cpa"], e["median_cpa"],
                                    sum(max(x["inventoryQuantity"] or 0, 0) for x in tracked) if tracked else float("inf"), count(pid, 7) / min((today - began).days + 1, 7),
                                    p["status"] in ON_SALE, len(recent), sum(back[i] for i in recent), float(e.get("planned_refunds", 0.05)),
                                    early_refunds=early.get(pid, 0), refunded=f"{money_back.get(pid, 0.0):.2f} {coin}".strip(),
                                    prices={t: (x, many[t] if t in many else max(x, min(many.values()))) for t, x in shown.items()} if many else {},
                                    draft=p["status"] == "DRAFT" and pid not in by_product and not any(a.product == pid and (a.active or a.spend_total) for a in ads)))

        day_of = lambda d: sum(r[2] for r in others if r[0] == d)        # noqa: E731
        in_month = [i for i in alive if when[i] >= month]
        month_spend = sum(spend["this_month"].values()) + sum(r[2] for r in listed if r[0] >= month)        # the cap: from the 1st, whenever the loop began
        counted_month = month_spend if began <= month else sum(spend["maximum"].values()) + elsewhere(None)
        old_costs = sum(c for d, c in self.costs if d < began)
        parts = {"orders": sum(earned.values()) + undone, "refunds": -refund_loss(alive) - sum(lost_goods.values()) - undone, "ads": -sum(spend["maximum"].values()) - elsewhere(None), "costs": -sum(c for d, c in self.costs if d >= began)}
        result = sum(parts.values())
        result_month = (sum(earned[i] for i in in_month) - refund_loss(in_month) - sum(x for i, x in lost_goods.items() if when[i] >= month)
                        - counted_month - sum(c for d, c in self.costs if d >= max(month, began)))
        spent_by = {} if isinstance(self.meta, NoMeta) else {f"Meta|{getattr(self.meta, 'account', '')}|{began}": sum(spend["maximum"].values()), f"Meta|{getattr(self.meta, 'account', '')}|{month}": sum(spend["this_month"].values())}
        for client, _ in self.platforms:
            for since in {began, month}:
                spent_by[f"{client.name}|{getattr(client, 'customer', getattr(client, 'advertiser', ''))}|{since}"] = sum(r[2] for r in listed if r[3] == client.name.lower() and r[0] >= since)
        read = {"store": getattr(self.shop, "shop", ""), "orders": per_day, "orders_from": max(began, today - dt.timedelta(days=30)).isoformat(), "spend": {k: round(x, 2) for k, x in spent_by.items()}}
        try:
            till = self._processor(today, seen, when)
        except ShopifyError as exc:     # a missing right to look at the processor must not hide orders and ads
            till = {}
            problems.append(f"disputes and payouts cannot be read ({exc!s:.160}): `ops connect check`")
        money_at_risk = till.pop("disputed_usd", 0.0)
        # an order of today or of the last working day is new, one that hand-off holds or has in its file is known: only the rest was forgotten
        fine = self.processed | {i for i in alive if work_days_between(when[i], today) <= 1 or self.waits & {i.rsplit("/", 1)[-1], str(seen[i].get("name"))}}
        return Snapshot(now, ads, products, len(alive), len(fine & set(alive)), month_spend, result, **{**till, **self.manual},
                        net_result_month=result_month, spend_today=sum(spend["today"].values()) + day_of(today),
                        spend_yesterday=sum(spend["yesterday"].values()) + day_of(today - dt.timedelta(days=1)), problems=problems, names=names, disputed_usd=money_at_risk, seen=read, parts={k: round(x, 2) for k, x in parts.items()},
                        remarks=remarks + ([f"costs of {old_costs:.2f} USD from before {began} are in state/costs.csv and not in the result"] if old_costs else []))

    def _processor(self, today: dt.date, seen: dict, when: dict) -> dict:
        """Disputes and payouts from Shopify Payments, when the store uses it and the scopes are there. Nothing = unknown, and the trips stay off."""
        scopes, out = getattr(self.shop, "scopes", set()), {}
        at = lambda x: dt.datetime.fromisoformat(x.replace("Z", "+00:00")).date()       # noqa: E731
        if not scopes & {"read_shopify_payments", "read_shopify_payments_accounts"}:       # both lists hang on the account, which has a right of its own: F:shopify.gql.scope.payments_account
            if scopes & {"read_shopify_payments_disputes", "read_shopify_payments_payouts"}:
                raise ShopifyError("the app lacks read_shopify_payments_accounts")
            return out
        if "read_shopify_payments_disputes" in scopes and (found := self.shop.disputes()) is not None:
            out["disputed_usd"] = sum(float((d.get("amount") or {}).get("amount") or 0) for d in found if d.get("status") in ("NEEDS_RESPONSE", "UNDER_REVIEW"))
            out["disputes_30d"] = sum(d["type"] == "CHARGEBACK" and (today - at(d["initiatedAt"])).days < 30 for d in found)
            out["prepaid_orders_30d"] = sum((today - when[i]).days < 30 and o.get("displayFinancialStatus") in ("PAID", "PARTIALLY_REFUNDED", "REFUNDED") for i, o in seen.items() if i in when)
        if "read_shopify_payments_payouts" in scopes and (found := self.shop.payouts()) is not None:
            waiting = [at(p["issuedAt"]) for p in found if p["status"] in ("SCHEDULED", "IN_TRANSIT", "FAILED") and overdue(today, at(p["issuedAt"]))]
            out["payout_days_late"] = max((sum((d + dt.timedelta(days=k)).weekday() < 5 for k in range(1, (today - d).days + 1)) for d in waiting), default=0)
        return out

    def pause_ad(self, ad_id):
        if ad_id in self.tagged:
            client, rows = self.tagged[ad_id]
            client.pause(rows)      # reads back by itself and raises when something is left
            del self.tagged[ad_id]
            _, platform, pid = ad_id.split(":", 2)
            self.there.pop((platform, pid), None)
            return
        self.meta.set_status(ad_id, "PAUSED")

    def _can_lower(self, ad_id: str) -> bool:
        client, rows = self.tagged.get(ad_id, (None, []))
        return hasattr(client, "lowerable") and client.lowerable(rows)

    def _budget_there(self, ad_id: str) -> float:
        """What the tagged ads on TikTok or Google may spend a day in USD, read now."""
        client, rows = self.tagged[ad_id]
        mine = {str(r.get("adgroup_id") or r.get("id")) for r in rows}
        now = [r for r in client.running() if str(r.get("adgroup_id") or r.get("id")) in mine]
        self.tagged[ad_id] = (client, now)
        return (client.a_day(now) or 0.0) * next(fx for c, fx in self.platforms if c is client)

    def set_budget(self, ad_id, usd):
        if ad_id.startswith("other:"):      # downward only, whoever calls: a raise there is a person's
            client, rows = self.tagged[ad_id]
            was = (client.a_day(rows) or 0.0) * next(fx for c, fx in self.platforms if c is client)
            if not 0 < usd < was:
                raise ValueError(f"{ad_id}: {was:.2f} a day may only be lowered here")
            client.lower(rows, usd / was)
            return
        self.meta.set_budget(ad_id, self.meta.money(usd / self.fx, self.info["currency"]))

    def unpublish(self, product_id):
        self.shop.set_status(f"gid://shopify/Product/{product_id}", "DRAFT")

    def pause_elsewhere(self) -> tuple[list[str], list[str]]:
        """Stop everything means every platform this code can reach."""
        done, failed = pause_reachable(None, *(c for c, _ in self.platforms))
        off = {c.name.lower() for c, _ in self.platforms if not any(x.startswith(c.name) for x in failed)}
        self.there = {k: v for k, v in self.there.items() if k[0] not in off}
        self.tagged = {k: v for k, v in self.tagged.items() if k.split(":")[1] not in off}
        return done, failed

    def emergency(self) -> tuple[list[str], list[str]]:
        return pause_reachable(self.meta, *(c for c, _ in self.platforms))

    def ad_state(self, ad_id):
        if ad_id.startswith("other:"):
            return ad_id in self.tagged, self._budget_there(ad_id) if self._can_lower(ad_id) else 0.0
        d = self.meta.read(ad_id)
        return d["status"] == "ACTIVE", self._usd(d.get("daily_budget") or 0)

    def product_active(self, product_id):
        return ((self.shop.product(f"gid://shopify/Product/{product_id}") or {}).get("status")) in ON_SALE
