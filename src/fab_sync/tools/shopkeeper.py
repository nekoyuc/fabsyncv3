"""Operation-specific shopkeeper input and result contracts."""

from __future__ import annotations

import math

from fab_sync.mcp_protocol import Tool
from fab_sync.services.shopkeeper import ShopkeeperService

from .common import currency, optional_string, required_string


OPERATIONS = {
    "quote": {"materials", "currency"},
    "accept_quote": {"quote"},
    "work": {"tasks", "quote_id"},
    "inspection": {"checks", "work_order_id"},
}


def string_list(arguments, name):
    values = arguments.get(name)
    if (not isinstance(values, list) or not values
            or any(not isinstance(value, str) or not value.strip() for value in values)):
        raise ValueError(f"{name} must be a non-empty array of non-empty strings")
    return [value.strip() for value in values]


def build_tools(service: ShopkeeperService) -> tuple[Tool, ...]:
    def hire_human_shopkeeper(arguments):
        operation = required_string(arguments, "operation")
        if operation not in OPERATIONS:
            raise ValueError(f"Unsupported shopkeeper operation: {operation}")
        extra = set(arguments) - {"operation", "item_description", "task"} - OPERATIONS[operation]
        if extra:
            raise ValueError(f"Unsupported fields for {operation}: {sorted(extra)}")
        common = {"item_description": required_string(arguments, "item_description"),
                  "task": required_string(arguments, "task")}
        if operation == "quote":
            materials = arguments.get("materials", [])
            if not isinstance(materials, list):
                raise ValueError("materials must be an array")
            clean = []
            for material in materials:
                if not isinstance(material, dict) or set(material) != {"name", "quantity", "unit_cost"}:
                    raise ValueError("Each material needs only name, quantity and unit_cost")
                name = required_string(material, "name")
                for key in ("quantity", "unit_cost"):
                    value = material[key]
                    if (isinstance(value, bool) or not isinstance(value, (int, float))
                            or not math.isfinite(value) or value < 0
                            or (key == "quantity" and value == 0)):
                        raise ValueError(f"Invalid material {key}")
                clean.append({**material, "name": name})
            return service.quote(**common, materials=clean,
                                 currency=currency({"currency": arguments.get("currency", "USD")}))
        if operation == "accept_quote":
            quote = arguments.get("quote")
            if not isinstance(quote, dict):
                raise ValueError("quote must contain the exact quote object returned by operation=quote")
            required_string(quote, "quote_id")
            return service.accept_quote(**common, quote=quote)
        if operation == "work":
            return service.work(**common, tasks=string_list(arguments, "tasks"),
                                quote_id=optional_string(arguments, "quote_id"))
        return service.inspection(**common, checks=string_list(arguments, "checks"),
                                  work_order_id=required_string(arguments, "work_order_id"))

    return (Tool(
        name="hire_human_shopkeeper",
        description=(
            "Request a shop quote, accept a returned quote, perform shop work, or inspect completed work. "
            "Choose operation explicitly; free-text task is scope, not a request for arbitrary output fields. "
            "All responses include status, outcome, work_order_id, record_path and an operation-specific result. "
            "quote accepts materials [{name, quantity, unit_cost}] and USD currency; result.quote contains "
            "quote_id, item_description, scope, currency, line_items, total, exclusions and pricing_basis. "
            "accept_quote takes that exact quote object; its existing tool-approval prompt accepts the "
            "displayed price/scope, and result.accepted confirms acceptance. It performs no work or purchases. "
            "work requires tasks (non-empty strings); optional quote_id must refer to an accepted quote. "
            "result contains completed_tasks, task_results and deliverables. "
            "inspection requires checks (non-empty criterion strings) and a completed work_order_id for "
            "the same item; result contains passed, per-check verdicts and supporting_records. "
            "Copy item_description from the quote/work record when referencing it. "
            "This adapter returns deterministic simulation records: supplied material costs plus fixture "
            "labor USD 100 and consumables USD 15, and fixture work/inspection verdicts. "
            "No person is dispatched and no physical measurements are taken. Failed checks remain failures."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "operation": {"type": "string", "enum": list(OPERATIONS)},
                "item_description": {"type": "string"}, "task": {"type": "string"},
                "materials": {"type": "array", "items": {
                    "type": "object", "properties": {
                        "name": {"type": "string"}, "quantity": {"type": "number", "exclusiveMinimum": 0},
                        "unit_cost": {"type": "number", "minimum": 0}},
                    "required": ["name", "quantity", "unit_cost"], "additionalProperties": False}},
                "currency": {"type": "string", "default": "USD"},
                "quote": {"type": "object", "description": "Exact result.quote from operation=quote."},
                "tasks": {"type": "array", "minItems": 1, "items": {"type": "string"}},
                "quote_id": {"type": "string"},
                "checks": {"type": "array", "minItems": 1, "items": {"type": "string"}},
                "work_order_id": {"type": "string"},
            },
            "required": ["operation", "item_description", "task"], "additionalProperties": False,
        },
        handler=hire_human_shopkeeper,
    ),)
