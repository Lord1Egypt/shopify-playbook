"""A made-up store for rehearsing the loop: hidden winners and losers, plus incidents on chosen days."""

from __future__ import annotations

import datetime as dt
import math
import random

from .loop import Ad, Product, Snapshot


class FakeWorld:
    """incidents: {day: "runaway" | "wrong_price" | "stockout" | "refunds" | "lost_webhook" | "stale"}"""

    def __init__(self, seed: int = 1, products: int = 4, breakeven: float = 14.0, median_cpa: float = 20.0, budget: float = 2.7,
                 incidents: dict[int, str] | None = None, start: dt.datetime | None = None):
        self.rng = random.Random(seed)
        self.incidents = incidents or {}
        self.day = 0
        self.t = start or dt.datetime(2027, 1, 4, 6, tzinfo=dt.timezone.utc)
        self.stale = False
        self.true = {f"p{i}": median_cpa * math.exp(self.rng.gauss(0, 0.875)) for i in range(products)}
        self.products = {k: Product(k, 39.0, 18.0, breakeven, median_cpa, 200, 0, True) for k in self.true}
        self.ads = {f"a{i}": Ad(f"a{i}", f"p{i}", True, budget, 0, 0, 0, 0, 0, 0) for i in range(products)}
        self.hist: dict[str, list[tuple[float, int]]] = {a: [] for a in self.ads}
        self.orders = self.processed = 0
        self.spend = self.month_spend = self.month_made = 0.0

    def clock(self) -> dt.datetime:
        return self.t

    def _poisson(self, lam: float) -> int:
        if lam > 50:
            return max(0, round(self.rng.gauss(lam, math.sqrt(lam))))
        limit, k, p = math.exp(-lam), 0, 1.0
        while True:
            p *= self.rng.random()
            if p <= limit:
                return k
            k += 1

    def advance(self) -> None:
        """One selling day passes."""
        self.day += 1
        month = self.t.month
        self.t += dt.timedelta(days=1)
        if self.t.month != month:
            self.month_spend = self.month_made = 0.0
        self.stale = False
        what = self.incidents.get(self.day)
        for a in self.ads.values():
            p = self.products[a.product]
            spent = a.daily_budget * self.rng.uniform(0.85, 1.1) if a.active else 0.0
            if what == "runaway" and a.active:
                spent *= 10
            cpa = self.true[a.product] * (10 if what == "runaway" else 1)
            got = min(self._poisson(spent / cpa), int(p.stock)) if spent and p.active else 0
            p.stock -= got
            self.orders += got
            self.processed += 0 if what == "lost_webhook" else got
            self.spend += spent
            self.month_spend += spent
            self.month_made += got * p.breakeven_cpa
            self.hist[a.id].append((spent, got))
            a.spend_yesterday, a.spend_today = spent, 0.0
            a.spend_total += spent
            a.orders_total += got
            a.spend_recent = sum(x for x, _ in self.hist[a.id][-7:])
            a.orders_recent = sum(n for _, n in self.hist[a.id][-7:])
            p.sells_per_day = a.orders_recent / min(7, self.day)
            p.orders_30d = sum(n for _, n in self.hist[a.id][-30:])
        best = max(self.products.values(), key=lambda p: p.orders_30d)
        if what == "wrong_price":
            best.price = 3.9
        elif what == "stockout":
            best.stock = 1
        elif what == "refunds":
            best.orders_30d, best.refunds_30d = max(best.orders_30d, 20), 6
        elif what == "stale":
            self.stale = True

    # --- World interface

    def read(self) -> Snapshot:
        made = sum(a.orders_total * self.products[a.product].breakeven_cpa for a in self.ads.values())
        return Snapshot(self.t - dt.timedelta(hours=30 if self.stale else 0), [Ad(**vars(a)) for a in self.ads.values()],
                        [Product(**vars(p)) for p in self.products.values()], self.orders, self.processed, self.month_spend, made - self.spend,
                        net_result_month=self.month_made - self.month_spend)

    def pause_ad(self, ad_id):
        self.ads[ad_id].active = False

    def set_budget(self, ad_id, usd):
        self.ads[ad_id].daily_budget = usd

    def unpublish(self, product_id):
        self.products[product_id].active = False

    def ad_state(self, ad_id):
        return self.ads[ad_id].active, self.ads[ad_id].daily_budget

    def product_active(self, product_id):
        return self.products[product_id].active


def rehearse(days: int = 21, seed: int = 1, incidents: dict[int, str] | None = None, state=None, auto_approve: bool = False, policy: dict | None = None, lang: str = "ar-EG") -> dict:
    """Runs the whole loop on fake data in a throwaway folder. auto_approve plays an owner who signs everything."""
    import tempfile
    from pathlib import Path

    from .guard import Guard
    from .loop import owner_text, run
    with tempfile.TemporaryDirectory() as tmp:
        g = Guard(Path(state or tmp), key=b"rehearsal", policy=policy)
        cap = g.policy["caps_usd"]["ads_per_day"]
        w = FakeWorld(seed, incidents=incidents, budget=round(cap / g.policy["platform"]["overspend_factor"] / 4 * 0.95, 2))     # four ads under the owner's own cap
        g.clock = w.clock
        prices = {p: x.price for p, x in w.products.items()}
        log = []
        for _ in range(days):
            w.advance()
            rep = run(w, g, prices, dry_run=False)
            if auto_approve and rep.asks:
                for a in rep.asks:
                    g.approve(a["id"])
                again = run(w, g, prices, dry_run=False)
                rep.done += again.done
                rep.approved += again.approved
                rep.refused += again.refused
            log.append({"day": w.day, "trips": rep.trips, "asks": rep.asks, "done": rep.done + rep.approved, "refused": rep.refused, "text": owner_text(rep, lang),
                        "stopped": bool(g.stopped), "budget": sum(a.daily_budget for a in w.ads.values() if a.active)})
        made = sum(a.orders_total * w.products[a.product].breakeven_cpa for a in w.ads.values())
        silent = [f"day {d} {what}" for d, what in (incidents or {}).items() if d <= days and not (log[d - 1]["trips"] or log[d - 1]["done"])]
        return {"incidents_with_nothing_to_hit": silent and f"{silent}: the ads were already off or had no orders; try another --seed", "days": log, "spend": round(w.spend, 2), "orders": w.orders, "result_before_fixed_costs": round(made - w.spend, 2),
                "ledger_lines": len(g.entries()), "stopped": g.stopped}
