"""Purchasing MCP tools."""

from __future__ import annotations

from fab_sync.mcp_protocol import Tool
from fab_sync.services.purchasing import PurchasingService

from .common import currency, product_url, required_string, unit_price


def build_tools(service: PurchasingService) -> tuple[Tool, ...]:
    def buy_product(arguments):
        quantity = arguments.get("quantity", 1)
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
            raise ValueError("quantity must be a positive integer")
        return service.buy_product(
            product=required_string(arguments, "product"),
            product_url=product_url(arguments),
            unit_price=unit_price(arguments),
            currency=currency(arguments),
            quantity=quantity,
            specification=arguments.get("specification"),
        )

    return (
        Tool(
            name="buy_product",
            description=(
                "Simulate purchasing a specific product from an exact listing. Use current "
                "listing evidence first. No payment or external order is processed."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "product": {"type": "string"},
                    "product_url": {"type": "string", "format": "uri"},
                    "unit_price": {"type": "number", "exclusiveMinimum": 0},
                    "currency": {"type": "string", "pattern": "^[A-Za-z]{3}$"},
                    "quantity": {"type": "integer", "minimum": 1, "default": 1},
                    "specification": {"type": "string"},
                },
                "required": ["product", "product_url", "unit_price", "currency"],
                "additionalProperties": False,
            },
            handler=buy_product,
        ),
    )

