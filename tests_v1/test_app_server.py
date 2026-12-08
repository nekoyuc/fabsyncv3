import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fab_sync.app_server import AppServerClient, AppServerError, ExecutionLogger, run
from fab_sync.previews import save_preview


PREVIEW = {
    "plan_title": "Lamp concept", "summary": "A preliminary compact lamp",
    "design": {
        "description": "A shade on a short stem", "style_rationale": "Simple proportions",
        "dimensions": ["Approximately 300 mm high"], "materials": ["Provisional PLA"],
        "assembly": ["Base, stem and shade"],
    },
    "assumptions": ["Indoor use"], "unresolved_choices": ["Final light source"],
    "sketch_svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 300">'
                  '<title>Preliminary lamp concept</title>'
                  '<path d="M100 100 L200 100 L180 50 L120 50 Z" fill="gray"/>'
                  '<path d="M150 100 V250 M100 250 H200" stroke="black"/></svg>',
}


class AppServerTests(unittest.TestCase):
    def test_command_overrides_blender_with_headless_mcp(self) -> None:
        command = AppServerClient(project_root=Path.cwd()).command()
        rendered = " ".join(command)
        self.assertIn("fab_sync.blender_mcp", rendered)
        self.assertIn("fab_sync.fabsync_mcp", rendered)
        self.assertIn('web_search="live"', rendered)
        self.assertIn("PYTHONPATH", rendered)
        self.assertIn("--project-root", rendered)

    def test_human_readable_completed_tool_log(self) -> None:
        output = io.StringIO()
        logger = ExecutionLogger(output)
        logger.heading("make a snowman")
        logger.handle(
            {
                "method": "item/started",
                "params": {
                    "item": {
                        "id": "1",
                        "type": "mcpToolCall",
                        "server": "fabsync",
                        "tool": "buy_product",
                        "arguments": {"product": "PLA"},
                    }
                },
            }
        )
        logger.handle(
            {
                "method": "item/completed",
                "params": {
                    "item": {
                        "id": "1",
                        "type": "mcpToolCall",
                        "server": "fabsync",
                        "tool": "buy_product",
                        "arguments": {"product": "PLA"},
                        "status": "completed",
                        "result": {"structuredContent": {"status": "completed"}},
                    }
                },
            }
        )
        log = output.getvalue()
        self.assertIn("CALL fabsync.buy_product", log)
        self.assertIn("COMPLETED", log)
        self.assertIn('"status": "completed"', log)

    def test_declines_unexpected_tool_elicitation_instead_of_auto_approving(self) -> None:
        client = AppServerClient(project_root=Path.cwd())
        sent: list[dict[str, object]] = []
        with mock.patch.object(client, "_send", side_effect=sent.append):
            client._answer_server_request(
                {
                    "id": 7,
                    "method": "mcpServer/elicitation/request",
                    "params": {"serverName": "fabsync", "mode": "form"},
                }
            )
        self.assertEqual(sent, [{"id": 7, "result": {"action": "decline"}}])

    def test_thread_stage_config_enforces_tool_allowlists(self) -> None:
        client = AppServerClient(project_root=Path.cwd())
        requests: list[tuple[str, dict[str, object]]] = []

        def request(method, params, *, deadline, on_event=None):
            requests.append((method, params))
            if method == "thread/start":
                return {"thread": {"id": "thread-1"}}
            return {
                "data": [
                    {"name": "blender", "tools": {}},
                    {
                        "name": "fabsync",
                        "tools": {
                            "buy_product": {},
                            "slice_model": {},
                        },
                    },
                ]
            }

        with mock.patch.object(client, "request", side_effect=request):
            thread_id = client.start_thread(
                instructions="maker",
                fabsync_tools={"buy_product", "slice_model"},
                blender_tools=set(),
            )

        self.assertEqual(thread_id, "thread-1")
        thread_params = requests[0][1]
        self.assertEqual(thread_params["approvalPolicy"], "on-request")
        self.assertEqual(
            thread_params["config"]["mcp_servers.fabsync.enabled_tools"],
            ["buy_product", "slice_model"],
        )
        self.assertIn(
            "order_shipping_label",
            thread_params["config"]["mcp_servers.fabsync.disabled_tools"],
        )
        self.assertEqual(
            thread_params["config"]["mcp_servers.blender.enabled_tools"], []
        )

    def test_execute_revises_client_rejected_design_and_reviews_final_before_shipping(self) -> None:
        plan = {
            "plan_title": "Lamp",
            "summary": "A reviewed lamp",
            "requirements": [
                {"id": "r1", "requirement": "lamp", "verification": "render"}
            ],
            "design": {
                "description": "lamp",
                "style_rationale": "Bauhaus",
                "dimensions": ["18 inches"],
                "materials": ["steel"],
                "assembly": ["assemble"],
            },
            "bom": [],
            "fabrication_steps": ["build"],
            "review_artifacts": ["render.png"],
            "acceptance_criteria": ["looks correct"],
        }
        approved = {
            "decision": "approved",
            "verdict": "Resolved",
            "strengths": ["Clear geometry"],
            "blocking_issues": [],
            "required_changes": [],
            "evidence_reviewed": ["render.png"],
        }
        execution = {
            "summary": "Built",
            "purchases": [],
            "fabrication": [],
            "work_orders": [],
            "evidence": ["render.png"],
            "deviations": [],
            "ready_for_final_review": True,
        }

        with tempfile.TemporaryDirectory() as directory:
            client = AppServerClient(project_root=Path(directory))
            output = io.StringIO()
            logger = ExecutionLogger(output)
            logger.heading("make a lamp")
            started: list[dict[str, object]] = []
            stages: list[str] = []

            def start_thread(**kwargs):
                started.append(kwargs)
                return f"thread-{len(started)}"

            def run_turn(**kwargs):
                stage = kwargs["stage"]
                stages.append(stage)
                if stage.startswith("DESIGN PREVIEW"):
                    return json.dumps(PREVIEW)
                if stage == "MAKER PLAN — REVISION 1":
                    self.assertIn("Approved concept direction", kwargs["prompt"])
                    self.assertIn("Lamp concept", kwargs["prompt"])
                    return json.dumps(plan)
                if stage == "MAKER PLAN — REVISION 2":
                    return json.dumps(plan)
                if stage.startswith("APPROVED PLAN EXECUTION"):
                    return json.dumps(execution)
                if stage.startswith("INDEPENDENT DESIGN REVIEW — FINAL"):
                    return json.dumps(approved)
                return "Packed and shipped."

            client_decisions = iter(
                [
                    {"decision": "approved", "feedback": "Preview direction accepted"},
                    {"decision": "revise", "feedback": "Refine proportions"},
                    {"decision": "approved", "feedback": "Design direction approved"},
                ]
            )

            review_kinds = []

            def client_review(_plan, _run_directory):
                review_kinds.append(_plan["review_kind"])
                if _plan["review_kind"] == "preview":
                    self.assertTrue((_run_directory / "preview-r1.json").is_file())
                    self.assertTrue((_run_directory / "preview-r1.svg").is_file())
                    self.assertEqual(len(started), 1)
                return next(client_decisions)

            with (
                mock.patch.object(client, "initialize"),
                mock.patch.object(client, "start_thread", side_effect=start_thread),
                mock.patch.object(client, "run_turn", side_effect=run_turn),
            ):
                result = client.execute("make a lamp", logger, client_design_review=client_review)

            self.assertEqual(result, "Packed and shipped.")
            self.assertEqual(stages.count("MAKER PLAN — REVISION 1"), 1)
            self.assertEqual(stages.count("MAKER PLAN — REVISION 2"), 1)
            self.assertLess(
                stages.index("INDEPENDENT DESIGN REVIEW — FINAL CYCLE 1"),
                stages.index("PACKING AND SHIPPING — DESIGN APPROVED"),
            )
            self.assertEqual(review_kinds, ["preview", "design", "design"])
            self.assertEqual(started[0]["fabsync_tools"], set())
            self.assertEqual(started[0]["blender_tools"], set())
            self.assertEqual(started[0]["web_search"], "disabled")
            planner_tools = started[1]["fabsync_tools"]
            executor_tools = started[2]["fabsync_tools"]
            shipper_tools = started[-1]["fabsync_tools"]
            self.assertEqual(
                planner_tools,
                {
                    "slice_model",
                    "check_3d_printer_status",
                    "lookup_inventory",
                    "estimate_cost",
                    "estimate_schedule",
                    "check_cnc_status",
                },
            )
            self.assertNotIn("order_shipping_label", executor_tools)
            self.assertEqual(
                shipper_tools, {"order_shipping_label", "hire_human_shopkeeper"}
            )
            run_directories = list((Path(directory) / "artifacts" / "runs").iterdir())
            self.assertEqual(len(run_directories), 1)
            preview_review = json.loads(
                (run_directories[0] / "client-preview-review-r1.json").read_text()
            )
            self.assertEqual(preview_review["review_kind"], "preview")
            detailed_review = json.loads((run_directories[0] / "client-review-r1.json").read_text())
            self.assertEqual(detailed_review["review_kind"], "design")
            self.assertEqual(detailed_review["decision"], "revise")
            self.assertTrue((run_directories[0] / "client-review-r1.json").is_file())
            self.assertTrue((run_directories[0] / "client-review-r2.json").is_file())
            self.assertTrue((run_directories[0] / "final-review-cycle-1.json").is_file())
            self.assertTrue((run_directories[0] / "run-manifest.json").is_file())

    def test_preview_rejection_and_cancellation_block_detailed_planning(self) -> None:
        for decisions in (["cancel"], ["revise", "revise", "revise"]):
            with self.subTest(decisions=decisions), tempfile.TemporaryDirectory() as directory:
                client = AppServerClient(project_root=Path(directory))
                review = mock.Mock(side_effect=[
                    {"decision": decision, "feedback": "Change proportions"} for decision in decisions
                ])
                with (
                    mock.patch.object(client, "initialize"),
                    mock.patch.object(client, "start_thread", return_value="preview") as start,
                    mock.patch.object(client, "run_turn", return_value=json.dumps(PREVIEW)) as turn,
                    self.assertRaises(AppServerError),
                ):
                    client.execute("make a lamp", ExecutionLogger(io.StringIO()), client_design_review=review)
                self.assertEqual(start.call_count, 1)
                self.assertEqual(turn.call_count, len(decisions))
                self.assertEqual(start.call_args.kwargs["fabsync_tools"], set())
                self.assertFalse(list(Path(directory).rglob("plan-r*.json")))
                if len(decisions) > 1:
                    self.assertIn("Change proportions", turn.call_args.kwargs["prompt"])

    def test_resume_at_preview_or_legacy_plan_preserves_review_boundaries(self) -> None:
        for state in ("request_only", "unreviewed_preview", "approved_preview", "revised_preview", "legacy_plan"):
            with self.subTest(state=state), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                run_directory = root / "artifacts" / "runs" / "interrupted"
                run_directory.mkdir(parents=True)
                (run_directory / "request.txt").write_text("make a lamp\n")
                if state.endswith("preview"):
                    save_preview(PREVIEW, run_directory, 1)
                if state in {"approved_preview", "revised_preview"}:
                    (run_directory / "client-preview-review-r1.json").write_text(json.dumps({
                        "decision": "approved" if state == "approved_preview" else "revise",
                        "feedback": "Taller stem", "review_kind": "preview", "plan_revision": 1,
                    }))
                if state == "legacy_plan":
                    (run_directory / "plan-r1.json").write_text(json.dumps({
                        "plan_title": "Legacy design", "revision": 1,
                    }))
                seen = []

                def callback(plan, _directory):
                    seen.append(plan["review_kind"])
                    return {"decision": "approved" if plan["review_kind"] == "preview" else "cancel"}

                def turn(**kwargs):
                    if kwargs["stage"].startswith("DESIGN PREVIEW"):
                        if state == "revised_preview":
                            self.assertIn("Taller stem", kwargs["prompt"])
                        return json.dumps(PREVIEW)
                    self.assertTrue(kwargs["stage"].startswith("MAKER PLAN"))
                    self.assertIn("Approved concept direction", kwargs["prompt"])
                    return json.dumps({"plan_title": "Detailed design"})

                client = AppServerClient(project_root=root)
                with (
                    mock.patch.object(client, "initialize"),
                    mock.patch.object(client, "start_thread", return_value="thread"),
                    mock.patch.object(client, "run_turn", side_effect=turn) as turns,
                    self.assertRaisesRegex(AppServerError, "cancelled.*design review"),
                ):
                    client.execute("make a lamp", ExecutionLogger(io.StringIO()),
                                   client_design_review=callback, resume_directory=run_directory)
                expected = ["design"] if state in {"approved_preview", "legacy_plan"} else ["preview", "design"]
                self.assertEqual(seen, expected)
                stages = [call.kwargs["stage"] for call in turns.call_args_list]
                previews = [stage for stage in stages if stage.startswith("DESIGN PREVIEW")]
                self.assertEqual(len(previews), int(state in {"request_only", "revised_preview"}))
                if state == "revised_preview":
                    self.assertEqual(previews, ["DESIGN PREVIEW — REVISION 2"])
                    self.assertTrue((run_directory / "preview-r1.json").is_file())

    def test_invalid_preview_is_not_presented_for_approval(self) -> None:
        for svg in ("", "not XML", '<svg viewBox="0 0 1 1"/>',
                    PREVIEW["sketch_svg"].replace('<title>', '<script/> <title>')):
            with self.subTest(svg=svg), tempfile.TemporaryDirectory() as directory:
                client = AppServerClient(project_root=Path(directory))
                callback = mock.Mock()
                with (
                    mock.patch.object(client, "initialize"),
                    mock.patch.object(client, "start_thread", return_value="preview"),
                    mock.patch.object(client, "run_turn", return_value=json.dumps({**PREVIEW, "sketch_svg": svg})),
                    self.assertRaises(AppServerError),
                ):
                    client.execute("make a lamp", ExecutionLogger(io.StringIO()), client_design_review=callback)
                callback.assert_not_called()
                self.assertFalse(list(Path(directory).rglob("client*review*.json")))

    def test_stage_loads_shared_timing_guidance_and_effective_limits(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "knowledge").mkdir()
            (root / "knowledge" / "timing.md").write_text("Do not learn from simulated durations.")
            client = AppServerClient(project_root=root, timeout=900, blender_timeout=400)
            with mock.patch.object(client, "request", side_effect=[
                {"thread": {"id": "preview"}}, {"data": []},
            ]) as requests:
                client.start_thread(instructions="Preview", fabsync_tools=set(),
                                    blender_tools=set(), web_search="disabled")
            params = requests.call_args_list[0].args[1]
            self.assertIn("Do not learn from simulated durations.", params["baseInstructions"])
            self.assertIn("Shared tool-result contract", params["baseInstructions"])
            self.assertIn("Failed checks", params["baseInstructions"])
            self.assertIn("accept_quote", params["baseInstructions"])
            self.assertIn("900s", params["baseInstructions"])
            self.assertIn("400s", params["baseInstructions"])
            self.assertEqual(params["config"]["web_search"], "disabled")
            command = " ".join(client.command())
            self.assertIn('"--timeout", "400"', command)
            self.assertIn("mcp_servers.blender.tool_timeout_sec=460", command)

    def test_run_tees_identical_output_to_default_log_file(self) -> None:
        class FakeClient:
            def __enter__(self):
                return self

            def __exit__(self, *_: object) -> None:
                return None

            def execute(self, prompt: str, logger: ExecutionLogger, **_kwargs: object) -> str:
                logger.handle(
                    {
                        "method": "item/completed",
                        "params": {
                            "item": {
                                "id": "answer",
                                "type": "agentMessage",
                                "text": "Finished.",
                            }
                        },
                    }
                )
                logger.finish("completed")
                return logger.final_message

        with tempfile.TemporaryDirectory() as directory:
            output = io.StringIO()
            with mock.patch("fab_sync.app_server.AppServerClient", return_value=FakeClient()):
                result = run(
                    "buy a board",
                    project_root=Path(directory) / "fab_sync",
                    projects_root=Path(directory) / "external",
                    project="painted-q-board",
                    output=output,
                    client_design_review=lambda _plan, _path: {"decision": "approved"},
                )
            log_files = list((Path(directory) / "external" / "painted-q-board" / "logs").glob("*.log"))
            self.assertEqual(result, "Finished.")
            self.assertEqual(len(log_files), 1)
            self.assertEqual(log_files[0].name, "execution.log")
            html_path = log_files[0].with_suffix(".html")
            self.assertTrue(html_path.is_file())
            self.assertIn("Finished.", html_path.read_text(encoding="utf-8"))
            self.assertEqual(output.getvalue(), log_files[0].read_text(encoding="utf-8"))
            self.assertIn(f"Log file: {log_files[0].resolve()}", output.getvalue())
            self.assertIn(f"HTML log: {html_path.resolve()}", output.getvalue())


if __name__ == "__main__":
    unittest.main()
