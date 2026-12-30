"""Numbers from results/*.csv that are repeated in prose, listed in data/quotes.toml, so `check` fails when they drift apart."""

from __future__ import annotations

import re
import tomllib

from . import ROOT, search


def live(v: dict) -> float:
    """A number the model gives now, without a study: unit = break-even, median cost per order or price; adtest = orders to go on or to scale."""
    from . import adtest, scenario
    c = scenario.build(v["market"], v["model"])
    if "adtest" in v:
        return next(iter(adtest.table(c.unit.contribution, c.median_cpa, multiples=(v["adtest"],))))[v["column"]] or 0
    return {"breakeven": c.unit.contribution, "cpa": c.median_cpa, "price": c.order.price, "beat": c.beat_share, "goods": c.order.goods,
            "cpm": scenario.tables()["markets"][v["market"]]["cpm"]}[v["unit"]]


def render(q: dict) -> str:
    vals = []
    for v in q["values"]:
        if "unit" in v or "adtest" in v:
            x = round(live(v) * v.get("mul", 1), v.get("round", 0))
            vals.append(f"{x:,.{v.get('round', 0)}f}")
            continue
        rows = search.results(v["result"], **v["where"])
        if len(rows) != 1:
            raise ValueError(f"{len(rows)} rows for {v['where']} in {v['result']}")
        x = float(rows[0][v["column"]]) * v.get("mul", 1)
        nd = v.get("round", 0)
        x = round(x, nd) if nd > 0 else int(round(x, nd))
        vals.append(f"{x:,}" if nd <= 0 else f"{x:,.{nd}f}")
    return q["text"].format(*vals)


def check(fix: bool = False) -> list[str]:
    """fix: put the new numbers into the prose. Read the sentences afterwards: a number can move far enough to make the claim wrong."""
    errs = []
    for q in tomllib.loads((ROOT / "data" / "quotes.toml").read_text(encoding="utf-8"))["quote"]:
        try:
            want = render(q)
        except (ValueError, KeyError) as exc:
            errs.append(f"quotes.toml: {q['text']!r}: {exc}")
            continue
        path = ROOT / q["file"]
        text = path.read_text(encoding="utf-8")
        if want in text:
            continue
        old = re.compile(r"-?[\d,]+(?:\.\d+)?".join(re.escape(x) for x in q["text"].split("{}")))
        if fix and len(old.findall(text)) == 1:
            path.write_text(old.sub(lambda _: want, text), encoding="utf-8")
            print(f"{q['file']}: now reads: {want}")
        else:
            errs.append(f"{q['file']}: results changed, the text should now read: {want}")
    return errs
