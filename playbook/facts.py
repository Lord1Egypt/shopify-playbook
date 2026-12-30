"""Fact registry: load, lint, query and age-check data/facts/*.toml.

A fact is a number or rule somebody read on a page. The linter's main job is to
make an invented number hard to commit: the numeric value must be visible in the
verbatim quote, or the fact must say how it was derived.
"""

from __future__ import annotations

import datetime as dt
import functools
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import ROOT

FACTS_DIR = ROOT / "data" / "facts"
ID_RE = re.compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*$")
CITE_RE = re.compile(r"\[F:([a-z0-9][a-z0-9._-]*[a-z0-9])\]")
REQUIRED = ("id", "market", "value", "unit", "source_url", "source_type", "quote", "accessed", "confidence")
OPTIONAL = ("claim", "claim_ar", "page_date", "derived", "notes")
SOURCE_TYPES = {"official", "government", "vendor", "benchmark", "secondary", "dataset"}
CONFIDENCE = {"high", "medium", "low"}
MAX_QUOTE_WORDS = 40
STALE_DAYS = 90


@dataclass
class Registry:
    facts: dict[str, dict] = field(default_factory=dict)
    gaps: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def value(self, fact_id: str):
        try:
            return self.facts[fact_id]["value"]
        except KeyError:
            raise KeyError(f"unknown fact id: {fact_id}") from None


def numbers_in(text: str) -> set[float]:
    """Every number in text, reading 1,234.5 and 1.234,5 and 1 234 and Arabic digits."""
    text = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,"))
    found: set[float] = set()
    for tok in re.findall(r"\d[\d.,\u00a0\u202f]*\d|\d", text):
        tok = re.sub(r"[\u00a0\u202f]", "", tok)
        candidates = {tok.replace(",", ""), tok.replace(".", "").replace(",", ".")}
        for c in candidates:
            try:
                found.add(float(c))
            except ValueError:
                pass
    for a, b in re.findall(r"(\d{1,3}) (\d{3})(?!\d)", text):
        found.add(float(a + b))
    return found


SCALE = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12, "k": 1e3, "m": 1e6, "bn": 1e9, "b": 1e9}


def value_in_quote(value, quote: str) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return True
    nums = numbers_in(quote)
    for m in re.finditer(r"(\d[\d.,]*)\s*(thousand|million|billion|trillion|bn|[kmb])\b", quote, re.I):
        for n in numbers_in(m.group(1)):
            nums.add(n * SCALE[m.group(2).lower()])
    return any(abs(n - value) <= 1e-9 * max(1.0, abs(value)) for n in nums)


def check_fact(f: dict, where: str) -> list[str]:
    e = []
    for k in REQUIRED:
        if k not in f or f[k] in ("", None):
            e.append(f"{where}: missing {k}")
    if e:
        return e
    if not (f.get("claim") or f.get("claim_ar")):
        e.append(f"{where}: needs claim (English) or claim_ar")
    unknown = set(f) - set(REQUIRED) - set(OPTIONAL)
    if unknown:
        e.append(f"{where}: unknown keys {sorted(unknown)}")
    if not ID_RE.match(f["id"]):
        e.append(f"{where}: bad id format")
    if not str(f["source_url"]).startswith("https://"):
        e.append(f"{where}: source_url must be https")
    if f["source_type"] not in SOURCE_TYPES:
        e.append(f"{where}: source_type {f['source_type']!r} not in {sorted(SOURCE_TYPES)}")
    if f["confidence"] not in CONFIDENCE:
        e.append(f"{where}: confidence must be one of {sorted(CONFIDENCE)}")
    if not isinstance(f["accessed"], dt.date):
        e.append(f"{where}: accessed must be a TOML date")
    if len(f["quote"].split()) > MAX_QUOTE_WORDS:
        e.append(f"{where}: quote longer than {MAX_QUOTE_WORDS} words")
    if not value_in_quote(f["value"], f["quote"]) and not f.get("derived"):
        e.append(f"{where}: value {f['value']} not found in quote; fix it or explain in 'derived'")
    return e


FX_SOURCE = ("https://www.gov.uk/csv-preview/6b0d9b54c29db7468056c298/consular-exchange-rates-December-2026.csv", dt.date(2026, 12, 1))


@functools.cache
def _rate_facts() -> dict[str, dict]:
    """USD for one unit by currency, from the facts: "ref" = fx.*.ref, a peg or a central bank's rate, with the fact's id, "parallel" = the street price of a dollar where one was read."""
    out: dict[str, dict] = {"ref": {}, "parallel": {}}
    reg = load().facts
    euro = reg["fx.eurusd.ref"]["value"]
    for i, f in sorted(reg.items()):
        if re.fullmatch(r"fx\..+\.ref|[a-z]{2}\.fx\.usd\.(peg|(cbe\.)?[\d-]+)", i):
            one, _, per = f["unit"].partition(" per ")
            if one == "USD":
                out["ref"][per] = (f["value"], i)
            elif per in ("USD", "EUR"):
                out["ref"][one] = ((1 if per == "USD" else euro) / f["value"], i)
        elif m := re.fullmatch(r"([A-Z]{3}) per (?:(\d+) )?USD", f["unit"]) if ".fx.parallel." in i else None:
            out["parallel"][m[1]] = (int(m[2] or 1) / f["value"], i)        # sorted by id, so the newest date wins
    return out


def rate(code: str) -> tuple[float, str] | None:
    """USD for one unit and where it was read: the reference rate among the facts, else data/fx.csv."""
    if code == "USD":
        return 1.0, ""
    if code in _rate_facts()["ref"]:
        value, i = _rate_facts()["ref"][code]
        return value, "F:" + i
    usd = _consular(code)
    return (usd, FX_SOURCE[0]) if usd else None


def parallel(code: str) -> tuple[float, str] | None:
    """What a dollar bought on the street makes of one unit, where a fact holds that price."""
    got = _rate_facts()["parallel"].get(code)
    return (got[0], "F:" + got[1]) if got else None


def usd_per(code: str) -> float | None:
    """USD for one unit. For sums and sanity checks, never for settling. The official side only: see `parallel`."""
    got = rate(code)
    return got[0] if got else None


def _consular(code: str) -> float | None:
    """From data/fx.csv: the UK's consular rates of December 2026, rounded to about 1% by the publisher."""
    with open(ROOT / "data" / "fx.csv", encoding="utf-8") as fh:
        rates = dict(line.strip().split(",") for line in fh)
    return float(rates["USD"]) / float(rates[code]) if code in rates and code != "code" else None


def load(directory: Path = FACTS_DIR) -> Registry:
    reg = Registry()
    seen: dict[str, str] = {}
    for path in sorted(directory.glob("*.toml")):
        try:
            doc = tomllib.loads(path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            reg.errors.append(f"{path.name}: invalid TOML: {exc}")
            continue
        for i, f in enumerate(doc.get("fact", [])):
            where = f"{path.name}:{f.get('id', f'#{i}')}"
            errs = check_fact(f, where)
            reg.errors += errs
            fid = f.get("id")
            if fid in seen:
                reg.errors.append(f"{where}: duplicate id, also in {seen[fid]}")
            elif fid:
                seen[fid] = path.name
                reg.facts[fid] = {**f, "file": path.name}
        reg.gaps += [{**g, "file": path.name} for g in doc.get("gap", [])]
    return reg


def check_citations(reg: Registry, root: Path = ROOT) -> list[str]:
    """Every [F:id] in Markdown and every source = "F:id" in TOML must exist."""
    errors = []
    for path in sorted(root.rglob("*.md")):
        if ".git" in path.parts:
            continue
        for fid in CITE_RE.findall(path.read_text(encoding="utf-8")):
            if fid not in reg.facts and fid != "id":
                errors.append(f"{path.relative_to(root)}: cites unknown fact {fid}")
    for path in sorted((root / "data").rglob("*.toml")):
        for fid in re.findall(r'"F:([a-z0-9._-]+)"', path.read_text(encoding="utf-8")):
            if fid not in reg.facts:
                errors.append(f"{path.relative_to(root)}: cites unknown fact {fid}")
    return errors


def stale(reg: Registry, today: dt.date | None = None, days: int = STALE_DAYS) -> list[dict]:
    today = today or dt.date.today()
    return [f for f in reg.facts.values() if (today - f["accessed"]).days > days]
