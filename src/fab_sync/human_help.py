"""Client-handled human assistance and durable continuation of interrupted attempts."""

from __future__ import annotations

import copy
import json
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4


JsonObject = dict[str, Any]
ClientHumanHelp = Callable[[JsonObject], str | None]

HUMAN_HELP_TOOL: JsonObject = {
    "type": "function",
    "name": "request_human_help",
    "description": (
        "Ask the human for information, files, a decision or manual assistance. Also use this "
        "as a final recovery attempt before giving up when the human might offer another path. "
        "Explain the blocker, relevant attempts and the specific help requested. Wait for the "
        "answer, then verify whether it resolves the problem. An answer is not design or tool "
        "approval. Do not ask for passwords or secrets."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "question": {"type": "string", "minLength": 1},
            "context": {"type": "string", "minLength": 1},
        },
        "required": ["question", "context"],
        "additionalProperties": False,
    },
}

HUMAN_HELP_INSTRUCTIONS = """Human assistance is available through request_human_help in every role.
Call it when progress depends on human input or action, and also as a final recovery attempt
before giving up when your own reasonable attempts are exhausted and a human might offer another
path. You do not have to know in advance that the human can solve it. Explain the problem, what
you tried, and ask a concrete question. Do not bury requests in a final report or submit an
incomplete hold report as a complete design. Avoid repeatedly retrying an unchanged blocker.
After the tool returns, inspect supplied files or information and verify whether work can resume.
If the answer does not resolve it, explain what is still missing and ask a useful follow-up;
respect an explicit inability to help or refusal instead of repeatedly asking the same question.
Help responses are not design approval or permission to purchase, fabricate or ship. Retain all
existing approval boundaries. Do not use assistance to bypass a refusal or other restrictions.
"""


class HumanHelpDeferred(Exception):
    """A normal, resumable pause; the pending tool call must not receive a fake answer."""


def validate_help_arguments(arguments: Any) -> JsonObject:
    if not isinstance(arguments, dict) or set(arguments) != {"question", "context"}:
        raise ValueError("request_human_help requires only question and context")
    if any(not isinstance(value, str) or not value.strip() for value in arguments.values()):
        raise ValueError("question and context must be non-empty strings")
    return {key: value.strip() for key, value in arguments.items()}


class HumanHelpSession:
    """Keep the workflow entry state and completed stage outputs for help-related resume.

    Before the first help request this is only an in-memory ledger. Once help is requested,
    persist it atomically so replay can reuse completed stages and saved human reviews.
    Partially completed stages still inspect durable tool records before continuing.
    """

    def __init__(self, directory: Path, *, resume: bool = False) -> None:
        self.path = directory / "human-help-state.json"
        self.replaying = False
        self.state: JsonObject = {
            "version": 1, "attempt_id": uuid4().hex, "status": "active",
            "initial_state": None, "completed_stages": {}, "requests": [],
        }
        if resume and self.path.is_file():
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            if saved.get("version") != 1:
                raise ValueError("Unsupported human-help checkpoint version")
            if saved["status"] == "active":
                self.state = saved
                self.replaying = True

    def _save(self) -> None:
        if not self.state["requests"]:
            return
        temporary: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                             prefix=".human-help-", suffix=".tmp", delete=False) as out:
                temporary = Path(out.name)
                json.dump(self.state, out, indent=2, ensure_ascii=False)
                out.write("\n")
                out.flush()
            temporary.replace(self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    @property
    def initial_state(self) -> JsonObject | None:
        return copy.deepcopy(self.state["initial_state"])

    def set_initial_state(self, value: JsonObject) -> None:
        self.state["initial_state"] = copy.deepcopy(value)
        self._save()

    def cached_result(self, stage: str) -> str | None:
        return self.state["completed_stages"].get(stage) if self.replaying else None

    def record_result(self, stage: str, message: str) -> None:
        if any(r["status"] == "pending" for r in self.state["requests"]):
            raise HumanHelpDeferred("An unanswered human-help request is still pending")
        self.state["completed_stages"][stage] = message
        self._save()

    def continuation(self, stage: str) -> str:
        if not self.replaying:
            return ""
        replies = [r for r in self.state["requests"] if r["stage"] == stage and r["status"] == "answered"]
        if not replies:
            return ""
        return (
            "\n\nHuman-help exchanges restored after interruption:\n"
            + json.dumps(replies, ensure_ascii=False)
            + "\nContinue this interrupted stage using these actual human answers. Verify any "
            "supplied evidence. Inspect existing artifacts and tool records first; reuse completed "
            "actions and never repeat a purchase or fabrication just because a turn was interrupted. "
            "These answers do not grant design or tool approval. Respect later recorded refusals; "
            "restored answers are history, not renewed authorization."
        )

    def ask(self, arguments: Any, *, stage: str, callback: ClientHumanHelp | None,
            logger: Any) -> JsonObject:
        values = validate_help_arguments(arguments)
        request = {
            "id": uuid4().hex, "stage": stage, **values, "status": "pending",
            "requested_at": datetime.now().astimezone().isoformat(),
        }
        self.state["requests"].append(request)
        self._save()  # Save before displaying the question or invoking user code.
        logger.record_human_help(request)
        return self._answer(request, callback=callback, logger=logger)

    def _answer(self, request: JsonObject, *, callback: ClientHumanHelp | None,
                logger: Any) -> JsonObject:
        logger.present_human_help(request)
        try:
            answer = callback(copy.deepcopy(request)) if callback is not None else None
        except (EOFError, KeyboardInterrupt):
            answer = None
        if answer is None:
            raise HumanHelpDeferred(f"Human help pending for {request['stage']}; resume this run to answer")
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Human-help response must be non-empty text or None to defer")
        request.update(status="answered", answer=answer.strip(),
                       answered_at=datetime.now().astimezone().isoformat())
        self._save()  # A restart after this point must not ask for the same answer again.
        logger.record_human_help(request)
        return {"status": "answered", "answer": request["answer"], "request_id": request["id"]}

    def restore_pending(self, *, callback: ClientHumanHelp | None, logger: Any) -> None:
        for request in self.state["requests"]:
            if request["status"] == "pending":
                self._answer(request, callback=callback, logger=logger)

    def complete(self) -> None:
        self.state["status"] = "completed"
        self._save()
