"""Business rules, kept apart from the pipeline so they are easy to read and test."""
from __future__ import annotations

import math

from .models import LineItem, PurchaseOrder
from .systems import Warehouse

LOCAL_DELIVERY_KM = 100
KG_PER_BOX = 14
UNIT_WEIGHT_KG = 0.25


def pick_warehouse(po: PurchaseOrder, wh: Warehouse) -> tuple[str | None, list[LineItem]]:
    """Choose the warehouse and the lines it can ship.

    Marketplace POs ship from the nearest warehouse only, up to what it holds;
    lines with no stock are dropped. Distributors use the nearest warehouse that
    can supply everything, otherwise the one that can supply the highest value.
    """
    by_distance = sorted(wh.warehouses, key=lambda c: wh.distance_km(c, po.ship_to_city))

    def fillable(code: str) -> list[LineItem]:
        out = []
        for line in po.lines:
            qty = min(line.quantity, wh.stock(code, line.sku))
            if qty > 0:
                out.append(LineItem(line.sku, qty, line.unit_price))
        return out

    if po.buyer_type == "marketplace":
        code = by_distance[0]
        lines = fillable(code)
        return (code, lines) if lines else (None, [])

    for code in by_distance:
        lines = fillable(code)
        if sum(l.quantity for l in lines) == sum(l.quantity for l in po.lines):
            return code, lines
    best = max(by_distance, key=lambda c: sum(l.quantity * l.unit_price for l in fillable(c)))
    lines = fillable(best)
    return (best, lines) if lines else (None, [])


def box_count(lines: list[LineItem]) -> int:
    weight = sum(l.quantity for l in lines) * UNIT_WEIGHT_KG
    return max(1, math.ceil(weight / KG_PER_BOX))


def courier_for(distance_km: int) -> str:
    return "LocalBike" if distance_km < LOCAL_DELIVERY_KM else "SurfaceCargo"
