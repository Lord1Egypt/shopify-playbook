"""New orders to the supplier or courier, and money back to a customer.

`ready` reads the open orders and sorts them: what may go out, and what a person has to look at first, with the reason. `write` puts the good ones into one file.
The file holds names and addresses: it stays in state/ (never in git), goes only to who ships, and is deleted after two weeks.
Nothing is paid here. NOT YET RUN AGAINST A REAL STORE: documented fields and the practice store only.
"""

from __future__ import annotations

import contextlib
import csv
import datetime as dt
import json
import re
import uuid
from pathlib import Path

from ..facts import usd_per
from .guard import Action, Guard, Refused, order_key, when
from .live import HELD_FOR, work_days_between
from .parcels import table
from .words import for_owner

COLUMNS = ("order", "name", "address1", "address2", "zip", "city", "province", "country", "phone", "product", "variant", "sku", "quantity", "note")
CASH = re.compile(r"cash on delivery|\bcod\b|الدفع عند|kapıda", re.I)
NO_ZIP = {"AE", "QA", "HK", "IE", "EG", "SA", "KW", "BH", "OM", "JO", "LY", "IQ", "NG", "KE", "GH"}       # an address there is complete without one
KEEP_DAYS = 14
AT_SUPPLIER = "the supplier has this order and it has no parcel number: cancel it there in writing first, or the goods leave although the money went back"
NO_TAG = re.compile(r"^(no money|more than 50|nothing|the address lacks|no address|cannot be read|partially|fulfilled|the goods of today)")       # reasons that `checked` does not lift


def safe(x) -> str:
    """A customer can type anything into a name field. A cell that starts like a formula runs in the supplier's spreadsheet."""
    x = " ".join(str(x or "").split()).replace(";", ",")       # a spreadsheet that splits at ; would start a new cell there
    formula = x.startswith(("=", "@")) or (x.startswith(("+", "-")) and not re.fullmatch(r"[+-][\d ()/-]+", x))
    return "'" + x if formula else x


def advice(why: str) -> str:
    """The next step for one held order."""
    if re.match(r"the address lacks|no address|no postcode|no phone", why):
        return "ask the buyer (`ops answer <order>,<their address> address_missing`), correct it in the admin"
    if "not confirmed" in why:
        return ""
    if why.startswith("no money"):
        return "nothing to do, it never leaves; archive it in the admin and this line ends"
    if "fraud check" in why:
        return "rb.support step 8"
    return "a person decides" if NO_TAG.match(why) else "a person looks; when it is fine: tag it `checked` in the admin"


def lacks(a: dict, phone: str | None, cash: bool) -> str | None:
    """What a courier would miss in this address."""
    if miss := [k for k in ("name", "address1", "city", "countryCodeV2") if not (a.get(k) or "").strip()]:
        return f"the address lacks {', '.join(miss)}"
    if not (a.get("zip") or "").strip() and a["countryCodeV2"] not in NO_ZIP:
        return "no postcode"
    if len(re.sub(r"\D", "", a.get("phone") or phone or "")) < 7 and (cash or a["countryCodeV2"] in NO_ZIP):
        return "no phone number, and the courier there needs one"
    return None


def keep_held(folder: Path, held: list[str], day: dt.date) -> None:
    """Which orders wait for a person and why, for the daily run and for `ops answer`."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "held.json").write_text(json.dumps({"day": day.isoformat(), "orders": dict(x.partition(": ")[::2] for x in held)}, ensure_ascii=False, indent=1), encoding="utf-8")


def held_now(folder: Path, day: dt.date) -> dict[str, str]:
    """{"#1007": why it waits} of the last hand-off. Empty when that one is older than HELD_FOR days: then nobody looks after them."""
    try:
        d = json.loads((folder / "held.json").read_text(encoding="utf-8"))
        return d["orders"] if (day - dt.date.fromisoformat(d["day"])).days <= HELD_FOR else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


NAME = re.compile(r"(\d{4}-\d\d-\d\d)-\d+")       # the files written here; anything else in the folder is somebody's own


def files(folder: Path) -> list[Path]:
    def day(f: Path) -> bool:
        try:
            return bool(m := NAME.fullmatch(f.stem)) and bool(dt.date.fromisoformat(m[1]))
        except ValueError:
            return False
    return [f for f in sorted(folder.glob("2*.csv")) if day(f)]


def orders_in(file: Path | str) -> set[str]:
    """The order ids of one file, also when a spreadsheet has saved it with semicolons. Refused when it cannot be read."""
    return {x for r in table(Path(file), ("order",)) if (x := (r["order"] or "").strip())}


def damaged(folder: Path) -> list[str]:
    """One line for each file here that cannot be read: nobody knows which orders are in it."""
    out = []
    for f in files(folder):
        try:
            orders_in(f)
        except (Refused, OSError) as exc:
            out.append(f"state/handoff/{f.name} cannot be read ({exc!s:.120}): nobody knows which orders the supplier has. Put the file back as it was written")
    return out


def in_fresh_file(folder: Path, processed: set[str], day: dt.date) -> set[str]:
    """Orders in a file that was written at most one working day ago and is not confirmed yet."""
    out = set()
    for f in map(Path, waiting(folder, processed)):
        with contextlib.suppress(Refused, OSError):
            if work_days_between(dt.date.fromisoformat(f.name[:10]), day) <= 1:
                out |= orders_in(f)
    return out


def waiting(folder: Path, processed: set[str]) -> list[str]:
    """Files that were written and never confirmed by `ops handed`: nobody knows whether the supplier has them. One that cannot be read is one of them."""
    out = []
    for f in files(folder):
        try:
            if orders_in(f) - processed:
                out.append(str(f))
        except (Refused, OSError):
            out.append(str(f))
    return out


def why_not(o: dict, eco: dict, store: dict, seen: dict) -> str | None:
    """The first reason a person has to look at this order before it goes out."""
    a, status, tags = o.get("shippingAddress") or {}, o["displayFinancialStatus"] or "UNKNOWN", {t.lower() for t in o.get("tags") or []}
    cash = any(CASH.search(g) for g in o.get("paymentGatewayNames") or [])
    lines = o["lineItems"]["nodes"]
    if status in ("REFUNDED", "VOIDED", "EXPIRED", "UNKNOWN"):      # no tag opens these: the tag may be older than the refund
        return f"no money for it ({status.lower()})"
    if not lines:
        return "nothing left to ship"
    if o["lineItems"].get("pageInfo", {}).get("hasNextPage"):
        return "more than 50 lines"
    if o.get("displayFulfillmentStatus") not in (None, "UNFULFILLED"):
        return f"{o['displayFulfillmentStatus'].lower().replace('_', ' ')}: send the rest by hand"
    if "ok" in tags or "checked" in tags:       # a person looked and said so in the admin
        return None if a.get("address1") else "no address"
    if o["risk"]["recommendation"] in ("CANCEL", "INVESTIGATE"):
        return f"Shopify's fraud check says {o['risk']['recommendation'].lower()}"
    if status not in ("PAID", "PARTIALLY_REFUNDED") and not cash:
        return f"not paid ({status.lower()})"
    if cash and not tags & {"confirmed", "مؤكد"}:
        return "cash on delivery and not confirmed: call, then tag it `confirmed`"
    if float(o["totalRefundedSet"]["shopMoney"]["amount"]) > 0:
        return "part of the money went back already"
    if miss := lacks(a, o.get("phone"), cash):
        return miss
    if store.get("ships_to") and a["countryCodeV2"] not in store["ships_to"]:
        return f"{a['countryCodeV2']} is not in ships_to"
    if sum(x["quantity"] for x in lines) > store.get("max_quantity", 5):
        return f"{sum(x['quantity'] for x in lines)} pieces in one order: resale or a stolen card? Ask first"
    unknown = [x["title"] for x in lines if ((x.get("product") or {}).get("id") or "").rsplit("/", 1)[-1] not in eco]
    if unknown:
        return f"not in state/products.toml: {', '.join(unknown)[:80]}"
    if float(o["currentTotalPriceSet"]["shopMoney"]["amount"]) <= 0:
        return "nothing was paid (0.00)"
    full = sum(float(eco[x["product"]["id"].rsplit("/", 1)[1]].get("approved_price", 0)) * x["quantity"] for x in lines)
    if full and float(o["currentTotalPriceSet"]["shopMoney"]["amount"]) < 0.5 * full:
        return "paid far under the approved price"
    key = (re.sub(r"\W", "", (a.get("phone") or a["address1"] + (a.get("zip") or "")).lower()), tuple(sorted(str((x.get("variant") or {}).get("id")) for x in lines)))
    if key in seen:
        return f"same buyer, same goods as {seen[key]}: ordered twice by mistake?"
    seen[key] = o["name"]
    n = seen[key[0]] = seen.get(key[0], 0) + sum(x["quantity"] for x in lines)
    if n > store.get("max_quantity", 5):
        return f"{n} pieces for one buyer over several orders: ask first"
    return None


def ready(shop, eco: dict, store: dict, processed: set[str], cap: float, spent: float = 0.0) -> tuple[list[dict], list[str], float]:
    """(rows for who ships, held orders with the reason, what the goods cost in USD). spent: goods handed over already today."""
    rows, held, seen, cost = [], [], {}, 0.0
    for o in sorted(shop.open_orders(), key=lambda o: not (order_key(o["id"]) in processed or o["id"] in processed)):       # handed over ones first: a double of them is a double too
        key = order_key(o["id"])
        if o["cancelledAt"] or (o.get("test") and not store.get("count_test_orders")):
            continue
        o["lineItems"]["nodes"] = [x | {"quantity": q} for x in o["lineItems"]["nodes"] if (q := x.get("currentQuantity", x["quantity"]))]        # `quantity` still counts removed pieces: F:shopify.gql.order.current_quantity
        if key in processed or o["id"] in processed:
            with contextlib.suppress(AttributeError, KeyError, TypeError, ValueError):
                why_not(o, eco, store, seen)
            continue
        try:
            why = why_not(o, eco, store, seen)
            goods = 0 if why else sum(float(eco[x["product"]["id"].rsplit("/", 1)[1]]["landed_cost"]) * x["quantity"] for x in o["lineItems"]["nodes"] if (x.get("product") or {}).get("id", "").rsplit("/", 1)[-1] in eco)
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            why = f"cannot be read ({exc!r})"
        if why:
            held.append(f"{o['name']}: {why}")
            continue
        if spent + cost + goods > cap:
            held.append(f"{o['name']}: the goods of today would pass supplier_per_day ({cap:.0f} USD). The owner raises it or this one waits")
            continue
        cost += goods
        a = o["shippingAddress"]
        for x in o["lineItems"]["nodes"]:
            rows.append({"order": key, "name": a.get("name"), "address1": a["address1"], "address2": a.get("address2"), "zip": a.get("zip"), "city": a.get("city"), "province": a.get("provinceCode") or a.get("province"),
                         "country": a.get("countryCodeV2"), "phone": a.get("phone") or o.get("phone"), "product": x["title"], "variant": x.get("variantTitle"), "sku": x.get("sku"), "quantity": x["quantity"], "note": o.get("note") and f"customer wrote: {o['note']}"})
    return rows, held, round(cost, 2)


def tidy(folder: Path, now: dt.datetime, processed: set[str]) -> None:
    """Addresses are kept no longer than a parcel needs them. By the day in the name, so on one clock; a file nobody confirmed stays until somebody does."""
    open_ = {Path(f).stem for f in waiting(folder, processed)}
    for old in folder.glob("2*"):
        if NAME.fullmatch(old.stem) and old.stem not in open_ and (now.date() - dt.date.fromisoformat(old.name[:10])).days > KEEP_DAYS:
            old.unlink()


def write(rows: list[dict], folder: Path, now: dt.datetime, cost: float = 0.0) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    n = 1
    while True:
        try:
            fh = open(f := folder / f"{now:%Y-%m-%d}-{n}.csv", "x", encoding="utf-8-sig", newline="")
            break
        except FileExistsError:
            n += 1
    with fh:
        w = csv.DictWriter(fh, COLUMNS)
        w.writeheader()
        w.writerows({k: safe(r.get(k)) for k in COLUMNS} for r in rows)
    f.chmod(0o600)
    f.with_suffix(".cost").write_text(f"{cost:.2f}")
    return f


def handed(file: Path, processed: Path, guard: Guard, dry_run: bool = False) -> int:
    """After the supplier has the file: its orders are never handed over twice."""
    with open(file, encoding="utf-8-sig", newline="") as fh:
        orders = list(dict.fromkeys(r["order"] for r in csv.DictReader(fh)))
    if bad := [x for x in orders if not re.fullmatch(r"[1-9]\d{8,}", x)]:
        raise Refused(f"{file.name}: {bad[0]!r} is not an order id. A spreadsheet has changed the file: give the one that `ops handoff` wrote")
    if not (c := file.with_suffix(".cost")).exists():
        raise Refused(f"{file.name}: its .cost file is missing, so the cap of today cannot be counted. Give the file as it lies in state/handoff")
    have = set(processed.read_text(encoding="utf-8").split()) if processed.exists() else set()
    new = [x for x in orders if x not in have]
    if dry_run:
        return len(new)
    torn = processed.exists() and not processed.read_bytes().endswith(b"\n") and processed.stat().st_size
    with open(processed, "a", encoding="utf-8") as fh:
        fh.write("\n" if torn else "")
        fh.writelines(x + "\n" for x in new)
    guard.log("handed", file=file.name, orders=len(new), goods_usd=float(c.read_text()) if new else 0.0)
    return len(new)


def today(guard: Guard) -> float:
    """Goods handed over since midnight, against supplier_per_day."""
    return sum(e.get("goods_usd", 0.0) for e in guard.entries() if e["event"] == "handed" and when(e).date() == guard.clock().date())


def _has_parcel(shop, gid: str) -> bool:
    """Unknown (no right to read parcels) counts as no: a warning too many costs a question, one too few costs the goods."""
    try:
        return any(t.get("number") for f in (shop.to_ship(gid) or {}).get("fulfillments") or [] for t in f["trackingInfo"])
    except Exception:
        return False


def refund(shop, guard: Guard, live: dict, order: str, amount: str, reason: str, lang: str = "en", dry_run: bool = False, processed: set[str] = frozenset()) -> str:
    """Money back through the way it came. amount: `all`, or a sum in the store's currency. One refund per order by code; a second one is a person's.
    processed: the ids of state/processed.txt, to say it when the goods can still leave."""
    key = order_key(order)
    if not re.fullmatch(r"[1-9][0-9]{8,}", key):       # the number the buyer sees
        found = shop.find_order(order)
        if not found:
            raise Refused(f"no single order {order} in the store: give the long id that `ops answer` prints")
        key = order_key(found["id"])
    gid = f"gid://shopify/Order/{key}"
    q = shop.refund_quote(gid)
    if not q:
        raise Refused(f"the store has no order {key}")
    s, code = q["suggestedRefund"], q["currentTotalPriceSet"]["shopMoney"]["currencyCode"]
    most = float(s["maximumRefundableSet"]["shopMoney"]["amount"]) if s else 0.0
    if most <= 0:
        raise Refused(f"{q['name']}: nothing left to refund by this way (cash on delivery, or refunded already)")
    try:
        sum_ = most if amount == "all" else round(float(re.sub(r"^(\d+),(\d\d)$", r"\1.\2", amount.strip())), 2)
    except ValueError:
        raise Refused("amount: `all`, or a number in the store's currency as 15.00 or 15,00, without a currency and without a mark for thousands") from None
    if not 0 < sum_ <= most:
        raise Refused(f"{q['name']}: at most {most:.2f} {code} can go back")
    ways = [t for t in s["suggestedTransactions"] if t["parentTransaction"]]
    if len(ways) != 1 or len(s["suggestedTransactions"]) != 1:
        raise Refused(f"{q['name']} was paid in {len(ways)} parts: refund it in the admin")
    if q["currentTotalPriceSet"]["presentmentMoney"]["currencyCode"] != code:
        raise Refused(f"{q['name']} was paid in another currency than the store's: refund it in the admin")
    if (rate := usd_per(code)) is None:
        raise Refused(f"no rate for {code} in data/fx.csv")
    usd = round(sum_ * rate, 2)
    there = sum_ == most and bool({key, gid} & set(processed)) and not _has_parcel(shop, gid)
    said = reason + (for_owner(lang, ar=" (الأوردر عند المورد: لازم يتلغي عنده الأول)", en=" (the supplier has the order: it has to be cancelled there first)", de=" (Die Bestellung liegt beim Lieferanten: Sie muss zuerst dort storniert werden)", tr=" (Sipariş tedarikçide: önce orada iptal edilmeli)") if there else "")
    a = Action("refund", f"order:{key}", {"order": key, "amount": usd, "title": q["name"], "in_store_currency": f"{sum_:.2f} {code}", "why": reason}, usd, said,
               for_owner(lang, ar="مفيش: الفلوس اللي رجعت ماترجعش تاني", en="none: money that went back stays back", de="Nicht möglich: Eine Erstattung ist endgültig", tr="Yok: iade edilen para geri alınamaz"))
    if dry_run:
        return f"would send {sum_:.2f} {code} ({usd:.2f} USD) back for {q['name']}" + (f"\nFIRST: {AT_SUPPLIER}" if there else "")
    before = float(q["totalRefundedSet"]["shopMoney"]["amount"])
    lines = [{"lineItemId": x["lineItem"]["id"], "quantity": x["quantity"], "restockType": "NO_RESTOCK"} for x in s["refundLineItems"]] if sum_ == most else []
    body = {"orderId": gid, "note": reason[:250], "notify": True, "refundLineItems": lines,
            "transactions": [{"orderId": gid, "parentId": ways[0]["parentTransaction"]["id"], "gateway": ways[0]["gateway"], "kind": "REFUND", "amount": s["maximumRefundableSet"]["shopMoney"]["amount"] if amount == "all" else f"{sum_:.2f}"}]}
    if lines and float(s["shipping"]["amountSet"]["shopMoney"]["amount"]) > 0:
        body["shipping"] = {"amount": s["shipping"]["amountSet"]["shopMoney"]["amount"]}

    def gone() -> bool:
        return abs(float(shop.refund_quote(gid)["totalRefundedSet"]["shopMoney"]["amount"]) - before - sum_) < 0.02
    try:
        guard.execute(a, lambda _: shop.refund(body, str(uuid.uuid5(uuid.NAMESPACE_URL, f"{guard.store}/{a.id}"))), gone, live, dry_run=False)
    except Refused as exc:
        if there and "needs the owner" in str(exc):
            exc.add_note(AT_SUPPLIER)
        raise
    return f"{sum_:.2f} {code} went back for {q['name']}. The customer gets a mail; the bank takes 5 to 10 days (know-how)" + (f"\nNOW, when it is not done: {AT_SUPPLIER}. The daily run names it until its id is out of state/processed.txt" if there else "")
