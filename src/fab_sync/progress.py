"""In-memory activity tracking for a single App Server turn."""

from __future__ import annotations

from typing import Any


class TurnProgress:
    def __init__(
        self, thread_id: str, *, now: float, inactivity: float, maximum: float
    ) -> None:
        self.thread_id = thread_id
        self.turn_id: str | None = None
        self.started = self.last_activity = self.last_report = now
        self.inactivity = inactivity
        self.maximum = maximum
        self.activity = "waiting for the model"
        self.excluded_wait = 0.0
        self._items: set[tuple[str, str]] = set()
        self._tool_progress: dict[str, str] = {}

    def belongs(self, message: dict[str, Any]) -> bool:
        params = message.get("params") or {}
        turn_id = params.get("turnId") or (params.get("turn") or {}).get("id")
        return (
            params.get("threadId") == self.thread_id
            and bool(turn_id)
            and (self.turn_id is None or turn_id == self.turn_id)
        )

    def observe(self, message: dict[str, Any], now: float) -> None:
        if not self.belongs(message):
            return
        method = message.get("method")
        params = message.get("params") or {}
        item = params.get("item") or {}
        activity = None
        if method in {"item/started", "item/completed"}:
            key = (method, item.get("id", ""))
            if not key[1] or key in self._items:
                return
            self._items.add(key)
            kind = item.get("type")
            if kind in {"reasoning", "agentMessage", "plan"}:
                activity = "generating response"
            elif kind in {
                "mcpToolCall", "dynamicToolCall", "commandExecution", "webSearch", "fileChange",
                "functionCallOutput", "imageView", "imageGeneration",
            }:
                name = item.get("tool") or item.get("name") or kind
                if item.get("server"):
                    name = f"{item['server']}.{name}"
                activity = (
                    f"executing {name}" if method == "item/started"
                    else f"waiting for the model after {name}"
                )
        elif method in {
            "item/agentMessage/delta", "item/plan/delta",
            "item/reasoning/summaryTextDelta", "item/reasoning/textDelta",
        } and params.get("delta"):
            activity = "generating response"
        elif method in {
            "item/commandExecution/outputDelta", "item/fileChange/outputDelta"
        } and params.get("delta"):
            activity = "receiving tool output"
        elif method == "item/mcpToolCall/progress":
            item_id, detail = params.get("itemId"), params.get("message")
            if item_id and detail and self._tool_progress.get(item_id) != detail:
                self._tool_progress[item_id] = detail
                activity = "receiving tool progress"
        if activity is not None:
            self.last_activity = now
            self.activity = activity

    def exclude_human_wait(self, seconds: float) -> None:
        self.started += seconds
        self.last_activity += seconds
        self.last_report += seconds
        self.excluded_wait += seconds

    @property
    def deadline(self) -> float:
        return min(self.started + self.maximum, self.last_activity + self.inactivity)

    def expired(self, now: float) -> str | None:
        if now >= self.started + self.maximum:
            return f"Stage runtime limit of {self.maximum:g}s reached"
        if now >= self.last_activity + self.inactivity:
            return f"No reported model/tool activity for {self.inactivity:g}s"
        return None

    def status(self, now: float) -> str:
        return (
            f"{self.activity}; elapsed {now - self.started:.0f}s; "
            f"last activity {now - self.last_activity:.0f}s ago"
        )
