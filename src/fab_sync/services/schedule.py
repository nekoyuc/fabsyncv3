"""Dependency-aware prototype schedule estimation."""

from __future__ import annotations

from typing import Any

from .common import JsonObject, completed, identifier


class ScheduleService:
    def estimate(self, *, tasks: list[dict[str, Any]]) -> JsonObject:
        by_id = {task["id"]: task for task in tasks}
        if len(by_id) != len(tasks):
            raise ValueError("schedule task ids must be unique")
        for task in tasks:
            unknown = set(task.get("depends_on", [])) - set(by_id)
            if unknown:
                raise ValueError(
                    f"Task {task['id']} has unknown dependencies: {sorted(unknown)}"
                )

        visiting: set[str] = set()
        finish_times: dict[str, float] = {}
        rows: dict[str, JsonObject] = {}

        def visit(task_id: str) -> float:
            if task_id in finish_times:
                return finish_times[task_id]
            if task_id in visiting:
                raise ValueError("schedule dependencies contain a cycle")
            visiting.add(task_id)
            task = by_id[task_id]
            dependencies = task.get("depends_on", [])
            start = max((visit(dependency) for dependency in dependencies), default=0.0)
            duration = float(task["duration_hours"])
            if duration < 0:
                raise ValueError("duration_hours must be non-negative")
            finish = start + duration
            visiting.remove(task_id)
            finish_times[task_id] = finish
            rows[task_id] = {
                "id": task_id,
                "name": task.get("name", task_id),
                "depends_on": dependencies,
                "duration_hours": duration,
                "earliest_start_hour": start,
                "earliest_finish_hour": finish,
            }
            return finish

        for task_id in by_id:
            visit(task_id)
        ordered = sorted(rows.values(), key=lambda row: (row["earliest_start_hour"], row["id"]))
        total = max(finish_times.values(), default=0.0)
        return completed(
            schedule_id=identifier("SCHEDULE", ordered),
            dependencies_valid=True,
            total_duration_hours=total,
            tasks=ordered,
        )

