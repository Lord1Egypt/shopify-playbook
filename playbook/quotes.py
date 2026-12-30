"""Numbers from results/*.csv that are repeated in prose, listed in data/quotes.toml, so `check` fails when they drift apart."""

from __future__ import annotations

import tomllib

from . import ROOT, search


def render(q: dict) -> str:
    vals = []
    for v in q["values"]:
        rows = search.results(v["result"], **v["where"])
        if len(rows) != 1:
            raise ValueError(f"{len(rows)} rows for {v['where']} in {v['result']}")
        x = float(rows[0][v["column"]]) * v.get("mul", 1)
        nd = v.get("round", 0)
        x = round(x, nd) if nd > 0 else int(round(x, nd))
        vals.append(f"{x:,}" if nd <= 0 else f"{x:,.{nd}f}")
    return q["text"].format(*vals)


def check() -> list[str]:
    errs = []
    for q in tomllib.loads((ROOT / "data" / "quotes.toml").read_text(encoding="utf-8"))["quote"]:
        try:
            want = render(q)
        except (ValueError, KeyError) as exc:
            errs.append(f"quotes.toml: {q['text']!r}: {exc}")
            continue
        if want not in (ROOT / q["file"]).read_text(encoding="utf-8"):
            errs.append(f"{q['file']}: results changed, the text should now read: {want}")
    return errs
