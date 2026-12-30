"""One product from a file to a running test: draft in the store, page live, paused ads, start. Every write passes the guard.

  check    what is missing or contradicts itself, and what the test can cost. Touches nothing.
  draft    creates the product as DRAFT, or finds the one an earlier run made. The agent may do it alone.
  publish  puts it in the web shop. The owner signs.
  ads      uploads the pictures, creates campaign, ad set and ads, all PAUSED. The agent may do it alone.
  start    switches exactly this ad set on. The owner signs, and the caps of data/ops/policy.toml hold.

The file is data/launch.example.toml, copied to state/launch/<id>.toml. What was created is written beside it in <id>.<shop>.json, one for each store, so a
practice run never mixes with the real one and a second run goes on where the first one ended. The store and Meta are read again before every step: what runs
is compared with the file and with what the owner signs. NOT YET RUN AGAINST A REAL STORE: tests/contracts and the practice store only.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import math
import re
import tomllib
import unicodedata
import urllib.parse
from pathlib import Path

from .. import ROOT, adtest
from ..search import EU
from .guard import Action, Guard, Refused
from .live import ON_SALE
from .loop import MAX_TEST, worst_day
from .words import PAUSE, best, for_owner

STEPS = ("check", "draft", "publish", "ads", "start")
BUTTONS = {"SHOP_NOW", "LEARN_MORE", "ORDER_NOW", "BUY_NOW", "GET_OFFER"}
UNFINISHED = re.compile(r"\{\{|\bTODO\b|\bXXX\b|lorem ipsum", re.I)
TESTS = (0.6, 3, 5)         # pace a day, planned spend and last stop of one product test, in break-even costs per order: docs/runbooks.md rb.adtest
MOST_VARIANTS = 100         # what one read-back shows
SIDE, GOOD_SIDE = 600, 1080     # shorter side of an ad's picture in pixels: under the first Meta is likely to refuse it or show it blurred, the second is the usual size (know-how)
GPSR = EU | {"XI"}          # XI = Northern Ireland, which follows the EU's product safety rules: F:uk.ni.gpsr.reo
MAKER = ("manufacturer_name", "manufacturer_address", "manufacturer_email")
IN_EU = ("responsible_person_name", "responsible_person_address", "responsible_person_email")
SPOKEN = {"DE": {"de"}, "AT": {"de"}, "FR": {"fr"}, "NL": {"nl"}, "BE": {"nl", "fr", "de"}, "LU": {"fr", "de"}, "RO": {"ro"}, "IE": {"en"}, "MT": {"en"}, "XI": {"en"}}
WANT = {"draft": {"write_products", "read_products"}, "publish": {"write_publications", "read_publications", "write_products"}}
WHY = {"media_rights": "product.media_rights: say who made the pictures or who gave the right in writing. A supplier's or a rival's picture is not yours",
       "sample_passed": "product.sample_passed: the day the sample was in hand and passed (rb.supplier). No sample, no launch",
       "legal_read": "product.legal_read: the day `legal <country>` and the documents for this kind of goods were read"}


def number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def above(x) -> bool:
    return number(x) and x > 0


def hidden(text: str) -> bool:
    """Characters nobody sees: they break the owner's page and tricks hide in them. Joiners inside Arabic and Persian words are normal."""
    return any(unicodedata.category(c) in ("Cf", "Cc", "Cs", "Co") and c not in "\n\t\u200c\u200d" for c in text)


def pixels(raw: bytes) -> tuple[int, int] | None:
    """Width and height out of the header of a PNG or JPEG file, None for anything else."""
    if raw[:8] == b"\x89PNG\r\n\x1a\n" and raw[12:16] == b"IHDR" and len(raw) >= 24:
        return int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")
    at = 2 if raw[:2] == b"\xff\xd8" else len(raw)
    while at + 9 <= len(raw) and raw[at] == 0xFF:
        kind = raw[at + 1]
        if kind == 0xFF or kind == 0x01 or 0xD0 <= kind <= 0xD7:        # fill byte, or a mark without a length
            at += 1 if kind == 0xFF else 2
        elif 0xC0 <= kind <= 0xCF and kind not in (0xC4, 0xC8, 0xCC):       # start of frame: length, bits, height, width
            return int.from_bytes(raw[at + 7:at + 9], "big"), int.from_bytes(raw[at + 5:at + 7], "big")
        else:
            at += 2 + int.from_bytes(raw[at + 2:at + 4], "big")
    return None


def usd_per(code: str) -> float | None:
    """The newest rate the fact files hold, or None."""
    from .. import facts
    if code == "USD":
        return 1.0
    return facts.usd_per(code)


class Launch:
    def __init__(self, path: Path, today: dt.date, shop: str = "", lang: str = "en"):
        self.path, self.today, self.lang, self.shop = Path(path), today, lang, shop
        self.d = tomllib.loads(self.path.read_text(encoding="utf-8"))
        self.id = str(self.d.get("id", ""))
        self.store = self.path.with_name(f"{self.path.stem}.{shop.removesuffix('.myshopify.com') or 'store'}.json")
        self.made = json.loads(self.store.read_text(encoding="utf-8")) if self.store.exists() else {}
        if self.made and self.made.get("id") != self.id:
            raise Refused(f"{self.store.name} belongs to the launch {self.made.get('id')}: a copied launch file starts without that json, with an id of its own")

    def keep(self, **new) -> None:
        self.made |= {"id": self.id, **new}
        tmp = self.store.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.made, indent=1), encoding="utf-8")
        tmp.replace(self.store)

    # --- the file itself

    @property
    def p(self) -> dict:
        return self.d.get("product") or {}

    @property
    def a(self) -> dict:
        return self.d.get("ads") or {}

    def options(self) -> dict[str, list[str]]:
        return {str(k): [str(x) for x in v] for k, v in (self.p.get("options") or {"Title": ["Default Title"]}).items()}

    def variants(self) -> dict[str, list[dict]]:
        """"Grey" or "Grey/Large" -> its option values."""
        combos: list[list[dict]] = [[]]
        for name, values in self.options().items():
            combos = [[*c, {"optionName": name, "name": v}] for c in combos for v in values]
        return {"/".join(x["name"] for x in c): c for c in combos}

    def prices(self) -> dict[str, float]:
        special = {str(k): v for k, v in (self.p.get("variant_price") or {}).items()}
        return {k: round(float(special.get(k, self.p["price"])), 2) for k in self.variants()}

    def pieces(self) -> int:
        """Three days of orders at the cost where the product just pays: under that the daily loop switches the ad off."""
        usd = self.a.get("daily_usd") if above(self.a.get("daily_usd")) else 0
        return math.ceil(3 * usd / self.d["money"]["breakeven_cpa"]) + 1

    @property
    def handle(self) -> str:
        """The page's address in the store. With ads it is the end of store_url, so that the ad and the page cannot drift apart."""
        url = str(self.a.get("store_url") or "")
        return urllib.parse.urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1] if url else str(self.p.get("handle") or self.id)

    # --- product safety: what EU law wants on the offer itself, F:eu.gpsr.listing_info

    @property
    def safe(self) -> dict:
        x = self.p.get("safety")
        return x if isinstance(x, dict) else {}

    def _safety_keys(self) -> list[str]:
        return [*MAKER, *(() if self.safe.get("manufacturer_in_eu") is True else IN_EU), "model_number", *(() if self.safe.get("safety_warnings") == "none" else ("safety_warnings",))]

    def safety(self) -> str:
        """The end of the description: the section product_safety of templates/product_page/<language>.md with the file's values, or the file's own text."""
        if not self.safe:
            return ""
        text = self.safe.get("text")
        if not text:
            page = (ROOT / "templates" / "product_page" / f"{self.p['language']}.md").read_text(encoding="utf-8")
            keys = self._safety_keys()
            lines = [x for x in re.split(r"^## product_safety[ ]*$", page, flags=re.M)[1].split("\n## ")[0].strip().splitlines() if all(k in keys for k in re.findall(r"\{\{(\w+)\}\}", x))]
            text = re.sub(r"\{\{(\w+)\}\}", lambda m: " ".join(str(self.safe[m[1]]).split()), "\n".join(lines))
        return "\n<p>" + "<br>".join(html.escape(x.strip(), quote=False) for x in str(text).splitlines() if x.strip()) + "</p>"

    def _safety_problems(self, where: list[str]) -> tuple[list[str], list[str]]:
        s, lang, say = self.safe, str(self.p.get("language") or ""), []
        ready = sorted(f.stem for f in (ROOT / "templates" / "product_page").glob("*.md") if "\n## product_safety" in f.read_text(encoding="utf-8"))
        if not s:
            return [f"product.safety: sales to {', '.join(where)} need the maker, the EU responsible person, model and warnings on the page (F:eu.gpsr.listing_info). Copy the block from data/launch.example.toml"], []
        bad = [f"product.safety.{k} is missing" for k in self._safety_keys() if not str(s.get(k) or "").strip()]
        if any(f"product.safety.{k} is missing" in bad for k in IN_EU):
            bad.append("product.safety: the responsible person is who answers for the goods in the EU. The maker itself sits there: manufacturer_in_eu = true, and these three fields go")
        bad += [f"product.safety.{k}: an e-mail address, or the https address of a contact form" for k in (MAKER[2], IN_EU[2]) if k in self._safety_keys() and s.get(k) and not re.search(r"\S@\S+\.\w|^https://", str(s[k]))]
        if not lang:
            bad.append('product.language: the language the page is written in, like "de"')
        elif not s.get("text") and lang not in ready:
            bad.append(f"product.safety.text: no ready words in {lang} ({', '.join(ready)}). Write the whole block in that language, with every value of product.safety in it")
        elif s.get("text") and (miss := [k for k in self._safety_keys() if str(s.get(k) or "") not in str(s["text"])]):
            bad.append(f"product.safety.text lacks what stands in {', '.join(miss)}")
        if s.get("safety_warnings") == "none":
            say.append("safety_warnings is \"none\": right only when the maker's own papers give no warning")
        if s.get("manufacturer_in_eu") is True:
            say.append("manufacturer_in_eu: no other responsible person is named, so the maker's address must be in the EU")
        if odd := [c for c in where if lang and lang not in SPOKEN.get(c, {lang})]:
            say.append(f"the page is in {lang} and sells to {', '.join(odd)}: warnings and product texts belong in a language buyers there read (know-how), so give that country a page of its own")
        return bad, say

    def _numbers(self) -> list[str]:
        p, bad = self.p, []
        if not above(p.get("price")):
            return ["product.price must be a positive number in the store's currency"]
        opts = p.get("options")
        if opts is not None and not (isinstance(opts, dict) and 1 <= len(opts) <= 3 and all(isinstance(v, list) and v and len({str(x) for x in v}) == len(v) and all(str(x).strip() for x in v) for v in opts.values())):
            return ["product.options: one to three names, each with a list of different values, like { Colour = [\"Grey\", \"Black\"] }"]
        keys = self.variants()
        if len(keys) > MOST_VARIANTS:
            bad.append(f"{len(keys)} variants: this tool reads back {MOST_VARIANTS} at most")
        special, stock = p.get("variant_price") or {}, p.get("stock", "untracked")
        if odd := [k for k in special if str(k) not in keys]:
            bad.append(f"product.variant_price names {', '.join(map(str, odd))}, the variants are {', '.join(keys)}")
        if odd := [k for k, v in special.items() if not above(v)]:
            bad.append(f"product.variant_price of {', '.join(map(str, odd))} must be a positive number")
        elif above(p.get("cost")) and (cheap := [k for k, x in self.prices().items() if x <= p["cost"]]):
            bad.append(f"{', '.join(cheap)} would sell under cost")
        whole = lambda n: isinstance(n, int) and not isinstance(n, bool) and n >= 0         # noqa: E731
        if isinstance(stock, dict):
            if {str(k) for k in stock} != set(keys) or not all(whole(n) for n in stock.values()):
                bad.append(f"product.stock needs one whole number for each of {', '.join(keys)}")
        elif stock != "untracked" and not whole(stock):
            bad.append('product.stock: a whole number, "untracked", or one number per variant')
        elif stock != "untracked" and len(keys) > 1:
            each = ", ".join(f'"{k}" = 0' for k in list(keys)[:3])
            bad.append(f"product.stock = {stock} for {len(keys)} variants does not say how many of each: write {{ {each} }}")
        if "compare_at" in p and not (above(p["compare_at"]) and p["compare_at"] > max(self.prices().values()) and p.get("compare_at_proof")):
            bad.append("product.compare_at: only a price that was really charged, above today's, with compare_at_proof = where and when. EU, UK and Turkey fine invented ones")
        return bad

    def _example(self) -> list[str]:
        """Values that nobody replaced would send paid clicks to somebody else's page."""
        ex = tomllib.loads((ROOT / "data" / "launch.example.toml").read_text(encoding="utf-8"))
        host = urllib.parse.urlsplit(str(self.a.get("store_url") or "")).hostname or ""
        out = [f"ads.{k} is still the example's" for k in ("page_id", "pixel_id", "advertiser") if self.a.get(k) and str(self.a[k]) == str(ex["ads"][k])]
        if host.endswith(("example.com", "example.org", ".invalid", ".test")):
            out.append("ads.store_url is still the example's")
        out += [f"product.safety.{k} is still the example's" for k in (MAKER[0], MAKER[2]) if self.safe.get(k) and self.safe[k] == ex["product"]["safety"][k]]
        return out + [f"picture {x} is still the example's" for x in self.images() if "/0000/0000/" in x]

    def problems(self, caps: dict | None = None, overspend: float = 1.75) -> tuple[list[str], list[str]]:
        """(what stops the launch, what is worth knowing)."""
        p, a, m, bad, say = self.p, self.a, self.d.get("money") or {}, [], []
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,30}", self.id):
            bad.append("id: 2 to 31 of a-z, 0-9 and -")
        if self.path.stem != self.id:
            bad.append(f"the file must be called {self.id}.toml: its name is what keeps two launches apart")
        for k in ("title", "description_html", "price", "images", "media_rights", "sample_passed", "legal_read"):
            if not p.get(k):
                bad.append(WHY.get(k, f"product.{k} is missing"))
            elif k in ("sample_passed", "legal_read") and not (isinstance(p[k], dt.date) and p[k] <= self.today):
                bad.append(f"product.{k} must be a past day like 2027-01-10")
        creatives = a.get("creative") if isinstance(a.get("creative"), list) else []
        texts = {"title": p.get("title"), "description_html": p.get("description_html"), "ads.advertiser": a.get("advertiser"), **{f"product.safety.{k}": v for k, v in self.safe.items()},
                 **{f"creative {i}": " ".join(str(c.get(k, "")) for k in ("message", "headline")) for i, c in enumerate(creatives, 1)}}
        bad += [f"{k}: a placeholder is still in it" for k, t in texts.items() if t and UNFINISHED.search(str(t))]
        bad += [f"{k}: it holds an invisible character, type it again" for k, t in texts.items() if t and hidden(str(t))]
        if p.get("price"):
            bad += self._numbers()
        sold_in = p.get("country_of_sale") or []
        sold_in = [sold_in] if isinstance(sold_in, str) else sold_in
        if not sold_in or not all(isinstance(x, str) and re.fullmatch("[A-Z]{2}", x) for x in sold_in):
            bad.append("product.country_of_sale: two capital letters, or a list of them")
        elif (where := [x for x in sold_in if x in GPSR]) or self.safe:
            more, notes = self._safety_problems(where)
            bad, say = bad + more, say + notes
        elif "GB" in sold_in:
            say.append("GB: Northern Ireland follows the EU's product safety rules (F:uk.ni.gpsr.reo). Leave it out at checkout, or add \"XI\" to product.country_of_sale and fill product.safety")
        if missing := [k for k in ("landed_cost", "breakeven_cpa", "median_cpa", "price_usd") if not above(m.get(k))]:
            bad.append(f"money: {', '.join(missing)} must be positive numbers in USD, from `unit` with this product's own costs")
        else:
            be, med = m["breakeven_cpa"], m["median_cpa"]
            if m["landed_cost"] >= m["price_usd"]:
                bad.append("money: the goods cost more than the price")
            if be >= m["price_usd"] - m["landed_cost"]:
                bad.append("money: break-even is not below price minus goods, so fees, tax or delivery were forgotten")
            a_day = a.get("daily_usd") if above(a.get("daily_usd")) else None
            pace = f", {math.ceil(TESTS[1] * be / a_day)} days at ads.daily_usd {a_day:.2f} (usual pace: about {TESTS[0] * be:.0f} a day)" if a_day else f", about {TESTS[0] * be:.0f} a day"
            say.append(f"plan about {TESTS[1] * be:.0f} USD for this test{pace}. Without enough orders the daily check switches it off after {TESTS[2] * be:.0f}; a product that pays runs on. "
                       f"An order may cost {be:.2f}, a typical new store pays {med:.2f}" + (", so expect this test to fail" if med > be else ""))
            if above(p.get("price")):
                say.append(f"the file takes one unit of the store's currency as {m['price_usd'] / p['price']:.4f} USD")
        if p.get("price") and not bad and p.get("stock", "untracked") != "untracked" and not self.made.get("product"):
            say.append(f"{sum(p['stock'].values()) if isinstance(p['stock'], dict) else p['stock']} pieces go into the store's stock")
        if not bad and p.get("stock", "untracked") != "untracked":
            have = sum(p["stock"].values()) if isinstance(p["stock"], dict) else p["stock"]
            if have < self.pieces():
                bad.append(f"product.stock: {have} pieces. The daily loop pauses an ad under three days of stock, so this test needs {self.pieces()} at least")
        for f in sorted(self.path.parent.glob("*.toml")):        # the same goods twice: two pages, two test budgets, one judged against the other
            try:
                o = tomllib.loads(f.read_text(encoding="utf-8")) if f != self.path else {}
            except (tomllib.TOMLDecodeError, OSError):
                continue
            url, title = str((o.get("ads") or {}).get("store_url") or "").rstrip("/"), str((o.get("product") or {}).get("title") or "").strip().lower()
            if (url and url == str(a.get("store_url") or "").rstrip("/")) or (title and title == str(p.get("title") or "").strip().lower()):
                bad.append(f"{f.name} has the same title or store_url: one product, one launch. Another test of the same product goes on in that file")
        if len(self.images()) != len(set(self.images())):
            bad.append("product.images holds the same picture twice")
        bad += [f"picture {x} is not there" for x in [*self.images(), *(str(c.get("image")) for c in creatives if c.get("image"))] if not x.startswith("https://") and not self._file(x).is_file()]
        for c in creatives:
            x = str(c.get("image") or "")
            if x and not x.startswith("https://") and self._file(x).is_file():
                size = pixels(self._file(x).read_bytes())
                if not size:
                    bad.append(f"picture {x} is not a PNG or JPEG file")
                elif min(size) < SIDE:
                    bad.append(f"picture {x} is {size[0]} x {size[1]}: too small for an ad, make it {GOOD_SIDE} x {GOOD_SIDE} or larger")
                elif min(size) < GOOD_SIDE:
                    say.append(f"picture {x} is {size[0]} x {size[1]}: {GOOD_SIDE} x {GOOD_SIDE} or larger looks sharper")
        if a:
            bad += self._ads_problems(a, creatives, sold_in, caps, overspend)
        else:
            say.append("no [ads]: the product can be drafted and published, `ads` and `start` have nothing to do")
        return bad + self._example(), say

    def _ads_problems(self, a: dict, creatives: list, sold_in: list, caps: dict | None, overspend: float) -> list[str]:
        bad = [f"ads.{k} is missing" for k in ("daily_usd", "countries", "page_id", "pixel_id", "store_url", "creative") if not a.get(k)]
        for i, c in enumerate(creatives, 1):
            if not all(c.get(k) for k in ("image", "message", "headline")):
                bad.append(f"creative {i} needs image, message and headline")
            if str(c.get("image", "")).startswith("https://"):
                bad.append(f"creative {i}: the picture of an ad must be a file here, it is uploaded")
            if c.get("button", "SHOP_NOW") not in BUTTONS:
                bad.append(f"creative {i}: button must be one of {', '.join(sorted(BUTTONS))}")
        url = urllib.parse.urlsplit(str(a.get("store_url") or "https://x.y/products/z"))
        if url.scheme != "https" or not re.fullmatch(r"/products/[a-z0-9][a-z0-9-]*/?", url.path):
            bad.append("ads.store_url must be this product's page: https://<your domain>/products/<name>, the name in a-z, 0-9 and -. The draft gets that name")
        for k in ("page_id", "pixel_id"):
            if a.get(k) and not str(a[k]).isdigit():
                bad.append(f"ads.{k} is digits only")
        where = a.get("countries")
        if where and not (isinstance(where, list) and all(isinstance(x, str) and re.fullmatch("[A-Z]{2}", x) for x in where)):
            bad.append('ads.countries is a list of two capital letters each, like ["DE", "AT"]')
        elif where:
            if out := [x for x in where if x not in sold_in]:
                bad.append(f"ads.countries has {', '.join(out)}, product.country_of_sale does not: no ad where the product may not be sold yet")
            if set(where) & EU and not a.get("advertiser"):
                bad.append("ads.advertiser: the legal name of who pays and profits is needed for ads shown in the EU")
        ages = a.get("ages")
        if ages is not None and not (isinstance(ages, list) and len(ages) == 2 and all(isinstance(x, int) for x in ages) and 18 <= ages[0] < ages[1] <= 65):
            bad.append("ads.ages: two numbers from 18 to 65")
        if a.get("daily_usd") and not above(a["daily_usd"]):
            bad.append("ads.daily_usd must be a positive number")
        elif a.get("daily_usd") and caps and a["daily_usd"] * overspend > caps["ads_per_day"]:
            bad.append(f"ads.daily_usd {a['daily_usd']} x {overspend} (what Meta may overspend in a day) is over ads_per_day {caps['ads_per_day']}")
        return bad

    def _file(self, x: str) -> Path:
        return Path(x) if Path(x).is_absolute() else self.path.parent / x

    def images(self) -> list[str]:
        x = self.p.get("images") or []
        return [str(i) for i in x] if isinstance(x, list) else [str(x)]

    @property
    def tag(self) -> str:
        return f"pb-launch-{self.id}"

    @property
    def name(self) -> str:
        """The [pb:...] at the end ties the ad set to the product for the daily loop."""
        return f"{self.id} [pb:{self.made['product']}]"

    @property
    def gid(self) -> str:
        return f"gid://shopify/Product/{self._need('product', 'draft')}"

    def _need(self, key: str, step: str) -> str:
        if not self.made.get(key):
            raise Refused(f"run `{step}` first")
        return self.made[key]

    # --- product

    def product_input(self, location: str | None) -> dict:
        p, prices, stock = self.p, self.prices(), self.p.get("stock", "untracked")

        def variant(key: str, c: list[dict]) -> dict:
            out = {"optionValues": c, "price": f"{prices[key]:.2f}", "inventoryPolicy": "DENY", "inventoryItem": {"tracked": stock != "untracked", **({"cost": f"{p['cost']:.2f}"} if p.get("cost") else {})}}
            if p.get("compare_at"):
                out["compareAtPrice"] = f"{p['compare_at']:.2f}"
            if p.get("sku"):
                out["sku"] = str(p["sku"]) + ("" if len(prices) == 1 else "-" + re.sub(r"\W+", "-", key))
            if stock != "untracked":
                out["inventoryQuantities"] = [{"locationId": location, "name": "available", "quantity": stock[key] if isinstance(stock, dict) else stock}]
            return out
        return {"title": p["title"], "handle": self.handle, "descriptionHtml": p["description_html"] + self.safety(), "vendor": p.get("vendor", ""), "productType": p.get("type", ""), "tags": [*p.get("tags", []), self.tag],
                "productOptions": [{"name": k, "position": i, "values": [{"name": v} for v in vs]} for i, (k, vs) in enumerate(self.options().items(), 1)],
                "variants": [variant(k, c) for k, c in self.variants().items()],
                "files": [{"originalSource": x, "alt": p.get("alt") or p["title"], "contentType": "IMAGE"} for x in self.images()]}

    def _same_product(self, now: dict) -> list[str]:
        """What the store shows against the file."""
        shown = {re.sub(r"\s*/\s*", "/", v.get("title") or "Default Title"): round(float(v["price"]), 2) for v in now["variants"]["nodes"]}
        want, out = {re.sub(r"\s*/\s*", "/", k): x for k, x in self.prices().items()}, []
        if shown != want:
            out.append(f"the store shows {', '.join(f'{k} {x:.2f}' for k, x in shown.items())}, the file says {', '.join(f'{k} {x:.2f}' for k, x in want.items())}")
        if now.get("title") not in (None, self.p["title"]):
            out.append(f"the store calls it \"{now['title']}\", the file \"{self.p['title']}\"")
        return out

    @staticmethod
    def _scopes(shop, step: str) -> None:
        have = getattr(shop, "scopes", set())
        have = have | {"read_" + s.removeprefix("write_") for s in have if s.startswith("write_")}
        if have and (miss := WANT[step] - have):
            raise Refused(f"the store app lacks {', '.join(sorted(miss))}: add it in the Dev Dashboard, release, and have the owner accept (rb.connect)")

    def draft(self, shop, guard: Guard, products: Path, dry_run: bool = False) -> str:
        if self.made.get("product"):
            if not shop.product(self.gid):
                raise Refused(f"product {self.made['product']} was deleted in the store. Start over: delete {self.store.name}, end its campaign, and give the launch a new id")
            if not dry_run:
                self.register(products)
            return f"product {self.made['product']} exists already. A changed file does not change it: price and text of a product in the store are changed there"
        if local := [x for x in self.images() if not x.startswith("https://")]:
            raise Refused(f"the store fetches pictures from an https address: {', '.join(local)}. Upload them in the admin under Content > Files and put their links in product.images")
        self._scopes(shop, "draft")
        target = f"shopify:launch:{self.id}"
        if lost := next((w["id"] for w in guard.open_writes() if w["target"] == target), None):
            raise Refused(f"an earlier `draft` got no answer: look in the admin whether the product is there, then `ops resolve {lost},happened` or `not-happened`")
        self._currency(shop.info().get("currencyCode", ""))
        found = shop.find_by_tag(self.tag)
        if len(found) > 1:
            raise Refused(f"{len(found)} products carry the tag {self.tag}: delete the extra ones in the admin")
        if found:
            now = shop.product(found[0]["id"])
            if odd := self._same_product(now):
                raise Refused(f"a product with the tag {self.tag} is in the store and is not this one: {'; '.join(odd)}. Give this launch an id of its own, or repair the file")
            if not dry_run:
                self.keep(product=found[0]["id"].rsplit("/", 1)[1])
                self.register(products)
            return f"found it again: product {found[0]['id'].rsplit('/', 1)[1]}, {now['status'].lower()}"
        where = None
        if self.p.get("stock", "untracked") != "untracked" and not (where := self.p.get("location") or shop.location()):
            raise Refused("the store has several stock locations: put the id of one in product.location")
        body, box = self.product_input(where), {}
        if dry_run:
            return f"would create the draft \"{self.p['title']}\" at /products/{self.handle}: " + ", ".join(f"{k} {x:.2f}" for k, x in self.prices().items())

        def do(_):
            box["p"] = shop.create_draft(body)
            self.keep(product=box["p"]["id"].rsplit("/", 1)[1])
            self.register(products)
        guard.execute(Action("create_draft_product", target, {"title": self.p["title"], "price": f"{self.p['price']:.2f}", "variants": len(body["variants"])}, 0, "new product as a draft", "delete the draft"),
                      do, lambda: bool(now := shop.product(box["p"]["id"])) and now["status"] == "DRAFT" and not self._same_product(now), dry_run=False)
        return f"draft {self.made['product']} is in the store. Look at its preview on a phone, then `publish`"

    def register(self, products: Path) -> None:
        """The daily loop judges only products it finds here, and compares the price of each variant with the approved one."""
        pid, m = self.made["product"], self.d["money"]
        text = products.read_text(encoding="utf-8") if products.exists() else ""
        if pid in tomllib.loads(text).get("product", {}):
            return
        new = (f"\n[product.{pid}]        # launch {self.id}\nlanded_cost = {float(m['landed_cost'])}\nbreakeven_cpa = {float(m['breakeven_cpa'])}\nmedian_cpa = {float(m['median_cpa'])}\n"
               + (f"approved_price = {min(self.prices().values())}\n" if len(self.prices()) == 1 else       # each variant by name even at one price: when one of them goes wrong, `ops price` knows where it belongs
                  f"approved_prices = {{ {', '.join(f'{json.dumps(k, ensure_ascii=False)} = {float(x)}' for k, x in self.prices().items())} }}\n"))
        tomllib.loads(text + new)
        with open(products, "a", encoding="utf-8") as fh:
            fh.write(new)

    def _currency(self, code: str) -> str:
        """Three-letter code of the store. A price in one currency read as another is the dearest typing error there is, so the file's own rate is held against the last known one."""
        rate, now = self.d["money"]["price_usd"] / self.p["price"], usd_per(code)
        if now and (abs(rate / now - 1) > (0.02 if code == "USD" else 0.12) or (rate == 1 and abs(now - 1) > 0.02)):
            raise Refused(f"the store sells in {code}: one {code} is about {now:.4g} USD, the file says {rate:.4g}. Correct money.price_usd ({self.d['money']['price_usd']}) or product.price ({self.p['price']})")
        return code

    def _shop_window(self, shop) -> str:
        where = self.p.get("publication") or shop.online_store()
        if not where:
            raise Refused("cannot tell which sales channel is the web shop: put the id of its publication in product.publication")
        return where

    def publish(self, shop, guard: Guard, dry_run: bool = False) -> str:
        gid = self.gid
        self._scopes(shop, "publish")
        now, where = shop.product(gid), self._shop_window(shop)
        if not now:
            raise Refused(f"product {self.made['product']} is not in the store any more")
        if odd := self._same_product(now):
            raise Refused("; ".join(odd) + ": one of them is wrong, repair that before the owner is asked")
        page = shop.page(gid, where)
        if page["status"] in ON_SALE and page["publishedOnPublication"]:
            return "it is on sale already"
        cur = self._currency(shop.info().get("currencyCode", ""))
        prices = (", ".join(f"{k} {x:.2f}" for k, x in self.prices().items()) if len(self.prices()) > 1 else f"{self.p['price']:.2f}") + f" {cur}"
        if dry_run:
            return f"would ask the owner to sign: on sale at {prices}"

        def do(_):
            shop.set_status(gid, "ACTIVE")
            shop.publish(gid, where)        # last: until here nobody can see it

        def shown() -> bool:
            page = shop.page(gid, where)
            return page["status"] == "ACTIVE" and page["publishedOnPublication"] is True
        guard.execute(Action("publish_product", f"product:{self.made['product']}", {"title": now["title"], "price": prices}, 0,
                             for_owner(self.lang, ar=f"يتعرض للبيع في المتجر، إطلاق {self.id}", en=f"goes on sale in the web shop, launch {self.id}", de=f"kommt im Shop in den Verkauf, Start {self.id}", tr=f"mağazada satışa açılıyor, lansman {self.id}"),
                             for_owner(self.lang, ar="يرجع مسودة في أي وقت", en="back to draft: allowed at any time", de="Jederzeit wieder aus dem Verkauf nehmen, dafür ist keine Freigabe nötig", tr="İstendiğinde onaysız taslağa döner")), do, shown, dry_run=False)
        return "on sale. Open the page logged out on a phone and place one test order before any ad (rb.open-store)"

    # --- ads

    def link(self, n: int) -> str:
        return self.a["store_url"].rstrip("/") + "?" + urllib.parse.urlencode({"utm_source": "meta", "utm_medium": "paid", "utm_campaign": self.id, "utm_content": f"ad-{n}"})

    def texts(self) -> str:
        """Fingerprint of what the ads say and show. Meta keeps ads as they were made: a later change in the file does not reach them."""
        h = hashlib.sha256()
        for i, x in enumerate(self.a["creative"], 1):
            h.update(json.dumps([self.link(i), str(self.a["page_id"]), x["message"], x["headline"], x.get("button", "SHOP_NOW")], ensure_ascii=False).encode() + self._file(str(x["image"])).read_bytes())
        return h.hexdigest()[:16]

    def minor(self, meta, info: dict, to_usd: float) -> int:
        """to_usd: USD for one unit of the ad account's currency, tax included: what the owner signs is what leaves the bank."""
        n = meta.money(self.a["daily_usd"] / to_usd, info["currency"])
        if n < int(info.get("min_daily_budget") or 0):
            raise Refused(f"the account's smallest daily budget is {int(info['min_daily_budget']) / meta.money(1, info['currency']) * to_usd:.2f} USD")
        return n

    def _differs(self, meta, adset: str, campaign: str, budget: int) -> list[str]:
        """What Meta would run against the file. The owner signs the file's numbers, so every difference stops here."""
        s, c, out = meta.whole(adset, True), meta.whole(campaign, False), []
        one = lambda k, x: int(float(x.get(k) or 0))        # noqa: E731
        if one("daily_budget", c) or one("lifetime_budget", c):
            out.append("the budget sits on the campaign")
        if one("lifetime_budget", s) or one("daily_budget", s) != budget:
            out.append(f"the ad set's daily budget is {one('daily_budget', s)}, the file's {budget} (smallest unit of the ad account's currency)" + (", and it has a lifetime budget" if one("lifetime_budget", s) else ""))
        if str(s.get("campaign_id")) != str(campaign):
            out.append("the ad set is in another campaign")
        target = s.get("targeting") or {}
        geo = target.get("geo_locations") or {}
        if sorted(geo.get("countries") or []) != sorted(self.a["countries"]) or any(v for k, v in geo.items() if k not in ("countries", "location_types")):
            out.append(f"the ad set shows ads in {geo}, the file says {', '.join(self.a['countries'])}")
        if self.a.get("ages") and [target.get("age_min"), target.get("age_max")] != self.a["ages"]:
            out.append("the ages differ")
        if str((s.get("promoted_object") or {}).get("pixel_id")) != str(self.a["pixel_id"]):
            out.append("the pixel differs")
        return out

    def _on_sale(self, shop) -> tuple[dict, dict]:
        """(product, its page) in the store. Refuses while nobody can buy there."""
        now, page = shop.product(self.gid), None
        if now:
            page = shop.page(self.gid, self._shop_window(shop))
        if not page or page["status"] not in ON_SALE or not page["publishedOnPublication"]:
            raise Refused("the product is not on sale: `publish` first, an ad to a missing page is money thrown away")
        return now, page

    def ads(self, shop, meta, guard: Guard, to_usd: float = 1.0, dry_run: bool = False) -> str:
        self._on_sale(shop)
        a, name, info = self.a, self.name, meta.account_info()
        budget, want, texts = self.minor(meta, info, to_usd), [f"{self.id} ad {i}" for i in range(1, len(self.a["creative"]) + 1)], self.texts()

        def one(edge: str, n: str, **parent) -> str | None:
            found = [x for x in meta.named(edge, n) if all(str(x.get(k)) == str(v) for k, v in parent.items())]
            if len(found) > 1:
                raise Refused(f"{len(found)} {edge} are called {n}: delete the extra ones in Ads Manager")
            return found[0]["id"] if found else None
        c = one("campaigns", name)
        s = one("adsets", name, campaign_id=c) if c else None
        if s and (odd := self._differs(meta, s, c, budget)):
            raise Refused(f"these ads exist and are not what the file says: {'; '.join(odd)}. Put the file back, or end this campaign and start a launch with a new id")
        have = [one("ads", n, adset_id=s) for n in want] if s else []
        if have and all(have):
            if self.made.get("texts", texts) != texts:
                raise Refused("text, picture or link in the file changed after the ads were made, and Meta keeps them as they were: put the file back, or use a new launch id")
            if not dry_run:
                self.keep(campaign=c, adset=s, ads=have, texts=texts)
            return f"campaign {c} exists already with its {len(want)} ads"
        if dry_run:
            return f"would create a paused campaign with {len(want)} ads at {a['daily_usd']} USD a day in {', '.join(a['countries'])}"

        def do(_):
            camp = c or meta.create_paused_campaign(name)
            self.keep(campaign=camp)
            group = s or meta.create_paused_adset(name, camp, budget, a["countries"], str(a["pixel_id"]), a.get("advertiser", ""), a.get("event", "PURCHASE"), tuple(a["ages"]) if a.get("ages") else None)
            self.keep(adset=group, texts=texts)
            ids = []
            for i, (n, x) in enumerate(zip(want, a["creative"]), 1):
                ids.append((have[i - 1] if have else None) or meta.create_link_ad(n, group, str(a["page_id"]), self.link(i), meta.upload_image(self._file(str(x["image"])).read_bytes()), x["message"], x["headline"], x.get("button", "SHOP_NOW")))
                self.keep(ads=ids)

        def held() -> bool:
            return (not self._differs(meta, self.made["adset"], self.made["campaign"], budget) and len(self.made["ads"]) == len(want)
                    and {meta.read(x)["status"] for x in (self.made["adset"], self.made["campaign"])} == {"PAUSED"})
        guard.execute(Action("create_paused_campaign", f"meta:launch:{self.id}", {"name": name, "daily_usd": a["daily_usd"], "ads": len(want), "done": sum(map(bool, (c, s, *have)))}, 0,
                             "campaign, ad set and ads, all paused", "delete the campaign"), do, held, dry_run=False)
        return f"campaign {self.made['campaign']}, ad set {self.made['adset']}, {len(want)} ads: all paused, nothing is spent. Look at each preview in Ads Manager, then `start`"

    def start(self, shop, meta, guard: Guard, live: dict, economics: dict, spent: float = 0.0, orders: int = 0, to_usd: float = 1.0, dry_run: bool = False) -> str:
        """The switch. Everything the owner cannot see on the phone is checked here first. economics: the products of state/products.toml."""
        s, c, pid, usd = self._need("adset", "ads"), self._need("campaign", "ads"), self._need("product", "draft"), float(self.a["daily_usd"])
        now, page = self._on_sale(shop)
        if page["handle"] != self.handle:
            raise Refused(f"the ads lead to /products/{self.handle}, the store has the product at /products/{page['handle']}: correct the address in the admin (search engine listing)")
        if odd := self._same_product(now):
            raise Refused("; ".join(odd) + ": one of them is wrong")
        tracked = [v for v in now["variants"]["nodes"] if v["inventoryItem"]["tracked"]]
        if len(tracked) == len(now["variants"]["nodes"]) and (have := sum(max(v["inventoryQuantity"] or 0, 0) for v in tracked)) < self.pieces():
            raise Refused(f"stock is {have}, and under {self.pieces()} the daily loop would pause this ad for want of goods: restock first")
        mine = economics.get(pid)
        if not mine:
            raise Refused(f"state/products.toml has no [product.{pid}]: the daily loop would spend on it and judge nothing. `draft` again writes it")
        be = float(mine["breakeven_cpa"])
        if abs(be - float(self.d["money"]["breakeven_cpa"])) > 0.01:
            raise Refused(f"break-even is {self.d['money']['breakeven_cpa']} in the launch file and {be} in state/products.toml: the loop uses the second, make them equal")
        if len(self.made.get("ads") or []) != len(self.a["creative"]) or self.made.get("texts") != self.texts():
            raise Refused("the ads are not complete, or the file changed after they were made: `ads` again says what differs")
        budget = self.minor(meta, meta.account_info(), to_usd)

        def as_signed() -> float:
            """The budget on Meta now. Refuses when anything else than the signed ad set would start with it."""
            if odd := self._differs(meta, s, c, budget):
                raise Refused(f"Meta holds something else than the file: {'; '.join(odd)}")
            if other := [x["id"] for x in meta.adsets() if str(x.get("campaign_id")) == str(c) and str(x["id"]) != str(s) and x.get("status") not in ("PAUSED", "DELETED", "ARCHIVED")]:
                raise Refused(f"ad set {', '.join(other)} in the same campaign is on and would start too: pause or delete it")
            return budget / meta.money(1, meta.account_info()["currency"]) * to_usd
        on = lambda x: x["status"] == "ACTIVE" and x.get("effective_status") not in ("PAUSED", "CAMPAIGN_PAUSED", "ADSET_PAUSED", "DELETED", "ARCHIVED")       # noqa: E731
        as_signed()
        if on(meta.read(s)):
            return "it runs already"
        until = MAX_TEST * be
        judged = adtest.decide(spent, orders, be, float(mine["median_cpa"]))["decision"] if spent >= be else "keep testing"
        if orders < 10 and (judged == "kill" or (judged != "scale" and spent >= until)):       # the daily loop's own rule: signed or not, it would pause this ad again tomorrow
            raise Refused(f"this test is over by the rule: {orders} orders for {spent:.2f} USD, break-even {be:.2f} an order" + (f", the end was {until:.2f} USD" if spent >= until else "")
                          + ". The next daily run would switch it off again after another day of spend. Drop the product (rb.kill), or launch a changed offer: a new file with an id, a title and a store_url of its own")
        caps, factor = guard.policy["caps_usd"], guard.policy["platform"]["overspend_factor"]
        if worst_day(live, guard.policy) + usd * factor > caps["ads_per_day"]:
            room = math.floor((caps["ads_per_day"] - worst_day(live, guard.policy)) / factor * 100) / 100
            raise Refused(f"ads for {live['ads_daily_budget_total']:.2f} USD a day run already. With {usd:.2f} more, and what platforms may spend over a daily budget, a day could cost {worst_day(live, guard.policy) + usd * factor:.2f}, "
                          f"the cap is {caps['ads_per_day']}: {(worst_day(live, guard.policy) + usd * factor - caps['ads_per_day']) / factor:.2f} USD a day have to go first"
                          + (f". Or start smaller: {room:.2f} a day fits. Set it as ads.daily_usd in the file and as the ad set's budget in Ads Manager, both the same" if room >= 1 else ""))
        if dry_run:
            return f"would ask the owner to sign: on at {usd:.2f} USD a day in {', '.join(self.a['countries'])}" + (f", after {spent:.2f} USD spent and {orders} orders so far" if spent else "")
        plan = TESTS[1] * be
        why = (for_owner(self.lang, ar=f"أول اختبار لـ {self.id}: متخطط له حوالي {plan:.0f} دولار، ولو الطلبات قليلة الفحص اليومي بيوقفه بعد ما يعدي {until:.0f}. لو كسب بيكمّل",
                         en=f"first test of {self.id}: about {plan:.0f} USD planned, off at the first daily check after {until:.0f} when orders stay away, runs on when it pays",
                         de=f"erster Test von {self.id}: geplant sind etwa {plan:.0f} USD. Bleiben Bestellungen aus, endet er bei der ersten täglichen Prüfung nach {until:.0f} USD. Lohnt er sich, läuft er weiter",
                         tr=f"{self.id} için ilk test: yaklaşık {plan:.0f} USD planlandı. Sipariş gelmezse {until:.0f} USD sonrasındaki ilk günlük kontrolde kapanır, kazandırırsa devam eder") if not spent else
               for_owner(self.lang, ar=f"تشغيل تاني لـ {self.id}: اتصرف عليه {spent:.2f} دولار وجاب {orders} طلب", en=f"{self.id} again: {spent:.2f} USD spent so far, {orders} orders",
                         de=f"{self.id} läuft wieder an: bisher {spent:.2f} USD ausgegeben, {best(orders)}", tr=f"{self.id} yeniden açılıyor: şimdiye kadar {spent:.2f} USD harcandı, {orders} sipariş geldi"))

        def do(_):
            for i in self.made["ads"]:
                meta.set_status(i, "ACTIVE")
            meta.set_status(c, "ACTIVE")
            meta.set_status(s, "ACTIVE")        # last: until here nothing can spend
            for wait in (0, 5, 15, 40):         # a parent's switch takes a moment to show
                meta.sleep(wait)
                if on(meta.read(s)):
                    return
            meta.set_status(s, "PAUSED")
            raise RuntimeError("Meta did not show the ad set as running, so it was paused again")
        guard.execute(Action("activate_ad", f"ad:{s}", {"from": 0.0, "to": usd, "worst_day": round(usd * factor, 2), **({"stop_after": round(until, 2)} if spent < until else {}), "product": now["title"], "countries": ", ".join(self.a["countries"])}, usd, why,
                             for_owner(self.lang, **PAUSE)), do, lambda: on(meta.read(s)), live, dry_run=False, current=as_signed)
        return f"on at {usd:.2f} USD a day. Meta reviews the ads first. From tomorrow `ops live write` judges it every day: do not touch it before {be:.0f} USD are spent"
