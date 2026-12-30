"""New orders to the supplier or courier, and money back to a customer.

`ready` reads the open orders and sorts them: what may go out, and what a person has to look at first, with the reason. `write` puts the good ones into one file.
The file holds names and addresses: it stays in state/ (never in git), goes only to who ships, and is deleted after two weeks.
Nothing is paid here. NOT YET RUN AGAINST A REAL STORE: documented fields and the practice store only.
"""

from __future__ import annotations

import contextlib
import csv
import datetime as dt
import hashlib
import json
import math
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from ..facts import usd_per
from .guard import Action, Guard, Refused, order_key, when
from .live import HELD_FOR, approved, work_days_between
from .parcels import ids, table
from .words import for_owner

COLUMNS = ("order", "name", "address1", "address2", "zip", "city", "province", "country", "phone", "product", "variant", "sku", "quantity", "note")
CASH = re.compile(r"cash on delivery|\bcod\b|الدفع عند|kapıda", re.I)
NO_ZIP = {"AE", "QA", "HK", "IE", "EG", "SA", "KW", "BH", "OM", "JO", "LY", "IQ", "NG", "KE", "GH"}       # an address there is complete without one
KEEP_DAYS = 14
AT_SUPPLIER = "the supplier has this order and it has no parcel number: cancel it there in writing first, or the goods leave although the money went back"
PERSON = ("no money", "not paid", "cash on delivery")      # these wait for the buyer, not for a decision: nobody owes them a parcel yet
THREE = {"KWD", "BHD", "OMR", "JOD", "TND", "LYD", "IQD"}       # money with three decimals


def safe(x) -> str:
    """A customer can type anything into a name field. A cell that starts like a formula runs in the supplier's spreadsheet."""
    x = " ".join(str(x or "").split()).replace(";", ",")       # a spreadsheet that splits at ; would start a new cell there
    formula = x.startswith(("=", "@")) or (x.startswith(("+", "-")) and not re.fullmatch(r"[+-][\d ()/-]+", x))
    return "'" + x if formula else x


def advice(why: str) -> str:
    """The next step for one reason of a held order. Only the first group ends with the tag `checked`; money, cash, goods and a bad batch have an answer of their own."""
    if re.match(r"the address lacks|no address|no postcode|no phone", why):
        return "ask the buyer (`ops answer <order>,<their address> address_missing`), correct it in the admin"
    if why.startswith("not paid"):
        return "no tag opens it: capture the payment or mark it as paid in the admin once the money is really there, or cancel it"
    if "not confirmed" in why:
        return ""
    if why.startswith("part of the money"):
        return "see which pieces still go, then tag it `part-ok`"
    if why.startswith("not in state/products.toml"):
        return "write its block with landed_cost (rb.launch), or send it by hand and note its id in state/processed.txt"
    if why.startswith("it went to the supplier"):
        return "put state/processed.txt back from a copy, or write its long id there, a line each. Only when the supplier says in writing that it never left: tag it `again`"
    if why.startswith("possible bad batch"):
        return "rb.bad-batch: look at a piece first. The goods are fine: `ops publish <product>`, signed, and it goes with the next file. They are not: refund it"
    if why.startswith("no money"):
        return "nothing to do, it never leaves; archive it in the admin and this line ends"
    if "fraud check" in why:
        return "rb.support step 8"
    if re.match(r"the goods of|nothing left|more than 50|cannot be read|partially|fulfilled", why):
        return "a person decides"
    return "a person looks; when it is fine: tag it `checked` in the admin"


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


def why_all(o: dict, eco: dict, store: dict, seen: dict, wait: dict[str, str] = {}) -> list[str]:
    """Every reason a person has to look at this order before it goes out. `checked` lifts what a look at the order answers: fraud check, pieces, double, country, address, price.
    It never lifts missing money, unconfirmed cash, money that went back, unknown goods or a bad batch, because the person who set it may not have seen them. wait: {product: "batch" or "price"}, see `Report.hold`."""
    a, status, tags = o.get("shippingAddress") or {}, o["displayFinancialStatus"] or "UNKNOWN", {t.lower() for t in o.get("tags") or []}
    cash = any(CASH.search(g) for g in o.get("paymentGatewayNames") or [])
    lines = o["lineItems"]["nodes"]
    if status in ("REFUNDED", "VOIDED", "EXPIRED", "UNKNOWN"):
        return [f"no money for it ({status.lower()})"]
    if not lines:
        return ["nothing left to ship"]
    if o["lineItems"].get("pageInfo", {}).get("hasNextPage"):
        return ["more than 50 lines"]
    if o.get("displayFulfillmentStatus") not in (None, "UNFULFILLED"):
        return [f"{o['displayFulfillmentStatus'].lower().replace('_', ' ')}: send the rest by hand"]
    look, own = [], []
    pid = lambda x: ((x.get("product") or {}).get("id") or "").rsplit("/", 1)[-1]       # noqa: E731
    if o["risk"]["recommendation"] in ("CANCEL", "INVESTIGATE"):
        look.append(f"Shopify's fraud check says {o['risk']['recommendation'].lower()}")
    if status not in ("PAID", "PARTIALLY_REFUNDED") and not cash:
        own.append(f"not paid ({status.lower()})")
    if cash and not tags & {"confirmed", "مؤكد"}:
        own.append("cash on delivery and not confirmed: call, then tag it `confirmed`")
    if float(o["totalRefundedSet"]["shopMoney"]["amount"]) > 0 and "part-ok" not in tags:
        own.append("part of the money went back already")
    if batch := sorted({x["title"] for x in lines if wait.get(pid(x)) == "batch"}):
        own.append(f"possible bad batch: many buyers of {', '.join(batch)[:80]} got their money back")
    if unknown := [x["title"] for x in lines if pid(x) not in eco or not isinstance(eco[pid(x)].get("landed_cost"), (int, float))]:
        own.append(f"not in state/products.toml: {', '.join(unknown)[:80]}")
    if miss := lacks(a, o.get("phone"), cash):
        (look if (a.get("address1") or "").strip() else own).append(miss)
    if store.get("ships_to") and a.get("countryCodeV2") and a["countryCodeV2"] not in store["ships_to"]:
        look.append(f"{a['countryCodeV2']} is not in ships_to")
    if sum(x["quantity"] for x in lines) > store.get("max_quantity", 5):
        look.append(f"{sum(x['quantity'] for x in lines)} pieces in one order: resale or a stolen card? Ask first")
    paid = float(o["currentTotalPriceSet"]["shopMoney"]["amount"])
    full = sum(approved(eco[pid(x)], x.get("variantTitle")) * x["quantity"] for x in lines if pid(x) in eco)
    if paid <= 0:
        look.append("nothing was paid (0.00)")
    elif full and (paid < 0.8 * full if any(wait.get(pid(x)) == "price" for x in lines) else paid <= 0.5 * full):
        look.append("paid far under the approved price")
    if a.get("address1"):
        who, goods = _double(o)
        if (who, goods) in seen and seen[who, goods] != o["name"]:
            look.append(f"same buyer, same goods as {seen[who, goods]}: ordered twice by mistake?")
        elif (n := seen.get(who, 0) + sum(x["quantity"] for x in lines)) > store.get("max_quantity", 5) and seen.get(who):
            look.append(f"{n} pieces for one buyer over several orders: ask first")
    return own + ([] if tags & {"ok", "checked"} else look)


def _double(o: dict) -> tuple[str, tuple]:
    a = o["shippingAddress"]
    return re.sub(r"\W", "", (a.get("phone") or a["address1"] + (a.get("zip") or "")).lower()), tuple(sorted(str((x.get("variant") or {}).get("id")) for x in o["lineItems"]["nodes"]))


def mark(o: dict) -> str:
    """What the supplier was told, as one short code without an address in it: variants, pieces, name, address, phone."""
    a = o.get("shippingAddress") or {}
    what = [sorted([str((x.get("variant") or {}).get("id") or x.get("title")), x["quantity"]] for x in o["lineItems"]["nodes"]), [" ".join(str(a.get(k) or "").split()).lower() for k in ("name", "address1", "address2", "zip", "city", "provinceCode", "countryCodeV2")], re.sub(r"\D", "", a.get("phone") or o.get("phone") or "")]
    return hashlib.sha256(json.dumps([order_key(o["id"]), what]).encode()).hexdigest()[:20]


def marks(folder: Path) -> dict[str, str]:
    out = {}
    for f in sorted(folder.glob("2*.marks")):
        with contextlib.suppress(OSError, ValueError):
            out |= json.loads(f.read_text(encoding="utf-8"))
    return out


@dataclass
class Sorted:
    """All open orders of the store, sorted for one hand-off."""
    rows: list[dict] = field(default_factory=list)
    held: list[tuple[str, str, list[str]]] = field(default_factory=list)       # (long id, name, reasons)
    cost: float = 0.0       # USD, the goods of `rows`
    over: dict[str, float] = field(default_factory=dict)       # name -> goods in USD of orders that only the daily goods limit holds
    old: list[str] = field(default_factory=list)        # paid orders that wait for a decision longer than the promised dispatch time
    changed: list[str] = field(default_factory=list)       # handed over, and not the same any more
    marks: dict[str, str] = field(default_factory=dict)
    open: dict[str, list[str]] = field(default_factory=dict)      # long id -> why it may not leave, [] = fine. Doubles and the limit do not count here

    def lines(self) -> list[str]:
        return [f"{name}: {'; '.join(why)}" for _, name, why in self.held]


def sort(shop, eco: dict, store: dict, processed: set[str], cap: float, spent: float = 0.0, wait: dict[str, str] = {}, given: dict[str, str] = {}, day: dt.date | None = None, sent: dict[str, str] = {}) -> Sorted:
    """sent: `gone_out`. spent: goods handed over already today. wait: Report.hold. given: `marks` of what went out."""
    out, seen, known = Sorted(), {}, set()
    for o in sorted(shop.open_orders(), key=lambda o: order_key(o["id"]) not in processed and o["id"] not in processed):       # handed over ones first: a double of them is a double too
        key = order_key(o["id"])
        if key in known or o["cancelledAt"] or (o.get("test") and not store.get("count_test_orders")):       # an order that changed while the pages were read comes twice
            continue
        known.add(key)
        try:
            o["lineItems"]["nodes"] = [x | {"quantity": q} for x in o["lineItems"]["nodes"] if (q := x.get("currentQuantity", x["quantity"]))]        # `quantity` still counts removed pieces: F:shopify.gql.order.current_quantity
            if key in processed or o["id"] in processed:
                if key in given and given[key] != mark(o):
                    out.changed.append(o["name"])
                why = None
            else:
                out.open[key] = why_all(o, eco, store, {}, wait)
                why = why_all(o, eco, store, seen, wait)
                if key in sent and not (why and why[0].startswith("no money")) and "again" not in {t.lower() for t in o.get("tags") or []}:
                    why = [f"it went to the supplier in {sent[key]}, and state/processed.txt does not hold it any more", *why]
            goods = 0.0 if why or why is None else sum(float(eco[x["product"]["id"].rsplit("/", 1)[1]]["landed_cost"]) * x["quantity"] for x in o["lineItems"]["nodes"])
            if not math.isfinite(goods):
                raise ValueError("landed_cost is not a number")
            who = _double(o) if (o.get("shippingAddress") or {}).get("address1") else None
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            if key in processed or o["id"] in processed:
                continue
            why = out.open[key] = [f"cannot be read ({exc!r:.80})"]
        if why:
            out.held.append((key, o["name"], why))
            if day and o.get("createdAt") and not why[0].startswith(PERSON) and work_days_between(dt.date.fromisoformat(o["createdAt"][:10]), day) > store.get("dispatch_days", 2):
                out.old.append(o["name"])
            continue
        if who:
            seen.setdefault(who, o["name"])
            seen[who[0]] = seen.get(who[0], 0) + sum(x["quantity"] for x in o["lineItems"]["nodes"])
        if why is None:
            continue
        if spent + out.cost + goods > cap:
            out.over[o["name"]] = goods
            out.held.append((key, o["name"], [f"the goods of today would pass supplier_per_day ({cap:.0f} USD). " + ("Its goods alone cost more: it never leaves until the owner raises that limit" if goods > cap else "The owner raises it or this one waits")]))
            continue
        out.cost += goods
        out.marks[key] = mark(o)
        a = o["shippingAddress"]
        for x in o["lineItems"]["nodes"]:
            out.rows.append({"order": key, "name": a.get("name"), "address1": a["address1"], "address2": a.get("address2"), "zip": a.get("zip"), "city": a.get("city"), "province": a.get("provinceCode") or a.get("province"),
                             "country": a.get("countryCodeV2"), "phone": a.get("phone") or o.get("phone"), "product": x["title"], "variant": x.get("variantTitle"), "sku": x.get("sku"), "quantity": x["quantity"], "note": o.get("note") and f"customer wrote: {o['note']}"})
    out.cost = round(out.cost, 2)
    return out


def ready(shop, eco: dict, store: dict, processed: set[str], cap: float, spent: float = 0.0, wait: dict[str, str] = {}) -> tuple[list[dict], list[str], float]:
    """(rows for who ships, held orders with the reasons, what the goods cost in USD)."""
    s = sort(shop, eco, store, processed, cap, spent, wait)
    return s.rows, s.lines(), s.cost


def gone(shop, ids: set[str], now: Sorted | None = None) -> dict[str, str]:
    """{long id: why} of the orders in a written file that may not leave any more: refunded, cancelled or held since. now: a sort of this moment, else it asks order by order."""
    out = {}
    for i in sorted(ids):
        if now and i in now.open:
            if now.open[i]:
                out[i] = "; ".join(now.open[i])
            continue
        try:
            o = shop.to_ship(f"gid://shopify/Order/{i}")
        except Exception:
            if now is None:
                raise
            continue        # this app may not read parcels: `ops handed` says so for the whole file
        if not o:
            out[i] = "the store does not know it"
        elif o["cancelledAt"]:
            out[i] = "it was cancelled"
        elif o["displayFinancialStatus"] in ("REFUNDED", "VOIDED", "EXPIRED"):
            out[i] = f"no money for it ({o['displayFinancialStatus'].lower()})"
    return out


def tidy(folder: Path, now: dt.datetime, processed: set[str]) -> None:
    """Addresses are kept no longer than a parcel needs them. By the day in the name, so on one clock; a file nobody confirmed stays until somebody does."""
    open_ = {Path(f).stem for f in waiting(folder, processed)}
    for old in folder.glob("2*"):
        if NAME.fullmatch(old.stem) and old.stem not in open_ and (now.date() - dt.date.fromisoformat(old.name[:10])).days > KEEP_DAYS:
            old.unlink()


def write(rows: list[dict], folder: Path, now: dt.datetime, cost: float = 0.0, marks: dict[str, str] | None = None) -> Path:
    """The .cost file first, then the csv under its name in one step: a crash in between leaves no file without its cost."""
    folder.mkdir(parents=True, exist_ok=True)
    n = 1
    while True:
        f = folder / f"{now:%Y-%m-%d}-{n}.csv"
        try:
            if not f.exists():
                with open(f.with_suffix(".cost"), "x") as fh:
                    fh.write(f"{cost:.2f}")
                break
        except FileExistsError:
            pass
        n += 1
    f.with_suffix(".marks").write_text(json.dumps(marks or {}), encoding="utf-8")
    tmp = f.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, COLUMNS)
        w.writeheader()
        w.writerows({k: safe(r.get(k)) for k in COLUMNS} for r in rows)
    tmp.chmod(0o600)
    tmp.rename(f)
    return f


def handed(file: Path, processed: Path, guard: Guard, dry_run: bool = False, back: dict[str, str] = {}) -> int:
    """After the supplier has the file: its orders are never handed over twice. back: orders in it that may not leave any more, see `gone`."""
    orders = list(dict.fromkeys((r["order"] or "").strip() for r in table(file, ("order",))))
    if bad := [x for x in orders if not re.fullmatch(r"[1-9]\d{8,}", x)]:
        raise Refused(f"{file.name}: {bad[0]!r} is not an order id. A spreadsheet has changed the file: give the one that `ops handoff` wrote")
    try:
        cost = float(file.with_suffix(".cost").read_text())
        if not 0 <= cost < math.inf:
            raise ValueError
    except (OSError, ValueError):
        raise Refused(f"{file.name}: its .cost file is missing or empty, so the cap of today cannot be counted. Give the file as it lies in state/handoff, or write the cost of its goods in USD into {file.with_suffix('.cost').name}, as 48.00") from None
    if stop := {i: why for i, why in back.items() if i in orders}:
        raise Refused(f"{file.name}: " + "; ".join(f"{i}: {why}" for i, why in stop.items()) + ". Nothing was noted. The supplier does not have the file yet: take these rows out and run this again. It has it: cancel them there in writing, take the rows out once that is confirmed, "
                      "or, when the goods have left already, run this with --sent-anyway")
    have = ids(processed)
    new = [x for x in orders if x not in have]
    if dry_run:
        return len(new)
    counted = any(e["event"] == "handed" and e.get("file") == file.name for e in guard.entries())
    torn = processed.exists() and not processed.read_bytes().endswith(b"\n") and processed.stat().st_size
    with open(processed, "a", encoding="utf-8") as fh:
        fh.write("\n" if torn else "")
        fh.writelines(x + "\n" for x in new)
    if new or not counted:
        guard.log("handed", file=file.name, orders=len(new), goods_usd=0.0 if counted else cost, ids=new)
    return len(new)


def gone_out(guard: Guard) -> dict[str, str]:
    """{long id: file} of every order the log has as handed over, whatever happened to state/processed.txt since."""
    return {i: e["file"] for e in guard.entries() if e["event"] == "handed" for i in e.get("ids", ())}


def today(guard: Guard) -> float:
    """Goods handed over since midnight, against supplier_per_day."""
    out = sum(e.get("goods_usd", 0.0) for e in guard.entries() if e["event"] == "handed" and when(e).date() == guard.clock().date())
    return max(out, guard.policy["caps_usd"]["supplier_per_day"]) if guard.used_up("day") else out


def _has_parcel(shop, gid: str) -> bool:
    """Unknown (no right to read parcels) counts as no: a warning too many costs a question, one too few costs the goods."""
    try:
        return any(t.get("number") for f in (shop.to_ship(gid) or {}).get("fulfillments") or [] for t in f["trackingInfo"])
    except Exception:
        return False


def _road(shop, key: str, lang: str) -> tuple[str, str]:
    """(for the owner's request, for the model) when the parcel has left: the money goes and the goods are away too."""
    try:
        parcels = [f for f in shop.find_order(key)["fulfillments"] if f["status"] == "SUCCESS"]
    except Exception:
        parcels = []
    if not parcels:
        return "", ""
    if all(f["deliveredAt"] for f in parcels):
        d = max(f["deliveredAt"] for f in parcels)[:10]
        return for_owner(lang, ar=f" (الأوردر وصل للعميل يوم {d}: لو ده إرجاع، الفلوس ممكن تستنى لحد ما البضاعة ترجع أو يبعت إثبات الشحن)", en=f" (delivered on {d}: for a return the money may wait until the goods or the proof of posting are there)",
                         de=f" (zugestellt am {d}: Bei einem Widerruf darf das Geld warten, bis die Ware oder der Versandnachweis da ist)", tr=f" ({d} tarihinde teslim edildi: iade ise para, ürün ya da gönderi belgesi gelene kadar bekleyebilir)"), \
            f"the buyer has the parcel since {d}. A withdrawal: the money may wait until the goods or the proof of posting are there (rb.support step 2)"
    d = min(f["createdAt"] for f in parcels)[:10]
    return for_owner(lang, ar=f" (الشحنة في الطريق من {d}: البضاعة هتضيع كمان لو مارجعتش)", en=f" (the parcel is on the road since {d}: the goods are lost too unless it comes back)",
                     de=f" (das Paket ist seit {d} unterwegs: Kommt es nicht zurück, ist auch die Ware verloren)", tr=f" (kargo {d} tarihinden beri yolda: geri gelmezse ürün de kaybedilir)"), \
        f"the parcel is on the road since {d}: the goods are lost too unless it comes back. Ask the courier to stop it, or the buyer to refuse it, first"


def refund(shop, guard: Guard, order: str, amount: str, reason: str, lang: str = "en", dry_run: bool = False, processed: set[str] = frozenset()) -> str:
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
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", amount.strip()) and not (code in THREE and re.fullmatch(r"\d+[.,]\d{3}", amount.strip())):
        raise Refused(f"amount {amount}: a mark for thousands or a decimal point? Write 1500.00")
    try:
        sum_ = most if amount == "all" else round(float(re.sub(r"^(\d+),(\d{2,3})$", r"\1.\2", amount.strip())), 2)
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
    road, hint = _road(shop, key, lang) if sum_ == most and not there else ("", "")
    said = reason + road + (for_owner(lang, ar=" (الأوردر عند المورد: لازم يتلغي عنده الأول)", en=" (the supplier has the order: it has to be cancelled there first)", de=" (Die Bestellung liegt beim Lieferanten: Sie muss zuerst dort storniert werden)", tr=" (Sipariş tedarikçide: önce orada iptal edilmeli)") if there else "")
    a = Action("refund", f"order:{key}", {"order": key, "amount": usd, "title": q["name"], "in_store_currency": f"{sum_:.2f} {code}", "why": reason}, usd, said,
               for_owner(lang, ar="مفيش: الفلوس اللي رجعت ماترجعش تاني", en="none: money that went back stays back", de="Nicht möglich: Eine Erstattung ist endgültig", tr="Yok: iade edilen para geri alınamaz"))
    if dry_run:
        return f"would send {sum_:.2f} {code} ({usd:.2f} USD) back for {q['name']}" + (f"\nFIRST: {AT_SUPPLIER if there else hint}" if there or hint else "")
    before = float(q["totalRefundedSet"]["shopMoney"]["amount"])
    lines = [{"lineItemId": x["lineItem"]["id"], "quantity": x["quantity"], "restockType": "NO_RESTOCK"} for x in s["refundLineItems"]] if sum_ == most else []
    body = {"orderId": gid, "note": reason[:250], "notify": True, "refundLineItems": lines,
            "transactions": [{"orderId": gid, "parentId": ways[0]["parentTransaction"]["id"], "gateway": ways[0]["gateway"], "kind": "REFUND", "amount": s["maximumRefundableSet"]["shopMoney"]["amount"] if amount == "all" else f"{sum_:.2f}"}]}
    if lines and float(s["shipping"]["amountSet"]["shopMoney"]["amount"]) > 0:
        body["shipping"] = {"amount": s["shipping"]["amountSet"]["shopMoney"]["amount"]}

    def went() -> bool:
        return abs(float(shop.refund_quote(gid)["totalRefundedSet"]["shopMoney"]["amount"]) - before - sum_) < 0.02
    try:
        guard.execute(a, lambda _: shop.refund(body, str(uuid.uuid5(uuid.NAMESPACE_URL, f"{guard.store}/{a.id}"))), went, None, dry_run=False)
    except Refused as exc:
        if (there or hint) and "needs the owner" in str(exc):
            exc.add_note(AT_SUPPLIER if there else hint)
        raise
    return f"{sum_:.2f} {code} went back for {q['name']}. The customer gets a mail; the bank takes 5 to 10 days (know-how)" + (f"\nNOW, when it is not done: {AT_SUPPLIER}. The daily run names it until its id is out of state/processed.txt" if there else "")
