"""Project-schedule MCP tools."""

from __future__ import annotations

from fab_sync.mcp_protocol import Tool
from fab_sync.services.schedule import ScheduleService


def build_tools(service: ScheduleService) -> tuple[Tool, ...]:
    def estimate_schedule(arguments):
        tasks = arguments.get("tasks")
        if not isinstance(tasks, list):
            raise ValueError("tasks must be an array")
        return service.estimate(tasks=tasks)

    return (
        Tool(
            name="estimate_schedule",
            description=(
                "Validate task dependencies and calculate an earliest-start project schedule. "
                "This estimate is local, deterministic, and not persisted."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "tasks": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "id": {"type": "string"},
                                "name": {"type": "string"},
                                "duration_hours": {"type": "number", "minimum": 0},
                                "depends_on": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "default": [],
                                },
                            },
                            "required": ["id", "duration_hours"],
                            "additionalProperties": False,
                        },
                    }
                },
                "required": ["tasks"],
                "additionalProperties": False,
            },
            handler=estimate_schedule,
        ),
    )

