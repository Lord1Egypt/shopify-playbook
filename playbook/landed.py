"""Landed cost per unit: parcel from China, bulk by air, bulk by sea, or local wholesale. Standard library only.

Unit price is the number suppliers advertise. This is the number that decides margin.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Route:
    name: str
    unit_price: float
    qty: int
    kg: float
    freight_per_kg: float = 0.0
    freight_fixed: float = 0.0          # per shipment: pickup, documents, customs broker
    duty_pct: float = 0.0
    duty_fixed_per_order: float = 0.0   # flat duty and entry fees on each parcel
    agent_pct: float = 0.0
    inspection: float = 0.0             # per shipment
    sample: float = 0.0                 # per product, once
    defect_rate: float = 0.02
    last_mile: float = 0.0              # delivery to the customer when stock is local
    unsold_rate: float = 0.0            # share of the lot that never sells
    salvage: float = 0.2                # share of unit price recovered on unsold stock
    days: int = 0
    cash_cost_year: float = 0.0         # yearly cost of the money tied up


def landed(r: Route) -> dict:
    goods = r.unit_price * (1 + r.agent_pct)
    freight = r.kg * r.freight_per_kg + (r.freight_fixed + r.inspection + r.sample) / r.qty
    duty = goods * r.duty_pct + r.duty_fixed_per_order
    base = goods + freight + duty
    good_units = (1 - r.defect_rate) * (1 - r.unsold_rate)
    recovered = r.unsold_rate * r.salvage * r.unit_price
    per_sold = (base - recovered) / good_units
    money = per_sold * r.cash_cost_year * r.days / 365
    return {"name": r.name, "goods": round(goods, 2), "freight": round(freight, 2), "duty": round(duty, 2),
            "delivered_per_order": round(per_sold + money + r.last_mile, 2),
            "cash_needed": round(base * r.qty, 2), "days": r.days}


def compare(routes: list[Route]) -> list[dict]:
    return sorted((landed(r) for r in routes), key=lambda d: d["delivered_per_order"])


def switch_quantity(parcel: Route, bulk: Route, max_qty: int = 20000) -> int | None:
    """Smallest lot at which bulk beats the parcel route on cost per sold order."""
    from dataclasses import replace
    target = landed(parcel)["delivered_per_order"]
    lo, hi = 1, max_qty
    if landed(replace(bulk, qty=hi))["delivered_per_order"] >= target:
        return None
    while lo < hi:
        mid = (lo + hi) // 2
        if landed(replace(bulk, qty=mid))["delivered_per_order"] < target:
            hi = mid
        else:
            lo = mid + 1
    return lo
