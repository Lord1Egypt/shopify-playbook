"""Parcel numbers into the store. Wrong numbers reach real customers by mail, so every row is checked before anything is sent."""

from __future__ import annotations

import re
from pathlib import Path

from .guard import Action, Guard, Refused, order_key

NUMBER = re.compile(r"[A-Za-z0-9][A-Za-z0-9 -]{5,38}[A-Za-z0-9]")


def wrong(rows: list[dict]) -> dict[int, str]:
    """Row number (from 2, as a spreadsheet shows it) -> what is wrong with it."""
    out, orders, numbers = {}, {}, {}
    for n, r in enumerate(rows, 2):
        r = {k: (v or "").strip() for k, v in r.items() if isinstance(k, str) and not isinstance(v, list)}
        key, num = order_key(r.get("order", "")), re.sub(r"[ -]", "", r.get("number", "")).upper()
        if not key.isdigit() or len(key) < 9:
            out[n] = "order must be the long digits of the Shopify order id, not the #1001 name"
        elif not r.get("company"):
            out[n] = "no company"
        elif not NUMBER.fullmatch(r.get("number", "")) or not any(c.isdigit() for c in num) or re.search(r"E\+\d+$", num):
            out[n] = f"'{r.get('number', '')}' does not look like a parcel number (a spreadsheet may have rounded it: format the column as text)"
        elif r.get("url") and not r["url"].startswith("https://"):
            out[n] = "url must start with https://"
        elif num in numbers and numbers[num] != key:
            out[n] = f"the same number stands for order {numbers[num]}: two customers would follow one parcel"
        elif key in orders and orders[key] != num:
            out[n] = "a second number for this order: split parcels are entered by hand"
        orders.setdefault(key, num)
        numbers.setdefault(num, key)
    return out


def upload(shop, guard: Guard, rows: list[dict], processed: Path, dry_run: bool = False) -> tuple[list[str], list[str]]:
    """(orders done, what was left out and why). Orders that have their number already are passed over in silence."""
    bad, done, left, seen = wrong(rows), [], [], set()
    known = set(processed.read_text(encoding="utf-8").split()) if processed.exists() else set()
    for n, r in enumerate(rows, 2):
        if n in bad:
            left.append(f"line {n}: {bad[n]}")
            continue
        key = order_key(r["order"])
        if key in seen:
            continue
        seen.add(key)
        gid = f"gid://shopify/Order/{key}"
        o = shop.to_ship(gid)
        if not o:
            left.append(f"line {n}: the store has no order {key}")
            continue
        parts = [e["node"] for e in o["fulfillmentOrders"]["edges"]]
        open_ = [x for x in parts if any(s["action"] == "CREATE_FULFILLMENT" for s in x["supportedActions"]) and any(i["node"]["remainingQuantity"] for i in x["lineItems"]["edges"])]
        if not open_:
            if o["cancelledAt"] or any(x["status"] not in ("CLOSED", "CANCELLED") for x in parts):
                left.append(f"line {n}: {o['name']} cannot be shipped (cancelled, on hold or waiting): look at it in the admin")
            continue
        if o["cancelledAt"] or o["displayFinancialStatus"] in ("REFUNDED", "VOIDED"):
            left.append(f"line {n}: {o['name']} was cancelled or refunded: stop the parcel")
            continue
        if len(open_) > 1:
            left.append(f"line {n}: {o['name']} ships from {len(open_)} places: enter it by hand")
            continue
        company, number, url = r["company"].strip(), r["number"].strip(), (r.get("url") or "").strip() or None

        def left_over(gid=gid) -> bool:
            again = shop.to_ship(gid)
            return not any(i["node"]["remainingQuantity"] for e in again["fulfillmentOrders"]["edges"] for i in e["node"]["lineItems"]["edges"])
        try:
            guard.execute(Action("upload_tracking", f"order:{key}", {"order": key, "company": company, "number": number}, 0, "the parcel is on its way", "correct the number in the admin; the mail is sent"),
                          lambda _, f=open_[0]["id"]: shop.fulfil(f, company, number, url, True), left_over, dry_run=dry_run)
        except Refused as exc:
            left.append(f"line {n}: {exc}")
            if "read back" in str(exc):     # one mail went out and the store does not show it: no more until somebody looked
                break
            continue
        done.append(key)
        if not dry_run and not known & {key, gid}:
            with open(processed, "a", encoding="utf-8") as fh:
                fh.write(key + "\n")
    return done, left
