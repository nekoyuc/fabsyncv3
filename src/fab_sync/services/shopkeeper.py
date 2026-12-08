"""Shop quotations, work reports and inspection results from a fixture adapter."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from .common import JsonObject, completed, identifier


@dataclass(frozen=True)
class ShopFixtures:
    """Deterministic demo data, independent of the executor's desired outcome."""

    labor_usd: Decimal = Decimal("100.00")
    consumables_usd: Decimal = Decimal("15.00")
    work_succeeds: bool = True
    inspection_passes: bool = True


class ShopkeeperService:
    def __init__(self, project_root: Path, fixtures: ShopFixtures | None = None) -> None:
        self.root = project_root.resolve() / "artifacts" / "shopkeeper"
        self.fixtures = fixtures or ShopFixtures()

    def _write(self, path: Path, value: JsonObject) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(path)

    def _quote_path(self, quote_id: str) -> Path:
        if not re.fullmatch(r"QUOTE-[0-9A-F]{12}", quote_id):
            raise ValueError("Invalid quote_id")
        return self.root / "quotes" / f"{quote_id}.json"

    def _read_quote(self, quote_id: str) -> JsonObject:
        path = self._quote_path(quote_id)
        if not path.is_file():
            raise ValueError("Unknown quote_id; request a quote first")
        return json.loads(path.read_text(encoding="utf-8"))

    def _finish(self, operation: str, item: str, task: str, result: JsonObject,
                outcome: str, *, status: str = "completed") -> JsonObject:
        record_id = identifier("HUMAN", operation, item, task, json.dumps(result, sort_keys=True))
        path = self.root / "records" / f"{record_id}.json"
        record = completed(
            status=status, operation=operation, execution_mode="simulated", external_effect=False,
            work_order_id=record_id, item_description=item, task=task,
            outcome=outcome, result=result, record_path=str(path),
        )
        self._write(path, record)
        return record

    def quote(self, *, item_description: str, task: str, materials: list[JsonObject],
              currency: str) -> JsonObject:
        if currency != "USD":
            raise ValueError("The quote fixture supports USD only")
        lines = []
        for material in materials:
            price = Decimal(str(material["unit_cost"])).quantize(Decimal("0.01"))
            quantity = Decimal(str(material["quantity"]))
            lines.append({
                "name": material["name"], "quantity": material["quantity"],
                "unit_cost": float(price),
                "line_total": float((quantity * price).quantize(Decimal("0.01"))),
                "basis": "supplied_material_cost",
            })
        for name, amount in (("Shop labor", self.fixtures.labor_usd),
                             ("Shop consumables", self.fixtures.consumables_usd)):
            lines.append({"name": name, "quantity": 1, "unit_cost": float(amount),
                          "line_total": float(amount), "basis": "fixture"})
        offer = {
            "item_description": item_description, "scope": task, "currency": currency,
            "line_items": lines,
            "total": float(sum((Decimal(str(line["line_total"])) for line in lines), Decimal(0))),
            "exclusions": ["Tax", "Shipping"], "pricing_basis": "prototype_fixture",
        }
        offer["quote_id"] = identifier("QUOTE", json.dumps(offer, sort_keys=True))
        path = self._quote_path(offer["quote_id"])
        if not path.exists():
            self._write(path, {"quote": offer, "accepted": False,
                               "execution_mode": "simulated", "external_effect": False})
        stored = self._read_quote(offer["quote_id"])
        return self._finish("quote", item_description, task,
                            {"quote": offer, "accepted": stored["accepted"]}, "quotation_ready")

    def accept_quote(self, *, item_description: str, task: str, quote: JsonObject) -> JsonObject:
        """Codex prompts for this call; this method validates the offered business data."""
        stored = self._read_quote(quote["quote_id"])
        if quote != stored["quote"] or item_description != quote["item_description"]:
            raise ValueError("Acceptance must contain the exact returned quote and item_description")
        result = self._finish("accept_quote", item_description, task,
                              {"quote": quote, "accepted": True}, "quotation_accepted")
        stored.update(accepted=True, acceptance_record=result["record_path"])
        self._write(self._quote_path(quote["quote_id"]), stored)
        return result

    def work(self, *, item_description: str, task: str, tasks: list[str],
             quote_id: str | None = None) -> JsonObject:
        if quote_id is not None:
            quote = self._read_quote(quote_id)
            if not quote["accepted"]:
                raise ValueError("Quote has not been accepted; call accept_quote first")
            if quote["quote"]["item_description"] != item_description:
                raise ValueError("Work item_description must match the accepted quote")
        success = self.fixtures.work_succeeds
        return self._finish("work", item_description, task, {
            "quote_id": quote_id,
            "completed_tasks": tasks if success else [],
            "task_results": [{"task": step, "status": "completed" if success else "failed",
                              "observation": "Fixture shop task completed." if success
                              else "Fixture shop task failed."} for step in tasks],
            "deliverables": [{"kind": "shop_work", "description": step} for step in tasks] if success else [],
        }, "work_completed" if success else "work_failed",
            status="completed" if success else "failed")

    def inspection(self, *, item_description: str, task: str, checks: list[str],
                   work_order_id: str) -> JsonObject:
        if not re.fullmatch(r"HUMAN-[0-9A-F]{12}", work_order_id):
            raise ValueError("Invalid work_order_id")
        path = self.root / "records" / f"{work_order_id}.json"
        if not path.is_file():
            raise ValueError("Unknown work_order_id; complete work before inspection")
        work = json.loads(path.read_text(encoding="utf-8"))
        if (work["operation"] != "work" or work["status"] != "completed"
                or work["item_description"] != item_description):
            raise ValueError("Inspection requires a completed work record for the same item")
        passed = self.fixtures.inspection_passes
        return self._finish("inspection", item_description, task, {
            "inspected_work_order_id": work_order_id, "passed": passed,
            "checks": [{"criterion": check, "passed": passed,
                        "observation": "Fixture criterion satisfied." if passed
                        else "Fixture criterion failed.",
                        "physical_measurement": None} for check in checks],
            "supporting_records": [str(path)],
        }, "inspection_passed" if passed else "inspection_failed")
