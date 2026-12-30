"""One customer question: what the store knows about the order, which macro is true right now, and the macro filled in.

It never sends. The model that reads the mailbox picks the key, this checks that the facts carry it, and prints a text whose dates and amounts come from the store.
Every date promised to a customer is kept in state/desk/promises.csv, because a promise nobody remembers becomes a chargeback.
NOT YET RUN AGAINST A REAL STORE.
"""

from __future__ import annotations

import csv
import datetime as dt
import re
from pathlib import Path

from .. import ROOT
from .guard import Refused
from .handoff import CASH, advice, lacks
from .live import zone
from .parcels import table
from .words import many

MONTHS = {
    "en": "January February March April May June July August September October November December", "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre", "nl": "januari februari maart april mei juni juli augustus september oktober november december",
    "ro": "ianuarie februarie martie aprilie mai iunie iulie august septembrie octombrie noiembrie decembrie",
    "tr": "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık", "ar": "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر"}
WAY = {"en": "your original payment method", "de": "Ihre ursprüngliche Zahlungsart", "fr": "votre moyen de paiement d'origine", "nl": "je oorspronkelijke betaalmethode", "ro": "metoda de plată folosită la comandă", "tr": "ödeme yaptığınız", "ar": "نفس وسيلة الدفع"}
DESK = {"dispatch_days": 2, "delivery_days": 5, "lost_after_days": 14, "reply_days": 5, "refund_days": 14, "bank_days": 10, "time_zone": "UTC", "free_days": [5, 6]}       # overridden by state/desk.toml
PUBLISHED = {"promised_date": "dispatch_days", "dispatch_days": "dispatch_days", "expected_by": "delivery_days", "refund_days": "refund_days"}       # a text that promises these needs the store's own number
EU = set("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE IS LI NO GB".split())       # goods back within 14 days of the notice: F:eu.consumer.withdrawal_send_back
BACK_FROM_NOTICE = EU - {"GB"}       # F:de.withdrawal.refund_from, F:de.withdrawal.refund_hold, article 13 of directive 2011/83: 14 days from the day the withdrawal arrived, and the shop may wait until the goods or the proof of posting are there. UK: from the goods, F:uk.consumer.refund_days
SILENCE_IS_NO_CANCEL = {"de", "fr", "nl", "ro"}       # F:de.delay.silence_default, the others by analogy (know-how): a German contract does not end because the buyer says nothing: those texts ask and never threaten to cancel. Have a lawyer check it
CONSENT = {"DE": "F:de.review_mail.is_ad", "AT": "know-how"}       # a mail that asks for a review is advertising there and needs an earlier yes; Austria is know-how
LEAVES = "must have left"       # a promise with these words is kept as soon as the store shows a parcel
COURIER = " (the courier says that the address is not complete)"       # the store's own look at the address proves nothing then
HELD_ANSWER = "A person decides first (rb.support step 8). Until then your own words, without a day and without the reason"
PROMISES = {"late_before_shipping": [("reply_deadline", "no answer: cancel and refund in full"), ("new_date", f"the new day: it {LEAVES}, unless they cancelled")],
            "late_in_transit": [("next_update_date", "write again, news or not"), ("lost_date", "not there by now: new parcel or full refund, they choose")], "being_prepared": [("promised_date", LEAVES)],
            "damaged_item": [("ship_by", "replacement or refund, once the photos are there")], "wrong_item": [("ship_by", "the right item must be on its way")], "refund_done": [("refund_expected_by", "money must have arrived")],
            "return_change_of_mind": [("refund_due", "refund due, counted from the day the withdrawal arrived. It may wait only until the goods or the proof of posting are there"), ("return_deadline", "has the parcel come back?")], "address_missing": [("reply_deadline", "no address: call, or refund and cancel")]}
KEEPS = {"late_before_shipping": ("reply_deadline", "no answer: ask once more. The order stands with the new day, silence cancels nothing"),        # for SILENCE_IS_NO_CANCEL
         "address_missing": ("reply_deadline", "no address: call or write once more. Silence cancels nothing, a refund needs their word")}
MAY_BE_EMPTY = {"delay_reason", "review_incentive_line"}
_M = {"presentmentMoney": {"amount": "0", "currencyCode": "USD"}}
NOBODY = {"name": "", "createdAt": "2000-01-01", "displayFinancialStatus": "", "cancelledAt": None, "currentTotalPriceSet": _M, "totalRefundedSet": _M, "refunds": [], "fulfillments": [], "lineItems": {"nodes": []}}


def day(x, where: str = "UTC") -> dt.date | None:
    return dt.datetime.fromisoformat(x.replace("Z", "+00:00")).astimezone(zone(where)).date() if x else None


def say(d: dt.date, lang: str) -> str:
    dot = "." if lang == "de" else ""
    return f"{d.day}{dot} {MONTHS[lang[:2]].split()[d.month - 1]} {d.year}"


def cash(amount, code: str, lang: str = "en") -> str:
    x = f"{float(amount):.2f}"
    return f"{x.replace('.', ',') if lang[:2] in ('de', 'fr', 'nl', 'ro', 'tr') else x} {code}"


def work_days(d: dt.date, n: int, free=(5, 6)) -> dt.date:
    while n > 0:
        d += dt.timedelta(days=1)
        n -= d.weekday() not in free
    return d


def work_day_before(d: dt.date, free=(5, 6)) -> dt.date:
    d -= dt.timedelta(days=1)
    while d.weekday() in free:
        d -= dt.timedelta(days=1)
    return d


def language(o: dict, wanted: str | None = None) -> str:
    have = [p.stem for p in (ROOT / "templates/support").glob("*.md") if p.stem != "chargeback_evidence"]
    if wanted:
        if wanted not in have:
            raise Refused(f"no macros in {wanted}: {', '.join(sorted(have))}. Take `en` and translate it without changing a date or an amount")
        return wanted
    l = (o.get("customerLocale") or "en")[:2].lower()
    if l == "ar":
        return "ar-EG" if ((o.get("shippingAddress") or {}).get("countryCodeV2")) == "EG" else "ar-SA"
    return l if l in have else "en"


def same_phone(a: str, b: str) -> bool:
    """Two whole numbers must be equal; one written without its country code must be the end of the other."""
    (x, wx), (y, wy) = ((re.sub(r"\D", "", p or "").lstrip("0"), (p or "").strip().startswith(("+", "00"))) for p in (a, b))
    return min(len(x), len(y)) >= 8 and (x == y if wx and wy else x.endswith(y) or y.endswith(x))


def same_person(o: dict, sender: str) -> bool:
    sender = sender.strip().lower()
    if "@" in sender:
        return bool(o.get("email")) and sender == o["email"].strip().lower()
    return same_phone(sender, o.get("phone")) or same_phone(sender, (o.get("shippingAddress") or {}).get("phone"))


def _held(o: dict, last: dict[str, str]) -> str | None:
    """Why this order waits: the store's fraud check as it is now, or what the last hand-off said, unless that was the address, which is read anew."""
    looked = bool({"ok", "checked"} & {t.lower() for t in o.get("tags") or []})
    if not looked and (risk := (o.get("risk") or {}).get("recommendation")) in ("CANCEL", "INVESTIGATE"):
        return f"Shopify's fraud check says {risk.lower()}"
    left = [x for x in (last.get(o["name"]) or "").split("; ") if x and not re.match(r"the address lacks|no address|no postcode|no phone|Shopify's fraud|no money", x) and not (looked and "`checked`" in advice(x))]
    return "; ".join(left) or None


def facts(o: dict, desk: dict, today: dt.date, processed: set[str] = frozenset(), held: dict[str, str] | None = None) -> dict:
    """What is true about this order today. Dates are dates, money is what the customer paid in. held: {order: why it waits} of the last hand-off."""
    d = {**DESK, **desk}
    at, free = d["time_zone"], d["free_days"]
    parcels = sorted((f for f in o["fulfillments"] if f["status"] == "SUCCESS"), key=lambda f: (bool(f["deliveredAt"]), f["createdAt"]))       # what is still on the road comes first
    first = parcels[0] if parcels else {}
    track = next((t for f in parcels for t in f["trackingInfo"] if t.get("number")), {})
    ordered, shipped, delivered = day(o["createdAt"], at), day(first.get("createdAt"), at), max((day(f["deliveredAt"], at) for f in parcels), default=None) if all(f["deliveredAt"] for f in parcels) else None
    total, back = float(o["currentTotalPriceSet"]["presentmentMoney"]["amount"]), float(o["totalRefundedSet"]["presentmentMoney"]["amount"])
    code = o["currentTotalPriceSet"]["presentmentMoney"]["currencyCode"]
    last = next((r for r in reversed(o["refunds"]) if r["createdAt"] and float(r["totalRefundedSet"]["presentmentMoney"]["amount"]) > 0), None)
    out = {"order": o["name"], "id": o.get("id", "").rsplit("/", 1)[-1], "with_supplier": o.get("id", "").rsplit("/", 1)[-1] in processed, "ordered": ordered, "status": o["displayFinancialStatus"], "part": o.get("displayFulfillmentStatus") == "PARTIALLY_FULFILLED", "paid": o["displayFinancialStatus"] in ("PAID", "PARTIALLY_REFUNDED") or any(CASH.search(g) for g in o.get("paymentGatewayNames") or []), "cancelled": bool(o["cancelledAt"]), "country": (o.get("shippingAddress") or {}).get("countryCodeV2"),
           "items": ", ".join(f"{x['quantity']} x {x['title']}" if x["quantity"] > 1 else x["title"] for x in o["lineItems"]["nodes"]), "total": f"{total:.2f} {code}", "refunded": f"{back:.2f} {code}" if back else None,
           "promised": work_days(ordered, d["dispatch_days"], free), "shipped": shipped, "delivered": delivered, "courier": track.get("company"), "tracking": track.get("number"), "tracking_url": track.get("url"), "parcels": len(parcels),
           "expected_by": day(first.get("estimatedDeliveryAt"), at) or (work_days(shipped, d["delivery_days"], free) if shipped else None), "today": today}
    if not shipped and not out["cancelled"] and out["paid"] and not out["with_supplier"]:
        out |= {"held": _held(o, held or {}), "address_lacks": lacks(o.get("shippingAddress") or {}, o.get("phone"), any(CASH.search(g) for g in o.get("paymentGatewayNames") or []))}
    if delivered and "return_window_days" in d:
        out["return_deadline"] = delivered + dt.timedelta(days=d["return_window_days"])
    if last:
        m = last["totalRefundedSet"]["presentmentMoney"]
        out["last_refund"] = {"day": day(last["createdAt"], at), "amount": cash(m["amount"], m["currencyCode"]), "reference": last["id"].rsplit("/", 1)[-1]}
    return out


def why_not(key: str, f: dict) -> str | None:
    """None when the macro is true for this order today."""
    t, open_ = f["today"], not f["shipped"]
    if key != "refund_done" and (f["cancelled"] or f["status"] in ("REFUNDED", "VOIDED")):
        return f"the order is {'cancelled' if f['cancelled'] else f['status'].lower()}: `refund_done` when money went back, otherwise your own words"
    if key not in ("refund_done", "other_address") and not f["paid"]:
        return f"the order is not paid ({(f['status'] or 'unknown').lower()}): nothing ships and nothing goes back"
    if key not in ("refund_done", "other_address") and f["part"]:
        return "only a part of the order has left: your own words"
    if key in ("damaged_item", "wrong_item", "late_before_shipping") and f["refunded"]:
        return f"{f['refunded']} went back already, so a full refund is not {f['total']}: your own words"
    held = f.get("held")
    if held and "fraud" in held and key in ("being_prepared", "late_before_shipping", "address_missing"):
        return f"held: {held}. {HELD_ANSWER}"
    if held and key == "being_prepared":
        return f"held: {held}: no day can be promised before that is settled"
    if key == "being_prepared" and f.get("address_lacks"):
        return f"{f['address_lacks']}: address_missing"
    end = f.get("return_deadline")
    return {
        "being_prepared": None if open_ and t <= f["promised"] else "it has left" if not open_ else f"it should have left by {f['promised']}: late_before_shipping",
        "on_the_way": "nothing has left yet" if open_ else "it was delivered" if f["delivered"] else "no parcel number in the store: `ops track` first" if not f["tracking"] else f"expected by {f['expected_by']}: late_in_transit" if t > f["expected_by"] else None,
        "late_before_shipping": "it has left" if not open_ else "the supplier has this order and sent no parcel number. Ask there first: a text that offers the money back can cost goods and money. They say it has not left: --set supplier=not-sent" if f["with_supplier"] and not f.get("supplier_said") else None if t >= f["promised"] else f"it is not late: promised for {f['promised']}. When you already know it will be, give --set new_date=... and --set known=yes",
        "late_in_transit": "nothing has left yet" if open_ else f"the store says delivered on {f['delivered']}: ask to look with neighbours and in the safe place, then open a trace with the courier" if f["delivered"] else None if t > f["expected_by"] else f"not late before {f['expected_by']}: on_the_way",
        "damaged_item": "nothing has left yet" if open_ else None, "damaged_keep_option": "nothing has left yet" if open_ else None, "wrong_item": "nothing has left yet" if open_ else None,
        "refund_done": None if f.get("last_refund") else "no money went back: `ops refund` first",
        "return_change_of_mind": "it has not left: refund it with `ops refund` instead of a parcel back and forth" if open_ else f"the window ended on {end}: outside_policy" if end and t > end else None,
        "address_missing": "it has left" if not open_ else "the supplier has it already: write there first" if f["with_supplier"] else None if f.get("address_lacks") else "the address is complete as hand-off reads it. The courier says that it is not: --set known=yes",
        "outside_policy": None if end and t > end else f"the window is open until {end}" if end else "no delivery date in the store or no return_window_days in state/desk.toml: nobody can say the window is over",
        "review_request": "not delivered" if not f["delivered"] else "money went back on this order" if f["refunded"] else None if 5 <= (t - f["delivered"]).days <= 21 else f"5 to 7 days after delivery on {f['delivered']}",
    }.get(key, "no such macro") if key not in ("other_address", "review_reply_negative") else ("not tied to the facts of one order: take it from the file") if key == "review_reply_negative" else None


def needs(key: str, f: dict) -> tuple[str, str] | None:
    """(slot, why): something the store cannot know and a person has to say with --set <slot>=yes before this text goes out."""
    if key == "late_in_transit":
        return "trace", "the text says that the courier is tracing the parcel. Open that trace first"
    if key == "review_request" and f["country"] in CONSENT:
        return "consent", f"a mail that asks for a review counts as advertising in {f['country']} and needs the buyer's earlier yes ({CONSENT[f['country']]}). No such yes: put a card into the parcel instead"
    return None


def keys(lang: str = "en") -> list[str]:
    return re.findall(r"^## (\w+)", (ROOT / f"templates/support/{lang}.md").read_text(encoding="utf-8"), re.M)


def fill(key: str, o: dict, f: dict, desk: dict, lang: str, given: dict) -> tuple[str, list[str], list[tuple[dt.date, str]]]:
    """(text, slots nobody has filled, the promises in it). A slot left open stays visible: such a text must not go out."""
    d, t, l = {**DESK, **desk}, f["today"], lang[:2]
    free = d["free_days"]
    a, code = o.get("shippingAddress") or {}, ""
    came = _a_day("withdrawal_day", given["withdrawal_day"]) if given.get("withdrawal_day") else t
    if came > t:
        raise Refused("withdrawal_day: the day it arrived, today or earlier")
    from_notice = f["country"] in BACK_FROM_NOTICE
    dates = {"promised_date": f["promised"], "ship_date": f["shipped"], "expected_by": f["expected_by"], "next_update_date": work_days(t, 2, free), "reply_deadline": t + dt.timedelta(days=d["reply_days"]), "ship_by": work_days(t, d["dispatch_days"], free),
             "lost_date": max(f["shipped"] + dt.timedelta(days=d["lost_after_days"]), t + dt.timedelta(days=4)) if f["shipped"] else None, "return_deadline": came + dt.timedelta(days=14) if key == "return_change_of_mind" and f["country"] in EU else f.get("return_deadline"),
             "refund_due": came + dt.timedelta(days=min(d["refund_days"], 14)) if from_notice else None}
    first = (o.get("customer") or {}).get("firstName") or (a.get("name") or "").split(" ")[0]
    v = {"customer_name": (a.get("name") or first) if l == "de" and key != "review_reply_negative" else first, "order_number": f["order"], "order_total": f["total"], "items": f["items"], "product_name": o["lineItems"]["nodes"][0]["title"] if o["lineItems"]["nodes"] else None,
         "courier_name": f["courier"], "tracking_url": f["tracking_url"] or f["tracking"], "dispatch_days": d["dispatch_days"], "refund_days": d["refund_days"], "refund_start": "of your withdrawal. We may wait until the item or your proof of posting reaches us" if from_notice else "of receiving it", **{k: d.get(k) for k in ("agent_name", "store_name", "return_address", "review_url")}}
    if len(v["customer_name"]) > 40 or re.search(r"[\d/\\:;`@<>{}\[\]]", v["customer_name"]):      # an address or an order to the reader, not a name
        v["customer_name"], code = "", "customer_name (the name in the store looks like an address or a code)"
    if r := f.get("last_refund"):
        dates |= {"refund_date": r["day"], "refund_expected_by": r["day"] + dt.timedelta(days=d["bank_days"])}
        v |= {"refund_amount": r["amount"], "refund_reference": r["reference"], "refund_method": WAY[l]}
    if own := [k for k in given if dates.get(k) or v.get(k) not in (None, "")]:
        raise Refused(f"{', '.join(own)}: the store or state/desk.toml says that, --set is for what they cannot know")
    if (n := given.get("new_date")) and not (re.fullmatch(r"\d{4}-\d\d-\d\d", n) and n > t.isoformat()):
        raise Refused("new_date: a day after today, as 2027-01-14")
    if n and key == "late_before_shipping":       # the answer is due before the parcel would leave, or goods and money are both gone
        dates["reply_deadline"] = min(dates["reply_deadline"], work_day_before(_a_day("new_date", n), free))
        if dates["reply_deadline"] <= t:
            ok = next(x for x in (t + dt.timedelta(days=k) for k in range(2, 30)) if x.weekday() not in free and work_day_before(x, free) > t)
            raise Refused(f"new_date: {n} leaves the buyer no day to answer. {ok} is the first that does")
    if "partial_refund" in given:
        given = given | {"partial_refund": re.sub(r"^(\d+),(\d\d) ", r"\1.\2 ", given["partial_refund"])}
    if (p := given.get("partial_refund")) and not ((m := re.fullmatch(r"(\d+(?:\.\d\d)?) ([A-Z]{3})", p)) and m[2] == f["total"][-3:] and float(m[1]) < float(f["total"][:-4]) - float((f["refunded"] or "0 XXX")[:-4])):
        raise Refused(f"partial_refund: as 10.00 {f['total'][-3:]} or 10,00 {f['total'][-3:]}, and less than what the customer paid")
    for k, x in given.items():
        if re.fullmatch(r"\d{4}-\d\d-\d\d", x):
            dates[k] = _a_day(k, x)
        else:
            v[k] = x
    v |= {k: say(x, lang) for k, x in dates.items() if x}
    v |= {k: cash(*v[k].split(), lang) for k in ("order_total", "refund_amount", "partial_refund") if v.get(k)}
    text = re.split(r"^## \w+[ ]*$", re.sub(r"<!--.*?-->", "", (ROOT / f"templates/support/{lang}.md").read_text(encoding="utf-8"), flags=re.S), flags=re.M)[1:][keys(lang).index(key)].strip()
    slots = list(dict.fromkeys(re.findall(r"\{\{(\w+)\}\}", text)))
    for k in MAY_BE_EMPTY & set(slots):
        if not v.get(k):
            text = re.sub(r"^\{\{%s\}\}\n|\{\{%s\}\} ?" % (k, k), "", text, flags=re.M)
    missing = [k for k in slots if k not in MAY_BE_EMPTY and v.get(k) in (None, "")]
    unsaid = {PUBLISHED[k] for k in slots if k in PUBLISHED and PUBLISHED[k] not in desk}
    missing += [f"{k} (state/desk.toml, as published)" for k in sorted(unsaid)]
    said = [code if k == "customer_name" and code else k for k in missing]
    text = re.sub(r"\{\{(\w+)\}\}", lambda m: m[0] if m[1] in missing else " ".join(str(v[m[1]]).split()), text)      # one pass: a name with braces in it opens nothing
    if l == "ar":
        text = re.sub(r"(?<![\d.,])(\d+) (?:يوما|يوم|أيام)( عمل)?(?![\u0600-\u06ff])", lambda m: many(m[1], "يوم واحد" if not m[2] else "يوم", "يومين", "أيام", "يوم") + (m[2] or ""), text)      # 2 days, 3 to 10 and 11 have forms of their own
    keep = [KEEPS[key], *PROMISES[key][1:]] if key in KEEPS and l in SILENCE_IS_NO_CANCEL else PROMISES.get(key, [])
    return text, said, [(dates[slot], what) for slot, what in keep if dates.get(slot)]


def _a_day(k: str, x: str) -> dt.date:
    try:
        return dt.date.fromisoformat(x)
    except ValueError:
        raise Refused(f"{k}={x}: there is no such day") from None


def keep(folder: Path, due: dt.date, order: str, what: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / "promises.csv"
    new = not f.exists()
    with open(f, "a", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["due", "order", "what", "done"])
        w.writerow([due.isoformat(), order, what, ""])


def _rows(folder: Path) -> list[dict]:
    f = folder / "promises.csv"
    return [{k: (r.get(k) or "").strip() for k in ("due", "order", "what", "done")} for r in table(f, ("due", "order", "what"))] if f.exists() else []


def open_promises(folder: Path, today: dt.date) -> list[dict]:
    return [r for r in _rows(folder) if r["due"] <= today.isoformat() and not r["done"]]


def due(folder: Path, today: dt.date) -> list[str]:
    return [f"{r['due']} {r['order']}: {r['what']}" for r in open_promises(folder, today)]


def state(o: dict) -> str:
    """One order in a few words, beside a promise."""
    back, done_ = float(o["totalRefundedSet"]["presentmentMoney"]["amount"]), [f for f in o["fulfillments"] if f["status"] == "SUCCESS"]
    arrived = max((f["deliveredAt"] or "" for f in done_), default="")[:10] if done_ and all(f["deliveredAt"] for f in done_) else ""
    return ", ".join([*["cancelled"] * bool(o["cancelledAt"]), *[f"{back:.2f} went back"] * (back > 0), f"delivered {arrived}" if arrived else f"on the road since {done_[-1]['createdAt'][:10]}" if done_ else "not shipped"])


def kept(what: str, o: dict) -> bool:
    """Does the store itself show that nothing is left to do for this promise? Unclear is no: a person closes it with `ops answer done,<order>`."""
    parcels = [f for f in o["fulfillments"] if f["status"] == "SUCCESS"]
    if what.startswith("money must have arrived"):
        return False
    if o["cancelledAt"] or o["displayFinancialStatus"] in ("REFUNDED", "VOIDED"):
        return True         # the order is over: nothing leaves and nothing more goes back
    if LEAVES in what or what.startswith("no answer"):
        return bool(parcels)
    if what.startswith("no address"):
        return bool(parcels) or (COURIER not in what and not lacks(o.get("shippingAddress") or {}, o.get("phone"), any(CASH.search(g) for g in o.get("paymentGatewayNames") or [])))
    if what.startswith(("write again", "not there by now")):
        return bool(parcels) and all(f["deliveredAt"] for f in parcels)
    return False


def done(folder: Path, order: str, today: dt.date) -> int:
    f, n = folder / "promises.csv", 0
    rows = _rows(folder)
    if not rows:
        return 0
    for r in rows:
        if r["order"].lstrip("#") == order.lstrip("#") and not r["done"]:
            r["done"], n = today.isoformat(), n + 1
    with open(f, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, ["due", "order", "what", "done"])
        w.writeheader()
        w.writerows(rows)
    return n
