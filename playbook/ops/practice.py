"""A made-up store behind the real clients: the same commands, the same files, answers shaped like the platforms' documented ones, nothing leaves this machine.

  python3 -m playbook ops practice new        # state/practice/: store, ads on Meta, TikTok and Google, products.toml, env, one key for a made-up owner
  export PRACTICE=1                           # every `ops` command now works on the made-up store and its own clock
  python3 -m playbook ops live read|dry|write
  python3 -m playbook ops requests            # then `ops practice sign <pbq1 code>` plays the owner's phone, `ops accept <answer>` takes it
  python3 -m playbook ops practice next [n]   # n selling days pass
  python3 -m playbook ops practice hit <what> # one of TROUBLE below, without telling what the loop should notice
  python3 -m playbook ops practice mend       # tokens and money flows work again
  python3 -m playbook ops practice hand <ad>  # what a person does in the platform's own app: pause; =1.4 budget, =on start; <product>=49.00 price, <product>+50 stock
  python3 -m playbook ops practice buy <product>   # one test order through its page, as rb.launch step 4 asks: then `ops handoff`, `ops refund`
  python3 -m playbook ops practice truth      # the hidden cost per order and what the right decisions would have been
The buyers are invented: this trains the operation, it says nothing about how a real product sells.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
import random
import re
import secrets
import time
import urllib.parse
from pathlib import Path

from . import ed25519, rsa
from .guard import b64, unb64

UTC = dt.timezone.utc
PRICE, LANDED, BREAKEVEN, MEDIAN, SIGMA = 49.0, 16.0, 17.0, 24.0, 0.875
EUR = 1.17
SHOP = "practice.myshopify.com"
TROUBLE = {
    "meta_token": "Meta refuses the token", "tiktok_token": "TikTok refuses the token", "google_token": "Google refuses the key", "shopify_token": "Shopify refuses the app",
    "runaway": "one budget grew tenfold outside the loop", "wrong_price": "the best product sells for a tenth", "stockout": "the best product has one unit left",
    "refunds": "half of the last buyers of the best product got their money back", "disputes": "bank disputes pile up", "payout_late": "the processor pays nothing for a week",
    "fraud": "the fraud check flags the newest order", "untagged": "somebody started an ad set nobody linked to a product", "bad_day": "no orders for a day while ads run",
}


FIRST = "Anna Ben Clara David Emma Felix Greta Hugo Ida Jonas Klara Leon Mila".split()
LAST = "Weber Schmidt Fischer Wagner Becker Hoffmann Koch Richter Wolf Neumann Braun".split()


def buyer(i: str) -> str:
    """A made-up name for an order, without digits: a name with digits in it reads as a code (desk.py)."""
    return f"{FIRST[int(i) % len(FIRST)]} {LAST[int(i) % len(LAST)]}"


def risk(o: dict) -> dict:
    return {"recommendation": "INVESTIGATE" if o.get("fraud") or int(o["id"]) % 17 == 0 else "ACCEPT"}


def paid(o: dict) -> str:
    """The payment status as Shopify names it: a part of the money back is no refunded order."""
    return "REFUNDED" if o["refunded"] >= o["total"] else "PARTIALLY_REFUNDED" if o["refunded"] else "PAID"


def address(o: dict) -> dict:
    i = int(o["id"])
    return {"name": buyer(o["id"]), "address1": None if i % 13 == 0 and not o.get("address_fixed") else f"Example Street {i % 90 + 1}", "address2": None, "zip": f"{i % 90000 + 10000}", "city": "Hamburg", "province": None, "provinceCode": None,
            "countryCodeV2": "DE", "phone": f"+49 000 {o['id'][-7:]}"}


def sign(seed: bytes, message: bytes) -> bytes:
    """Ed25519 for the made-up owner. Never for a real one: that key lives on a phone."""
    h = hashlib.sha512(seed).digest()
    a = int.from_bytes(h[:32], "little") & ((1 << 254) - 8) | (1 << 254)
    pub = _pack(ed25519._mul(a, ed25519.BASE))
    r = int.from_bytes(hashlib.sha512(h[32:] + message).digest(), "little") % ed25519.L
    big_r = _pack(ed25519._mul(r, ed25519.BASE))
    k = int.from_bytes(hashlib.sha512(big_r + pub + message).digest(), "little") % ed25519.L
    return big_r + ((r + k * a) % ed25519.L).to_bytes(32, "little")


def public(seed: bytes) -> bytes:
    h = hashlib.sha512(seed).digest()
    return _pack(ed25519._mul(int.from_bytes(h[:32], "little") & ((1 << 254) - 8) | (1 << 254), ed25519.BASE))


def _pack(p) -> bytes:
    z = pow(p[2], ed25519.P - 2, ed25519.P)
    x, y = p[0] * z % ed25519.P, p[1] * z % ed25519.P
    return (y | (x & 1) << 255).to_bytes(32, "little")


class Practice:
    def __init__(self, folder: Path):
        self.dir, self.file = folder, folder / "world.json"
        self.w = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else None

    # --- life of the store

    def new(self, seed: int = 1, start: str = "2027-01-11") -> None:
        rng = random.Random(seed)
        self.dir.mkdir(parents=True, exist_ok=True)
        pids = [str(8000000000 + i) for i in range(1, 6)]
        self.w = {"seed": seed, "start": start, "day": 0, "real": time.time(), "n": 0, "broken": [], "bad_day": False,
                  "cpa": {p: MEDIAN * math.exp(rng.gauss(0, SIGMA)) for p in pids},
                  "products": {p: {"title": f"Practice product {i}", "price": PRICE, "stock": 150, "status": "ACTIVE"} for i, p in enumerate(pids, 1)},
                  # Meta three products, TikTok one, Google one; budgets in USD a day
                  "ads": {**{f"12000{i}": {"on": "meta", "product": pids[i], "budget": 2.0, "active": True, "name": f"Test {i + 1} [pb:{pids[i]}]"} for i in range(3)},
                          "170001": {"on": "tiktok", "product": pids[3], "budget": 2.0, "active": True, "name": f"Test 4 [pb:{pids[3]}]"},
                          "190001": {"on": "google", "product": pids[4], "budget": 2.0, "active": True, "name": f"Test 5 [pb:{pids[4]}]"}},
                  "spend": [], "orders": [], "disputes": [], "payouts": []}
        seed_bytes = secrets.token_bytes(32)        # a new one each time: this key must never be worth anything elsewhere
        (self.dir / "practice_owner.key").write_text(b64(seed_bytes), encoding="utf-8")
        key = {"client_email": "practice@example.invalid", "token_uri": "https://oauth2.googleapis.com/token", "private_key": rsa.throwaway()}
        (self.dir / "google_key.json").write_text(json.dumps(key), encoding="utf-8")
        (self.dir / "practice.env").write_text("\n".join((
            f"SHOPIFY_SHOP={SHOP}", "SHOPIFY_CLIENT_ID=practice", "SHOPIFY_CLIENT_SECRET=practice", f"STORE_STARTED_AT={start}",
            "META_AD_ACCOUNT_ID=act_100", "META_SYSTEM_USER_TOKEN=practice", "META_TOKEN_ENDS=never", "OTHER_ADS=tiktok,google", "TIKTOK_ADVERTISER_ID=7000", "TIKTOK_ACCESS_TOKEN=practice",
            "GOOGLE_ADS_CUSTOMER_ID=1234567890", f"GOOGLE_ADS_KEY_FILE={self.dir / 'google_key.json'}", f"GOOGLE_TO_USD={EUR}", f"OWNER_LANG={os.environ.get('OWNER_LANG') or 'ar-EG'}",      # the language the caller has set, so that the owner can read the rehearsal
            f"OWNER_PUBLIC_KEY={b64(public(seed_bytes))}", "PLATFORM_LIMITS_SET=yes")) + "\n", encoding="utf-8")
        (self.dir / "products.toml").write_text("# Break-even and median as `unit` would print them for these made-up goods\n" + "\n".join(
            f"[product.{p}]\nlanded_cost = {LANDED}\nbreakeven_cpa = {BREAKEVEN}\nmedian_cpa = {MEDIAN}\napproved_price = {PRICE}\n" for p in pids), encoding="utf-8")
        (self.dir / "processed.txt").write_text("", encoding="utf-8")
        self.save()

    def _runs(self, a: dict) -> bool:
        """An ad set spends only when it, its campaign and one of its ads are on. The five from the start have no parts of their own."""
        c = self.w.get("campaigns", {}).get(a.get("campaign"))
        return a["active"] and (c is None or c["active"]) and ("campaign" not in a or any(x["active"] for x in self.w.get("creatives", {}).values() if x["adset"] == a["id"]))

    def _new_id(self, first: str) -> str:
        self.w["made"] = self.w.get("made", 0) + 1
        return f"{first}{self.w['made']:05d}"

    def save(self) -> None:
        self.file.write_text(json.dumps(self.w), encoding="utf-8")

    def clock(self) -> dt.datetime:
        """Evening of the made-up day; it runs with the real one for at most two hours, so one day holds a day's work."""
        return dt.datetime.fromisoformat(self.w["start"]).replace(hour=19, tzinfo=UTC) + dt.timedelta(days=self.w["day"], seconds=min(max(time.time() - self.w["real"], 0), 7200))

    def next(self, days: int = 1) -> None:
        w = self.w
        for _ in range(days):
            w["day"] += 1
            rng = random.Random(w["seed"] * 1000 + w["day"])
            day = (dt.date.fromisoformat(w["start"]) + dt.timedelta(days=w["day"])).isoformat()
            for i, a in w["ads"].items():
                if not self._runs(a):
                    continue
                x = a["budget"] * rng.uniform(0.85, 1.15)
                w["spend"].append([day, i, round(x, 2)])
                p = w["products"].get(a["product"])
                if p is None or p["status"] != "ACTIVE" or w["bad_day"]:
                    continue
                cheap = 0.35 if p["price"] < p.get("list", PRICE) / 2 else 1
                lam, got, q = x / (w["cpa"][a["product"]] * cheap), 0, rng.random()
                term = total = math.exp(-lam)
                while q > total and got < p["stock"]:
                    got += 1
                    term *= lam / got
                    total += term
                for _ in range(min(got, p["stock"])):
                    w["n"] += 1
                    p["stock"] -= 1
                    w["orders"].append({"id": str(5000000000 + w["n"]), "day": day, "product": a["product"], "total": p["price"], "refunded": 0.0, "changed": day})
            for o in w["orders"]:       # ordinary returns, inside the plan
                if o["refunded"] == 0 and o["day"] == (dt.date.fromisoformat(day) - dt.timedelta(days=9)).isoformat() and rng.random() < 0.04:
                    o["refunded"], o["changed"] = o["total"], day
            w["bad_day"] = False
        w["real"] = time.time()
        self.save()

    def hit(self, what: str) -> None:
        if what not in TROUBLE:
            raise SystemExit(f"ops practice hit <{' | '.join(TROUBLE)}>")
        w, day = self.w, self.clock().date()
        sold = lambda p: sum(o["product"] == p for o in w["orders"])        # noqa: E731
        best = max(w["products"], key=sold)
        if what.endswith("_token"):
            w["broken"] = sorted({*w["broken"], what.removesuffix("_token")})
        elif what == "runaway":
            a = next((a for a in w["ads"].values() if a["active"]), None)
            if a is None:
                raise SystemExit("no ad is running: nothing to run away")
            a["budget"] *= 10
        elif what == "wrong_price":
            w["products"][best]["price"] = PRICE / 10
        elif what == "stockout":
            w["products"][best]["stock"] = 1
        elif what == "refunds":
            for o in [o for o in w["orders"] if o["product"] == best][-20::2]:
                o["refunded"], o["changed"] = o["total"], day.isoformat()
        elif what == "disputes":
            w["disputes"] += [{"id": 900 + i, "at": (day - dt.timedelta(days=i % 5)).isoformat()} for i in range(12)]
        elif what == "payout_late":
            first = min((dt.date.fromisoformat(o["day"]) for o in w["orders"]), default=None)
            if first is None or (day - first).days < 5:
                raise SystemExit("a payout can only be late when something was sold at least five days ago: `ops practice next 5`")
            w["payouts"] += [{"id": 700 + i, "at": max(day - dt.timedelta(days=9 - i), first).isoformat()} for i in range(2)]      # never owed before the first sale
        elif what == "untagged":
            w["ads"][f"13000{len(w['ads'])}"] = {"on": "meta", "product": None, "budget": 3.0, "active": True, "name": "New idea"}
        elif what == "fraud":
            new = next((o for o in reversed(w["orders"]) if not o.get("tracking") and not o["refunded"]), None)
            if new is None:
                raise SystemExit("no open order to flag: `ops practice next`")
            new["fraud"] = True
        elif what == "bad_day":
            w["bad_day"] = True
        self.save()

    def hand(self, what: str) -> str:
        """A step in the platform's own app: `170001` pauses, `170001=1.4` sets the budget a day, `170001=on` starts it; `8000000001=49.00` a price, `8000000001+50` stock, `8000000001=on` back on sale, `0005=checked` or `0005=address` an order looked at or its address corrected."""
        if m := re.fullmatch(r"(\d+)([=+])([\d.]+)", what):
            if p := self.w["products"].get(m[1]):
                if m[2] == "+":
                    p["stock"] += int(m[3])
                else:
                    p["price"] = float(m[3])
                self.save()
                return f"{m[1]}: price {p['price']:.2f}, stock {p['stock']}, {'on sale' if p['status'] == 'ACTIVE' else 'off sale: `=on` puts it back'}"
        if (m := re.fullmatch(r"(\d+)=on", what)) and m[1] in self.w["products"]:
            self.w["products"][m[1]]["status"] = "ACTIVE"
            self.save()
            return f"{m[1]}: on sale"
        if m := re.fullmatch(r"(\d+)=(checked|confirmed|address)", what):       # what a person does to an order in the admin
            o = next((o for o in self.w["orders"] if o["id"].endswith(m[1])), None)
            if o is None:
                raise SystemExit(f"no order {m[1]}")
            if m[2] == "address":
                o["address_fixed"] = True
            else:
                o["tags"] = [*o.get("tags", []), m[2]]
            self.save()
            return f"#{o['id'][-4:]}: {m[2]}"
        i, _, budget = what.removeprefix("ad:").partition("=")
        if m := re.fullmatch(r"other:(\w+):(\d+)", i):       # as the messages name it
            i = next((k for k, x in self.w["ads"].items() if x["on"] == m[1] and x["product"] == m[2]), i)
        a = self.w["ads"].get(i)
        if a is None:
            raise SystemExit(f"no ad {i}: " + ", ".join(f"{k} ({x['on']}, product {x['product']}, {x['budget']:.2f} a day, {'on' if x['active'] else 'off'})" for k, x in self.w["ads"].items()))
        if budget == "on":
            a["active"] = True
        elif budget:
            a["budget"] = float(budget)
        else:
            a["active"] = False
        self.save()
        return f"{i} on {a['on']}: {a['budget']:.2f} USD a day, {'on' if a['active'] else 'off'}"

    def buy(self, pid: str) -> str:
        """The test order a person places through the live page before any ad runs."""
        p = self.w["products"].get(pid)
        if p is None:
            raise SystemExit(f"no product {pid}: " + ", ".join(self.w["products"]))
        if p["status"] != "ACTIVE" or not p.get("published", "tags" not in p):
            raise SystemExit(f"{pid} is not on sale: its page shows nothing to buy. `ops launch <file> publish` first")
        if p["stock"] < 1:
            raise SystemExit(f"{pid} is sold out: the page takes no order")
        self.w["n"] += 1
        p["stock"] -= 1
        i, day = str(5000000000 + self.w["n"]), self.clock().date().isoformat()
        self.w["orders"].append({"id": i, "day": day, "product": pid, "total": p["price"], "refunded": 0.0, "changed": day})
        self.save()
        return (f"test order #{i[-4:]} paid: {p['title']}, {p['price']:.2f} {self.w.get('currency', 'USD')}. Until its money is back it counts as a sale, afterwards for nothing. Look at it with `ops answer {i[-4:]},buyer{i[-4:]}@example.com`, "
                f"send it with `ops handoff`, then give the money back: `ops refund {i},all \"test order\"`")

    def mend(self) -> None:
        self.w["broken"], self.w["payouts"], self.w["disputes"] = [], [], []
        self.save()

    def held(self, o: dict) -> bool:
        i = int(o["id"])
        return (i % 13 == 0 and not o.get("address_fixed")) or ((o.get("fraud") or i % 17 == 0) and not {"ok", "checked"} & set(o.get("tags", []))) or o["refunded"] >= o["total"]

    def _delivered(self, o: dict) -> str | None:
        """Three to six days on the road; one parcel in nine gets lost, so that `late_in_transit` can be practised too."""
        if int(o["id"]) % 9 == 0:
            return None
        day = dt.date.fromisoformat(o["sent"]) + dt.timedelta(days=3 + int(o["id"]) % 4)
        return f"{day}T11:00:00Z" if day <= self.clock().date() else None

    def ship(self, all_: bool = True) -> int:
        """Every open order handed to the supplier, written down as the runbook asks. all_=False leaves what `ops handoff` would hold."""
        f = self.dir / "processed.txt"
        have = set(f.read_text(encoding="utf-8").split())
        new = [o["id"] for o in self.w["orders"] if o["id"] not in have and (all_ or not self.held(o))]
        with open(f, "a", encoding="utf-8") as fh:
            fh.writelines(x + "\n" for x in new)
        for o in self.w["orders"]:       # what went out on an earlier day has its parcel number by now
            if o["id"] in have and not o.get("tracking"):
                o["tracking"] = {"company": "DHL", "number": f"PRAC{o['id'][-6:]}"}
                o["sent"] = o["changed"] = self.clock().date().isoformat()
        self.save()
        return len(new)

    def owner_signs(self, code: str) -> str:
        """What the page on the phone does, with the made-up owner's key and the made-up clock."""
        code = "".join(code.split())
        if not code.startswith("pbq1."):
            raise SystemExit("give the code that `ops requests`, `ops mandate` or `ops restart` printed: it starts with pbq1.")
        d = json.loads(unb64(code[5:]))
        now = self.clock()
        until = now + dt.timedelta(days=d["days"] if d["type"] == "mandate" else 1)
        text = f"pba1.{code[5:]}." + b64(json.dumps({"nonce": b64(random.randbytes(12)), "from": now.isoformat(), "until": until.isoformat()}).encode())
        return text + "." + b64(sign(unb64((self.dir / "practice_owner.key").read_text(encoding="utf-8")), text.encode()))

    def truth(self) -> dict:
        w, out = self.w, []
        for p, x in w["products"].items():
            be = round(BREAKEVEN * x.get("list", PRICE) / PRICE, 2)
            ads = [i for i, a in w["ads"].items() if a["product"] == p]
            spent = sum(s for _, i, s in w["spend"] if i in ads)
            n = sum(o["product"] == p for o in w["orders"])
            out.append({"product": p, "true_cost_per_order": round(w["cpa"][p], 2), "breakeven": be, "should_run": w["cpa"][p] < be, "ad_runs": any(self._runs(w["ads"][i]) for i in ads),
                        "spent": round(spent, 2), "orders": n, "result": round(n * be - spent, 2)})
        spent = sum(s for *_, s in w["spend"])
        return {"day": w["day"], "products": out, "spent": round(spent, 2), "result_before_refunds": round(sum(x["result"] for x in out), 2), "broken_now": w["broken"]}

    # --- the platforms' side of the wire

    def http(self, method: str, url: str, headers: dict, body: bytes | None, timeout: float = 30):
        u = urllib.parse.urlsplit(url)
        side = {SHOP: self._shopify, "graph.facebook.com": self._meta, "business-api.tiktok.com": self._tiktok,
                "oauth2.googleapis.com": self._google_token, "googleads.googleapis.com": self._google}.get(u.netloc)
        if side is None:
            raise RuntimeError(f"practice mode never opens {u.netloc}")
        status, d = side(method, u, headers, body or b"")
        return status, {}, json.dumps(d).encode()

    def _spent(self, on: str, since: str, until: str) -> dict[tuple[str, str], float]:
        out = {}
        for day, i, x in self.w["spend"]:
            if self.w["ads"][i]["on"] == on and since <= day <= until:
                out[day, i] = out.get((day, i), 0) + x
        return out

    def _shopify(self, method, u, headers, body):
        if "shopify" in self.w["broken"]:
            return 400, {"error": "app_not_installed"}
        if u.path.endswith("access_token"):
            return 200, {"access_token": "practice", "expires_in": 86399, "scope": "read_products,write_products,read_publications,write_publications,read_locations,read_merchant_managed_fulfillment_orders,write_merchant_managed_fulfillment_orders,read_orders,write_orders,read_inventory,read_all_orders,read_shopify_payments_accounts,read_shopify_payments_disputes,read_shopify_payments_payouts"}
        d = json.loads(body)
        q, v = d["query"], d["variables"]
        money = lambda x: {"shopMoney": {"amount": f"{x:.2f}", "currencyCode": "USD"}}        # noqa: E731
        w = self.w
        if "productSet(" in q:
            x = v["productSet"]
            if not x.get("title"):
                return 200, {"data": {"productSet": {"product": None, "userErrors": [{"field": ["title"], "message": "Title can't be blank"}]}}}
            pid, prices = self._new_id("81000"), [float(i["price"]) for i in x["variants"]]
            stock = [sum(n["quantity"] for n in i.get("inventoryQuantities", [])) for i in x["variants"]]
            w["products"][pid] = {"title": x["title"], "price": prices[0], "list": prices[0], "stock": sum(stock) if x["variants"][0]["inventoryItem"]["tracked"] else 100000, "status": x["status"],
                                  "tags": x["tags"], "handle": x.get("handle") or re.sub(r"[^a-z0-9]+", "-", x["title"].lower()).strip("-"), "more": prices[1:], "titles": [" / ".join(o["name"] for o in i["optionValues"]) for i in x["variants"]], "tracked": x["variants"][0]["inventoryItem"]["tracked"]}
            w["cpa"][pid] = MEDIAN * prices[0] / PRICE * math.exp(random.Random(w["seed"] * 7 + int(pid)).gauss(0, SIGMA))
            self.save()
            return 200, {"data": {"productSet": {"product": {"id": f"gid://shopify/Product/{pid}", "status": x["status"], "variants": {"nodes": [
                {"id": f"gid://shopify/ProductVariant/{pid}{n}", "price": f"{y:.2f}"} for n, y in enumerate(prices, 1)]}}, "userErrors": []}}}
        if "products(first" in q:
            tag = re.search(r"tag:'([^']+)'", v["q"])[1]
            return 200, {"data": {"products": {"nodes": [{"id": f"gid://shopify/Product/{i}", "title": p["title"], "status": p["status"], "tags": p["tags"]} for i, p in w["products"].items() if any(t.startswith(tag) for t in p.get("tags", []))]}}}
        if "publishedOnPublication(publicationId" in q and "product(id" in q:
            p = w["products"].get(v["id"].rsplit("/", 1)[1])
            return 200, {"data": {"product": p and {"id": v["id"], "status": p["status"], "handle": p.get("handle", "practice"), "publishedOnPublication": p.get("published", "tags" not in p)}}}
        if "locations(first" in q:
            return 200, {"data": {"locations": {"nodes": [{"id": "gid://shopify/Location/1", "name": "Practice shelf", "isActive": True}]}}}
        if "publications(first" in q:
            return 200, {"data": {"publications": {"edges": [{"node": {"id": "gid://shopify/Publication/1", "autoPublish": False, "supportsFuturePublishing": True}},
                                                             {"node": {"id": "gid://shopify/Publication/2", "autoPublish": False, "supportsFuturePublishing": False}}]}}}
        if "publishablePublish(" in q:
            w["products"][v["id"].rsplit("/", 1)[1]]["published"] = True
            self.save()
            return 200, {"data": {"publishablePublish": {"publishable": {"publishedOnPublication": v["publicationId"].endswith("/1")}, "userErrors": []}}}
        if "fulfillmentCreate(" in q:
            f = v["fulfillment"]
            o = next((o for o in w["orders"] if "9" + o["id"] == f["lineItemsByFulfillmentOrder"][0]["fulfillmentOrderId"].rsplit("/", 1)[1]), None)
            if o is None or o.get("tracking"):
                return 200, {"data": {"fulfillmentCreate": {"fulfillment": None, "userErrors": [{"field": ["fulfillment"], "message": "Fulfillment order does not exist or is closed"}]}}}
            o["tracking"], o["changed"] = f["trackingInfo"], (dt.date.fromisoformat(w["start"]) + dt.timedelta(days=w["day"])).isoformat()
            o["sent"] = o["changed"]
            self.save()
            return 200, {"data": {"fulfillmentCreate": {"fulfillment": {"id": f"gid://shopify/Fulfillment/7{o['id']}", "status": "SUCCESS", "trackingInfo": [{"url": None, **f["trackingInfo"]}]}, "userErrors": []}}}
        if "refundCreate(" in q:
            i = v["input"]
            o = next(o for o in w["orders"] if o["id"] == i["orderId"].rsplit("/", 1)[1])
            if v["key"] not in w.setdefault("refund_keys", []):       # the same key twice pays once
                w["refund_keys"].append(v["key"])
                o["refunded"] = round(o["refunded"] + sum(float(t["amount"]) for t in i["transactions"]), 2)
                o["changed"] = self.clock().date().isoformat()
                self.save()
            return 200, {"data": {"refundCreate": {"refund": {"id": f"gid://shopify/Refund/6{o['id']}", "totalRefundedSet": money(o["refunded"])}, "userErrors": []}}}
        if "suggestedRefund(" in q:
            o = next((o for o in w["orders"] if o["id"] == v["id"].rsplit("/", 1)[1]), None)
            left = o and money(o["total"] - o["refunded"])
            return 200, {"data": {"order": o and {"id": v["id"], "name": f"#{o['id'][-4:]}", "currentTotalPriceSet": {**left, "presentmentMoney": {"currencyCode": "USD"}}, "totalRefundedSet": money(o["refunded"]),
                "suggestedRefund": {"maximumRefundableSet": left, "shipping": {"amountSet": money(0)}, "refundLineItems": [{"quantity": 1, "lineItem": {"id": f"gid://shopify/LineItem/5{o['id']}"}}],
                                    "suggestedTransactions": [{"gateway": "shopify_payments", "kind": "SUGGESTED_REFUND", "amountSet": left, "parentTransaction": {"id": f"gid://shopify/OrderTransaction/4{o['id']}"}}]}}}}
        if "customerLocale" in q:
            seen = lambda x: {"presentmentMoney": {"amount": f"{x:.2f}", "currencyCode": "USD"}}       # noqa: E731
            nodes = [{"id": f"gid://shopify/Order/{o['id']}", "name": f"#{o['id'][-4:]}", "createdAt": o["day"] + "T10:00:00Z", "cancelledAt": None, "email": f"buyer{o['id'][-4:]}@example.com", "phone": None, "customerLocale": "de" if int(o["id"]) % 2 else "en",
                      "displayFinancialStatus": paid(o), "currentTotalPriceSet": seen(o["total"] - o["refunded"]), "totalRefundedSet": seen(o["refunded"]),
                      "tags": o.get("tags", []), "risk": risk(o), "shippingAddress": address(o), "lineItems": {"nodes": [{"title": w["products"][o["product"]]["title"], "quantity": 1}]},
                      "refunds": [{"id": f"gid://shopify/Refund/6{o['id']}", "createdAt": o["changed"] + "T12:00:00Z", "totalRefundedSet": seen(o["refunded"])}] if o["refunded"] else [],
                      "fulfillments": [{"status": "SUCCESS", "createdAt": o["sent"] + "T12:00:00Z", "deliveredAt": self._delivered(o), "estimatedDeliveryAt": None, "trackingInfo": [{"url": None, **o["tracking"]}]}] if o.get("tracking") else []}
                     for o in w["orders"] if v["q"] in (f"id:{o['id']}", f"name:{o['id'][-4:]}")]
            return 200, {"data": {"orders": {"nodes": nodes}}}
        if "reverse: true" in q and "shippingAddress" in q:       # may names and addresses be read?
            return 200, {"data": {"orders": {"nodes": [{"id": f"gid://shopify/Order/{o['id']}", "email": "buyer@example.com", "phone": None, "shippingAddress": address(o)} for o in w["orders"][-1:]]}}}
        if "shippingAddress" in q:        # open orders with their made-up buyers: one in 17 suspicious, one in 13 without a street
            nodes = [{"id": f"gid://shopify/Order/{o['id']}", "name": f"#{o['id'][-4:]}", "createdAt": o["day"] + "T10:00:00Z", "cancelledAt": None, "test": False, "note": None, "tags": o.get("tags", []), "phone": None,
                      "displayFinancialStatus": paid(o), "paymentGatewayNames": ["shopify_payments"], "risk": risk(o),
                      "currentTotalPriceSet": money(o["total"] - o["refunded"]), "totalRefundedSet": money(o["refunded"]),
                      "shippingAddress": address(o),
                      "lineItems": {"pageInfo": {"hasNextPage": False}, "nodes": [{"title": w["products"][o["product"]]["title"], "variantTitle": None, "sku": f"P{o['product'][-2:]}", "quantity": 1, "product": {"id": f"gid://shopify/Product/{o['product']}"},
                                                                                   "variant": {"id": f"gid://shopify/ProductVariant/{o['product']}1"}}]}} for o in w["orders"] if not o.get("tracking")]
            return 200, {"data": {"orders": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": nodes}}}
        if "order(id" in q:
            o = next((o for o in w["orders"] if o["id"] == v["id"].rsplit("/", 1)[1]), None)
            return 200, {"data": {"order": o and {"id": v["id"], "name": f"#{o['id'][-4:]}", "cancelledAt": None, "displayFinancialStatus": paid(o), "fulfillments": [{"trackingInfo": [{"number": o["tracking"]["number"]}]}] if o.get("tracking") else [], "fulfillmentOrders": {"edges": [{"node": {
                "id": f"gid://shopify/FulfillmentOrder/9{o['id']}", "status": "CLOSED" if o.get("tracking") else "OPEN", "supportedActions": [] if o.get("tracking") else [{"action": "CREATE_FULFILLMENT"}],
                "lineItems": {"edges": [{"node": {"id": f"gid://shopify/FulfillmentOrderLineItem/8{o['id']}", "remainingQuantity": 0 if o.get("tracking") else 1}}]}}}]}}}}
        if "productUpdate(" in q:
            pid = v["product"]["id"].rsplit("/", 1)[1]
            w["products"][pid]["status"] = v["product"]["status"]
            self.save()
            return 200, {"data": {"productUpdate": {"product": {"id": v["product"]["id"], "status": v["product"]["status"]}, "userErrors": []}}}
        if "productVariantsBulkUpdate(" in q:
            pid = v["productId"].rsplit("/", 1)[1]
            p = w["products"][pid]
            for x in v["variants"]:
                n = int(x["id"].rsplit("/", 1)[1].removeprefix(pid)) - 1
                if n:
                    p["more"][n - 1] = float(x["price"])
                else:
                    p["price"] = p["list"] = float(x["price"])
            self.save()
            return 200, {"data": {"productVariantsBulkUpdate": {"productVariants": v["variants"], "userErrors": []}}}
        if "orders(first" in q:
            since = re.search(r">='([\d-]+)", v["q"])[1]
            nodes = [{"id": f"gid://shopify/Order/{o['id']}", "name": f"#{o['id'][-4:]}", "createdAt": o["day"] + "T10:00:00Z", "updatedAt": o["changed"] + "T12:00:00Z", "cancelledAt": None, "test": False,
                      "displayFinancialStatus": paid(o), "displayFulfillmentStatus": "FULFILLED" if o.get("tracking") else "UNFULFILLED", "currentTotalPriceSet": money(o["total"] - o["refunded"]),
                      "originalTotalPriceSet": money(o["total"]), "totalRefundedSet": money(o["refunded"]),
                      "lineItems": {"pageInfo": {"hasNextPage": False}, "nodes": [{"quantity": 1, "product": {"id": f"gid://shopify/Product/{o['product']}"},
                                                                                "variant": {"id": f"gid://shopify/ProductVariant/{o['product']}1", "product": {"id": f"gid://shopify/Product/{o['product']}"}}}]}}
                     for o in w["orders"] if o["changed"] >= since]
            at = int(v.get("after") or 0)
            return 200, {"data": {"orders": {"pageInfo": {"hasNextPage": at + 100 < len(nodes), "endCursor": str(at + 100)}, "nodes": nodes[at:at + 100]}}}
        if "disputes(" in q:
            return 200, {"data": {"shopifyPaymentsAccount": {"disputes": {"edges": [{"node": {"id": f"gid://shopify/ShopifyPaymentsDispute/{x['id']}", "status": "NEEDS_RESPONSE", "type": "CHARGEBACK",
                                                                                              "initiatedAt": x["at"] + "T00:00:00Z", "evidenceDueBy": None, "amount": money(PRICE)["shopMoney"]}} for x in w["disputes"]]}}}}
        if "payouts(" in q:
            return 200, {"data": {"shopifyPaymentsAccount": {"payouts": {"nodes": [{"id": f"gid://shopify/ShopifyPaymentsPayout/{x['id']}", "issuedAt": x["at"] + "T00:00:00Z", "status": "SCHEDULED",
                                                                                    "transactionType": "DEPOSIT", "net": money(300)["shopMoney"]} for x in w["payouts"]]}}}}
        if "product(id" in q:
            pid = v["id"].rsplit("/", 1)[1]
            p = w["products"].get(pid)
            return 200, {"data": {"product": p and {"id": v["id"], "title": p["title"], "status": p["status"], "variants": {"pageInfo": {"hasNextPage": False}, "nodes": [
                {"id": f"gid://shopify/ProductVariant/{pid}{n}", "title": (p.get("titles") or ["Default Title"])[n - 1], "price": f"{x:.2f}", "inventoryQuantity": p["stock"] if n == 1 else 0, "inventoryItem": {"tracked": p.get("tracked", True), "unitCost": {"amount": str(LANDED)}}}
                for n, x in enumerate([p["price"], *p.get("more", [])], 1)]}}}}
        return 200, {"data": {"shop": {"name": "Practice", "myshopifyDomain": u.netloc, "currencyCode": w.get("currency", "USD"), "ianaTimezone": "UTC", "timezoneOffsetMinutes": 0,
                                       "plan": {"publicDisplayName": "Basic", "shopifyPlus": False, "partnerDevelopment": False}}}}

    def _meta(self, method, u, headers, body):
        if "meta" in self.w["broken"]:
            return 400, {"error": {"message": "Error validating access token: Session has expired", "type": "OAuthException", "code": 190, "error_subcode": 463}}
        node = u.path.split("/", 2)[2]
        q = {k: v[0] for k, v in urllib.parse.parse_qs((body.decode() if method == "POST" else u.query)).items()}
        if node == "me/permissions":
            return 200, {"data": [{"permission": x, "status": "granted"} for x in ("ads_read", "ads_management", "business_management", "pages_show_list", "pages_read_engagement", "pages_manage_ads")]}
        ads = {i: a for i, a in self.w["ads"].items() if a["on"] == "meta"}
        word = lambda on: "ACTIVE" if on else "PAUSED"      # noqa: E731
        camps, creatives = self.w.setdefault("campaigns", {}), self.w.setdefault("creatives", {})
        show = lambda i: {"id": i, "name": ads[i]["name"], "status": word(ads[i]["active"]), "daily_budget": str(round(ads[i]["budget"] * 100)), "campaign_id": ads[i].get("campaign", "c" + i),       # noqa: E731
                          "effective_status": "PAUSED" if not ads[i]["active"] else "CAMPAIGN_PAUSED" if not camps.get(ads[i].get("campaign"), {"active": True})["active"] else "ACTIVE"}
        if method == "POST" and node.startswith("act_"):
            edge, new = node.split("/")[1], None
            if q.get("status", "PAUSED") != "PAUSED":
                return 400, {"error": {"message": "practice: everything is created paused", "type": "OAuthException", "code": 100}}
            if edge == "campaigns":
                new = self._new_id("12100")
                camps[new] = {"name": q["name"], "active": False}
            elif edge == "adsets":
                new, tag = self._new_id("12200"), re.search(r"\[pb:(\d+)\]", q["name"])
                self.w["ads"][new] = {"id": new, "on": "meta", "product": tag[1] if tag else "", "budget": int(q["daily_budget"]) / 100, "active": False, "name": q["name"], "campaign": q["campaign_id"], "targeting": json.loads(q.get("targeting", "{}")), "promoted_object": json.loads(q.get("promoted_object", "{}"))}
            elif edge == "adimages":
                return 200, {"images": {"bytes": {"hash": hashlib.md5(q["bytes"].encode()).hexdigest(), "url": "https://example.invalid/i"}}}
            elif edge == "adcreatives":
                new = self._new_id("12300")
            elif edge == "ads":
                new = self._new_id("12400")
                creatives[new] = {"name": q["name"], "active": False, "adset": q["adset_id"]}
            self.save()
            return 200, {"id": new}
        if node.endswith("/campaigns") or node.endswith("/ads"):
            return 200, {"data": [{"id": i, "name": x["name"], "status": word(x["active"]), "effective_status": word(x["active"]), **({"adset_id": x["adset"], "campaign_id": ads[x["adset"]].get("campaign")} if "adset" in x else {})} for i, x in (camps if node.endswith("/campaigns") else creatives).items()]}
        if part := camps.get(node) or creatives.get(node):
            if method == "POST":
                part["active"] = q["status"] == "ACTIVE"
                self.save()
                return 200, {"success": True}
            return 200, {"id": node, "name": part["name"], "status": word(part["active"]), "effective_status": word(part["active"]), **({"daily_budget": str(round(part["budget"] * 100))} if part.get("budget") else {})}
        if node.endswith("/adsets"):
            return 200, {"data": [show(i) for i in ads]}
        if node.endswith("/insights"):
            today = self.clock().date()
            t = today.isoformat()
            if "time_range" in q:
                r = json.loads(q["time_range"])
                a, b = r["since"], r["until"]
            else:
                y = (today - dt.timedelta(days=1)).isoformat()
                a, b = {"today": (t, t), "yesterday": (y, y), "this_month": (t[:8] + "01", t), "last_7d": ((today - dt.timedelta(days=7)).isoformat(), y), "maximum": ("2000-01-01", t)}[q["date_preset"]]
            total = {}
            for (_, i), x in self._spent("meta", a, b).items():
                total[i] = total.get(i, 0) + x
            return 200, {"data": [{"adset_id": i, "spend": f"{x:.2f}", "impressions": str(round(x * 90)), "clicks": str(round(x * 1.4)), "date_start": a, "date_stop": b} for i, x in total.items()]}
        if node.startswith("act_"):
            return 200, {"id": node, "currency": "USD", "min_daily_budget": 100, "account_status": 1, "spend_cap": "30000", "amount_spent": "0", "timezone_name": "UTC"}
        i = node.removeprefix("c")
        if i not in ads:
            return 400, {"error": {"message": "Unsupported request: object does not exist", "type": "GraphMethodException", "code": 100}}
        if method == "POST":
            if "status" in q:
                ads[i]["active"] = q["status"] == "ACTIVE"
            if "daily_budget" in q:
                ads[i]["budget"] = int(q["daily_budget"]) / 100
            self.save()
            return 200, {"success": True}
        return 200, {**show(i), **{k: ads[i][k] for k in ("targeting", "promoted_object") if k in ads[i]}}

    def _tiktok(self, method, u, headers, body):
        if "tiktok" in self.w["broken"]:
            return 200, {"code": 40105, "message": "Access token is incorrect or has been revoked.", "request_id": "practice", "data": {}}
        ok = lambda d: (200, {"code": 0, "message": "OK", "request_id": "practice", "data": d})        # noqa: E731
        ads = {i: a for i, a in self.w["ads"].items() if a["on"] == "tiktok"}
        page = {"page": 1, "page_size": 200, "total_number": len(ads), "total_page": 1}
        if "advertiser/info" in u.path:
            return ok({"list": [{"advertiser_id": "7000", "currency": "USD", "timezone": "Etc/GMT", "status": "STATUS_ENABLE"}]})
        if "report/" in u.path:
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            return ok({"page_info": page, "list": [{"dimensions": {"adgroup_id": i, "stat_time_day": d + " 00:00:00"}, "metrics": {"spend": f"{x:.2f}", "adgroup_name": ads[i]["name"]}}
                                                   for (d, i), x in self._spent("tiktok", q["start_date"], q["end_date"]).items()]})
        today = self.clock().date().isoformat()
        for a in ads.values():       # a daily budget changes at the next midnight
            if a.get("next_budget") and a["next_budget"][0] < today:
                a["budget"] = a.pop("next_budget")[1]
        if "budget/update" in u.path:
            for x in json.loads(body)["scheduled_budget"]:
                ads[x["adgroup_id"]]["next_budget"] = [today, x["scheduled_budget"]]
            self.save()
            return ok({})
        if "status/update" in u.path:
            d = json.loads(body)
            for i in d["adgroup_ids"]:       # an unknown id is a crash here on purpose
                ads[i]["active"] = d["operation_status"] == "ENABLE"
            self.save()
            return ok({"adgroup_ids": d["adgroup_ids"]})
        return ok({"page_info": page, "list": [{"adgroup_id": i, "adgroup_name": a["name"], "operation_status": "ENABLE" if a["active"] else "DISABLE", "campaign_automation_type": "MANUAL", "budget": a["budget"], "budget_mode": "BUDGET_MODE_DAY"} for i, a in ads.items()]})

    def _google_token(self, method, u, headers, body):
        if "google" in self.w["broken"]:
            return 400, {"error": "invalid_grant", "error_description": "Invalid JWT Signature."}
        return 200, {"access_token": "practice", "expires_in": 3599, "token_type": "Bearer"}

    def _google(self, method, u, headers, body):
        if "google" in self.w["broken"]:
            return 401, {"error": {"code": 401, "message": "Request had invalid authentication credentials.", "status": "UNAUTHENTICATED"}}
        d = json.loads(body)
        ads = {i: a for i, a in self.w["ads"].items() if a["on"] == "google"}
        name = lambda i: f"customers/1234567890/campaigns/{i}"      # noqa: E731
        if u.path.endswith("campaignBudgets:mutate"):
            for op in d["operations"]:
                ads[op["update"]["resourceName"].rsplit("/", 1)[1].removeprefix("5")]["budget"] = int(op["update"]["amountMicros"]) / 1e6 * EUR
            self.save()
            return 200, {"results": [{"resourceName": op["update"]["resourceName"]} for op in d["operations"]]}
        if u.path.endswith("campaigns:mutate"):
            for op in d["operations"]:
                ads[op["update"]["resourceName"].rsplit("/", 1)[1]]["active"] = op["update"]["status"] == "ENABLED"
            self.save()
            return 200, {"results": [{"resourceName": op["update"]["resourceName"]} for op in d["operations"]]}
        q = d["query"]
        if "FROM customer" in q:
            rows = [{"customer": {"resourceName": "customers/1234567890", "id": "1234567890", "currencyCode": "EUR", "timeZone": "UTC", "status": "ENABLED"}}]
        elif "segments.date" in q:
            a, b = re.search(r"BETWEEN '([\d-]+)' AND '([\d-]+)'", q).groups()
            rows = [] if "shopping_performance_view" in q else [
                {"segments": {"date": day}, "campaign": {"resourceName": name(i), "id": i, "name": ads[i]["name"]}, "metrics": {"costMicros": str(round(x / EUR * 1e6)), "clicks": "3", "conversions": 0}}
                for (day, i), x in self._spent("google", a, b).items()]
        else:
            rows = [{"campaign": {"resourceName": name(i), "id": i, "name": a["name"], "status": "ENABLED" if a["active"] else "PAUSED"}, "campaignBudget": {"id": "5" + i, "amountMicros": str(round(a["budget"] / EUR * 1e6)), "period": "DAILY"}} for i, a in ads.items()]
        return 200, [{"results": rows, "requestId": "practice"}]
