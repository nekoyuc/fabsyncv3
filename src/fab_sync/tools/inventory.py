"""Local inventory MCP tools with canonical external-source references."""

from __future__ import annotations

from fab_sync.mcp_protocol import Tool
from fab_sync.services.inventory import InventoryService

from .common import optional_string, positive_number, required_string


def build_tools(service: InventoryService) -> tuple[Tool, ...]:
    def lookup_inventory(arguments):
        query = optional_string(arguments, "query")
        item_id = optional_string(arguments, "item_id")
        if query is None and item_id is None:
            query = ""
        return service.lookup(query=query, item_id=item_id)

    def reserve_inventory(arguments):
        return service.reserve(
            item_id=required_string(arguments, "item_id"),
            quantity=positive_number(arguments, "quantity"),
            project_id=required_string(arguments, "project_id"),
        )

    def release_inventory(arguments):
        return service.release(
            reservation_id=required_string(arguments, "reservation_id")
        )

    def consume_inventory(arguments):
        return service.consume(
            reservation_id=required_string(arguments, "reservation_id")
        )

    return (
        Tool(
            name="lookup_inventory",
            description=(
                "Look up local stock by item ID or text and list configured external inventory "
                "sources. Read-only; does not fetch or download external contents. matches/count "
                "cover local records only. A canonical external source takes precedence for its "
                "category: consult it online and follow its download policy before relying on "
                "stock availability. Empty local matches do not mean external stock is absent."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "item_id": {"type": "string"},
                },
                "additionalProperties": False,
            },
            handler=lookup_inventory,
        ),
        Tool(
            name="reserve_inventory",
            description=(
                "Reserve available inventory for a project before fabrication. "
                "A reservation can later be released or consumed. Updates local records only; "
                "does not reserve stock in linked external sources."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "item_id": {"type": "string"},
                    "quantity": {"type": "number", "exclusiveMinimum": 0},
                    "project_id": {"type": "string"},
                },
                "required": ["item_id", "quantity", "project_id"],
                "additionalProperties": False,
            },
            handler=reserve_inventory,
        ),
        Tool(
            name="release_inventory",
            description="Release an active inventory reservation without consuming its stock.",
            input_schema={
                "type": "object",
                "properties": {"reservation_id": {"type": "string"}},
                "required": ["reservation_id"],
                "additionalProperties": False,
            },
            handler=release_inventory,
        ),
        Tool(
            name="consume_inventory",
            description=(
                "Mark reserved local inventory as physically consumed. This is a durable local "
                "stock change; it does not update linked external sources."
            ),
            input_schema={
                "type": "object",
                "properties": {"reservation_id": {"type": "string"}},
                "required": ["reservation_id"],
                "additionalProperties": False,
            },
            handler=consume_inventory,
        ),
    )
