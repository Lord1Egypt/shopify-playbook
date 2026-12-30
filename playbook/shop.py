"""A shop that lives on a marketplace or a local builder: its settlement or order file into money per item.

Column names: data/shop_columns.toml, each with its source, or a map the model writes from the header (templates/shop/map.toml).
Reads CSV with commas, semicolons or tabs, in UTF-8, UTF-16 or the Windows code pages for Turkish and Arabic. Buyers' names, phones and addresses are never read.

What is counted, in the file's own currency:
  kept        sales - refunds - commission - delivery - other fees. Where the file states the payout of a row, that number wins and `other fees` takes the difference.
  goods       units that stayed with buyers x goods cost, plus the share of units that came back unsellable (costs.csv: lost, percent)
  per_order   (kept - VAT - own delivery - goods - ads) / orders that are decided: delivered, returned, refused or cancelled. Open orders are left out.
Money without an item (parcel invoices, storage, penalties) is spread over the items by orders that were shipped, and shown on its own as well.
"""

from __future__ import annotations

import csv
import datetime as dt
import functools
import hashlib
import io
import json
import math
import re
import statistics
import tomllib
import unicodedata
from pathlib import Path

from . import ROOT

SUMS = {"commission", "delivery", "other", "refund", "ads"}
FIELDS = {"order", "item", "name", "day", "delivered", "paid_on", "status", "qty", "price", "unit_price", "net", "profit", "type", "detail", "amount", "debt", "credit", "revenue", "currency"} | SUMS
FEW = 30            # decided orders of one item: under it a loss may be chance
SHIPPED = ("delivered", "returned", "refused")
EXCEL = ("this is an Excel file, not CSV. Excel: File, Save as, \"CSV UTF-8 (Comma delimited)\". Google Sheets: File, Import, then File, Download, Comma-separated values. "
         "LibreOffice: Save as, Text CSV, UTF-8. One sheet at a time, formulas become their values")


class ShopError(ValueError):
    pass


@functools.cache
def maps() -> dict:
    return tomllib.loads((ROOT / "data" / "shop_columns.toml").read_text(encoding="utf-8"))


ARABIC = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي", "ـ": None})


def fold(text) -> str:
    """One spelling for "Sipariş No", "SIPARIS_NO" and "sipariş no."; "الإجمالي" and "الاجمالى"."""
    t = unicodedata.normalize("NFKC", str(text or "")).replace("İ", "i").replace("I", "i").casefold().replace("ı", "i").translate(ARABIC)
    t = "".join(c for c in unicodedata.normalize("NFD", t) if not unicodedata.combining(c))
    return "".join(c for c in t if c.isalnum())


# --- numbers and dates

def _digits(s) -> str:
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in str(s or ""))


def _bare(s) -> tuple[str, bool]:
    """The number without currency, spaces and percent sign, and whether it is negative: "-", "12,50-" and "(12,50)"."""
    t = unicodedata.normalize("NFKC", _digits(s)).replace("٫", ",").replace("٬", "." if "٫" in str(s) else "").replace("\u2212", "-").strip()
    minus = "-" in t or (t.startswith("(") and t.endswith(")"))
    return re.sub(r"[^\d.,]", "", t).strip(".,"), minus


def _sign(t: str) -> str:
    """The decimal sign this one number proves: "," or ".", or "" when it proves none ("1.234" may be either)."""
    dot, comma = t.count("."), t.count(",")
    if dot and comma:
        return "," if t.rfind(",") > t.rfind(".") else "."
    sep = "." if dot else "," if comma else ""
    if not sep:
        return ""
    if t.count(sep) > 1:
        return "," if sep == "." else "."
    head, tail = t.split(sep)
    return sep if len(tail) != 3 or len(head) > 3 or head in ("", "0") else ""


def number(s, decimal: str = "") -> float:
    """decimal: the sign the rest of the file proves. Without one, "1.234" is a thousand: money has seldom three decimals."""
    t, minus = _bare(s)
    if not t:
        return 0.0
    sep = _sign(t) or decimal
    if sep:
        t = t.replace("," if sep == "." else ".", "").replace(sep, ".")
    else:
        t = t.replace(",", "").replace(".", "")
    return -float(t) if minus else float(t)


MONTHS = {fold(n): i for i, names in enumerate((
    "jan january ocak oca يناير كانونالثاني", "feb february şubat şub فبراير شباط", "mar march mart مارس اذار", "apr april nisan nis ابريل نيسان", "may mayıs مايو ايار",
    "jun june haziran haz يونيو حزيران", "jul july temmuz tem يوليو تموز", "aug august ağustos ağu اغسطس اب", "sep sept september eylül eyl سبتمبر ايلول",
    "oct october ekim eki اكتوبر", "nov november kasım kas نوفمبر", "dec december aralık ara ديسمبر كانونالاول"), 1) for n in names.split()}


def date(s, month_first: bool = False) -> dt.date | None:
    t = _digits(s).strip()
    if not t:
        return None
    try:
        if re.fullmatch(r"\d{12,13}", t):
            return dt.datetime.fromtimestamp(int(t) / 1000, dt.timezone.utc).date()
        if re.fullmatch(r"[45]\d{4}([.,]\d+)?", t):         # Excel counts days from 1899-12-30
            return dt.date(1899, 12, 30) + dt.timedelta(days=int(t[:5]))
        if m := re.match(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", t):
            return dt.date(int(m[1]), int(m[2]), int(m[3]))
        if m := re.match(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})(?!\d)", t):
            a, b, y = int(m[1]), int(m[2]), int(m[3]) + (2000 if len(m[3]) == 2 else 0)
            return dt.date(y, a, b) if month_first else dt.date(y, b, a)
        if m := re.match(r"(\d{1,2})[\s-]+([^\W\d]+)\.?,?[\s-]+(\d{4})", t):
            return dt.date(int(m[3]), MONTHS[fold(m[2])], int(m[1]))
        if m := re.match(r"([^\W\d]+)\.?\s+(\d{1,2}),?\s+(\d{4})", t):
            return dt.date(int(m[3]), MONTHS[fold(m[1])], int(m[2]))
    except (ValueError, KeyError):
        pass
    return None


def _month_first(values) -> bool:
    """Day first, unless the file itself proves the other order: 12/25/2026."""
    pairs = [(int(m[1]), int(m[2])) for v in values if (m := re.match(r"\s*(\d{1,2})[-/.](\d{1,2})[-/.]\d{2,4}", _digits(v)))]
    return any(b > 12 for _, b in pairs) and not any(a > 12 for a, _ in pairs)


# --- the file and its columns

def _index(names: dict) -> dict[str, tuple[str, int]]:
    return {fold(h): (f, n) for f, hs in reversed(names.items()) for n, h in reversed(list(enumerate(hs)))}


def _heads(cells: list[str]) -> list[str]:
    return [fold(c) for c in cells]


def _known(cells: list[str], names: dict) -> int:
    ix = _index(names)
    return sum(fold(c) in ix or fold(re.sub(r"[(\[].*?[)\]]", "", c)) in ix for c in cells)


def table(path: str | Path, names: dict) -> tuple[list[str], list[list[str]]]:
    """Header and rows. names: every header that is known, to find the header row under title lines and the right code page."""
    raw = Path(path).read_bytes()
    if raw[:4] in (b"PK\x03\x04", b"\xd0\xcf\x11\xe0") or raw.lstrip()[:6].lower() in (b"<table", b"<html>"):
        raise ShopError(EXCEL)
    tries = ["utf-16"] if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ["utf-8-sig", "cp1254", "cp1256"]
    best = None
    for enc in tries:
        try:
            text = raw.decode(enc)
        except UnicodeDecodeError:
            continue
        for sep in ",;\t|":
            rows = [r for r in csv.reader(io.StringIO(text), delimiter=sep) if any(c.strip() for c in r)]
            for i, r in enumerate(rows[:20]):
                score = (_known(r, names), len(r) if sep in text else 0)
                if best is None or score > best[0]:
                    best = (score, [c.strip() for c in r], rows[i + 1:])
        if enc == "utf-8-sig":      # it decodes as UTF-8: nothing else will read it better
            break
    if best is None:
        raise ShopError("the file is empty or in an unknown encoding: save it as CSV UTF-8")
    return best[1], best[2]


def read_map(path: str | Path) -> dict:
    """templates/shop/map.toml, filled in."""
    m = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    cols = {k: [v] if isinstance(v, str) else v for k, v in (m.get("columns") or {}).items() if v}
    if bad := set(cols) - FIELDS:
        raise ShopError(f"{path}: unknown fields {sorted(bad)}. Fields: {', '.join(sorted(FIELDS))}")
    return {"title": "map written from the header", "basis": "own", "layout": "rows", **m, "columns": cols}


def choose_map(header: list[str], own: dict | None = None) -> tuple[str, dict]:
    if own:
        return str(own.get("platform") or "own"), {**own, "columns": {**(maps()["generic"]["columns"] if own["layout"] == "rows" else {}), **own["columns"]}}
    have = set(_heads(header))
    for key, m in maps()["platform"].items():
        if all(fold(h) in have for h in m["detect"]):
            return key, m
    return "generic", maps()["generic"]


def _place(header: list[str], names: dict) -> dict[str, list[int]]:
    """field -> column numbers, the wanted name first."""
    ix, out = _index(names), {}
    for n, h in enumerate(header):
        if hit := ix.get(fold(h)) or ix.get(fold(re.sub(r"[(\[].*?[)\]]", "", h))):
            out.setdefault(hit[0], []).append((hit[1], n))
    return {f: [n for _, n in sorted(v)] for f, v in out.items()}


def _word(text: str, words: dict[str, list[str]]) -> str | None:
    """The whole text is one of the words, else it holds one."""
    t = fold(text)
    return next((k for same in (True, False) for k, ws in words.items() if any(fold(w) == t if same else fold(w) in t for w in ws)), None) if t else None


def _kind(m: dict, text: str) -> str | None:
    """What a booking is. The platform's own words first, exactly; then the general ones."""
    own = {fold(w): k for k, ws in (m.get("kinds") or {}).items() for w in ws}
    return own.get(fold(text)) or _word(text, maps()["ledger_words"])


# --- counting

def _blank() -> dict:
    return {"name": "", "state": {}, "units": {}, "back": {}, "sales": 0.0, "refunds": 0.0, "commission": 0.0, "delivery": 0.0, "other": 0.0, "ads": 0.0}


RANK = {"open": 0, "cancelled": 1, "delivered": 2, "refused": 3, "returned": 4}


def _state(it: dict, order: str, state: str) -> None:
    if RANK[state] >= RANK.get(it["state"].get(order), -1):
        it["state"][order] = state


def read(path: str | Path, own: dict | None = None, decimal: str = "") -> dict:
    """The file as totals per item. Nothing about buyers leaves this function."""
    every = {f: [h for m in [own or {}, *maps()["platform"].values(), maps()["generic"]] for h in m.get("columns", {}).get(f, [])] for f in FIELDS}
    header, rows = table(path, every)
    key, m = choose_map(header, own)
    at = _place(header, m["columns"])
    ledger, notes = m["layout"] == "ledger", []
    money = ("amount",) if ledger and "amount" in at else ("debt", "credit") if ledger else ("price", "unit_price", "net", "profit")
    need = [] if any(f in at for f in ("item", "name")) else ["item or name"]
    need += [] if any(f in at for f in money) else [" or ".join(money)]
    if need:
        raise ShopError(f"cannot read this file: no column for {' and '.join(need)}. Its header: {' | '.join(header)}. Copy templates/shop/map.toml to state/shop_map.toml, write these names beside the fields, then add --map state/shop_map.toml")

    def cell(r: list[str], f: str) -> str:
        return next((r[n].strip() for n in at.get(f, []) if n < len(r) and r[n].strip()), "")
    cash = [n for f in ("price", "unit_price", "net", "profit", "amount", "debt", "credit", "revenue", *SUMS) for n in at.get(f, [])]
    proofs = [p for r in rows for n in cash if n < len(r) and (p := _sign(_bare(r[n])[0]))]
    sep = decimal or (max(set(proofs), key=proofs.count) if proofs else m.get("decimal", ""))
    if not decimal and len(set(proofs)) > 1:
        notes.append("numbers in this file use both 1.234,50 and 1,234.50: each was read by itself. Compare the total with the platform's page")
    if not sep and any(re.search(r"[.,]", _bare(r[n])[0]) for r in rows for n in cash if n < len(r)):
        notes.append("numbers like 1.234 were read as one thousand two hundred thirty-four. Wrong: add --decimal . or --decimal ,")
    num = lambda r, n: number(r[n], sep) if n < len(r) else 0.0        # noqa: E731
    val = lambda r, f: num(r, at[f][0]) if f in at else 0.0        # noqa: E731
    add = lambda r, f: sum(num(r, n) for n in at.get(f, []))        # noqa: E731
    days = {f: _month_first(r[n] for r in rows for n in at.get(f, []) if n < len(r)) for f in ("day", "delivered", "paid_on")}
    us = any(days.values())
    if us:
        notes.append("dates in this file have the month first")
    when = lambda r, f: next((d for n in at.get(f, []) if n < len(r) and (d := date(r[n], us))), None)        # noqa: E731

    # Fees may stand there with or without a minus. Rows that are sales say which: a fee lowers the payout.
    flip = {}
    for f in SUMS:
        seen = [x for r in rows if (x := add(r, f)) and (not at.get("price") or val(r, "price") > 0)]
        flip[f] = -1 if sum(x < 0 for x in seen) * 2 > len(seen) else 1
    signed = not ledger or "amount" not in at or any(val(r, "amount") < 0 for r in rows)
    if not signed:
        notes.append("no amount in this file is negative: fees and returns were taken off by their type")

    items: dict[str, dict] = {}
    loose: list[tuple[str, str, float]] = []        # (order, kind, money in the seller's eyes) of rows without an item
    unknown: dict[str, int] = {}
    seen_days, waits, dues, coins, profit_file = [], [], {}, set(), "profit" in at and "net" not in at and "price" not in at and "unit_price" not in at
    last_paid = {when(r, "paid_on") for r in rows} - {None}
    whole = last_paid.pop() if len(last_paid) == 1 and sum(bool(when(r, "paid_on")) for r in rows) == 1 else None        # Amazon writes the transfer once, on the first line
    for n, r in enumerate(rows):
        code, title = cell(r, "item"), cell(r, "name")
        ident, order = code or ("" if ledger and "item" in at else title), cell(r, "order") or f"row {n + 1}"
        if fold(ident) in ("total", "toplam", "الاجمالي", "اجمالي", "geneltoplam", "grandtotal"):
            continue
        if c := cell(r, "currency"):
            coins.add(c.upper())
        day, there, paid = when(r, "day"), when(r, "delivered"), when(r, "paid_on") or whole
        qty = abs(val(r, "qty")) or 1.0
        it = items.setdefault(ident, _blank()) if ident else _blank()
        it["name"] = it["name"] or title
        kind = _kind(m, cell(r, "detail" if "detail" in at else "type")) if ledger or "kinds" in m else None
        if kind == "payout":
            if ident and not any((it["state"], it["sales"], it["other"])):
                items.pop(ident, None)
            continue
        if day or there:
            seen_days.append(day or there)
        got = 0.0           # what this row pays the seller
        if ledger:
            if "amount" in at:
                got = val(r, "amount")
                gross = got
            else:
                gross = val(r, "credit") - val(r, "debt")
                got = math.copysign(abs(val(r, "revenue")), gross) if val(r, "revenue") and gross else gross
            if not gross:
                continue
            back = _word(cell(r, "type"), {"returned": maps()["words"]["returned"]}) if "detail" in at else None
            if kind is None:
                kind = "other"
                unknown[cell(r, "detail") or cell(r, "type") or "(empty)"] = unknown.get(cell(r, "detail") or cell(r, "type") or "(empty)", 0) + 1
            if not signed and kind not in ("sale", "sale_extra"):
                got = gross = -abs(got)
            if kind == "sale" and (back or gross < 0):
                kind = "refund"
            if not ident:
                loose.append((order, kind, got))
                continue
            if kind in ("sale", "sale_extra", "refund"):
                it["refunds" if kind == "refund" or back else "sales"] += -gross if kind == "refund" or back else gross
                it["commission"] += gross - got
                if kind == "sale":
                    _state(it, order, "delivered")
                    it["units"][order] = it["units"].get(order, 0) + qty
                elif kind == "refund" and gross < 0:
                    _state(it, order, "returned")
                    it["back"][order] = it["back"].get(order, 0) + qty
            else:
                it[kind] -= got
        else:
            price = val(r, "price") or val(r, "unit_price") * qty
            net = val(r, "net") if "net" in at else None
            said = cell(r, "status")
            state = _word(said, maps()["words"]) if said else None
            if said and not state:
                unknown[said] = unknown.get(said, 0) + 1
                state = "open"
            if not said:        # a statement without a status lists what was sold, and what came back with a minus
                state = "delivered" if price > 0 or (profit_file and val(r, "profit") > 0) else "returned" if price < 0 else None
            fee = {f: flip[f] * add(r, f) for f in SUMS}
            if not ident:
                loose.append((order, "other", net if net is not None else price - sum(fee.values())))
                continue
            if state in (None, "open") and not (state == "open" and net):
                if state == "open":
                    _state(it, order, "open")
                elif net is not None or any(fee.values()):
                    it["other"] -= net if net is not None else -sum(fee.values())
                continue
            _state(it, order, state)
            if profit_file:
                it["sales"] += val(r, "profit") if state != "cancelled" else 0.0
                it["units"][order] = it["units"].get(order, 0) + qty
                if state in ("returned", "refused", "cancelled"):
                    it["back"][order] = it["units"][order]
                continue
            sold = price if state in ("delivered", "returned") else 0.0
            if price > 0 or state in ("refused", "cancelled"):
                it["units"][order] = it["units"].get(order, 0) + qty
            if state != "delivered":
                it["back"][order] = it["back"].get(order, 0) + qty
            it["sales"] += max(sold, 0.0)
            refund = max(-sold, 0.0) if price < 0 else sold if state == "returned" else abs(fee["refund"])
            it["refunds"] += refund
            keep = state == "delivered" or net is not None      # a commission on an order that came back is given back: with no payout column nobody can tell otherwise
            took = {"commission": fee["commission"] if keep else 0.0, "delivery": fee["delivery"] if state != "cancelled" or net is not None else 0.0, "other": fee["other"]}
            if net is not None and state != "open":
                took["other"] = max(sold, 0.0) - refund - took["commission"] - took["delivery"] - net
            for f, x in took.items():
                it[f] += x
            it["ads"] += fee["ads"]
            got = net if net is not None else max(sold, 0.0) - refund - sum(took.values())
        if paid:
            if got > 0 and (there or day):
                waits.append((paid - (there or day)).days)
            dues[paid] = dues.get(paid, 0.0) + got
    if len(coins) > 1:
        raise ShopError(f"more than one currency in the file ({', '.join(sorted(coins))}): export one at a time")

    # money that names an order but no item goes to that order's items, the rest is spread
    owner: dict[str, list[dict]] = {}
    for it in items.values():
        for o in it["state"]:
            owner.setdefault(o, []).append(it)
    spread: dict[str, float] = {}
    field = {"commission": "commission", "delivery": "delivery", "ads": "ads"}
    for order, kind, x in loose:
        f = field.get(kind, "other")
        if mine := owner.get(order):
            for it in mine:
                it[f] -= x / len(mine)
        else:
            spread[f] = spread.get(f, 0.0) - x
    if unknown:
        what = ", ".join(f"{k} ({n})" for k, n in sorted(unknown.items(), key=lambda x: -x[1])[:8])
        notes.append(f"unknown types counted as other fees: {what}" if ledger else f"unknown statuses counted as open: {what}. Rename them in the file, or add the words to [words] in data/shop_columns.toml")
    share = {o: len(v) for o, v in owner.items()}
    used = {n for v in at.values() for n in v}
    return {"platform": key, "map": m, "columns": {f: [header[n] for n in v] for f, v in at.items()}, "not_used": [h for n, h in enumerate(header) if n not in used and h], "currency": next(iter(coins), None),
            "items": items, "spread": spread, "items_in_order": share, "from": min(seen_days, default=None), "to": max(seen_days, default=None), "waits": waits, "dues": dues, "notes": notes,
            "profit_only": profit_file, "has_delivery": "delivery" in at or "net" in at or any(it["delivery"] for it in items.values()) or bool(spread.get("delivery")), "sha": hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]}


def read_costs(path: str | Path, decimal: str = "") -> dict[str, dict]:
    """item, goods (one unit, ready to go out), delivery (an order that goes out, if the file does not hold it), refused (extra for a parcel that comes back), lost (percent of returned units that cannot be sold), ads (all of the period)."""
    names = maps()["costs"]["columns"]
    header, rows = table(path, names)
    at = _place(header, names)
    if "item" not in at or "goods" not in at:
        raise ShopError(f"{path}: needs the columns item and goods. Example: templates/shop/costs.csv")
    cells = [r[n] for r in rows for f, v in at.items() if f != "item" for n in v[:1] if n < len(r)]
    proofs = [p for c in cells if (p := _sign(_bare(c)[0]))]
    sep = decimal or (max(set(proofs), key=proofs.count) if proofs else "")
    out = {}
    for r in rows:
        get = lambda f, r=r: r[at[f][0]].strip() if f in at and at[f][0] < len(r) else ""       # noqa: E731
        if get("item"):
            out[fold(get("item"))] = {f: number(get(f), sep) if get(f) else None for f in ("goods", "delivery", "refused", "lost", "ads")}
    return out


def _r(x):
    return None if x is None else round(x, 2) + 0.0


def report(path: str | Path, costs: str | Path | None = None, own: dict | None = None, vat: float = 0.0, decimal: str = "", last: dict | None = None, today: dt.date | None = None) -> dict:
    """vat: percent, only for an owner who is registered and hands it over. last: what an earlier run kept (`keep`)."""
    f, cost = read(path, own, decimal), read_costs(costs, decimal) if costs else {}
    rate, today, notes = vat / (100 + vat), today or dt.date.today(), list(f["notes"])
    shipped = {k: sum(s in SHIPPED for s in it["state"].values()) for k, it in f["items"].items()}
    all_shipped = sum(shipped.values())
    out, missing = [], []
    for k, it in f["items"].items():
        c = cost.get(fold(k)) or cost.get(fold(it["name"])) or {}
        n = {s: sum(x == s for x in it["state"].values()) for s in RANK}
        fresh = {o for o in it["state"] if o in it["units"] or it["state"][o] in ("open", "cancelled", "refused")}
        part = {x: v * shipped[k] / all_shipped if all_shipped else 0.0 for x, v in f["spread"].items()}
        fees = {x: it[x] + part.get(x, 0.0) for x in ("commission", "delivery", "other")}
        kept = it["sales"] - it["refunds"] - sum(fees.values())
        sent = [o for o, s in it["state"].items() if s in SHIPPED and o in fresh]
        own_delivery = sum((c.get("delivery") or 0.0) / f["items_in_order"].get(o, 1) for o in sent) + sum((c.get("refused") or 0.0) / f["items_in_order"].get(o, 1) for o, s in it["state"].items() if s in ("refused", "returned"))
        due_vat = (it["sales"] - it["refunds"]) * rate - (sum(fees.values()) * rate if f["map"].get("fees_vat_included") else 0.0)
        back = sum(it["back"].values())
        stay = sum(it["units"].values()) - back
        goods = 0.0 if f["profit_only"] else None if c.get("goods") is None else c["goods"] * (stay + back * (c.get("lost") or 0.0) / 100)
        ads = it["ads"] + part.get("ads", 0.0) + (c.get("ads") or 0.0)
        decided = sum(it["state"][o] != "open" for o in fresh)
        if goods is None and it["state"]:
            missing.append(k)
        before = kept - due_vat - own_delivery
        total = None if goods is None else before - goods - ads
        bought = {o for o in fresh if it["state"][o] in ("delivered", "returned")}
        units, came = sum(x for o, x in it["units"].items() if o in bought), sum(x for o, x in it["back"].items() if o in bought)
        row = {"item": k, "name": it["name"] if it["name"] != k else "", "orders": len(fresh), "delivered": n["delivered"], "returned": n["returned"], "refused": n["refused"], "cancelled": n["cancelled"], "open": n["open"],
               "sales": _r(it["sales"]), "refunds": _r(it["refunds"]), **{x: _r(v) for x, v in fees.items()}, "kept": _r(kept), "vat": _r(due_vat), "own_delivery": _r(own_delivery), "goods": _r(goods), "ads": _r(ads), "result": _r(total),
               "per_order": _r(total / decided) if total is not None and decided else None, "most_an_order_may_cost_in_ads": _r((before - goods) / decided) if goods is not None and decided else None,
               "ads_per_order": _r(ads / decided) if decided else None, "decided": decided, "bought": len(bought)}
        if total is not None and total < 0 and units > came and it["sales"]:
            cut = min(max(it["commission"], 0.0) / it["sales"] + rate, 0.9)
            row["average_price"], row["price_for_zero"] = _r(it["sales"] / units), _r(it["sales"] / units - total / (units - came) / (1 - cut))
        if decided < FEW:
            row["sure"] = f"no: {decided} decided orders"
        out.append(row)
    out.sort(key=lambda x: (0, x["result"]) if x["result"] is not None and x["result"] < 0 else (1, 0) if x["result"] is None else (2, -x["result"]))
    whole = lambda x: None if any(i[x] is None for i in out if i["orders"] or x != "goods") and x in ("goods", "result") else _r(sum(i[x] or 0.0 for i in out))       # noqa: E731
    total = {x: whole(x) for x in ("sales", "refunds", "commission", "delivery", "other", "kept", "vat", "own_delivery", "goods", "ads", "result")}
    count = {x: sum(i[x] for i in out) for x in ("orders", "delivered", "returned", "refused", "cancelled", "open", "decided", "bought")}
    total["per_order"] = _r(total["result"] / count["decided"]) if total["result"] is not None and count["decided"] else None
    m = f["map"]
    if m["basis"] != "page":
        notes.append("no public page shows the columns of this file: check `columns` against the header, and `kept` against the platform's own total, once")
    if m.get("note"):
        notes.append(m["note"])
    gave_delivery = any(c.get("delivery") for c in cost.values())
    if not f["has_delivery"] and not gave_delivery and not f["profit_only"]:
        notes.append("no parcel cost in this file: put it into costs.csv, column delivery, or every result is too good")
    if "net" in f["columns"] and "other" not in f["columns"] and total["sales"] and abs(total["other"]) > 0.03 * total["sales"]:
        notes.append(f"the payout column and the fee columns differ by {total['other']:.2f}: a fee has no column in the map. It stands under other")
    if f["profit_only"]:
        notes.append("this file holds only the owner's profit per order: goods and delivery are taken to be off already")
    if f["spread"]:
        notes.append("without an item, spread over the shipped orders: " + ", ".join(f"{k} {_r(v)}" for k, v in f["spread"].items()))
    if vat:
        notes.append(f"VAT {vat:g}% taken out of the sales" + ("" if m.get("fees_vat_included") else ". The VAT inside fees is not taken back here: the invoices of the platform carry it") + ". Goods cost has to be without VAT")
    res = {"platform": f["platform"], "map": {"title": m["title"], "basis": m["basis"], **({"source": m["source"]} if m.get("source") else {})}, "columns": f["columns"], "not_used": f["not_used"], "currency": f["currency"],
           "period": [str(f["from"]), str(f["to"])] if f["from"] else None, "counts": count, "total": total, "items": out}
    res["payout"] = _payout(f, today)
    if last and last.get("sha") != f["sha"]:
        res["changed"] = _changed(last, res)
    elif last:
        notes.append("the same file as last time")
    res["next"] = _next(res, missing, f, bool(costs), gave_delivery)
    if count["bought"] and not f["profit_only"]:
        cod = f["platform"] == "easyorders" or bool(count["refused"])
        res["calibrate"] = (f"python3 -m playbook calibrate {m.get('market', '<market>')} {'cod_stock' if cod else 'marketplace_local'} --fx <USD for one {f['currency'] or 'unit'}> --goods <USD an order> --counts placed={count['decided']},"
                            f"delivered={count['bought']},average={_r(total['sales'] / count['bought'])},ads={total['ads']:.2f},refunded={total['refunds']:.2f}" + ("" if cod else ",prepaid=all"))
    return {**res, "notes": notes, "sha": f["sha"]}


def _payout(f: dict, today: dt.date) -> dict:
    out = {}
    if f["waits"]:
        out["days_to_payout"] = statistics.median(f["waits"])
        out["counted_from"] = (f["columns"].get("delivered") or f["columns"].get("day") or [""])[0]
    if due := {d: x for d, x in f["dues"].items() if d > today}:
        out |= {"still_to_come": _r(sum(due.values())), "next": str(min(due)), "last": str(max(due))}
    if not f["waits"]:
        ref = f["map"].get("payout_fact")
        if ref:
            from . import facts
            x = facts.load().facts.get(ref) or {}
            out["days_to_payout"] = f"not in the file. {x.get('value')} {x.get('unit') if x.get('unit') != 'text' else ''}".strip() + f" [F:{ref}]"
        else:
            out["days_to_payout"] = "not in the file: add a column paid on, or read it in the platform's payout page"
    return out


def keep(res: dict) -> dict:
    """What the next run compares with: sums per item, no orders, no buyers."""
    return {"sha": res["sha"], "period": res["period"], "total": res["total"], "counts": res["counts"], "items": {i["item"]: {k: i[k] for k in ("orders", "returned", "refused", "decided", "kept", "per_order")} for i in res["items"]}}


def _changed(last: dict, now: dict) -> dict:
    old, new = last["items"], {i["item"]: i for i in now["items"]}
    rate = lambda x: round(100 * (x["returned"] + x["refused"]) / x["decided"], 1) if x["decided"] else None       # noqa: E731
    each = lambda x: _r(x["kept"] / x["decided"]) if x["decided"] else None       # noqa: E731
    items = []
    for k in new:
        if k in old:
            a, b = old[k], new[k]
            row = {"orders": [a["orders"], b["orders"]], "came_back_percent": [rate(a), rate(b)], "kept_per_order": [each(a), each(b)], "per_order": [a["per_order"], b["per_order"]]}
            if row := {x: v for x, v in row.items() if v[0] != v[1]}:
                items.append({"item": k, **row, **({"now_under_zero": True} if (a["per_order"] or 0) >= 0 > (b["per_order"] or 0) and a["per_order"] is not None else {})})
    items.sort(key=lambda x: not x.get("now_under_zero"))
    out = {"before": last["period"], "result": [last["total"]["result"], now["total"]["result"]], "orders": [last["counts"]["orders"], now["counts"]["orders"]], "items": items,
           "new_items": [k for k in new if k not in old], "not_there_any_more": [k for k in old if k not in new]}
    if last["period"] and now["period"] and now["period"][0] <= last["period"][1]:
        out["overlap"] = "the two files share days: compare per order, not sums"
    return out


def _next(res: dict, missing: list[str], f: dict, had_costs: bool, gave_delivery: bool) -> dict:
    """The first thing that is true, in the order of rb.next: numbers first, then losses, then the ads, then the gate."""
    items, c = res["items"], res["counts"]
    under = [i for i in items if i["result"] is not None and i["result"] < 0]
    if missing:
        return {"code": "costs", "items": missing[:10], "do": f"write the goods cost of these items into {'the costs file' if had_costs else 'state/shop_costs.csv (templates/shop/costs.csv)'} and run again with --costs: without it nobody knows what an order leaves"}
    if not f["has_delivery"] and not gave_delivery and not f["profit_only"]:
        return {"code": "delivery", "items": [], "do": "write the parcel cost per order into costs.csv, column delivery, and for cash on delivery the cost of a refused parcel, column refused"}
    if sure := [i for i in under if i["decided"] >= FEW or i["most_an_order_may_cost_in_ads"] is not None and i["most_an_order_may_cost_in_ads"] < 0]:      # enough orders, or it loses before one ad is paid
        return {"code": "under_zero", "items": [i["item"] for i in sure], "do": "end the ads of these items now (needs nobody's yes). Then ask the owner: the price in price_for_zero, if the lowest offer beside it allows that, or stock to 0. `floor <market> marketplace_local` for the goods share; rb.local-listing, rb.kill"}
    if c["decided"] >= FEW and (c["returned"] + c["refused"]) / c["decided"] > 0.25:
        return {"code": "back", "items": [i["item"] for i in items if i["decided"] and (i["returned"] + i["refused"]) / i["decided"] > 0.25], "do": "more than a quarter comes back: confirm orders before shipping (rb.cod), check photos, size and description. No more ads until it falls"}
    if c["decided"] < 100:
        return {"code": "few", "items": [], "do": "under 100 decided orders everything here is a first guess: run it again with next week's file, change one thing at a time (rb.local-listing step 6 and 9)"}
    if strong := [i for i in items if i["ads_per_order"] and i["ads_per_order"] <= 0.7 * i["most_an_order_may_cost_in_ads"] and i["decided"] >= FEW]:
        return {"code": "raise", "items": [i["item"] for i in strong], "do": "ads cost 70% of break-even or less: ask the owner for 30% more budget on these (rb.scale), first row of rb.next. Look again after 2 to 4 weeks"}
    return {"code": "gate", "items": [], "do": "above zero. Close the month (rb.month-close) with wages, rent and tax; after three closed months above zero take the first line that is true in rb.next step 2"}


OWNER = {
    "en": {"all": "{n} orders: {d} delivered, {b} came back or were refused, {o} still open. After fees, returns and delivery {kept} {cur} are left{res}.", "res": ", after goods and ads {x} {cur}", "under": "These lose money: {what}.", "one": "{i} ({x} an order)",
           "price": "{i} needs a price of about {p}", "due": "Still to come from the platform: {x} {cur}, the last on {d}.", "changed": "Last file: {a} {cur}, this one: {b} {cur}.",
           "costs": "Please tell me what one piece costs you, ready to ship: {items}.", "delivery": "Please tell me what you pay for one parcel, and for one that comes back.", "under_zero": "I stop their ads where I can. You decide: raise the price, or stop selling them.",
           "back": "Too many parcels come back. We confirm orders before shipping and add no ads until that falls.", "few": "Still too few orders to be sure. I look again with next week's file.", "raise": "The ads of {items} pay well. Do you want to give them 30% more?", "gate": "All items are above zero. Next: close the month with wages, rent and tax."},
    "ar": {"all": "{n} طلب: {d} اتسلموا، {b} رجعوا أو اترفضوا، {o} لسه مفتوحين. بعد العمولة والمرتجع والشحن فاضل {kept} {cur}{res}.", "res": "، وبعد البضاعة والإعلانات {x} {cur}", "under": "دول بيخسروا: {what}.", "one": "{i} ({x} في الطلب)",
           "price": "{i} محتاج سعر حوالي {p}", "due": "لسه جاي من المنصة: {x} {cur}، وآخر تحويل يوم {d}.", "changed": "الملف اللي فات: {a} {cur}، وده: {b} {cur}.",
           "costs": "محتاج أعرف القطعة بتقف عليك بكام وهي جاهزة للشحن: {items}.", "delivery": "محتاج أعرف بتدفع كام على الشحنة، وكام على اللي بترجع.", "under_zero": "هوقف إعلاناتهم في الأماكن اللي أقدر عليها. القرار ليك: نرفع السعر أو نوقف بيعهم.",
           "back": "الشحنات اللي بترجع كتير. هنأكد الطلبات قبل الشحن، ومفيش إعلانات زيادة لحد ما الرقم ده ينزل.", "few": "الطلبات لسه قليلة ومتأكدش حاجة. هبص تاني على ملف الأسبوع الجاي.", "raise": "إعلانات {items} بتكسب كويس. تحب نزودلها 30%؟", "gate": "كل المنتجات فوق الصفر. الخطوة الجاية: نقفل الشهر بالمرتبات والإيجار والضريبة."},
    "de": {"all": "{n} Bestellungen: {d} zugestellt, {b} zurückgekommen oder verweigert, {o} noch offen. Nach Gebühren, Rückgaben und Versand bleiben {kept} {cur}{res}.", "res": ", nach Ware und Werbung {x} {cur}", "under": "Diese machen Verlust: {what}.", "one": "{i} ({x} je Bestellung)",
           "price": "{i} braucht einen Preis von etwa {p}", "due": "Von der Plattform kommen noch {x} {cur}, das letzte Geld am {d}.", "changed": "Letzte Datei: {a} {cur}, diese: {b} {cur}.",
           "costs": "Bitte sagen Sie mir, was ein Stück versandfertig kostet: {items}.", "delivery": "Bitte sagen Sie mir, was ein Paket kostet und was eines kostet, das zurückkommt.", "under_zero": "Ihre Anzeigen stoppe ich, wo ich kann. Sie entscheiden: Preis erhöhen oder nicht mehr verkaufen.",
           "back": "Zu viele Pakete kommen zurück. Wir bestätigen Bestellungen vor dem Versand und erhöhen keine Werbung, bis das sinkt.", "few": "Noch zu wenige Bestellungen für ein sicheres Urteil. Ich prüfe es mit der Datei der nächsten Woche.", "raise": "Die Anzeigen für {items} lohnen sich. Wollen Sie 30% mehr dafür freigeben?", "gate": "Alle Artikel liegen über null. Als Nächstes: den Monat mit Löhnen, Miete und Steuer abschließen."},
    "tr": {"all": "{n} sipariş: {d} teslim edildi, {b} iade veya teslim alınmadı, {o} hâlâ açık. Komisyon, iade ve kargodan sonra {kept} {cur} kalıyor{res}.", "res": ", ürün ve reklamdan sonra {x} {cur}", "under": "Bunlar zarar ettiriyor: {what}.", "one": "{i} (sipariş başına {x})",
           "price": "{i} için fiyat yaklaşık {p} olmalı", "due": "Platformdan gelecek: {x} {cur}, son ödeme {d}.", "changed": "Önceki dosya: {a} {cur}, bu dosya: {b} {cur}.",
           "costs": "Bir adedin gönderime hazır maliyetini yazar mısınız: {items}.", "delivery": "Bir kargoya ve geri dönen bir kargoya ne ödediğinizi yazar mısınız?", "under_zero": "Reklamlarını yapabildiğim yerde durduruyorum. Karar sizin: fiyatı artırmak ya da satışı bırakmak.",
           "back": "Çok fazla kargo geri dönüyor. Siparişleri göndermeden önce teyit ediyoruz; bu azalana kadar reklam artmaz.", "few": "Emin olmak için sipariş sayısı az. Gelecek haftanın dosyasıyla yeniden bakacağım.", "raise": "{items} reklamları iyi kazandırıyor. Bütçeyi %30 artıralım mı?", "gate": "Bütün ürünler sıfırın üstünde. Sırada ay kapanışı var: maaş, kira ve vergi."},
}


def owner_text(res: dict, lang: str = "en") -> str:
    """Four to six short lines for the owner. Every number is in the file's currency."""
    w, c, t, cur = OWNER.get(lang) or OWNER.get(lang.split("-")[0], OWNER["en"]), res["counts"], res["total"], res["currency"] or ""

    def m(x: float) -> str:
        s = f"{x:,.2f}"
        return s if lang[:2] in ("en", "ar") else s.translate(str.maketrans(",.", ".,"))
    called = {i["item"]: i["name"] or i["item"] for i in res["items"]}
    wanted = ("، " if lang.startswith("ar") else ", ").join(called.get(i, i) for i in res["next"]["items"][:5])
    out = [w["all"].format(n=c["orders"], d=c["delivered"], b=c["returned"] + c["refused"], o=c["open"], kept=m(t["kept"]), cur=cur, res=w["res"].format(x=m(t["result"]), cur=cur) if t["result"] is not None else "")]
    if under := [i for i in res["items"] if i["result"] is not None and i["result"] < 0]:
        out.append(w["under"].format(what="; ".join(w["one"].format(i=called[i["item"]], x=m(i["per_order"] or 0.0)) for i in under[:5])))
        if dear := [w["price"].format(i=called[i["item"]], p=m(i["price_for_zero"])) for i in under[:5] if "price_for_zero" in i]:
            out.append("; ".join(dear) + ".")
    if res.get("changed") and None not in res["changed"]["result"]:
        out.append(w["changed"].format(a=m(res["changed"]["result"][0]), b=m(res["changed"]["result"][1]), cur=cur))
    if "still_to_come" in res["payout"]:
        d = res["payout"]["last"]
        out.append(w["due"].format(x=m(res["payout"]["still_to_come"]), cur=cur, d=".".join(reversed(d.split("-"))) if lang in ("de", "tr") else d))
    out.append(w[res["next"]["code"]].format(items=wanted))
    return re.sub(r" +(?=[.,،)]|$)", "", "\n".join(out), flags=re.M)


def main(path, costs=None, map_=None, vat=0.0, decimal="", dry=False, state: Path | None = None, today=None) -> dict:
    """One run: read, compare with the last file of this platform, and remember this one unless `dry`."""
    if not 0 <= vat < 50:
        raise ShopError("--vat is a percent, for example 20")
    own = read_map(map_) if map_ else None
    folder = (state or ROOT / "state") / "shop"
    first = report(path, costs, own, vat, decimal, today=today)
    file = folder / f"{re.sub(r'[^a-z0-9_-]', '_', first['platform'].lower())}.json"
    try:
        old = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
    except ValueError:
        old = {}
    # The same file again compares with the one before it, so a second look shows the same change.
    last = old.get("before") if old.get("now", {}).get("sha") == first["sha"] else old.get("now")
    res = report(path, costs, own, vat, decimal, last, today) if last else first
    if not dry:
        folder.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps({"now": keep(res), "before": last}, ensure_ascii=False, indent=1), encoding="utf-8")
    return res
