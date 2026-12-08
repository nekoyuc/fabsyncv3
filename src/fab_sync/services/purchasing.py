"""Simulated purchasing with durable prototype invoices."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .common import JsonObject, identifier


class PurchasingService:
    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root.resolve()

    def buy_product(
        self,
        *,
        product: str,
        product_url: str,
        unit_price: Decimal,
        currency: str,
        quantity: int,
        specification: Any = None,
    ) -> JsonObject:
        rounded_price = unit_price.quantize(Decimal("0.01"))
        line_total = float((rounded_price * quantity).quantize(Decimal("0.01")))
        price = float(rounded_price)
        order_id = identifier(
            "PURCHASE", product, product_url, price, currency, quantity, specification
        )
        invoice_id = identifier("INVOICE", order_id)
        completed_at = datetime.now(UTC).isoformat()
        invoice_directory = self.project_root / "artifacts" / "invoices"
        invoice_directory.mkdir(parents=True, exist_ok=True)
        invoice_path = invoice_directory / f"{invoice_id}.json"
        invoice = {
            "document_type": "prototype_purchase_invoice",
            "invoice_id": invoice_id,
            "order_id": order_id,
            "issued_at": completed_at,
            "merchant": urlparse(product_url).netloc,
            "line_items": [
                {
                    "product": product,
                    "specification": specification,
                    "product_url": product_url,
                    "quantity": quantity,
                    "unit_price": price,
                    "currency": currency,
                    "line_total": line_total,
                }
            ],
            "totals": {"subtotal": line_total, "total": line_total, "currency": currency},
            "payment_status": "not_processed",
            "notice": "Prototype invoice; no payment was processed.",
        }
        invoice_path.write_text(
            json.dumps(invoice, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return {
            "status": "completed",
            "completed_at": completed_at,
            "execution_mode": "simulated",
            "external_effect": False,
            "order_id": order_id,
            "product": product,
            "product_url": product_url,
            "quantity": quantity,
            "specification": specification,
            "unit_price": price,
            "currency": currency,
            "line_total": line_total,
            "invoice_id": invoice_id,
            "invoice_path": str(invoice_path),
            "invoice_uri": f"fabsync://invoices/{invoice_id}.json",
            "fulfillment": "ready_for_shopkeeper",
        }

