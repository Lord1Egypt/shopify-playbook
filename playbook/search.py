"""One search over every record in the repo, so a model loads the few rows it needs instead of whole files."""

from __future__ import annotations

import csv
import functools
import json
import re
import tomllib

from . import ROOT, facts

WEIGHT = {"id": 4, "name": 4, "title": 4, "claim": 3, "claim_ar": 2, "trigger": 3, "topic": 3, "practice": 3, "lesson": 2, "use": 2}


@functools.cache
def rows() -> list[dict]:
    out = [{"kind": "fact", **f} for f in facts.load().facts.values()]
    for path in sorted((ROOT / "data").rglob("*.toml")):
        if path.parent.name in ("facts", "model", "ops") or path.name == "intake.example.toml":
            continue
        for kind, items in tomllib.loads(path.read_text(encoding="utf-8")).items():
            if isinstance(items, list):
                out += [{**r, **({"subkind": r["kind"]} if "kind" in r else {}), "kind": kind, "file": str(path.relative_to(ROOT))}
                        for r in items if isinstance(r, dict)]
    idx = ROOT / "templates" / "index.toml"
    if idx.exists():
        out += [{"kind": "template", **{**r, "file": "templates/" + r["file"]}} for r in tomllib.loads(idx.read_text(encoding="utf-8")).get("template", [])]
    return out


# Words people use for the same thing. A query word matches when any word of its group is in the record.
SAME = [g.split("|") for g in (
    "refund|money back|استرداد|استرجاع|رد الفلوس", "return|returns|مرتجع|ارجاع", "cod|cash on delivery|cash-on-delivery|الدفع عند الاستلام", "chargeback|dispute|نزاع",
    "supplier|wholesaler|vendor|مورد|موردين|جملة", "cheap|cheaper|cheapest|low price|ارخص|أرخص|رخيص", "shipping|delivery|freight|postage|شحن|توصيل", "customs|duty|duties|tariff|جمارك|جمرك",
    "vat|sales tax|ضريبة|ضرايب", "payout|held money|reserve|hold|محجوز|محجوزة|تحويلات", "ads|advert|paid traffic|اعلان|إعلان|اعلانات|إعلانات", "free|organic|without money|no money|بدون فلوس|من غير فلوس|ببلاش",
    "influencer|creator|ugc|مؤثر", "ban|banned|suspended|suspension|restricted|اتقفل|حظر", "fee|fees|commission|عمولة|رسوم", "warehouse|fulfilment|fulfillment|3pl|مخزن", "refuse|refused|rejection|undelivered|رفض",
    "company|llc|ltd|register|registration|شركة|سجل", "scale|raise budget|grow|زيادة الميزانية", "kill|stop the product", "price|pricing|سعر|تسعير", "product|منتج|منتجات", "money|cash|فلوس|سيولة")]


def _groups(query: str) -> list[list[str]]:
    """The query as groups of equal words; a phrase of a group counts as one word."""
    q, out = f" {query.lower()} ", []
    for phrase in sorted((w for g in SAME for w in g if " " in w), key=len, reverse=True):
        if f" {phrase} " in q:
            out.append(next(g for g in SAME if phrase in g))
            q = q.replace(f" {phrase} ", " ")
    for w in (w for w in re.split(r"[\s,؟?]+", q) if w):
        bare = w.removeprefix("ال")
        g = next((g for g in SAME if w in g or bare in g or w.rstrip("s") in g), None)
        out.append(g if g else [w])
    return out


def find(query: str, kind: str | None = None, market: str | None = None, limit: int = 12, strict: bool = False) -> list[dict]:
    names = {str(r["id"]) for r in rows() if r["kind"] == "country"}
    codes = [w for w in query.split() if w in names]          # "wholesaler DE": a country in capitals is a filter
    if codes and not market and len(query.split()) > 1:
        market, query = codes[0], " ".join(w for w in query.split() if w != codes[0])
    if codes and kind and not market and len(query.split()) == 1:       # "HU --kind event": rows of that country, not words that hold these two letters
        mine = [r for r in rows() if r["kind"] == kind and codes[0] in ([r["market"]] if isinstance(r.get("market"), str) else r.get("market") or r.get("markets") or [])]
        if mine:
            return sorted(mine, key=lambda r: (str(r.get("date") or r.get("start") or ""), str(r.get("id"))))[:limit]
    words, scored = _groups(query), []
    for r in rows():
        if kind and r["kind"] != kind:
            continue
        near = 0
        if market:
            m = r.get("market") or r.get("markets") or []
            m = [m] if isinstance(m, str) else m
            if m and not ({x.upper() for x in m} & {market.upper(), "GLOBAL"}):
                continue
            near = 15 * (market.upper() in {x.upper() for x in m})
        text = {k: json.dumps(v, ensure_ascii=False, default=str).lower() for k, v in r.items()}
        whole = " ".join(text.values())
        hits = [g for g in words if any(w in whole for w in g)]
        if len(hits) < max(1, len(words) - (len(words) > 3)):       # with four or more words, one may miss
            continue
        score = near + (100 if str(r.get("id", "")).lower() == query.lower() else 0) + 10 * len(hits) + sum(WEIGHT.get(k, 1) * sum(1.0 if g[0] in t else 0.9 for g in words if any(w in t for w in g)) for k, t in text.items())
        scored.append((score, r))
    if not scored and len(words) > 1 and not strict:       # nothing holds every word: show what holds most of them
        return [r for w in ([g for g in words if g != x] for x in reversed(words)) for r in find(" ".join(g[0] for g in w), kind, market, limit, True)][:limit]
    scored.sort(key=lambda x: (-x[0], str(x[1].get("id"))))
    return [r for _, r in scored[:limit]]


def get(ident: str) -> dict | None:
    ident = ident.removeprefix("F:")
    kind, _, rest = ident.partition(":")
    if rest:        # `find` prints kind:id
        kind = {"fail": "failure"}.get(kind, kind)
        return next((r for r in rows() if r["kind"] == kind and str(r.get("id")) == rest), None)
    return next((r for r in rows() if r.get("id") == ident), None) or next((r for r in rows() if str(r.get("id")).lower() == ident.lower()), None)


def country_test(r: dict) -> dict:
    """The card names the model to try; the numbers are computed now, so they never go stale."""
    from . import choose, scenario
    out = {"why": r["first_test"].get("why")}
    for label, t in (("first", r["first_test"]), ("alternative", r["first_test"].get("alternative") or {})):
        try:
            c = scenario.build(r["id"], t.get("model", ""))
        except (scenario.NotApplicable, KeyError):
            continue
        out[label] = {"model": c.model, "price_usd": round(c.order.price, 2), "share_of_stores_that_beat_breakeven": round(c.beat_share, 3),
                      **choose.first_test(c, 1e9), "product_must": choose.product_bar(c.market, c.model)}
        for k in ("products_affordable_now", "months_of_bills"):       # both hang on the owner's stop
            out[label].pop(k, None)
    return out


def candidate_now(r: dict) -> dict:
    """What one order of this product leaves today, at its lowest and its middle shop price, with no VAT taken off the wholesale price."""
    from . import choose, facts as fx, scenario
    usd, out = fx.usd_per(r["currency"]), {}
    for label, price in (("lowest_shop_price", r["retail_low_local"]), ("middle_shop_price", r["retail_mid_local"])):
        try:
            c = scenario.build(r["market"], r["model"], {"price_usd": price * usd, "goods_usd": r["wholesale_local"] * usd})
        except (scenario.NotApplicable, KeyError, ValueError) as exc:
            return {"not_computed": str(exc)}
        out[label] = {"price_usd": round(c.order.price, 2), "goods_usd": round(c.order.goods, 2), "break_even_per_order": round(c.unit.contribution, 2), "typical_ad_cost_per_order": round(c.median_cpa, 2),
                      "share_of_stores_that_beat_it": round(c.beat_share, 2), "test_money_usd": choose.first_test(c, 1e9).get("all_in_per_product_usd")}
    pays = [k for k, v in out.items() if v["break_even_per_order"] >= v["typical_ad_cost_per_order"]]
    return out | {"model": r["model"], "says": ("pays a typical new listing's ads at both prices" if len(pays) == 2 else "pays them only at the middle price" if pays else "does not pay the ads of a typical new store at either price: only without ads, or inside a bigger order"),
                  "before_money": "read the wholesale and the shop page again, order one sample, ask whether VAT is inside the wholesale price"}


def line(r: dict) -> str:
    if r["kind"] == "fact":
        return f"F:{r['id']} = {r['value']} {r['unit']} [{r['market']}] ({r['confidence']}, read {r['accessed']}) {r.get('claim') or r.get('claim_ar')} <{r['source_url']}>"
    head = r.get("title") or r.get("name") or r.get("claim") or r.get("trigger") or r.get("practice") or r.get("lesson") or r.get("what_happened") or r.get("use") or r.get("what") or r.get("idea") or ""
    if r["kind"] in ("candidate", "rejected") and "wholesale_local" in r:
        head = f"{r['name']} [{r['market']}] wholesale {r['wholesale_local']:g}, shops from {r['retail_low_local']:g} {r['currency']}, read {r['read']}" + (f": {r['why']}" if "why" in r else "")
    if r["kind"] == "event":
        head = f"{r.get('date') or r.get('start')} {r.get('end') or ''} prepare by {r.get('prepare_by')}: {head}"
    return f"{r['kind']}:{r.get('id')} {str(head)[:240]} ({r['file']})"


def results(name: str, **where) -> list[dict]:
    with open(ROOT / "results" / f"{name}.csv", encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh) if all(str(r[k]) == str(v) for k, v in where.items() if v is not None)]


EU = set("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE".split())


def _reaches(codes: list[str], market: str) -> bool:
    return market in codes or "worldwide" in codes or ("EU" in codes and market in EU)


DEALER_WORDS = {"nl": "dealer worden, wederverkoper worden", "de": "Händler werden, Fachhändler werden", "fr": "devenir revendeur, espace revendeurs", "it": "diventa rivenditore", "es": "hazte distribuidor",
                "pl": "zostań dealerem, współpraca hurtowa", "pt": "seja revendedor", "sv": "bli återförsäljare", "da": "bliv forhandler", "cs": "staňte se prodejcem", "ro": "devino distribuitor", "tr": "bayi olmak, bayilik başvurusu"}


def dealer_recipe(market: str) -> str:
    """How to find makers with their own dealers: no list of them exists here."""
    from .choose import LANGUAGE
    lang = LANGUAGE.get(market, "en")
    letters = sorted(r["language"] for r in rows() if r["kind"] == "template" and str(r["id"]).startswith("supplier.dealer_application."))
    known = len(suppliers(market, kind="brand_dealer"))
    return (f"{known or 'No'} card{'s' * (known != 1)} of a brand with its own dealers fit{'s' * (known == 1)} {market}. Find more (know-how): 1. web search `<niche> {DEALER_WORDS.get(lang, 'become a dealer, become a stockist')}`; "
            f"2. the exhibitor list of the niche's trade fair, filtered to {market}; 3. the brand pages of three shops that already sell the niche: brands found in all three sell through dealers. "
            f"Then `supplier.dealer_application.{lang if lang in letters else 'en'}` to ten of them. A yes needs a price list, single orders shipped from their own warehouse, and EANs")


LOT_KINDS = {"china_marketplace", "wholesaler_market", "liquidation"}      # sell a lot to a shop; the others send single parcels to its buyers


def closed_to_parcels(market: str, found: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """Where parcels from abroad are closed (china_parcel = "blocked"): cards with stock in the country, cards that send parcels from outside and so fall away, cards for a lot that has to be imported."""
    from . import scenario
    if scenario.tables()["markets"].get(market, {}).get("china_parcel") != "blocked":
        return found, [], []
    home = [r for r in found if _reaches(r["ships_from"], market)]
    away = [r for r in found if r not in home]
    return home, [r for r in away if r["subkind"] not in LOT_KINDS], [r for r in away if r["subkind"] in LOT_KINDS]


def suppliers(into: str | None = None, ships_from: str | None = None, kind: str | None = None, max_share: float | None = None) -> list[dict]:
    """Cards that fit, cheapest known goods share first, unknown prices last, those above max_share left out."""
    out = []
    for r in rows():
        if r["kind"] != "supplier" or (kind and r["subkind"] != kind):
            continue
        # A card that names no country says so in its own text: keep it, the reader has to ask.
        if into and r["sells_into"] and not _reaches(r["sells_into"], into.upper()):
            continue
        if ships_from and not _reaches(r["ships_from"], ships_from.upper()):
            continue
        share = r.get("goods_share")
        if max_share is not None and share and share[0] > max_share:
            continue
        out.append(r)
    return sorted(out, key=lambda r: (r.get("goods_share") is None, (r.get("goods_share") or [0])[0], r["id"]))
