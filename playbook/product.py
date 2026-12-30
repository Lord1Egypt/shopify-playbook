"""Score a product idea and a supplier from measured fields. Standard library only.

    from playbook import product
    product.main_product("state/candidates.toml")     # ranks every [product.<id>] table; fields as in data/product.example.toml
    product.score(record), product.score_supplier(record)

Order of judgement: law, rights and safety; margin at this market's prices; missing evidence; only then a ranking score.
Rules, weights and the documents per class and market are in data/product_score.toml.
"""

from __future__ import annotations

import datetime as dt
import functools
import json
import math
import re
import tomllib
from pathlib import Path

from . import ROOT, params, scenario
from .search import EU

LOG = ROOT / "data" / "rejected_products.toml"      # created by the first log_rejections call
ORDER = ["bounded paid test", "order samples", "change supplier", "not enough data", "reject", "blocked"]
CLASSES = {"electrics", "radio", "battery", "button_cell", "toys", "cosmetics", "food", "supplement", "medical", "food_contact", "textiles", "wood"}
IMPORTED = {"china", "stock"}       # supply kinds where the seller is the importer
SHIPPING = {"china": "market.china_ship", "stock": "model.freight", "pod": "model.pod_ship", "domestic": "market.local_delivery"}
DUTY = {"china": "market.china_duty_pct", "stock": "market.bulk_duty_pct"}


@functools.cache
def config() -> dict:
    d = tomllib.loads((ROOT / "data" / "product_score.toml").read_text(encoding="utf-8"))
    return {**d, "rules": params.values(d["rules"]), "evidence": {e["field"]: e for e in d["evidence"]}}


def words_hit(words: list[str], text: str) -> list[str]:
    """Hint words found in a text. A word counts from its beginning ("led" is in "led lamp", not in "handled"); one written with a space at its end counts only whole ("brace " is not in "bracelet"). The Arabic article in front of a word does not hide it."""
    return [w for w in words if re.search(r"(?<!\w)(?:ال)?" + re.escape(w.strip()) + (r"(?!\w)" if w.endswith(" ") else ""), text.lower())]


def reason(what: str, undo: str) -> dict:
    return {"why": what, "changes_if": undo}


# ---- law, rights, safety

@functools.cache
def rows_from_the_lists() -> list[dict]:
    """Rows of data/legal.toml that name kinds of goods, in the form of a document row: a rule read for a country's list counts here too."""
    lists = tomllib.loads((ROOT / "data" / "legal.toml").read_text(encoding="utf-8"))["legal"]
    out, seen = [], {}
    for country, rows in lists.items():
        for r in rows:
            for c in r.get("goods", []):
                n = seen[country, c] = seen.get((country, c), 0) + 1
                out.append({"id": f"doc.{c.replace('_', '-')}.{country.lower()}" + (f".{n}" if n > 1 else ""), "class": c, "markets": [country], "document": r["duty"], "who": r["who"], "facts": r["facts"],
                            "when": "import" if r["who"].startswith("importer") and "sell" not in r["who"] and "deal" not in r["who"] and "trades" not in r["who"] else "always"})
    return out


def documents_needed(flags: list[str], market: str, importer: bool) -> tuple[list[dict], list[str]]:
    """Rows of the document table that apply, and the flagged classes for which this repo knows no rule in this market.
    A class without a row there takes the rows of the country's legal list."""
    here = lambda d: market in d["markets"] or "*" in d["markets"] or ("EU" in d["markets"] and market in EU)        # noqa: E731
    rows = [d for d in config()["document"] if d["class"] in {"any", *flags} and here(d)]
    held = {d["class"] for d in rows if "*" not in d["markets"]}
    rows += [d for d in rows_from_the_lists() if d["class"] in set(flags) - held and here(d)]
    unknown = sorted(f for f in flags if f in CLASSES and not any(d["class"] == f and "*" not in d["markets"] for d in rows)
                     and f != "battery")        # UN 38.3 for batteries is world-wide
    return [d for d in rows if importer or d["when"] == "always"], unknown


def legal(p: dict, importer: bool) -> tuple[list[dict], list[str], list[str], list[dict]]:
    blockers, missing, notes = [], [], []
    flags = p.get("flags", [])
    for f in flags:
        if f in config()["refuse"]:
            blockers.append(reason(f"{f}: {config()['refuse'][f]}", "never in this playbook"))
        elif f not in CLASSES:
            raise ValueError(f"unknown flag {f!r}: use {sorted(CLASSES | set(config()['refuse']))}")
    for cls, words in config()["hints"].items():
        if cls not in flags and (hit := words_hit(words, str(p.get('name', '')))):
            notes.append(f"the name says {hit[0].strip()!r}: check whether the {cls} flag is missing")
    docs, unknown = documents_needed(flags, p.get("market", ""), importer)
    waived = p.get("documents_not_needed", {})      # {id = "why, who said so, date"}: some rules cover only listed goods
    notes += [f"{d['id']} treated as not needed: {waived[d['id']]}" for d in docs if waived.get(d["id"])]
    docs = [d for d in docs if not waived.get(d["id"])]
    if not importer and flags:
        notes.append("bought from a local dealer: ask for a real invoice and a copy of the importer's papers for this model")
    if "documents" in p:
        for d in docs:
            if d["id"] not in p["documents"]:
                blockers.append(reason(f"no {d['document']} ({d['id']})", f"paper shown for this model by: {d['who']}"))
    elif docs:
        missing.append("documents")
    if unknown:
        notes.append(f"no rule in this repo for {', '.join(unknown)} in {p.get('market')}: read that country's authority and add the fact before paying")
        if not set(unknown) <= set(p.get("rules_checked", [])):
            missing.append("documents")

    if p.get("lookalike"):
        blockers.append(reason("copies a protected shape, brand or character", "your own design"))
    if p.get("brand_on_product") and not p.get("licence"):
        blockers.append(reason("carries a brand without a written licence", "a licence in writing from the owner"))
    for field, label in (("trademark_search", "trademark"), ("image_search", "design or picture")):
        if p.get(field) == "conflict":
            blockers.append(reason(f"{label} conflict found", "another name or design, searched again"))
        elif p.get(field) != "clear":
            missing.append(field)
    if p.get("recalls_same_fault", 0) > 0:
        blockers.append(reason("the same kind of item was recalled for a fault this version shares", "a lab report that this model does not have the fault"))
    if p.get("injury_reports", 0) > 0:
        blockers.append(reason("injury reported", "never with this model"))
    return blockers, list(dict.fromkeys(missing)), notes, docs


# ---- money

def case(p: dict, price: float | None = None) -> scenario.Case:
    """The repo's model for this market with the record's own numbers put in."""
    t = scenario.tables()
    m, b = t["markets"].get(p["market"]), t["models"].get(p["model"])
    if b is None:
        raise ValueError(f"unknown model {p['model']!r}: use {sorted(t['models'])}")
    if m is None:
        raise scenario.NotApplicable(f"no parameters for market {p['market']}")
    price = p["price_usd"] if price is None else price
    ov = {"model.base_price": price / m["price_level"]}
    if b["goods_mode"] == "abs":
        ov["model.goods"] = p["goods_usd"]
    else:
        ov["model.goods_share"] = p["goods_usd"] / (price / (1 + m["vat"]))
    for field, key in (("shipping_usd", SHIPPING.get(b["supply"])), ("duty_rate", DUTY.get(b["supply"])), ("return_rate", "model.return_rate"),
                       ("test_cost_usd", "model.test_cost"), ("test_units", "model.test_moq")):
        if field in p and key and key.split(".")[1] in (m if key.startswith("market") else b):
            ov[key] = p[field]
    return scenario.build(p["market"], p["model"], ov)


def cpa(p: dict, c: scenario.Case) -> float:
    return p.get("measured_cpa_usd") or c.median_cpa


def price_needed(p: dict) -> float | None:
    """Lowest price at which break-even CPA reaches min_ratio x expected CPA, all costs unchanged. None: no such price under 20x."""
    ok = lambda x: (c := case(p, x)).unit.contribution >= config()["rules"]["min_ratio"] * cpa(p, c)
    lo, hi = p["goods_usd"] or 0.01, 20 * p["price_usd"]
    if not ok(hi):
        return None
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if ok(mid) else (mid, hi)
    return hi


def money(p: dict) -> tuple[dict, list[dict], list[dict]]:
    r, blockers, stops = config()["rules"], [], []
    c = case(p)
    be, expected = c.unit.contribution, cpa(p, c)
    out = {"breakeven_cpa_usd": round(be, 1), "expected_cpa_usd": round(expected, 1),
           "expected_cpa_is": "measured by the owner" if p.get("measured_cpa_usd") else "median new store in this repo's model"}
    if be <= 0:
        return out, [reason("every order loses money before any advertising", "higher price, cheaper goods or another route")], stops
    ratio = be / expected
    out["breakeven_ratio"] = round(ratio, 2)
    if not p.get("measured_cpa_usd"):
        out["share_of_stores_that_beat_breakeven"] = round(c.beat_share, 2)
    if ratio < r["min_ratio"]:
        need = price_needed(p)
        out["price_needed_usd"] = round(need) if need else None
        top = p.get("price_high_usd")
        if need is None or (top and need > top):
            blockers.append(reason(f"no margin at this market's prices: needs {f'{need:.0f} USD' if need else 'an impossible price'}, the dearest live seller asks {top}",
                                   "goods cost falls, a bundle raises the order value, or a measured CPA is lower"))
        else:
            stops.append(reason(f"break-even CPA is {ratio:.2f} of the expected CPA, the floor is {r['min_ratio']}", f"buyers accept about {need:.0f} USD"))
    if bid := p.get("top_bid_usd"):
        out["search_ads_cpa_usd"] = round(bid / r["search_cvr"], 1)
    ads = r["ad_breakevens"] * be
    stock = c.test_moq * p.get("test_unit_usd", c.unit_landed * c.test_markup) if c.stock else 0.0
    out["test"] = {"ads_usd": round(ads), "samples_and_creative_usd": round(c.test_cost), "stock_usd": round(stock),
                   "maximum_loss_usd": round(ads + c.test_cost + stock)}
    if p.get("capital_usd") and stock > r["first_lot_share"] * p["capital_usd"]:
        stops.append(reason(f"test stock {stock:.0f} USD is over {r['first_lot_share']:.0%} of the capital", "smaller lot or more capital"))
    return out, blockers, stops


# ---- market signals

def market_stops(p: dict) -> list[dict]:
    r, out = config()["rules"], []
    if p.get("trend_from_peak_pct", 0) <= r["faded_pct"]:
        out.append(reason(f"interest is {-p['trend_from_peak_pct']:.0f}% under its peak", "a season explains it: compare the same months"))
    low, price = p.get("price_low_usd"), p.get("price_usd")
    if p.get("same_image_sellers", 0) >= r["copied_sellers"] and low and price and low < price * (1 - r["undercut_pct"] / 100) and not p.get("difference"):
        out.append(reason(f"{p['same_image_sellers']} sellers use the same picture and one sells at {low} USD", "a difference the supplier page does not offer"))
    return out


def ranking(signals: dict) -> dict:
    """Range of the score: unknown signals count 0 at the low end and full at the high end. Rounded to 5: the weights are guesses."""
    low = known = total = 0.0
    for w in config()["weight"]:
        total += w["weight"]
        x = signals.get(w["signal"])
        if x is None:
            continue
        f = (lambda v: math.log(max(v, 1e-9))) if w.get("scale") == "log" else float
        a, b = f(w["at_zero"]), f(w["at_one"])
        known += w["weight"]
        low += w["weight"] * min(1.0, max(0.0, (f(x) - a) / (b - a)))
    share = known / total
    if share < config()["rules"]["min_coverage"]:
        return {"score": None, "why": f"not enough data: {share:.0%} of the ranking weight is known", "known_weight": round(share, 2)}
    five = lambda v: int(5 * round(100 * v / total / 5))
    return {"score": [five(low), five(low + total - known)], "known_weight": round(share, 2), "weights_are": "hypotheses, data/product_score.toml"}


# ---- supplier

def defect_upper(bad: int, n: int, conf: float = 0.95) -> float:
    """Highest true defect rate that still fits `bad` faulty units out of n (exact binomial, one-sided)."""
    if n <= 0 or bad >= n:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(60):
        q = (lo + hi) / 2
        fits = sum(math.comb(n, i) * q ** i * (1 - q) ** (n - i) for i in range(bad + 1)) > 1 - conf
        lo, hi = (q, hi) if fits else (lo, q)
    return hi


# field, what a pass is, how to find out. Every field is true or false in the record; absent = unknown.
CHECKS = [
    ("licence_checked", "company number found in the official register, active, same name and business scope", "ask for the licence; look the number up by hand"),
    ("name_matches_bank", "name on the licence = invoice = bank account holder", "compare the pro-forma invoice with the licence"),
    ("protected_payment", "paid through the platform's protected order or a method with dispute rights", "quote through the platform"),
    ("says_factory_or_trader", "answers the question and shows it on a video walk", "supplier.first_message question 1"),
    ("inspection_allowed", "accepts third-party inspection before the balance", "supplier.quality_agreement point 4"),
    ("neutral_parcel", "no supplier price, advert or other shop's box in the parcel", "seen on the sample"),
    ("tracking_real", "tracking number scanned by the carrier within 72 hours", "follow the sample parcel"),
    ("photo_rights", "written permission for photos and videos, or you shoot your own", "supplier.first_message question 12"),
    ("fault_terms_written", "who pays for faulty units and the days to claim, in writing", "supplier.first_message question 9"),
    ("backup_sampled", "a second supplier of the same item sampled", "order both samples in the same week"),
]
FATAL = {"name_matches_bank": "money would go to someone else than the company that signed",
         "protected_payment": "no way to get the money back", "tracking_real": "fake or recycled tracking"}


def score_supplier(s: dict, stock: bool = False, capital_usd: float | None = None, today: dt.date | None = None) -> dict:
    r, blockers, todo, passed = config()["rules"], [], [], 0
    for field, good, how in CHECKS:
        v = s.get(field)
        passed += v is True
        if v is None:
            todo.append(f"{field}: {how}")
        elif v is False and field in FATAL:
            blockers.append(reason(FATAL[field], f"{good}, proven"))
        elif v is False and field == "inspection_allowed" and stock:
            blockers.append(reason("refuses inspection of a bulk order", "accepts it in writing"))
        elif v is False:
            todo.append(f"{field} failed: needs {good}")
    if s.get("other_model_certificate"):
        blockers.append(reason("certificate names another model or another factory", "a certificate for this model, found at the issuer"))
    if s.get("critical_defect"):
        blockers.append(reason("critical defect: unsafe, illegal or wrong model", "a new version and new samples"))
    n, bad = s.get("sample_units", 0), s.get("sample_defects", 0)
    out = {"checks_passed": f"{passed} of {len(CHECKS)}", "sample_units": n}
    if n:
        out["defect_rate_could_be_up_to"] = round(defect_upper(bad, n), 2)
        if n >= 50 and bad / n > r["max_defect_share"]:
            blockers.append(reason(f"{bad} of {n} faulty", "sorted or remade lot that passes inspection"))
    if n < r["min_sample_units"]:
        todo.append(f"sample {int(r['min_sample_units'])} units through the customer's own shipping line (supplier.sample_checklist)")
    elif bad:
        todo.append("a faulty sample: one more sample after the fix, then decide")
    if isinstance(d := s.get("sample_date"), dt.date) and ((today or dt.date.today()) - d).days > r["sample_age_days"]:
        todo.append(f"sample older than {int(r['sample_age_days'])} days: sample again")
    if (days := s.get("sample_days_door")) and (promise := s.get("promised_days")) and days > promise:
        todo.append(f"print {days} days on the page, not the promised {promise}")
    if s.get("reply_hours", 0) > r["reply_hours"]:
        todo.append(f"answers in {s['reply_hours']} hours: agree a contact for urgent orders")
    if capital_usd and s.get("deposit_usd", 0) > r["deposit_share"] * capital_usd:
        blockers.append(reason(f"deposit is over {r['deposit_share']:.0%} of the capital", "smaller lot or smaller deposit"))
    needed = {"licence_checked", "name_matches_bank", "protected_payment"}
    if blockers:
        verdict = "reject"
    elif any(s.get(f) is not True for f in needed):
        verdict = "not enough data"
    elif n < r["min_sample_units"] or bad:
        verdict = "sample first"
    elif any(s.get(f) is False for f, _, _ in CHECKS):
        verdict = "fix first"
    else:
        verdict = "small lot, inspected" if stock else "test orders only"
    return {"verdict": verdict, "blockers": blockers, **out, "to_do": todo}


# ---- everything together

def score(p: dict) -> dict:
    ev = config()["evidence"]
    p = {**p, "market": str(p.get("market", "")).upper()}
    model = scenario.tables()["models"].get(p.get("model"), {})
    stock = bool(model.get("stock"))
    importer = p.get("you_import", model.get("supply") in IMPORTED)
    blockers, missing, notes, docs = legal(p, importer)
    stops, econ = market_stops(p), None
    absent = lambda f: p.get(f) in (None, "")
    missing += [f for f, e in ev.items() if e["key"] and f not in ("documents", "trademark_search", "image_search", "demand") and absent(f)]
    if all(absent(f) for f in ("searches_month", "longest_ad_days", "paid_orders")):
        missing.append("demand")
    if not any(absent(f) for f in ("market", "model", "price_usd", "goods_usd")):
        try:
            econ, b, s = money(p)
            blockers, stops = blockers + b, stops + s
        except scenario.NotApplicable as exc:
            blockers.append(reason(str(exc), "another model or market from playbook choose"))
        if absent("shipping_usd"):
            notes.append("shipping is this repo's default, not a quote")
    if p.get("live_sellers") == 0 and not p.get("paid_orders"):
        notes.append("nobody sells it here: that is not proof of a gap. Look for a legal reason, then take pre-orders before buying stock")
    sup = p.get("supplier")
    vetted = score_supplier(sup, stock, p.get("capital_usd")) if sup else None
    signals = {**p, "breakeven_ratio": (econ or {}).get("breakeven_ratio"), "sample_days_door": (sup or {}).get("sample_days_door")}
    optional = [f for f, e in ev.items() if not e["key"] and signals.get(f) in (None, "") and f not in missing]
    missing = list(dict.fromkeys(missing))
    if blockers:
        verdict = "blocked"
    elif stops:
        verdict = "reject"
    elif missing:
        verdict = "not enough data"
    elif vetted and vetted["verdict"] == "reject":
        verdict = "change supplier"
    elif not vetted or vetted["verdict"] in ("not enough data", "sample first", "fix first"):
        verdict = "order samples"
    else:
        verdict = "bounded paid test"
    return {"id": p.get("id"), "name": p.get("name"), "market": p["market"], "model": p.get("model"), "verdict": verdict,
            "blockers": blockers, "reasons_to_reject": stops, "economics": econ,
            "missing": [{"field": f, "needed_for_verdict": ev[f]["key"], "cheapest_way": ev[f]["how"], "cost_usd": ev[f]["cost_usd"], "sources": ev[f]["sources"]}
                        for f in missing + optional],
            "documents_needed": [{"id": d["id"], "document": d["document"], "who": d["who"], "facts": d["facts"]} for d in docs],
            "supplier": vetted, "ranking": ranking(signals), "notes": notes}


def _key(name: str, market: str) -> tuple:
    return tuple(sorted("".join(ch if ch.isalnum() else " " for ch in name.lower()).split())), market.upper()


def rejected(path: Path = LOG) -> list[dict]:
    return tomllib.loads(path.read_text(encoding="utf-8")).get("rejected", []) if path.exists() else []


def log_rejections(results: list[dict], path: Path = LOG, today: dt.date | None = None) -> int:
    """Append blocked and rejected products to the log, once per name and market. The caller commits the file."""
    seen = {_key(r["name"], r["market"]) for r in rejected(path)}
    rows = []
    for r in results:
        if r["verdict"] not in ("blocked", "reject") or _key(r["name"], r["market"]) in seen:
            continue
        seen.add(_key(r["name"], r["market"]))
        why = r["blockers"] + r["reasons_to_reject"]
        row = {"id": f"rejected.{r['market'].lower()}.{r['id']}", "name": r["name"], "market": r["market"], "model": r["model"] or "", "verdict": r["verdict"],
               "reasons": [x["why"] for x in why], "retry_only_if": [x["changes_if"] for x in why]}
        rows.append("\n[[rejected]]\n" + "".join(f"{k} = {json.dumps(v, ensure_ascii=False)}\n" for k, v in row.items()) + f"date = {today or dt.date.today()}\n")
    if rows:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("".join(rows))
    return len(rows)


def main_product(path: str | Path, log: Path = LOG) -> dict:
    """Read [product.<id>] tables, score and rank them. Writes nothing; pass "ranked" to log_rejections to record the rejects."""
    records = tomllib.loads(Path(path).read_text(encoding="utf-8")).get("product", {})
    old = {_key(r["name"], r["market"]): r for r in rejected(log)}
    out = []
    for pid, p in records.items():
        r = score({"id": pid, **p})
        if hit := old.get(_key(p.get("name", ""), p.get("market", ""))):
            r["notes"].insert(0, f"rejected on {hit['date']}: {'; '.join(hit['reasons'])}. Retry only if: {'; '.join(hit['retry_only_if'])}")
        out.append(r)
    out.sort(key=lambda r: (ORDER.index(r["verdict"]), -(r["ranking"]["score"] or [-1])[0]))
    return {"ranked": out, "summary": {v: n for v in ORDER if (n := sum(r["verdict"] == v for r in out))}}
