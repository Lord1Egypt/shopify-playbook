"""Parcel numbers into the store. Wrong numbers reach real customers by mail, so every row is checked before anything is sent."""

from __future__ import annotations

import csv
import io
import re
import urllib.parse
from pathlib import Path

from .guard import Action, Guard, Refused, order_key

NUMBER = re.compile(r"[A-Za-z0-9][A-Za-z0-9 -]{5,38}[A-Za-z0-9]")
DATE = re.compile(r"(19|20)\d\d-?[01]\d-?[0-3]\d|[0-3]\d-?[01]\d-?(19|20)\d\d")
COLUMNS = ("order", "company", "number", "url")


def bare(number: str) -> str:
    return re.sub(r"[ -]", "", number or "").upper()


def table(path: Path, need: tuple[str, ...]) -> list[dict]:
    """A csv as people save it: comma, semicolon or tab, with or without a BOM, UTF-8 or UTF-16. Refused, with the file's name, when a column of `need` is missing."""
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        raise Refused(f"{path.name} is not UTF-8: save it again as \"CSV UTF-8\"") from None
    head = text.split("\n", 1)[0]
    rows = csv.DictReader(io.StringIO(text, newline=""), delimiter=max(",;\t", key=head.count))
    rows.fieldnames = [(x or "").strip().lower() for x in rows.fieldnames or []]
    if miss := set(need) - set(rows.fieldnames):
        raise Refused(f"{path.name}: the first line must hold the columns {','.join(need)}. Missing: {', '.join(sorted(miss))}")
    try:
        return list(rows)
    except csv.Error as exc:
        raise Refused(f"{path.name} is not a table: {exc}") from None


def ids(book: Path) -> set[str]:
    """The orders in state/processed.txt."""
    try:
        return set(book.read_text(encoding="utf-8").split()) if book.exists() else set()
    except (OSError, ValueError) as exc:
        raise Refused(f"state/{book.name} cannot be used: {exc}") from None


def line(book: Path, text: str) -> None:
    """One more line. A crash in the middle of the last one must not glue two of them together."""
    torn = book.exists() and book.stat().st_size and not book.read_bytes().endswith(b"\n")
    with open(book, "a", encoding="utf-8") as fh:
        fh.write("\n" * bool(torn) + text + "\n")


def read(path: Path) -> list[dict]:
    try:
        return table(path, COLUMNS[:3])
    except Refused as exc:
        raise SystemExit(str(exc)) from None


def clean(r: dict) -> dict:
    return {k: (r.get(k) or "").strip() if isinstance(r.get(k), str) else "" for k in COLUMNS}


def wrong(rows: list[dict], sent: dict[str, str] | None = None) -> dict[int, str]:
    """Row number (from 2, as a spreadsheet shows it) -> what is wrong with it. When two rows contradict each other nobody knows which is right: both stay out.
    sent: parcel number -> order of earlier runs."""
    out, rows = {}, [clean(r) for r in rows]
    orders, numbers = {}, {}
    for r in rows:
        orders.setdefault(order_key(r["order"]), set()).add(bare(r["number"]))
        numbers.setdefault(bare(r["number"]), set()).add(order_key(r["order"]))
    for n, r in enumerate(rows, 2):
        key, num = order_key(r["order"]), bare(r["number"])
        url = urllib.parse.urlsplit(r["url"]) if r["url"] else None
        if not key.isdigit() or len(key) < 9:
            out[n] = "no single order with this number in the store: write it as the store does (#1007), or the long digits of its Shopify id"
        elif not r["company"]:
            out[n] = "no company"
        elif re.search(r"E\+?\d+$", num) and "." in r["number"] or re.search(r"E\+\d+$", num):
            out[n] = f"'{r['number']}': the spreadsheet rounded it. Format the column as text and copy the numbers again"
        elif not NUMBER.fullmatch(r["number"]) or len(num) < 8 or not any(c.isdigit() for c in num):
            out[n] = f"'{r['number']}' does not look like a parcel number: 8 to 40 letters and digits"
        elif DATE.fullmatch(r["number"]):
            out[n] = f"'{r['number']}' is a date"
        elif num == key:
            out[n] = "the parcel number is the order id"
        elif url and (url.scheme != "https" or "." not in (url.hostname or "") or re.search(r"\s", r["url"])):
            out[n] = "url must be a whole https:// address without spaces"
        elif len(numbers[num]) > 1:
            out[n] = f"the same number stands for {len(numbers[num])} orders: two customers would follow one parcel. One parcel for both is entered by hand"
        elif (sent or {}).get(num, key) != key:
            out[n] = f"this number already went to the customer of order {sent[num]}"
        elif len(orders[key]) > 1:
            out[n] = "two different numbers for this order: split parcels are entered by hand"
    return out


def _long_id(shop, r: dict) -> dict:
    """#1007 -> the long id, when the store has exactly one such order. Anything unclear stays as it is and is refused below."""
    short = clean(r)["order"]
    if not re.fullmatch(r"#?[A-Za-z-]*\d{1,8}", short):
        return r
    try:
        o = shop.find_order(short)
    except Exception:       # no right to read customer data: the long id still works
        o = None
    return {**r, "order": o["id"].rsplit("/", 1)[-1]} if o else r


def upload(shop, guard: Guard, rows: list[dict], processed: Path, dry_run: bool = False) -> tuple[list[str], list[str]]:
    """(orders done, what was left out and why). Orders that have this very number already are passed over in silence."""
    rows = [_long_id(shop, r) for r in rows]
    book = processed.with_name("tracking_sent.csv")         # number,order of every parcel this tool wrote
    sent = dict(re.findall(r"(?m)^([^,\s]+),(\d+)\s*$", book.read_text(encoding="utf-8", errors="replace"))) if book.exists() else {}      # a damaged line only takes one comparison away: parcels go on
    bad, done, left, seen = wrong(rows, sent), [], [], set()
    known = ids(processed)

    def noted(key: str, gid: str) -> None:
        if not dry_run and not known & {key, gid}:
            line(processed, key)
            known.add(key)
    for n, r in enumerate(map(clean, rows), 2):
        if n in bad:
            left.append(f"line {n}: {bad[n]}")
            continue
        key = order_key(r["order"])
        if key in seen:
            continue
        seen.add(key)
        try:
            why, stop = _one(shop, guard, key, r, dry_run)
        except Exception as exc:        # a gateway error on one order is no reason to keep the others waiting
            left.append(f"line {n}: {exc!r:.200}. Look at the order in the admin before a second try")
            continue
        if why is None:
            done.append(key)
            if not dry_run:
                line(book, f"{bare(r['number'])},{key}")
        elif why:
            left.append(f"line {n}: {why}")
        if why in (None, ""):
            noted(key, f"gid://shopify/Order/{key}")
        if stop:
            break
    return done, left


def _one(shop, guard: Guard, key: str, r: dict, dry_run: bool) -> tuple[str | None, bool]:
    """(None = written, "" = was there already, else why not; whether to stop the whole run)."""
    gid = f"gid://shopify/Order/{key}"
    o = shop.to_ship(gid)
    if not o:
        return f"the store has no order {key}", False
    nodes = lambda x: [e["node"] for e in x["fulfillmentOrders"]["edges"]]      # noqa: E731
    has = lambda x: {bare(t["number"]) for f in x.get("fulfillments") or [] for t in f["trackingInfo"] if t.get("number")}       # noqa: E731
    left = [x for x in nodes(o) if x["status"] not in ("CLOSED", "CANCELLED")]
    company, number, url = r["company"], r["number"], r["url"] or None
    if bare(number) in has(o):
        return "", False
    if o["cancelledAt"] or o["displayFinancialStatus"] in ("REFUNDED", "VOIDED"):
        return f"{o['name']} was cancelled or refunded: stop the parcel", False
    if not left:
        return f"{o['name']} is shipped already with {', '.join(sorted(has(o))) or 'no number'}, the file says {number}: correct it in the admin, the customer gets a new mail", False
    if len(left) > 1:
        return f"{o['name']} is in {len(left)} parts: enter it by hand", False
    part = left[0]
    if not any(s["action"] == "CREATE_FULFILLMENT" for s in part["supportedActions"]) or not any(i["node"]["remainingQuantity"] for i in part["lineItems"]["edges"]):
        return f"{o['name']} is {part['status'].lower().replace('_', ' ')} and cannot be shipped now: look at it in the admin", False
    a = Action("upload_tracking", f"order:{key}", {"order": key, "company": company, "number": number}, 0, "the parcel is on its way", "correct the number in the admin; the mail is sent")

    def shipped() -> bool:
        again = shop.to_ship(gid)
        mine = next((x for x in nodes(again) if x["id"] == part["id"]), None)
        return bare(number) in has(again) and (mine is None or not any(i["node"]["remainingQuantity"] for i in mine["lineItems"]["edges"]))
    try:
        if dry_run:
            guard.check(a)
        else:
            guard.execute(a, lambda _: shop.fulfil(part["id"], company, number, url, True), shipped, dry_run=False)
    except Refused as exc:
        return str(exc), "read back" in str(exc)        # one mail went out and the store does not show it: no more until somebody looked
    return None, False
