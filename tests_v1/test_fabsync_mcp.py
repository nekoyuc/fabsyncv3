import io
import json
import tempfile
import unittest
from pathlib import Path

from fab_sync.mcp_protocol import serve
from fab_sync.tools import TOOL_NAMES, build_tools


class FabSyncMcpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.inventory_path = self.root / "state" / "inventory.json"
        self.inventory_path.parent.mkdir(parents=True)
        self.inventory_path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "items": {
                        "pla-black": {
                            "name": "Black PLA",
                            "category": "filament",
                            "unit": "grams",
                            "quantity_on_hand": 1000,
                            "quantity_reserved": 0,
                            "location": "Shelf A2",
                        }
                    },
                    "reservations": {},
                }
            ),
            encoding="utf-8",
        )
        self.tools = build_tools(self.root, self.inventory_path)
        self.tool_map = {tool.name: tool for tool in self.tools}

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def purchase_arguments(self) -> dict[str, object]:
        return {
            "product": "two-by-four",
            "product_url": "https://hardware.example/products/kiln-dried-2x4",
            "unit_price": 8.49,
            "currency": "USD",
        }

    def test_registry_has_unique_expected_capabilities(self) -> None:
        self.assertEqual({tool.name for tool in self.tools}, set(TOOL_NAMES))
        self.assertEqual(len(self.tools), len(TOOL_NAMES))
        self.assertTrue(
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
            }.issubset(TOOL_NAMES)
        )

    def test_purchase_requires_specific_link_and_price_and_writes_invoice(self) -> None:
        purchase = self.tool_map["buy_product"]
        required = set(purchase.input_schema["required"])
        self.assertEqual(required, {"product", "product_url", "unit_price", "currency"})
        result = purchase.handler({**self.purchase_arguments(), "quantity": 2})
        self.assertEqual(result["line_total"], 16.98)
        self.assertEqual(result["execution_mode"], "simulated")
        self.assertFalse(result["external_effect"])
        invoice_path = Path(result["invoice_path"])
        self.assertTrue(invoice_path.is_file())
        invoice = json.loads(invoice_path.read_text(encoding="utf-8"))
        self.assertEqual(invoice["line_items"][0]["product_url"], result["product_url"])
        self.assertEqual(invoice["totals"]["total"], 16.98)
        self.assertEqual(invoice["payment_status"], "not_processed")

    def test_purchase_rejects_store_homepage_and_missing_price(self) -> None:
        purchase = self.tool_map["buy_product"]
        with self.assertRaisesRegex(ValueError, "specific product"):
            purchase.handler(
                {
                    "product": "paint",
                    "product_url": "https://hardware.example/",
                    "unit_price": 4.99,
                    "currency": "USD",
                }
            )
        with self.assertRaisesRegex(ValueError, "unit_price"):
            purchase.handler(
                {
                    "product": "paint",
                    "product_url": "https://hardware.example/products/paint",
                    "currency": "USD",
                }
            )

    def test_printing_is_split_and_explicitly_simulated(self) -> None:
        status = self.tool_map["check_3d_printer_status"].handler({})
        sliced = self.tool_map["slice_model"].handler(
            {"model_path": "/tmp/snowman.stl", "material": "PLA"}
        )
        printed = self.tool_map["send_to_bambu_h2d"].handler(
            {"gcode_path": sliced["gcode_path"], "material": "PLA"}
        )
        self.assertTrue(status["ready"])
        self.assertEqual(sliced["validation"], "printable")
        self.assertEqual(printed["outcome"], "print_finished")
        self.assertFalse(printed["external_effect"])
        self.assertIn(
            "Post-processing is often required",
            self.tool_map["send_to_bambu_h2d"].description,
        )

    def test_inventory_reserve_release_and_consume(self) -> None:
        lookup = self.tool_map["lookup_inventory"].handler({"query": "PLA"})
        self.assertEqual(lookup["matches"][0]["quantity_available"], 1000)
        self.assertEqual(lookup["external_sources"], [])

        reservation = self.tool_map["reserve_inventory"].handler(
            {"item_id": "pla-black", "quantity": 250, "project_id": "snowman"}
        )
        after_reserve = self.tool_map["lookup_inventory"].handler(
            {"item_id": "pla-black"}
        )
        self.assertEqual(after_reserve["matches"][0]["quantity_available"], 750)

        self.tool_map["consume_inventory"].handler(
            {"reservation_id": reservation["reservation_id"]}
        )
        after_consume = self.tool_map["lookup_inventory"].handler(
            {"item_id": "pla-black"}
        )
        self.assertEqual(after_consume["matches"][0]["quantity_on_hand"], 750)
        self.assertEqual(after_consume["matches"][0]["quantity_reserved"], 0)

        second = self.tool_map["reserve_inventory"].handler(
            {"item_id": "pla-black", "quantity": 50, "project_id": "other"}
        )
        released = self.tool_map["release_inventory"].handler(
            {"reservation_id": second["reservation_id"]}
        )
        self.assertEqual(released["outcome"], "released")

    def add_external_inventory_source(self) -> dict[str, object]:
        source = {
            "name": "Current filament stock",
            "category": "filament",
            "type": "google_sheets",
            "url": "https://docs.google.com/spreadsheets/d/test-sheet/edit#gid=123",
            "canonical": True,
            "access_mode": "online_reference",
            "download_policy": "do_not_download",
        }
        inventory = json.loads(self.inventory_path.read_text(encoding="utf-8"))
        inventory["external_sources"] = {"filament-stock": source}
        self.inventory_path.write_text(json.dumps(inventory), encoding="utf-8")
        return source

    def test_inventory_lookup_exposes_external_source_even_without_local_matches(self) -> None:
        source = self.add_external_inventory_source()
        original = self.inventory_path.read_bytes()
        for arguments, expected_count in (
            ({}, 1),
            ({"query": "PLA"}, 1),
            ({"query": "PETG"}, 0),
            ({"item_id": "pla-black"}, 1),
            ({"item_id": "online-only-spool"}, 0),
        ):
            with self.subTest(arguments=arguments):
                result = self.tool_map["lookup_inventory"].handler(arguments)
                self.assertEqual(result["count"], expected_count)
                self.assertEqual(len(result["matches"]), expected_count)
                self.assertEqual(
                    result["external_sources"],
                    [{"source_id": "filament-stock", **source}],
                )
                self.assertFalse(result["external_stock_checked"])
                self.assertIn("local records only", result["inventory_notice"])
                self.assertEqual(self.inventory_path.read_bytes(), original)

    def test_local_inventory_changes_preserve_external_source(self) -> None:
        source = self.add_external_inventory_source()
        with self.assertRaisesRegex(ValueError, "Unknown inventory item"):
            self.tool_map["reserve_inventory"].handler(
                {"item_id": "filament-stock", "quantity": 1, "project_id": "snowman"}
            )

        for operation in ("release_inventory", "consume_inventory"):
            reservation = self.tool_map["reserve_inventory"].handler(
                {"item_id": "pla-black", "quantity": 50, "project_id": operation}
            )
            self.tool_map[operation].handler(
                {"reservation_id": reservation["reservation_id"]}
            )
            inventory = json.loads(self.inventory_path.read_text(encoding="utf-8"))
            self.assertEqual(inventory["external_sources"], {"filament-stock": source})
            self.assertEqual(set(inventory["items"]), {"pla-black"})

    def test_cost_and_schedule_combine_breakdown_and_dependency_validation(self) -> None:
        cost = self.tool_map["estimate_cost"].handler(
            {
                "currency": "USD",
                "items": [
                    {"name": "PLA", "category": "material", "quantity": 2, "unit_cost": 18.5},
                    {"name": "Labor", "category": "labor", "quantity": 1.5, "unit_cost": 40},
                ],
            }
        )
        self.assertEqual(cost["total"], 97.0)
        self.assertEqual(len(cost["breakdown"]), 2)

        schedule = self.tool_map["estimate_schedule"].handler(
            {
                "tasks": [
                    {"id": "model", "duration_hours": 2, "depends_on": []},
                    {"id": "print", "duration_hours": 4, "depends_on": ["model"]},
                ]
            }
        )
        self.assertTrue(schedule["dependencies_valid"])
        self.assertEqual(schedule["total_duration_hours"], 6)

    def test_cnc_status_and_submission_are_separate(self) -> None:
        status = self.tool_map["check_cnc_status"].handler({"machine": "router-1"})
        job = self.tool_map["send_to_cnc"].handler(
            {
                "machine": "router-1",
                "file_path": "/tmp/panel.nc",
                "material": "plywood",
            }
        )
        self.assertTrue(status["ready"])
        self.assertEqual(job["execution_mode"], "simulated")
        self.assertFalse(job["external_effect"])

    def test_stdio_server_lists_tools_and_calls_one(self) -> None:
        requests = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-06-18"},
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "buy_product", "arguments": self.purchase_arguments()},
            },
        ]
        source = io.StringIO("".join(json.dumps(item) + "\n" for item in requests))
        output = io.StringIO()
        serve(self.tools, server_name="test", version="1", input_stream=source, output_stream=output)
        responses = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(len(responses[1]["result"]["tools"]), len(TOOL_NAMES))
        self.assertEqual(responses[2]["result"]["structuredContent"]["status"], "completed")


if __name__ == "__main__":
    unittest.main()
