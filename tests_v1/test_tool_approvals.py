import copy
import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from fab_sync.app_server import AppServerClient, AppServerError, ExecutionLogger
from fab_sync.cli import _console_tool_approval, main
from fab_sync.progress import TurnProgress


# Captured from the installed Codex App Server during a real model-to-MCP call.
REQUEST = json.loads((Path(__file__).parent / "fixtures" / "mcp_tool_approval.json").read_text())


class ToolApprovalTests(unittest.TestCase):
    def test_native_policy_uses_server_defaults_and_explicit_exceptions(self):
        client = AppServerClient(project_root=Path.cwd())
        command = client.command()
        config = dict(value.split("=", 1) for i, value in enumerate(command) if i and command[i - 1] == "-c")
        self.assertEqual(json.loads(config["approval_policy"]), "on-request")
        self.assertEqual(json.loads(config["approvals_reviewer"]), "user")
        for server in ("fabsync", "blender"):
            self.assertEqual(json.loads(config[f"mcp_servers.{server}.default_tools_approval_mode"]), "approve")
        exceptions = {key.split(".")[3] for key, value in config.items()
                      if key.startswith("mcp_servers.") and ".tools." in key and json.loads(value) == "prompt"}
        self.assertEqual(exceptions, {"buy_product", "order_shipping_label", "hire_human_shopkeeper"})

    def test_human_decisions_are_recorded_and_translated_to_native_responses(self):
        with tempfile.TemporaryDirectory() as directory:
            logger = ExecutionLogger(io.StringIO())
            logger.artifact_directory(Path(directory))
            for decision, action in (("approved", "accept"), ("declined", "decline"), ("cancelled", "cancel")):
                callback = mock.Mock(return_value=decision)
                client = AppServerClient(project_root=Path(directory), client_tool_approval=callback)
                progress = TurnProgress("thread", now=time.monotonic(), inactivity=60, maximum=180)
                progress.turn_id = "turn"
                with mock.patch.object(client, "_send") as send:
                    client._answer_server_request(REQUEST, logger=logger, progress=progress)
                send.assert_called_once_with({"id": 0, "result": {
                    "action": action, "content": {} if action == "accept" else None,
                }})
                self.assertEqual(callback.call_args.args[0]["_meta"]["tool_params"], REQUEST["params"]["_meta"]["tool_params"])
            recorded = [json.loads(line) for line in (Path(directory) / "tool-approvals.jsonl").read_text().splitlines()]
            self.assertEqual([entry["decision"] for entry in recorded], ["approved", "declined", "cancelled"])
            self.assertTrue(all(entry["request"]["request_id"] == 0 for entry in recorded))
            self.assertIn("DECLINED TEST FIXTURE", logger.output.getvalue())

    def test_only_codex_approval_requests_for_the_active_local_turn_reach_the_callback(self):
        for mismatch in ("ordinary_form", "required_field", "other_server", "other_thread", "other_turn"):
            with self.subTest(mismatch=mismatch):
                request = copy.deepcopy(REQUEST)
                params = request["params"]
                if mismatch == "ordinary_form":
                    params.pop("_meta")
                elif mismatch == "required_field":
                    params["requestedSchema"] = {"type": "object", "properties": {"confirmation": {"type": "boolean"}}}
                else:
                    params[{"other_server": "serverName", "other_thread": "threadId", "other_turn": "turnId"}[mismatch]] = "other"
                callback = mock.Mock(return_value="approved")
                client = AppServerClient(project_root=Path.cwd(), client_tool_approval=callback)
                progress = TurnProgress("thread", now=time.monotonic(), inactivity=60, maximum=180)
                progress.turn_id = "turn"
                with mock.patch.object(client, "_send") as send:
                    client._answer_server_request(request, logger=ExecutionLogger(io.StringIO()), progress=progress)
                callback.assert_not_called()
                self.assertNotEqual(send.call_args.args[0].get("result", {}).get("action"), "accept")

    def test_missing_callback_declines_and_invalid_callback_cannot_grant_permission(self):
        for answer in (None, "maybe", {"approved": True}):
            with self.subTest(answer=answer):
                callback = None if answer is None else mock.Mock(return_value=answer)
                client = AppServerClient(project_root=Path.cwd(), client_tool_approval=callback)
                progress = TurnProgress("thread", now=time.monotonic(), inactivity=60, maximum=180)
                progress.turn_id = "turn"
                logger = ExecutionLogger(io.StringIO())
                with mock.patch.object(client, "_send") as send:
                    if callback is None:
                        client._answer_server_request(REQUEST, logger=logger, progress=progress)
                        self.assertIn("No tool-approval callback supplied", logger.output.getvalue())
                    else:
                        with self.assertRaises(AppServerError):
                            client._answer_server_request(REQUEST, logger=logger, progress=progress)
                self.assertEqual(send.call_args.args[0]["result"]["action"], "decline")

    def test_console_requires_a_decision_and_shows_purchase_total(self):
        for entered, expected in (("approve", "approved"), ("decline", "declined"), ("cancel", "cancelled")):
            with self.subTest(entered=entered), mock.patch("builtins.input", side_effect=["", entered]), mock.patch("sys.stdout", new_callable=io.StringIO) as output, mock.patch("sys.stderr", new_callable=io.StringIO):
                self.assertEqual(_console_tool_approval(REQUEST["params"]), expected)
                self.assertIn("1.00 USD", output.getvalue())
        with mock.patch("builtins.input", side_effect=EOFError), mock.patch("sys.stderr", new_callable=io.StringIO), mock.patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(_console_tool_approval(REQUEST["params"]), "cancelled")

    def test_quote_acceptance_displays_the_offer_and_records_a_native_decline(self):
        request = copy.deepcopy(REQUEST)
        request["params"]["_meta"]["tool_params"] = {
            "operation": "accept_quote", "quote": {
                "quote_id": "QUOTE-0123456789AB", "scope": "Assemble a cabinet",
                "total": 140.0, "currency": "USD", "pricing_basis": "prototype_fixture",
                "exclusions": ["Tax", "Shipping"],
            },
        }
        with mock.patch("builtins.input", return_value="decline"), mock.patch("sys.stdout", new_callable=io.StringIO) as output:
            answer = _console_tool_approval(request["params"])
        self.assertEqual(answer, "declined")
        self.assertIn("140.0 USD", output.getvalue())
        self.assertIn("Assemble a cabinet", output.getvalue())
        self.assertIn("prototype_fixture", output.getvalue())
        progress = TurnProgress("thread", now=time.monotonic(), inactivity=60, maximum=180)
        progress.turn_id = "turn"
        with tempfile.TemporaryDirectory() as directory:
            logger = ExecutionLogger(io.StringIO())
            logger.artifact_directory(Path(directory))
            client = AppServerClient(project_root=Path(directory), client_tool_approval=lambda _: answer)
            with mock.patch.object(client, "_send") as send:
                client._answer_server_request(request, logger=logger, progress=progress)
            self.assertEqual(send.call_args.args[0]["result"]["action"], "decline")
            saved = json.loads((Path(directory) / "tool-approvals.jsonl").read_text())
            self.assertEqual(saved["decision"], "declined")
            self.assertEqual(saved["request"]["_meta"]["tool_params"], request["params"]["_meta"]["tool_params"])

    def test_cli_supplies_the_tool_approval_callback(self):
        with mock.patch("fab_sync.cli.run") as run:
            main(["--project", "permission-test", "make a test object"])
        self.assertIs(run.call_args.kwargs["client_tool_approval"], _console_tool_approval)


if __name__ == "__main__":
    unittest.main()
