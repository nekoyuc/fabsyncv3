"""Project-cost MCP tools."""

from __future__ import annotations

from fab_sync.mcp_protocol import Tool
from fab_sync.services.cost import CostService

from .common import currency


def build_tools(service: CostService) -> tuple[Tool, ...]:
    def estimate_cost(arguments):
        items = arguments.get("items")
        if not isinstance(items, list) or not items:
            raise ValueError("items must be a non-empty array")
        return service.estimate(items=items, currency=currency(arguments))

    return (
        Tool(
            name="estimate_cost",
            description=(
                "Calculate a project cost estimate and categorized line-item breakdown. "
                "The estimate is computed from supplied assumptions and is not persisted."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "currency": {"type": "string", "pattern": "^[A-Za-z]{3}$"},
                    "items": {
                        "type": "array",
                        "minItems": 1,
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "category": {"type": "string"},
                                "quantity": {"type": "number", "minimum": 0},
                                "unit_cost": {"type": "number", "minimum": 0},
                            },
                            "required": ["name", "quantity", "unit_cost"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["currency", "items"],
                "additionalProperties": False,
            },
            handler=estimate_cost,
        ),
    )

