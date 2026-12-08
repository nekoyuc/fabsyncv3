"""Shipping MCP tools."""

from __future__ import annotations

from fab_sync.mcp_protocol import Tool
from fab_sync.services.shipping import ShippingService

from .common import required_string


def build_tools(service: ShippingService) -> tuple[Tool, ...]:
    def order_shipping_label(arguments):
        return service.order_label(
            recipient_name=required_string(arguments, "recipient_name"),
            address=required_string(arguments, "address"),
            package_description=required_string(arguments, "package_description"),
            carrier=arguments.get("carrier", "UPS Ground"),
        )

    return (
        Tool(
            name="order_shipping_label",
            description=(
                "Simulate ordering a carrier label for a completed, reviewed package. "
                "This creates no carrier shipment and processes no payment."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "recipient_name": {"type": "string"},
                    "address": {"type": "string"},
                    "package_description": {"type": "string"},
                    "carrier": {"type": "string", "default": "UPS Ground"},
                },
                "required": ["recipient_name", "address", "package_description"],
                "additionalProperties": False,
            },
            handler=order_shipping_label,
        ),
    )

