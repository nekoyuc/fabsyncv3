"""Explicit human interaction checkpoints for FabSync workflows."""

from __future__ import annotations

import json

from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Protocol


JsonObject = dict[str, Any]
ClientDesignReview = Callable[[JsonObject, Path], JsonObject]
ClientToolApproval = Callable[[JsonObject], str]


class DesignReviewLogger(Protocol):
    def present_design_to_client(self, plan: JsonObject, run_directory: Path) -> None: ...

    def record_client_design_review(self, response: JsonObject) -> None: ...


def review_design(
    *,
    plan: JsonObject,
    run_directory: Path,
    callback: ClientDesignReview,
    logger: DesignReviewLogger,
    kind: str = "design",
    reuse_saved: bool = False,
) -> JsonObject:
    if kind not in {"preview", "design"}:
        raise ValueError("Unknown client review kind")
    prefix = "client-preview-review" if kind == "preview" else "client-review"
    path = run_directory / f"{prefix}-r{plan['revision']}.json"
    if reuse_saved and path.is_file():
        saved = json.loads(path.read_text(encoding="utf-8"))
        if (saved.get("review_kind", "design") != kind
                or saved.get("plan_revision") != plan["revision"]
                or saved.get("decision") not in {"approved", "revise", "cancel"}):
            raise ValueError("Saved client review does not match the restored design")
        return saved
    plan = {**plan, "review_kind": kind}
    logger.present_design_to_client(plan, run_directory)
    response = callback(plan, run_directory)
    if not isinstance(response, dict):
        raise ValueError("Client design review must return an object")
    decision = response.get("decision")
    if decision not in {"approved", "revise", "cancel"}:
        raise ValueError("Client design review decision must be approved, revise, or cancel")
    feedback = response.get("feedback", "")
    if not isinstance(feedback, str):
        raise ValueError("Client design review feedback must be a string")
    recorded = {
        "decision": decision,
        "feedback": feedback.strip(),
        "plan_revision": plan["revision"],
        "review_kind": kind,
        "recorded_at": datetime.now().astimezone().isoformat(),
    }
    path.write_text(
        json.dumps(recorded, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    logger.record_client_design_review(recorded)
    return recorded


class ToolApprovalLogger(Protocol):
    def present_tool_approval(self, request: JsonObject) -> None: ...

    def record_tool_approval(self, response: JsonObject) -> None: ...


def review_tool_call(
    *, request: JsonObject, callback: ClientToolApproval | None, logger: ToolApprovalLogger,
) -> JsonObject:
    """Return the human's decision using Codex's MCP approval response protocol."""
    logger.present_tool_approval(request)
    decision = callback(request) if callback is not None else "declined"
    if not isinstance(decision, str) or decision not in {"approved", "declined", "cancelled"}:
        raise ValueError("Tool approval must be approved, declined, or cancelled")
    response = {
        "action": {"approved": "accept", "declined": "decline", "cancelled": "cancel"}[decision],
        "content": {} if decision == "approved" else None,
    }
    logger.record_tool_approval({
        "request": request,
        "decision": decision,
        "response": response,
        "reason": "Human decision" if callback is not None else "No tool-approval callback supplied",
        "recorded_at": datetime.now().astimezone().isoformat(),
    })
    return response
