"""LiveWorld: the World interface on top of the real Shopify and Meta clients.

NOT YET RUN AGAINST A REAL STORE. It is covered by tests against recorded-shape fakes only. Before the first live day:
run it read-only for a week next to the owner's own numbers (docs/runbooks.md, rb.go-live) and compare every field.

Links an ad set to a product by a tag in the ad set's name: "... [pb:PRODUCT_ID]", PRODUCT_ID being the digits of the Shopify id.
Product economics come from state/products.toml, written by the owner or the agent from supplier quotes:
  [product.1234567890]
  landed_cost = 18.0
  breakeven_cpa = 14.2      # from `python3 -m playbook unit`, on the store's own numbers
  median_cpa = 30.0
  approved_price = 39.0

Limits, all on purpose loud rather than silent:
- disputes, prepaid order counts and late payouts are not read from any API. Pass them in `manual`, or those trips stay off.
- orders are not tied to the ad that brought them. Several ad sets on one product share its orders by spend.
- a budget set on the campaign instead of the ad set stops the read.
- without the read_all_orders scope Shopify returns 60 days (F:shopify.api.orders.window_days); an older start date is refused.
"""

from __future__ import annotations

import datetime as dt
import re

from .loop import Ad, Product, Snapshot
from .meta import Meta
from .shopify import Shopify

TAG = re.compile(r"\[pb:(\d+)\]")


class LiveWorld:
    def __init__(self, shop: Shopify, meta: Meta, economics: dict, processed: set[str], started: str, fx_to_usd: float = 1.0, fixed_cost_so_far: float = 0.0,
                 all_orders_scope: bool = False, manual: dict | None = None):
        self.shop, self.meta, self.eco, self.processed, self.started = shop, meta, economics, processed, started
        self.fx, self.fixed = fx_to_usd, fixed_cost_so_far
        self.manual = manual or {}      # {"prepaid_orders_30d": 120, "disputes_30d": 1, "payout_days_late": 0}
        age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(started).replace(tzinfo=dt.timezone.utc)
        if age.days > 59 and not all_orders_scope:
            raise ValueError("the store is older than 60 days: without read_all_orders the loss total would be wrong")
        self.info = meta.account_info()

    def _usd(self, minor) -> float:
        return float(minor) / self.meta.money(1, self.info["currency"]) * self.fx

    def read(self) -> Snapshot:
        now = dt.datetime.now(dt.timezone.utc)
        orders = [o for o in self.shop.orders_since(self.started) if not o["test"] and not o["cancelledAt"]]
        when = {o["id"]: dt.datetime.fromisoformat(o["createdAt"].replace("Z", "+00:00")) for o in orders}
        by_product: dict[str, list[str]] = {}
        refunded: dict[str, int] = {}
        for o in orders:
            for li in o["lineItems"]["nodes"]:
                v = li.get("variant")
                if v:
                    pid = v["product"]["id"].rsplit("/", 1)[1]
                    by_product.setdefault(pid, []).append(o["id"])
                    if float(o["totalRefundedSet"]["shopMoney"]["amount"]) > 0:
                        refunded[pid] = refunded.get(pid, 0) + (now - when[o["id"]] < dt.timedelta(days=30))
        spend = {p: {r["adset_id"]: float(r["spend"]) * self.fx for r in self.meta.insights(p)} for p in ("today", "yesterday", "last_7d", "this_month", "maximum")}

        def count(pid: str, days: float | None = None) -> int:
            return len({i for i in by_product.get(pid, []) if days is None or now - when[i] < dt.timedelta(days=days)})

        ads = []
        sets = self.meta.adsets()
        for s in sets:
            m = TAG.search(s["name"])
            if not m or m[1] not in self.eco:
                if s["effective_status"] == "ACTIVE":
                    raise RuntimeError(f"active ad set {s['id']} has no product tag or no economics: fix it before running the loop")
                continue
            if s["effective_status"] == "ACTIVE" and not s.get("daily_budget"):
                raise RuntimeError(f"ad set {s['id']} has no daily budget of its own (campaign or lifetime budget): not supported")
            pid, i = m[1], s["id"]
            mates = [x["id"] for x in sets if (y := TAG.search(x["name"])) and y[1] == pid]

            def share(period: str, i=i, mates=mates) -> float:
                total = sum(spend[period].get(x, 0) for x in mates)
                return spend[period].get(i, 0) / total if total else 0.0
            ads.append(Ad(i, pid, s["effective_status"] == "ACTIVE", self._usd(s.get("daily_budget") or 0), spend["today"].get(i, 0), spend["yesterday"].get(i, 0),
                          spend["last_7d"].get(i, 0), round(count(pid, 7) * share("last_7d")), spend["maximum"].get(i, 0), round(count(pid) * share("maximum"))))
        products = []
        for pid, e in self.eco.items():
            p = self.shop.product(f"gid://shopify/Product/{pid}")
            v = p["variants"]["nodes"]
            tracked = all((x.get("inventoryItem") or {}).get("tracked", True) for x in v)
            products.append(Product(pid, min(float(x["price"]) for x in v), e["landed_cost"], e["breakeven_cpa"], e["median_cpa"],
                                    sum(max(x["inventoryQuantity"] or 0, 0) for x in v) if tracked else float("inf"), count(pid, 7) / 7, p["status"] == "ACTIVE", count(pid, 30), refunded.get(pid, 0)))
        made = sum(count(pid) * e["breakeven_cpa"] for pid, e in self.eco.items())
        return Snapshot(now, ads, products, len(orders), len(self.processed & set(when)), sum(spend["this_month"].values()),
                        made - sum(spend["maximum"].values()) - self.fixed, **self.manual)

    def pause_ad(self, ad_id):
        self.meta.set_status(ad_id, "PAUSED")

    def set_budget(self, ad_id, usd):
        self.meta.set_budget(ad_id, self.meta.money(usd / self.fx, self.info["currency"]))

    def unpublish(self, product_id):
        self.shop.set_status(f"gid://shopify/Product/{product_id}", "DRAFT")

    def ad_state(self, ad_id):
        d = self.meta.read(ad_id)
        return d["status"] == "ACTIVE", self._usd(d.get("daily_budget") or 0)

    def product_active(self, product_id):
        return self.shop.product(f"gid://shopify/Product/{product_id}")["status"] == "ACTIVE"
