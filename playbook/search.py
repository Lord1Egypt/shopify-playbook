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


def find(query: str, kind: str | None = None, market: str | None = None, limit: int = 12) -> list[dict]:
    words = [w for w in re.split(r"[\s,]+", query.lower()) if w]
    scored = []
    for r in rows():
        if kind and r["kind"] != kind:
            continue
        if market:
            m = r.get("market") or r.get("markets") or []
            m = [m] if isinstance(m, str) else m
            if m and not ({x.upper() for x in m} & {market.upper(), "GLOBAL"}):
                continue
        text = {k: json.dumps(v, ensure_ascii=False, default=str).lower() for k, v in r.items()}
        whole = " ".join(text.values())
        hits = [w for w in words if w in whole]
        if len(hits) < max(1, len(words) - (len(words) > 3)):       # with four or more words, one may miss
            continue
        score = 10 * len(hits) + sum(WEIGHT.get(k, 1) * sum(w in t for w in words) for k, t in text.items())
        scored.append((score, r))
    scored.sort(key=lambda x: (-x[0], str(x[1].get("id"))))
    return [r for _, r in scored[:limit]]


def get(ident: str) -> dict | None:
    ident = ident.removeprefix("F:")
    kind, _, rest = ident.partition(":")
    if rest:        # `find` prints kind:id
        kind = {"fail": "failure"}.get(kind, kind)
        return next((r for r in rows() if r["kind"] == kind and str(r.get("id")) == rest), None)
    return next((r for r in rows() if r.get("id") == ident), None)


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
        out[label].pop("products_affordable_now")
    return out


def line(r: dict) -> str:
    if r["kind"] == "fact":
        return f"F:{r['id']} = {r['value']} {r['unit']} [{r['market']}] ({r['confidence']}, read {r['accessed']}) {r.get('claim') or r.get('claim_ar')} <{r['source_url']}>"
    head = r.get("title") or r.get("name") or r.get("claim") or r.get("trigger") or r.get("practice") or r.get("lesson") or r.get("what_happened") or r.get("use") or r.get("what") or r.get("idea") or ""
    if r["kind"] == "event":
        head = f"{r.get('date') or r.get('start')} {r.get('end') or ''} prepare by {r.get('prepare_by')}: {head}"
    return f"{r['kind']}:{r.get('id')} {str(head)[:240]} ({r['file']})"


def results(name: str, **where) -> list[dict]:
    with open(ROOT / "results" / f"{name}.csv", encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh) if all(str(r[k]) == str(v) for k, v in where.items() if v is not None)]


EU = set("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE".split())


def _reaches(codes: list[str], market: str) -> bool:
    return market in codes or "worldwide" in codes or ("EU" in codes and market in EU)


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
