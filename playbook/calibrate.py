"""Replace the repo's assumptions with the owner's own numbers, from the CSV files Shopify and Meta export.

Rates are blended with the repo's prior, so ten orders do not swing the plan and a thousand decide it.
Output is an override dictionary for `playbook sim` and `playbook unit`. Customer names, emails and addresses are never read.
"""

from __future__ import annotations

import csv
import datetime as dt
import math
from pathlib import Path

from . import params, scenario

PAID = {"paid", "partially_refunded", "refunded"}


def _num(s: str | None) -> float:
    s = (s or "").replace("\u00a0", "").replace(",", "").strip()
    return float(s) if s else 0.0


def read_orders(path: str | Path, settle_days: int = 21, tax_included: bool = True) -> dict:
    """Shopify Admin > Orders > Export (CSV for spreadsheets). One order spans several rows; totals sit on its first row.

    Money is counted without tax added on top, per order and per unit. Refunds count by value, so a small goodwill refund is not a
    return. COD orders younger than `settle_days` before the newest order are left out: they may still be on the road."""
    first: dict[str, dict] = {}
    units: dict[str, float] = {}
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh)
        need = {"Name", "Financial Status", "Total", "Cancelled at", "Refunded Amount", "Payment Method", "Currency", "Created at", "Taxes", "Lineitem quantity"}
        if miss := need - set(rd.fieldnames or []):
            raise ValueError(f"not a Shopify orders export: missing columns {sorted(miss)}")
        for r in rd:
            units[r["Name"]] = units.get(r["Name"], 0) + _num(r["Lineitem quantity"])
            if r["Financial Status"] or r["Total"]:
                first.setdefault(r["Name"], r)
    rows = [{**r, "units": units[n], "at": dt.datetime.fromisoformat(r["Created at"][:10]).date()} for n, r in first.items()]
    net = lambda r: _num(r["Total"]) - (0 if tax_included else _num(r["Taxes"]))
    if len({r["Currency"] for r in rows}) > 1:
        raise ValueError("more than one currency in the file: export one currency at a time")
    newest = max((r["at"] for r in rows), default=None)
    is_cod = lambda r: any(w in r["Payment Method"].lower() for w in ("cash on delivery", "cod", "الدفع عند"))
    done = lambda r: r["Cancelled at"] or r["Financial Status"] in PAID or (newest - r["at"]).days >= settle_days
    waiting = [r for r in rows if is_cod(r) and not done(r)]
    rows = [r for r in rows if not (is_cod(r) and not done(r))]
    cod = [r for r in rows if is_cod(r)]
    pre = [r for r in rows if r not in cod and r["Financial Status"] in PAID]
    delivered_cod = [r for r in cod if not r["Cancelled at"] and r["Financial Status"] in PAID]
    refunds = sum(_num(r["Refunded Amount"]) for r in pre + delivered_cod)
    sales = sum(_num(r["Total"]) for r in pre + delivered_cod)
    n = sum(r["units"] for r in rows)
    return {"orders": len(rows), "currency": rows[0]["Currency"] if rows else None, "cod_orders": len(cod), "cod_delivered": len(delivered_cod),
            "prepaid_orders": len(pre), "cod_not_settled_left_out": len(waiting),
            "average_order": round(sum(net(r) for r in rows) / len(rows), 2) if rows else None, "units_per_order": round(n / len(rows), 3) if rows else None,
            "refunded_orders": sum(_num(r["Refunded Amount"]) > 0 for r in pre + delivered_cod), "refund_share_of_sales": round(refunds / sales, 4) if sales else 0.0,
            "sales": round(sales, 2),
            "refunds": round(refunds, 2)}


def read_ads(path: str | Path) -> dict:
    """Meta Ads Manager > Export table data (CSV). Any level; rows are summed, total rows without a name are skipped."""
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh)
        cols = rd.fieldnames or []
        spend = next((c for c in cols if c.startswith("Amount spent")), None)
        name = next((c for c in cols if c in ("Campaign name", "Ad set name", "Ad name")), None)
        if not spend or not name:
            raise ValueError("not a Meta export: needs 'Amount spent (...)' and a name column. Spend of Google, TikTok and others: add it up and give --other-spend")
        rows = [r for r in rd if r[name].strip()]
    imp = sum(_num(r.get("Impressions")) for r in rows)
    total = sum(_num(r[spend]) for r in rows)
    return {"currency": spend[spend.find("(") + 1:-1] if "(" in spend else None, "spend": round(total, 2), "impressions": int(imp),
            "cpm": round(1000 * total / imp, 2) if imp else None}


def from_counts(text: str) -> tuple[dict, dict | None]:
    """For a store that lives in WhatsApp or on paper: placed=40,delivered=22,average=850,ads=3200, all in the store's currency.
    Count only orders old enough to be decided. prepaid=5 if some were paid in advance, prepaid=all where a marketplace or card takes the money, refunded=300 in money (0 = counted and none).
    Without refunded= the refund rate stays the repo's: nobody counted is not the same as none."""
    v, everything = {}, False
    for part in text.split(","):
        k, _, x = part.partition("=")
        if k.strip() not in ("placed", "delivered", "average", "ads", "prepaid", "refunded"):
            raise ValueError(f"unknown count {k.strip()!r}: placed, delivered, average, ads, prepaid, refunded")
        if k.strip() == "prepaid" and x.strip() == "all":
            everything = True
            continue
        v[k.strip()] = float(x)
    if not {"placed", "delivered", "average"} <= set(v):
        raise ValueError("needs at least placed=, delivered= and average=")
    if everything:       # an order that was never delivered was cancelled before anybody paid at a door: its ad money is spread over the delivered ones
        v["prepaid"] = v["delivered"]
    pre = int(v.get("prepaid", 0))
    if not 0 <= pre <= v["delivered"] <= v["placed"]:
        raise ValueError("prepaid <= delivered <= placed does not hold")
    sales = v["delivered"] * v["average"]
    orders = {"orders": int(v["delivered"] if everything else v["placed"]), "currency": None, "cod_orders": 0 if everything else int(v["placed"]) - pre, "cod_delivered": int(v["delivered"]) - pre, "prepaid_orders": pre, "cod_not_settled_left_out": None, **({"cancelled_before_delivery": int(v["placed"] - v["delivered"])} if everything else {}),
              "average_order": v["average"], "units_per_order": None, "refunded_orders": None, "refund_share_of_sales": None if "refunded" not in v else round(v["refunded"] / sales, 4) if sales else 0.0,
              "sales": round(sales, 2), "refunds": v.get("refunded")}
    return orders, {"currency": None, "spend": v["ads"], "impressions": 0, "cpm": None} if "ads" in v else None


def blend_rate(hits: int, n: int, prior: float, lo: float, hi: float) -> tuple[float, float, float]:
    """Beta prior matched to the repo's central value and range (range read as a 90% band). Returns mean, 5%, 95%."""
    sd = max((hi - lo) / 3.29, 1e-3)
    m = min(max(prior, 0.002), 0.998)
    k = max(m * (1 - m) / sd ** 2 - 1, 2.0)
    a, b = m * k + hits, (1 - m) * k + n - hits
    mean = a / (a + b)
    s = math.sqrt(mean * (1 - mean) / (a + b + 1))
    return mean, max(0.0, mean - 1.645 * s), min(1.0, mean + 1.645 * s)


def _range(node, key):
    p = node[key]
    return (p["v"], p.get("lo", p["v"]), p.get("hi", p["v"])) if isinstance(p, dict) else (p, p, p)


def override(market: str, model: str, orders: dict, ads: dict | None, fx_to_usd: float, goods_per_order: float | None = None, vat_registered: bool = False) -> dict:
    """vat_registered matters where ads carry a tax the owner may get back (Egypt). fx_to_usd: dollars for one unit of the store currency. Ad and store currency must be the same."""
    raw_model, raw_market = params.load_raw("models")[model], params.load_raw("markets")[market]
    ok = orders["prepaid_orders"] + orders["cod_delivered"]
    ov, notes = {}, []
    if ok and orders["refund_share_of_sales"] is None:
        notes.append(f"refunds were not counted: the repo's rate stays, {_range(raw_model, 'return_rate')[0]:.1%} of sales. Give refunded=<money>, 0 if none")
    elif ok:
        mean, lo, hi = blend_rate(orders["refund_share_of_sales"] * ok, ok, *_range(raw_model, "return_rate"))
        ov["model.return_rate"] = round(mean, 4)
        notes.append(f"refunds {mean:.1%} of sales (90% band {lo:.1%} to {hi:.1%}) from {ok} delivered orders")
    if orders["cod_orders"]:
        c0, r0 = _range(raw_market, "cod_confirm"), _range(raw_market, "cod_refuse")
        base = c0[0] * (1 - r0[0])
        mean, lo, hi = blend_rate(orders["cod_delivered"], orders["cod_orders"], base, c0[1] * (1 - r0[2]), c0[2] * (1 - r0[1]))
        ov["market.cod_refuse"] = round(1 - mean / c0[0], 4) if mean < c0[0] else 0.0
        notes.append(f"{mean:.1%} of placed COD orders end delivered (90% band {lo:.1%} to {hi:.1%}); confirmation kept at {c0[0]:.0%}, the rest put on refusal")
    level = scenario.tables()["markets"][market]["price_level"]
    if orders["average_order"]:
        ov["model.base_price"] = round(orders["average_order"] * fx_to_usd / level, 2)
        if goods_per_order is not None:
            net_price = orders["average_order"] * fx_to_usd / (1 + scenario.tables()["markets"][market]["vat"])
            share = scenario.tables()["models"][model]["goods_mode"] != "abs"
            ov["model.goods_share" if share else "model.goods"] = round(goods_per_order / net_price if share else goods_per_order, 4)
            # The owner's figure includes the way to the customer or the warehouse, so the model's own freight and duty must not come on top.
            supply = scenario.tables()["models"][model]["supply"]
            ov |= {"china": {"market.china_ship": 0.0, "market.china_duty_pct": 0.0, "market.china_duty_fixed": 0.0}, "pod": {"model.pod_ship": 0.0},
                   "stock": {"model.freight": 0.0, "market.bulk_duty_pct": 0.0}}.get(supply, {})
            notes.append("--goods is taken as everything per order until the goods are ready to go out: price, freight, duty; from China and print on demand also the parcel to the customer")
        else:
            notes.append(f"goods cost is still the repo's guess for ONE unit, and an order holds {orders['units_per_order']} units: give --goods, the real goods cost per order in USD, before using the break-even")
    out = {"override": ov, "notes": notes}
    if ads and orders["orders"]:
        if ads["currency"] and orders["currency"] and ads["currency"] != orders["currency"]:
            raise ValueError(f"ads are in {ads['currency']}, orders in {orders['currency']}: convert one first")
        tax = scenario.tables()["markets"][market].get("ad_tax", 0.0) if not vat_registered else 0.0
        if tax:
            ov["market.vat"] = 0.0
        fee = scenario.tables()["markets"][market].get("google_fee" if scenario.tables()["models"][model]["channel"].startswith("google") else "meta_fee", 0.0)
        cpa = ads["spend"] / orders["orders"] * fx_to_usd * (1 + tax) * (1 + fee)
        if fee:
            notes.append(f"{fee:.1%} digital tax fee added to the spend: the platform bills it on top and does not show it in the campaign table")
        if tax:
            notes.append(f"{tax:.0%} tax on ads added to the spend, as Ads Manager shows it without, and no VAT taken out of the price: this is an owner under the VAT limit. A registered one adds --vat-registered")
        model_cpa = scenario.build(market, model, ov).median_cpa
        ov["model.cpa_adj"] = round(scenario.tables()["models"][model]["cpa_adj"] * cpa / model_cpa, 4)
        out["measured_cpa_usd"] = round(cpa, 2)
        out["model_cpa_usd"] = round(model_cpa, 2)
        notes.append("cost per order = all ad spend / all store orders, so organic orders make it look better than the ads are")
    if ok < 100:
        notes.append(f"only {ok} delivered orders: treat every number here as a first guess")
    out["breakeven_cpa_usd"] = round(scenario.build(market, model, ov).unit.contribution, 2)
    return out
