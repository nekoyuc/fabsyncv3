import io
import json
import queue
import unittest
from collections import deque
from pathlib import Path
from unittest import mock

from fab_sync.app_server import AppServerClient, AppServerError, ExecutionLogger
from fab_sync.progress import TurnProgress


def event(method, **params):
    return {"method": method, "params": {"threadId": "thread", "turnId": "turn", **params}}


class TimedMessages:
    """Exercise the real receive loop with a deterministic clock and scheduled messages."""
    def __init__(self, messages):
        self.now = 0.0
        self.messages = deque(messages)

    def get(self, *, timeout):
        until = self.now + timeout
        if self.messages and self.messages[0][0] <= until:
            arrived, message = self.messages.popleft()
            self.now = max(self.now, arrived)
            return message
        self.now = until
        raise queue.Empty


START = {"id": 1, "result": {"turn": {"id": "turn"}}}
DONE = event("turn/completed", turn={"id": "turn", "status": "completed"})
ANSWER = event("item/completed", item={"id": "answer", "type": "agentMessage", "text": "Finished"})


class ProgressTests(unittest.TestCase):
    def drive(self, scheduled, *, timeout=60, maximum=180, human_wait=0):
        messages = TimedMessages(scheduled)
        def approve(_request):
            messages.now += human_wait
            return "approved"
        client = AppServerClient(project_root=Path.cwd(), timeout=timeout,
                                 max_turn_seconds=maximum, client_tool_approval=approve)
        client._messages = messages
        output = io.StringIO()
        sent = []
        with (
            mock.patch("fab_sync.app_server.time.monotonic", side_effect=lambda: messages.now),
            mock.patch.object(client, "_send", side_effect=sent.append),
        ):
            try:
                result = client.run_turn(thread_id="thread", prompt="make", logger=ExecutionLogger(output), stage="TEST")
            except AppServerError as exc:
                result = exc
        return result, output.getvalue(), sent, messages.now

    def test_model_and_tool_activity_extend_the_inactivity_deadline(self):
        result, log, _, now = self.drive([
            (0, START),
            (40, event("item/reasoning/summaryTextDelta", delta="working")),
            (80, event("item/started", item={"id": "model", "type": "mcpToolCall", "server": "blender", "tool": "create_model"})),
            (120, event("item/mcpToolCall/progress", itemId="model", message="Geometry exported")),
            (130, ANSWER), (130, DONE),
        ])
        self.assertEqual(result, "Finished")
        self.assertEqual(now, 130)
        self.assertIn("executing blender.create_model", log)
        self.assertIn("elapsed 90s", log)

    def test_silent_turn_reports_status_without_extending_its_life(self):
        result, log, sent, now = self.drive([(0, START)], timeout=95)
        self.assertIsInstance(result, AppServerError)
        self.assertIn("TEST: No reported model/tool activity for 95s", str(result))
        self.assertIn("elapsed 90s; last activity 90s ago", log)
        self.assertEqual(now, 95)
        self.assertEqual(sent[-1]["method"], "turn/interrupt")
        self.assertEqual(sent[-1]["params"], {"threadId": "thread", "turnId": "turn"})

    def test_unrelated_events_heartbeats_and_repeated_tool_progress_do_not_refresh(self):
        progress = event("item/mcpToolCall/progress", itemId="tool", message="Still running")
        result, _, _, now = self.drive([
            (0, START), (0, progress),
            (10, event("thread/tokenUsage/updated", tokenUsage={"total": 1})),
            (20, event("item/agentMessage/delta", threadId="other", delta="ignore")),
            (30, event("item/agentMessage/delta", turnId="previous", delta="ignore")),
            (40, progress), (50, event("heartbeat")),
        ])
        self.assertIn("No reported model/tool activity for 60s", str(result))
        self.assertEqual(now, 60)

    def test_activity_cannot_extend_the_absolute_turn_limit(self):
        result, _, sent, now = self.drive([
            (0, START),
            (40, event("item/agentMessage/delta", delta="one")),
            (80, event("item/agentMessage/delta", delta="two")),
            (119, event("item/agentMessage/delta", delta="three")),
            (150, ANSWER), (150, DONE),
        ], maximum=120)
        self.assertIn("Stage runtime limit of 120s reached", str(result))
        self.assertEqual(now, 120)
        self.assertEqual(sent[-1]["method"], "turn/interrupt")

    def test_completion_notifications_before_start_response_are_preserved(self):
        result, _, _, _ = self.drive([(0, ANSWER), (0, DONE), (1, START)])
        self.assertEqual(result, "Finished")

    def test_start_response_is_bounded_and_server_exit_still_reports_diagnostics(self):
        result, _, sent, now = self.drive([])
        self.assertIn("No reported model/tool activity", str(result))
        self.assertEqual(now, 60)
        self.assertEqual(len(sent), 1)
        result, _, _, _ = self.drive([(0, START), (10, None)])
        self.assertIn("exited unexpectedly", str(result))

    def test_duplicate_lifecycle_events_and_empty_deltas_are_not_activity(self):
        progress = TurnProgress("thread", now=0, inactivity=60, maximum=180)
        progress.turn_id = "turn"
        started = event("item/started", item={"id": "cmd", "type": "commandExecution"})
        progress.observe(started, 10)
        progress.observe(started, 40)
        progress.observe(event("item/agentMessage/delta", delta=""), 50)
        self.assertEqual(progress.deadline, 70)
        progress.observe(event("item/commandExecution/outputDelta", delta="saved"), 60)
        self.assertEqual(progress.deadline, 120)

    def test_human_wait_is_excluded_from_both_deadlines_including_before_start_reply(self):
        approval = json.loads((Path(__file__).parent / "fixtures" / "mcp_tool_approval.json").read_text())
        activity = event("item/agentMessage/delta", delta="working")
        for before_reply in (False, True):
            with self.subTest(before_reply=before_reply):
                scheduled = [(10, activity), (20, approval), (141, START)] if before_reply else [(0, START), (10, activity), (20, approval)]
                result, _, sent, now = self.drive(scheduled + [(150, ANSWER), (151, DONE)],
                                                maximum=90, human_wait=120)
                self.assertEqual(result, "Finished")
                self.assertEqual(now, 151)
                self.assertEqual(sent[0]["params"]["approvalPolicy"], "on-request")
                self.assertEqual(sent[1]["result"], {"action": "accept", "content": {}})

    def test_human_wait_preserves_remaining_inactivity_and_absolute_budgets(self):
        approval = json.loads((Path(__file__).parent / "fixtures" / "mcp_tool_approval.json").read_text())
        result, _, _, now = self.drive([(0, START), (20, approval)], human_wait=120)
        self.assertIn("No reported model/tool activity for 60s", str(result))
        self.assertEqual(now, 180)
        activity = event("item/agentMessage/delta", delta="working")
        result, _, _, now = self.drive([(0, START), (10, activity), (20, approval),
                                       (160, activity), (190, activity), (208, activity)],
                                      maximum=90, human_wait=120)
        self.assertIn("Stage runtime limit of 90s reached", str(result))
        self.assertEqual(now, 210)

    def test_invalid_runtime_limits_are_rejected(self):
        for name in ("timeout", "max_turn_seconds", "blender_timeout"):
            for value in (0, -1, float("nan"), float("inf")):
                with self.subTest(name=name, value=value), self.assertRaises(AppServerError):
                    AppServerClient(project_root=Path.cwd(), **{name: value})


if __name__ == "__main__":
    unittest.main()
