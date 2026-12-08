import io
import json
import tempfile
import unittest
from pathlib import Path

from fab_sync.mcp_protocol import serve
from fab_sync.services.shopkeeper import ShopFixtures, ShopkeeperService
from fab_sync.tools.shopkeeper import build_tools


class ShopkeeperTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.tool = build_tools(ShopkeeperService(self.root))[0]
        self.common = {"item_description": "Fixture cabinet", "task": "Build and finish the cabinet"}

    def call(self, operation, **arguments):
        return self.tool.handler(dict(self.common, operation=operation, **arguments))

    def offer(self):
        return self.call("quote", materials=[{"name": "Board", "quantity": 2, "unit_cost": 12.5}])

    def test_quote_returns_priced_scope_and_survives_a_new_service_instance(self):
        response = self.offer()
        offer = response["result"]["quote"]
        self.assertEqual(offer["total"], 140.0)
        self.assertEqual(offer["currency"], "USD")
        self.assertEqual(offer["scope"], self.common["task"])
        self.assertEqual([line["line_total"] for line in offer["line_items"]], [25, 100, 15])
        self.assertFalse(response["result"]["accepted"])
        self.assertEqual(json.loads(Path(response["record_path"]).read_text()), response)
        with self.assertRaisesRegex(ValueError, "not been accepted"):
            self.call("work", tasks=["Assemble"], quote_id=offer["quote_id"])
        acceptance = self.call("accept_quote", quote=offer)
        self.assertTrue(acceptance["result"]["accepted"])
        self.assertEqual(acceptance["outcome"], "quotation_accepted")
        self.tool = build_tools(ShopkeeperService(self.root))[0]
        self.assertTrue(self.offer()["result"]["accepted"])
        self.assertEqual(self.offer()["result"]["quote"], offer)
        work = self.call("work", tasks=["Assemble"], quote_id=offer["quote_id"])
        self.assertEqual(work["result"]["completed_tasks"], ["Assemble"])

    def test_quote_acceptance_rejects_changed_or_unknown_offers(self):
        offer = self.offer()["result"]["quote"]
        for key, value in (("total", 1), ("currency", "EUR"), ("scope", "Different job"),
                           ("line_items", []), ("quote_id", "QUOTE-000000000000")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.call("accept_quote", quote={**offer, key: value})
        with self.assertRaisesRegex(ValueError, "exact returned quote"):
            self.tool.handler(dict(self.common, item_description="Other item",
                                   operation="accept_quote", quote=offer))
        self.assertFalse(self.offer()["result"]["accepted"])
        with tempfile.TemporaryDirectory() as other:
            foreign = build_tools(ShopkeeperService(Path(other)))[0]
            with self.assertRaisesRegex(ValueError, "Unknown quote_id"):
                foreign.handler(dict(self.common, operation="accept_quote", quote=offer))

    def test_work_and_inspection_have_records_and_explicit_fixture_provenance(self):
        work = self.call("work", tasks=["Assemble", "Finish"])
        self.assertEqual(len(work["result"]["deliverables"]), 2)
        checks = ["Doors open smoothly", "All edges are finished"]
        inspection = self.call("inspection", checks=checks, work_order_id=work["work_order_id"])
        self.assertTrue(inspection["result"]["passed"])
        self.assertEqual([c["criterion"] for c in inspection["result"]["checks"]], checks)
        self.assertTrue(all(c["passed"] for c in inspection["result"]["checks"]))
        self.assertTrue(all(c["physical_measurement"] is None for c in inspection["result"]["checks"]))
        self.assertEqual(inspection["result"]["supporting_records"], [work["record_path"]])
        for record in (work, inspection):
            self.assertEqual(record["execution_mode"], "simulated")
            self.assertFalse(record["external_effect"])
            self.assertEqual(json.loads(Path(record["record_path"]).read_text()), record)

    def test_inspection_rejects_unknown_wrong_item_or_nonwork_records(self):
        quote = self.offer()
        with self.assertRaisesRegex(ValueError, "completed work"):
            self.call("inspection", checks=["OK"], work_order_id=quote["work_order_id"])
        with self.assertRaisesRegex(ValueError, "Unknown work_order_id"):
            self.call("inspection", checks=["OK"], work_order_id="HUMAN-000000000000")
        work = self.call("work", tasks=["Assemble"])
        with self.assertRaisesRegex(ValueError, "same item"):
            self.tool.handler(dict(self.common, operation="inspection", item_description="Other item",
                                   checks=["OK"], work_order_id=work["work_order_id"]))

    def test_negative_fixtures_remain_unsuccessful_results(self):
        self.tool = build_tools(ShopkeeperService(self.root, ShopFixtures(work_succeeds=False)))[0]
        work = self.call("work", tasks=["Assemble"])
        self.assertEqual(work["status"], "failed")
        self.assertEqual(work["result"]["completed_tasks"], [])
        self.assertEqual(work["result"]["deliverables"], [])
        with self.assertRaisesRegex(ValueError, "completed work"):
            self.call("inspection", checks=["OK"], work_order_id=work["work_order_id"])
        self.tool = build_tools(ShopkeeperService(self.root, ShopFixtures(inspection_passes=False)))[0]
        work = self.call("work", tasks=["Assemble"])
        inspection = self.call("inspection", checks=["Doors open smoothly"], work_order_id=work["work_order_id"])
        self.assertEqual(inspection["status"], "completed")  # The inspection ran; its checks failed.
        self.assertEqual(inspection["outcome"], "inspection_failed")
        self.assertFalse(inspection["result"]["passed"])
        self.assertFalse(inspection["result"]["checks"][0]["passed"])

    def test_invalid_or_unsupported_requests_return_mcp_errors_without_records(self):
        bad = [
            dict(self.common),
            dict(self.common, operation="anything"),
            dict(self.common, operation="work", tasks=[]),
            dict(self.common, operation="work", tasks=[" "]),
            dict(self.common, operation="work", tasks=["Assemble"], result={"passed": True}),
            dict(self.common, operation="inspection", checks=["OK"]),
            dict(self.common, operation="quote", currency="EUR"),
        ]
        for invalid in (float("nan"), float("inf"), -1, True):
            bad.append(dict(self.common, operation="quote", materials=[
                {"name": "Board", "quantity": 1, "unit_cost": invalid}]))
        for arguments in bad:
            with self.subTest(arguments=arguments):
                request = {"id": 1, "method": "tools/call", "params": {
                    "name": self.tool.name, "arguments": arguments}}
                output = io.StringIO()
                serve([self.tool], server_name="test", version="1", input_stream=io.StringIO(json.dumps(request)+"\n"),
                      output_stream=output)
                response = json.loads(output.getvalue())["result"]
                self.assertTrue(response["isError"])
                self.assertNotIn("structuredContent", response)
        self.assertFalse((self.root / "artifacts").exists())


if __name__ == "__main__":
    unittest.main()
