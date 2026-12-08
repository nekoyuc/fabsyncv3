"""Deterministic cost estimation."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from .common import JsonObject, completed, identifier


class CostService:
    def estimate(self, *, items: list[dict[str, Any]], currency: str) -> JsonObject:
        breakdown: list[JsonObject] = []
        total = Decimal("0")
        for item in items:
            quantity = Decimal(str(item["quantity"]))
            unit_cost = Decimal(str(item["unit_cost"]))
            if quantity < 0 or unit_cost < 0:
                raise ValueError("cost quantities and unit costs must be non-negative")
            line_total = (quantity * unit_cost).quantize(Decimal("0.01"))
            total += line_total
            breakdown.append(
                {
                    "name": item["name"],
                    "category": item.get("category", "other"),
                    "quantity": float(quantity),
                    "unit_cost": float(unit_cost.quantize(Decimal("0.01"))),
                    "line_total": float(line_total),
                }
            )
        total = total.quantize(Decimal("0.01"))
        return completed(
            estimate_id=identifier("ESTIMATE", currency, breakdown),
            currency=currency,
            breakdown=breakdown,
            total=float(total),
        )

