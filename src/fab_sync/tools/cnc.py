"""CNC MCP tools split between status and job submission."""

from __future__ import annotations

from fab_sync.mcp_protocol import Tool
from fab_sync.services.cnc import CncService

from .common import optional_string, required_string


def build_tools(service: CncService) -> tuple[Tool, ...]:
    def check_cnc_status(arguments):
        return service.check_status(machine=required_string(arguments, "machine"))

    def send_to_cnc(arguments):
        return service.send_file(
            machine=required_string(arguments, "machine"),
            file_path=required_string(arguments, "file_path"),
            material=required_string(arguments, "material"),
            setup_notes=optional_string(arguments, "setup_notes"),
        )

    return (
        Tool(
            name="check_cnc_status",
            description="Check CNC machine availability and readiness. Read-only and simulated.",
            input_schema={
                "type": "object",
                "properties": {"machine": {"type": "string"}},
                "required": ["machine"],
                "additionalProperties": False,
            },
            handler=check_cnc_status,
        ),
        Tool(
            name="send_to_cnc",
            description=(
                "Simulate uploading a CNC file without starting machine motion. "
                "A real integration must later separate validation/upload from machine start."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "machine": {"type": "string"},
                    "file_path": {"type": "string"},
                    "material": {"type": "string"},
                    "setup_notes": {"type": "string"},
                },
                "required": ["machine", "file_path", "material"],
                "additionalProperties": False,
            },
            handler=send_to_cnc,
        ),
    )

