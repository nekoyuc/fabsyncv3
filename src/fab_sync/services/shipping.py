"""Simulated shipping operations."""

from __future__ import annotations

from .common import JsonObject, completed, identifier


class ShippingService:
    def order_label(
        self,
        *,
        recipient_name: str,
        address: str,
        package_description: str,
        carrier: str,
    ) -> JsonObject:
        label_id = identifier(
            "LABEL", recipient_name, address, package_description, carrier
        )
        return completed(
            execution_mode="simulated",
            external_effect=False,
            label_id=label_id,
            recipient_name=recipient_name,
            address=address,
            package_description=package_description,
            carrier=carrier,
            tracking_number=identifier("TRACK", label_id).replace("-", ""),
            label_uri=f"fabsync://shipping-labels/{label_id}.pdf",
        )

