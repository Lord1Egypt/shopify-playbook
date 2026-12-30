"""One product from a file to a running test: draft in the store, page live, paused ads, start. Every write passes the guard.

  check    what is missing or contradicts itself, and what the test can cost. Touches nothing.
  draft    creates the product as DRAFT, or finds the one an earlier run made. The agent may do it alone.
  publish  puts it in the web shop. The owner signs.
  ads      uploads the pictures, creates campaign, ad set and ads, all PAUSED. The agent may do it alone.
  start    switches exactly this ad set on. The owner signs, and the caps of data/ops/policy.toml hold.

The file is data/launch.example.toml, copied to state/launch/<id>.toml. What was created is written beside it in <id>.json, so a second run goes on where
the first one ended. NOT YET RUN AGAINST A REAL STORE: tests/contracts and the practice store only.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import tomllib
import urllib.parse
from pathlib import Path

from ..search import EU
from .guard import Action, Guard, Refused
from .live import ON_SALE
from .meta import QUIET
from .words import for_owner

STEPS = ("check", "draft", "publish", "ads", "start")
BUTTONS = {"SHOP_NOW", "LEARN_MORE", "ORDER_NOW", "BUY_NOW", "GET_OFFER"}
UNFINISHED = re.compile(r"\{\{|\bTODO\b|\bXXX\b|lorem ipsum", re.I)
TESTS = (0.6, 3, 5)         # pace a day, planned spend and last stop of one product test, in break-even costs per order: docs/runbooks.md rb.adtest


class Launch:
    def __init__(self, path: Path, today: dt.date, lang: str = "en"):
        self.path, self.today, self.lang = Path(path), today, lang
        self.d = tomllib.loads(self.path.read_text(encoding="utf-8"))
        self.id = str(self.d.get("id", ""))
        self.store = self.path.with_suffix(".json")
        self.made = json.loads(self.store.read_text(encoding="utf-8")) if self.store.exists() else {}

    def keep(self, **new) -> None:
        self.made |= new
        tmp = self.store.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.made, indent=1), encoding="utf-8")
        tmp.replace(self.store)

    # --- the file itself

    def problems(self, caps: dict | None = None, overspend: float = 1.75) -> tuple[list[str], list[str]]:
        """(what stops the launch, what is worth knowing)."""
        d, bad, say = self.d, [], []
        p, a, m = d.get("product", {}), d.get("ads", {}), d.get("money", {})
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,30}", self.id):
            bad.append("id: 2 to 31 of a-z, 0-9 and -")
        if self.path.stem != self.id:
            bad.append(f"the file must be called {self.id}.toml: its name is what keeps two launches apart")
        for k in ("title", "description_html", "price", "images", "media_rights", "sample_passed", "legal_read"):
            if not p.get(k):
                bad.append({"media_rights": "product.media_rights: say who made the pictures or who gave the right in writing. A supplier's or a rival's picture is not yours",
                            "sample_passed": "product.sample_passed: the day the sample was in hand and passed (rb.supplier). No sample, no launch",
                            "legal_read": "product.legal_read: the day `legal <country>` and the documents for this kind of goods were read"}.get(k, f"product.{k} is missing"))
        for k in ("sample_passed", "legal_read"):
            if p.get(k) and not (isinstance(p[k], dt.date) and p[k] <= self.today):
                bad.append(f"product.{k} must be a past day like 2027-01-10")
        texts = {"title": p.get("title"), "description_html": p.get("description_html"), **{f"creative {i}": " ".join(str(c.get(k, "")) for k in ("message", "headline")) for i, c in enumerate(a.get("creative", []), 1)}}
        bad += [f"{k}: a placeholder is still in it" for k, t in texts.items() if t and UNFINISHED.search(str(t))]
        num = lambda t, k: isinstance(t.get(k), (int, float)) and not isinstance(t.get(k), bool) and t[k] > 0        # noqa: E731
        if p.get("price") and not num(p, "price"):
            bad.append("product.price must be a positive number in the store's currency")
        elif p.get("compare_at") and not (num(p, "compare_at") and p["compare_at"] > p["price"] and p.get("compare_at_proof")):
            bad.append("product.compare_at: only a price that was really charged, above today's, with compare_at_proof = where and when. EU, UK and Turkey fine invented ones")
        if not p.get("country_of_sale"):
            bad.append("product.country_of_sale is missing: two letters, or a list")
        if missing := [k for k in ("landed_cost", "breakeven_cpa", "median_cpa", "price_usd") if not num(m, k)]:
            bad.append(f"money: {', '.join(missing)} must be positive numbers in USD, from `unit` with this product's own costs")
        else:
            be, med = m["breakeven_cpa"], m["median_cpa"]
            if m["landed_cost"] >= m["price_usd"]:
                bad.append("money: the goods cost more than the price")
            if be >= m["price_usd"] - m["landed_cost"]:
                bad.append("money: break-even is not below price minus goods, so fees, tax or delivery were forgotten")
            say.append(f"plan about {TESTS[1] * be:.0f} USD for this test, never more than {TESTS[2] * be:.0f}, about {TESTS[0] * be:.0f} a day. An order may cost {be:.2f}; a typical new store pays {med:.2f}"
                       + (", so expect this test to fail" if med > be else ""))
        if len(self.images()) != len({x for x in self.images()}):
            bad.append("product.images holds the same picture twice")
        for x in self.images() + self.pictures():
            if not x.startswith("https://") and not self._file(x).is_file():
                bad.append(f"picture {x} is not there")
        if a:
            for k in ("daily_usd", "countries", "page_id", "pixel_id", "store_url", "creative"):
                if not a.get(k):
                    bad.append(f"ads.{k} is missing")
            for i, c in enumerate(a.get("creative", []), 1):
                if not all(c.get(k) for k in ("image", "message", "headline")):
                    bad.append(f"creative {i} needs image, message and headline")
                if str(c.get("image", "")).startswith("https://"):
                    bad.append(f"creative {i}: the picture of an ad must be a file here, it is uploaded")
                if c.get("button", "SHOP_NOW") not in BUTTONS:
                    bad.append(f"creative {i}: button must be one of {', '.join(sorted(BUTTONS))}")
            if not str(a.get("store_url", "https://")).startswith("https://"):
                bad.append("ads.store_url must start with https://")
            if set(a.get("countries", [])) & EU and not a.get("advertiser"):
                bad.append("ads.advertiser: the legal name of who pays and profits is needed for ads shown in the EU")
            if a.get("ages") and not (len(a["ages"]) == 2 and 18 <= a["ages"][0] < a["ages"][1] <= 65):
                bad.append("ads.ages: two numbers from 18 to 65")
            if num(a, "daily_usd") and caps and a["daily_usd"] * overspend > caps["ads_per_day"]:
                bad.append(f"ads.daily_usd {a['daily_usd']} x {overspend} (what Meta may overspend in a day) is over ads_per_day {caps['ads_per_day']}")
        else:
            say.append("no [ads]: the product can be drafted and published, `ads` and `start` have nothing to do")
        return bad, say

    def _file(self, x: str) -> Path:
        return x if (x := Path(x)).is_absolute() else self.path.parent / x

    def images(self) -> list[str]:
        return [str(x) for x in self.d.get("product", {}).get("images", [])]

    def pictures(self) -> list[str]:
        return [str(c.get("image")) for c in self.d.get("ads", {}).get("creative", []) if c.get("image")]

    @property
    def tag(self) -> str:
        return f"pb-launch-{self.id}"

    @property
    def name(self) -> str:
        """The [pb:...] at the end ties the ad set to the product for the daily loop."""
        return f"{self.id} [pb:{self.made['product']}]"

    # --- product

    def product_input(self, location: str | None) -> dict:
        p = self.d["product"]
        options = p.get("options") or {"Title": ["Default Title"]}
        combos = [[]]
        for name, values in options.items():
            combos = [[*c, {"optionName": name, "name": str(v)}] for c in combos for v in values]
        stock = p.get("stock", "untracked")
        special = {str(k): v for k, v in (p.get("variant_price") or {}).items()}

        def variant(c: list[dict]) -> dict:
            key = "/".join(x["name"] for x in c)
            out = {"optionValues": c, "price": f"{special.get(key, p['price']):.2f}", "inventoryPolicy": "DENY",
                   "inventoryItem": {"tracked": stock != "untracked", **({"cost": f"{p['cost']:.2f}"} if p.get("cost") else {})}}
            if p.get("compare_at"):
                out["compareAtPrice"] = f"{p['compare_at']:.2f}"
            if p.get("sku"):
                out["sku"] = str(p["sku"]) + ("" if len(combos) == 1 else "-" + re.sub(r"\W+", "-", key))
            if stock != "untracked":
                n = stock.get(key, 0) if isinstance(stock, dict) else stock
                out["inventoryQuantities"] = [{"locationId": location, "name": "available", "quantity": int(n)}]
            return out
        return {"title": p["title"], "descriptionHtml": p["description_html"], "vendor": p.get("vendor", ""), "productType": p.get("type", ""), "tags": [*p.get("tags", []), self.tag],
                "productOptions": [{"name": k, "position": i, "values": [{"name": str(v)} for v in vs]} for i, (k, vs) in enumerate(options.items(), 1)],
                "variants": [variant(c) for c in combos],
                "files": [{"originalSource": x, "alt": p.get("alt") or p["title"], "contentType": "IMAGE"} for x in self.images()]}

    def draft(self, shop, guard: Guard, products: Path, dry_run: bool = False) -> str:
        if self.made.get("product"):
            return f"product {self.made['product']} exists already"
        if local := [x for x in self.images() if not x.startswith("https://")]:
            raise Refused(f"the store fetches pictures from an https address: {', '.join(local)}. Upload them in the admin under Content > Files and put their links in product.images")
        found = shop.find_by_tag(self.tag)
        if len(found) > 1:
            raise Refused(f"{len(found)} products carry the tag {self.tag}: delete the extra ones in the admin")
        if not found:
            p = self.d["product"]
            where = None
            if p.get("stock", "untracked") != "untracked" and not (where := p.get("location") or shop.location()):
                raise Refused("the store has several stock locations: put the id of one in product.location")
            body, box = self.product_input(where), {}
            a = Action("create_draft_product", f"shopify:launch:{self.id}", {"title": p["title"], "price": f"{p['price']:.2f}", "variants": len(body["variants"])}, 0, "new product as a draft", "delete the draft")

            def do(_):
                box["p"] = shop.create_draft(body)
                self.keep(product=box["p"]["id"].rsplit("/", 1)[1])

            def same() -> bool:
                now = shop.product(box["p"]["id"])
                return bool(now) and now["status"] == "DRAFT" and sorted(f"{float(v['price']):.2f}" for v in now["variants"]["nodes"]) == sorted(v["price"] for v in body["variants"])
            guard.execute(a, do, same, dry_run=dry_run)
            if dry_run:
                return f"would create the draft \"{p['title']}\" with {len(body['variants'])} variants"
        else:
            self.keep(product=found[0]["id"].rsplit("/", 1)[1])
        self.register(products)
        return f"draft {self.made['product']} is in the store. Look at its preview on a phone, then `publish`"

    def register(self, products: Path) -> None:
        """The daily loop judges only products it finds here."""
        pid, m = self.made["product"], self.d["money"]
        text = products.read_text(encoding="utf-8") if products.exists() else ""
        if pid in tomllib.loads(text).get("product", {}):
            return
        new = (f"\n[product.{pid}]        # launch {self.id}\nlanded_cost = {float(m['landed_cost'])}\nbreakeven_cpa = {float(m['breakeven_cpa'])}\nmedian_cpa = {float(m['median_cpa'])}\n"
               f"approved_price = {float(self.d['product']['price'])}\n")
        tomllib.loads(text + new)
        with open(products, "a", encoding="utf-8") as fh:
            fh.write(new)

    def publish(self, shop, guard: Guard, dry_run: bool = False) -> str:
        pid = self._need("product", "draft")
        gid = f"gid://shopify/Product/{pid}"
        now = shop.product(gid)
        if not now:
            raise Refused(f"product {pid} is not in the store any more")
        want = float(self.d["product"]["price"])
        shown = sorted({float(v["price"]) for v in now["variants"]["nodes"]})
        if self.made.get("published") and now["status"] in ON_SALE:
            return "it is on sale already"
        where = self.d["product"].get("publication") or shop.online_store()
        if not where:
            raise Refused("cannot tell which sales channel is the web shop: put the id of its publication in product.publication")
        a = Action("publish_product", f"product:{pid}", {"title": now["title"], "price": ", ".join(f"{x:.2f}" for x in shown), "planned_price": f"{want:.2f}"}, 0,
                   for_owner(self.lang, f"يتعرض للبيع في المتجر، إطلاق {self.id}", f"goes on sale in the web shop, launch {self.id}"),
                   for_owner(self.lang, "يرجع مسودة في أي وقت", "back to draft: allowed at any time"))
        box = {}

        def do(_):
            box["seen"] = shop.publish(gid, where)["publishedOnPublication"]
            shop.set_status(gid, "ACTIVE")
        guard.execute(a, do, lambda: box.get("seen") is True and (shop.product(gid) or {}).get("status") == "ACTIVE", dry_run=dry_run)
        if dry_run:
            return "would publish it"
        self.keep(published=self.today.isoformat())
        return "on sale. Open the page logged out on a phone and place one test order before any ad (rb.open-store)"

    # --- ads

    def link(self, n: int) -> str:
        base = self.d["ads"]["store_url"]
        return base + ("&" if "?" in base else "?") + urllib.parse.urlencode({"utm_source": "meta", "utm_medium": "paid", "utm_campaign": self.id, "utm_content": f"ad-{n}"})

    def minor(self, meta, info: dict, to_usd: float) -> int:
        """to_usd: USD for one unit of the ad account's currency, tax included: what the owner signs is what leaves the bank."""
        n = meta.money(self.d["ads"]["daily_usd"] / to_usd, info["currency"])
        if n < int(info.get("min_daily_budget") or 0):
            raise Refused(f"the account's smallest daily budget is {int(info['min_daily_budget']) / meta.money(1, info['currency']) * to_usd:.2f} USD")
        return n

    def ads(self, meta, guard: Guard, to_usd: float = 1.0, dry_run: bool = False) -> str:
        self._need("product", "draft")
        a, name, info = self.d["ads"], self.name, meta.account_info()
        budget, want = self.minor(meta, info, to_usd), [f"{self.id} ad {i}" for i in range(1, len(a["creative"]) + 1)]
        act = Action("create_paused_campaign", f"meta:launch:{self.id}", {"name": name, "daily_usd": a["daily_usd"], "ads": len(want)}, 0, "campaign, ad set and ads, all paused", "delete the campaign")

        def one(edge: str, n: str) -> str | None:
            found = meta.named(edge, n)
            if len(found) > 1:
                raise Refused(f"{len(found)} {edge} are called {n}: delete the extra ones in Ads Manager")
            return found[0]["id"] if found else None

        def do(_):
            c = one("campaigns", name) or meta.create_paused_campaign(name)
            self.keep(campaign=c)
            s = one("adsets", name) or meta.create_paused_adset(name, c, budget, a["countries"], str(a["pixel_id"]), a.get("advertiser", ""), a.get("event", "PURCHASE"), tuple(a["ages"]) if a.get("ages") else None)
            self.keep(adset=s)
            ids = []
            for i, (n, x) in enumerate(zip(want, a["creative"]), 1):
                ids.append(one("ads", n) or meta.create_link_ad(n, s, str(a["page_id"]), self.link(i), meta.upload_image(self._file(str(x["image"])).read_bytes()), x["message"], x["headline"], x.get("button", "SHOP_NOW")))
                self.keep(ads=ids)

        def held() -> bool:
            s = meta.read(self.made["adset"])
            return s["status"] == "PAUSED" and int(s["daily_budget"]) == budget and meta.read(self.made["campaign"])["status"] == "PAUSED" and len(self.made["ads"]) == len(want)
        if self.made.get("ads") and len(self.made["ads"]) == len(want):
            return f"campaign {self.made['campaign']} exists already"
        guard.execute(act, do, held, dry_run=dry_run)
        return f"would create a paused campaign with {len(want)} ads at {a['daily_usd']} USD a day" if dry_run else f"campaign {self.made['campaign']}, ad set {self.made['adset']}, {len(want)} ads: all paused, nothing is spent. Look at each preview in Ads Manager, then `start`"

    def start(self, shop, meta, guard: Guard, live: dict, to_usd: float = 1.0, dry_run: bool = False) -> str:
        """The switch. Everything the owner cannot see on the phone is checked here first."""
        s, pid, usd = self._need("adset", "ads"), self._need("product", "draft"), float(self.d["ads"]["daily_usd"])
        now = shop.product(f"gid://shopify/Product/{pid}")
        if not now or now["status"] not in ON_SALE or not self.made.get("published"):
            raise Refused("the product is not on sale: `publish` first, an ad to a missing page is money thrown away")
        prices = {round(float(v["price"]), 2) for v in now["variants"]["nodes"]}
        allowed = {round(float(x), 2) for x in [self.d["product"]["price"], *(self.d["product"].get("variant_price") or {}).values()]}
        if not prices <= allowed:
            raise Refused(f"the store shows {sorted(prices)}, the file says {sorted(allowed)}: one of them is wrong")
        tracked = [v for v in now["variants"]["nodes"] if v["inventoryItem"]["tracked"]]
        if tracked and sum(max(v["inventoryQuantity"] or 0, 0) for v in tracked) < 1 and len(tracked) == len(now["variants"]["nodes"]):
            raise Refused("no stock: nobody could buy")
        if not self.made.get("ads"):
            raise Refused("the ad set holds no ads yet: `ads` again")
        rate = lambda: int(meta.read(s).get("daily_budget") or 0) / meta.money(1, meta.account_info()["currency"]) * to_usd       # noqa: E731
        is_on = lambda: meta.read(s)["status"] == "ACTIVE" and meta.read(s).get("effective_status") not in QUIET                    # noqa: E731
        if is_on():
            return "it runs already"
        be = float(self.d["money"]["breakeven_cpa"])
        act = Action("activate_ad", f"ad:{s}", {"from": 0.0, "to": usd, "product": now["title"], "countries": ", ".join(self.d["ads"]["countries"])}, usd,
                     for_owner(self.lang, f"أول اختبار لـ {self.id}: متخطط له {TESTS[1] * be:.0f} دولار كلهم، وبيقف عند {TESTS[2] * be:.0f}", f"first test of {self.id}: planned {TESTS[1] * be:.0f} USD in all, stops at {TESTS[2] * be:.0f}"),
                     for_owner(self.lang, "يتوقف في أي وقت من غير موافقة", "pause: allowed at any time"))

        def do(_):
            for i in self.made["ads"]:
                meta.set_status(i, "ACTIVE")
            meta.set_status(self.made["campaign"], "ACTIVE")
            meta.set_status(s, "ACTIVE")        # last: until here nothing can spend
        guard.execute(act, do, is_on, live, dry_run=dry_run, current=rate)
        return f"would switch it on at {usd} USD a day" if dry_run else f"on at {usd} USD a day. Meta reviews the ads first. From tomorrow `ops live write` judges it every day: do not touch it before {be:.0f} USD are spent"

    def _need(self, key: str, step: str) -> str:
        if not self.made.get(key):
            raise Refused(f"run `{step}` first")
        return self.made[key]
