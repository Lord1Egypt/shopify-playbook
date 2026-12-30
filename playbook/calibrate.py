"""Replace the repo's assumptions with the owner's own numbers, from the CSV files Shopify and Meta export.

Rates are blended with the repo's prior, so ten orders do not swing the plan and a thousand decide it.
Output is an override dictionary for `playbook sim` and `playbook unit`. Customer names, emails and addresses are never read.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

from . import params, scenario

PAID = {"paid", "partially_refunded", "refunded"}


def _num(s: str | None) -> float:
    s = (s or "").replace("\u00a0", "").replace(",", "").strip()
    return float(s) if s else 0.0


def read_orders(path: str | Path) -> dict:
    """Shopify Admin > Orders > Export (CSV for spreadsheets). One order spans several rows; totals sit on its first row."""
    first: dict[str, dict] = {}
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh)
        need = {"Name", "Financial Status", "Total", "Cancelled at", "Refunded Amount", "Payment Method", "Currency"}
        if miss := need - set(rd.fieldnames or []):
            raise ValueError(f"not a Shopify orders export: missing columns {sorted(miss)}")
        for r in rd:
            if r["Financial Status"] or r["Total"]:
                first.setdefault(r["Name"], r)
    rows = list(first.values())
    if len({r["Currency"] for r in rows}) > 1:
        raise ValueError("more than one currency in the file: export one currency at a time")
    cod = [r for r in rows if any(w in r["Payment Method"].lower() for w in ("cash on delivery", "cod", "الدفع عند"))]
    pre = [r for r in rows if r not in cod and r["Financial Status"] in PAID]
    delivered_cod = [r for r in cod if not r["Cancelled at"] and r["Financial Status"] in PAID]
    refunds = sum(_num(r["Refunded Amount"]) for r in pre + delivered_cod)
    return {"orders": len(rows), "currency": rows[0]["Currency"] if rows else None, "cod_orders": len(cod), "cod_delivered": len(delivered_cod),
            "prepaid_orders": len(pre), "average_order": round(sum(_num(r["Total"]) for r in rows) / len(rows), 2) if rows else None,
            "refunded_orders": sum(_num(r["Refunded Amount"]) > 0 for r in pre + delivered_cod), "sales": round(sum(_num(r["Total"]) for r in pre + delivered_cod), 2),
            "refunds": round(refunds, 2)}


def read_ads(path: str | Path) -> dict:
    """Meta Ads Manager > Export table data (CSV). Any level; rows are summed, total rows without a name are skipped."""
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh)
        cols = rd.fieldnames or []
        spend = next((c for c in cols if c.startswith("Amount spent")), None)
        name = next((c for c in cols if c in ("Campaign name", "Ad set name", "Ad name")), None)
        if not spend or not name:
            raise ValueError("not a Meta export: needs 'Amount spent (...)' and a name column")
        rows = [r for r in rd if r[name].strip()]
    imp = sum(_num(r.get("Impressions")) for r in rows)
    total = sum(_num(r[spend]) for r in rows)
    return {"currency": spend[spend.find("(") + 1:-1] if "(" in spend else None, "spend": round(total, 2), "impressions": int(imp),
            "cpm": round(1000 * total / imp, 2) if imp else None}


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


def override(market: str, model: str, orders: dict, ads: dict | None, fx_to_usd: float) -> dict:
    """fx_to_usd: dollars for one unit of the store currency. Ad and store currency must be the same."""
    raw_model, raw_market = params.load_raw("models")[model], params.load_raw("markets")[market]
    ok = orders["prepaid_orders"] + orders["cod_delivered"]
    ov, notes = {}, []
    if ok:
        mean, lo, hi = blend_rate(orders["refunded_orders"], ok, *_range(raw_model, "return_rate"))
        ov["model.return_rate"] = round(mean, 4)
        notes.append(f"return rate {mean:.1%} (90% band {lo:.1%} to {hi:.1%}) from {ok} delivered orders")
    if orders["cod_orders"]:
        c0, r0 = _range(raw_market, "cod_confirm"), _range(raw_market, "cod_refuse")
        base = c0[0] * (1 - r0[0])
        mean, lo, hi = blend_rate(orders["cod_delivered"], orders["cod_orders"], base, c0[1] * (1 - r0[2]), c0[2] * (1 - r0[1]))
        ov["market.cod_refuse"] = round(1 - mean / c0[0], 4) if mean < c0[0] else 0.0
        notes.append(f"{mean:.1%} of placed COD orders end delivered (90% band {lo:.1%} to {hi:.1%}); confirmation kept at {c0[0]:.0%}, the rest put on refusal")
    level = scenario.tables()["markets"][market]["price_level"]
    if orders["average_order"]:
        ov["model.base_price"] = round(orders["average_order"] * fx_to_usd / level, 2)
    out = {"override": ov, "notes": notes}
    if ads and orders["orders"]:
        if ads["currency"] and ads["currency"] != orders["currency"]:
            raise ValueError(f"ads are in {ads['currency']}, orders in {orders['currency']}: convert one first")
        cpa = ads["spend"] / orders["orders"] * fx_to_usd
        model_cpa = scenario.build(market, model, ov).median_cpa
        ov["model.cpa_adj"] = round(scenario.tables()["models"][model]["cpa_adj"] * cpa / model_cpa, 4)
        out["measured_cpa_usd"] = round(cpa, 2)
        out["model_cpa_usd"] = round(model_cpa, 2)
        notes.append("cost per order = all ad spend / all store orders, so organic orders make it look better than the ads are")
    if ok < 100:
        notes.append(f"only {ok} delivered orders: treat every number here as a first guess")
    out["breakeven_cpa_usd"] = round(scenario.build(market, model, ov).unit.contribution, 2)
    return out
