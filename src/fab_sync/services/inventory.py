"""Local inventory records and references to canonical external stock sources."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from .common import JsonObject, completed, identifier


class InventoryService:
    def __init__(self, inventory_path: Path) -> None:
        self.inventory_path = inventory_path.resolve()

    def _read(self) -> JsonObject:
        if not self.inventory_path.is_file():
            return {"schema_version": 1, "items": {}, "reservations": {}}
        data = json.loads(self.inventory_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("inventory must be a JSON object")
        self._stock(data)
        return data

    @staticmethod
    def _stock(data: JsonObject) -> JsonObject:
        """Read v2's internal consumables without creating a second stock ledger."""
        stock = (data["internal_resources"].setdefault("consumables", {})
                 if "internal_resources" in data else data)
        stock.setdefault("items", {})
        stock.setdefault("reservations", {})
        return stock

    def _write(self, data: JsonObject) -> None:
        self.inventory_path.parent.mkdir(parents=True, exist_ok=True)
        data["updated_at"] = datetime.now(UTC).isoformat()
        descriptor, temporary_name = tempfile.mkstemp(
            prefix="inventory-", suffix=".json", dir=self.inventory_path.parent
        )
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as output:
                json.dump(data, output, indent=2, sort_keys=True)
                output.write("\n")
            os.replace(temporary_path, self.inventory_path)
        finally:
            temporary_path.unlink(missing_ok=True)

    @staticmethod
    def _available(item: JsonObject) -> float:
        return float(item.get("quantity_on_hand", 0)) - float(
            item.get("quantity_reserved", 0)
        )

    def lookup(self, *, query: str | None = None, item_id: str | None = None) -> JsonObject:
        data = self._read()
        stock = self._stock(data)
        items = stock["items"]
        if item_id is not None:
            item = items.get(item_id)
            matches = [] if item is None else [{"item_id": item_id, **item}]
        else:
            needle = (query or "").casefold()
            matches = [
                {"item_id": key, **value}
                for key, value in items.items()
                if not needle
                or needle in key.casefold()
                or needle in str(value.get("name", "")).casefold()
                or needle in str(value.get("category", "")).casefold()
            ]
        for item in matches:
            item["quantity_available"] = self._available(item)
        # Always expose source references, including for searches such as PLA/PETG
        # or exact item IDs. The local catalog cannot search rows held only online.
        sources = [
            {"source_id": key, **source}
            for key, source in stock.get("sources", data.get("external_sources", {})).items()
        ]
        result = completed(
            query=query, item_id=item_id, matches=matches, count=len(matches),
            external_sources=sources,
        )
        if sources:
            result["external_stock_checked"] = False
            result["inventory_notice"] = (
                "matches, count and quantities cover local records only. For categories "
                "with a canonical external source, that source takes precedence; consult "
                "it online for current stock and follow its download policy. Empty local "
                "matches do not establish that external stock is unavailable. Local "
                "reservations and consumption do not update external sources."
            )
        return result

    def reserve(self, *, item_id: str, quantity: float, project_id: str) -> JsonObject:
        data = self._read()
        stock = self._stock(data)
        item = stock["items"].get(item_id)
        if item is None:
            raise ValueError(f"Unknown inventory item: {item_id}")
        available = self._available(item)
        if quantity > available:
            raise ValueError(
                f"Insufficient inventory for {item_id}: requested {quantity}, available {available}"
            )
        reservation_id = identifier("RESERVATION", item_id, quantity, project_id)
        existing = stock["reservations"].get(reservation_id)
        if existing is None:
            item["quantity_reserved"] = float(item.get("quantity_reserved", 0)) + quantity
            stock["reservations"][reservation_id] = {
                "item_id": item_id,
                "quantity": quantity,
                "project_id": project_id,
                "status": "active",
            }
            self._write(data)
        elif existing.get("status") != "active":
            raise ValueError(f"Reservation is no longer active: {reservation_id}")
        return completed(
            reservation_id=reservation_id,
            item_id=item_id,
            quantity=quantity,
            project_id=project_id,
            quantity_available=self._available(item),
        )

    def release(self, *, reservation_id: str) -> JsonObject:
        data = self._read()
        stock = self._stock(data)
        reservation = stock["reservations"].get(reservation_id)
        if reservation is None:
            raise ValueError(f"Unknown reservation: {reservation_id}")
        if reservation.get("status") == "active":
            item = stock["items"][reservation["item_id"]]
            item["quantity_reserved"] = max(
                0.0,
                float(item.get("quantity_reserved", 0)) - float(reservation["quantity"]),
            )
            reservation["status"] = "released"
            self._write(data)
        return completed(reservation_id=reservation_id, outcome=reservation["status"])

    def consume(self, *, reservation_id: str) -> JsonObject:
        data = self._read()
        stock = self._stock(data)
        reservation = stock["reservations"].get(reservation_id)
        if reservation is None:
            raise ValueError(f"Unknown reservation: {reservation_id}")
        if reservation.get("status") == "active":
            item = stock["items"][reservation["item_id"]]
            quantity = float(reservation["quantity"])
            item["quantity_reserved"] = max(
                0.0, float(item.get("quantity_reserved", 0)) - quantity
            )
            item["quantity_on_hand"] = float(item.get("quantity_on_hand", 0)) - quantity
            reservation["status"] = "consumed"
            self._write(data)
        return completed(reservation_id=reservation_id, outcome=reservation["status"])
