"""Build the FabSync MCP tool registry from capability services."""

from __future__ import annotations

from pathlib import Path

from fab_sync.mcp_protocol import Tool
from fab_sync.services.cnc import CncService
from fab_sync.services.cost import CostService
from fab_sync.services.inventory import InventoryService
from fab_sync.services.printing import ThreeDPrintingService
from fab_sync.services.purchasing import PurchasingService
from fab_sync.services.schedule import ScheduleService
from fab_sync.services.shipping import ShippingService
from fab_sync.services.shopkeeper import ShopkeeperService

from . import cnc, cost, inventory, printing, purchasing, schedule, shipping, shopkeeper


TOOL_NAMES = frozenset(
    {
        "buy_product",
        "order_shipping_label",
        "slice_model",
        "check_3d_printer_status",
        "send_to_bambu_h2d",
        "lookup_inventory",
        "reserve_inventory",
        "release_inventory",
        "consume_inventory",
        "estimate_cost",
        "estimate_schedule",
        "check_cnc_status",
        "send_to_cnc",
        "hire_human_shopkeeper",
    }
)


def build_tools(project_root: Path, inventory_path: Path | None = None) -> tuple[Tool, ...]:
    inventory_file = inventory_path or project_root / "state" / "inventory.json"
    result = (
        *purchasing.build_tools(PurchasingService(project_root)),
        *shipping.build_tools(ShippingService()),
        *printing.build_tools(ThreeDPrintingService()),
        *inventory.build_tools(InventoryService(inventory_file)),
        *cost.build_tools(CostService()),
        *schedule.build_tools(ScheduleService()),
        *cnc.build_tools(CncService()),
        *shopkeeper.build_tools(ShopkeeperService(project_root)),
    )
    names = [tool.name for tool in result]
    if len(names) != len(set(names)) or set(names) != TOOL_NAMES:
        raise RuntimeError("FabSync MCP tool registry is inconsistent")
    return result

