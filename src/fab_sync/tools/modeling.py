"""3D-model creation MCP tools served by the Blender MCP process."""

from __future__ import annotations

import re

from fab_sync.mcp_protocol import Tool
from fab_sync.services.modeling import BlenderModelingService

from .common import required_string


def _safe_model_name(value: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", value).strip("-.")
    if not safe:
        raise ValueError("model_name must contain a letter or number")
    return safe[:80]


def build_tools(service: BlenderModelingService) -> tuple[Tool, ...]:
    def create_model(arguments):
        return service.create_model(
            model_name=_safe_model_name(required_string(arguments, "model_name")),
            description=required_string(arguments, "description"),
            python_code=required_string(arguments, "python_code"),
        )

    return (
        Tool(
            name="create_model",
            description=(
                "Create printable mesh geometry with self-contained Blender bpy code and export "
                "a verified STL in headless mode. This is a local artifact operation."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "model_name": {"type": "string"},
                    "description": {"type": "string"},
                    "python_code": {"type": "string"},
                },
                "required": ["model_name", "description", "python_code"],
                "additionalProperties": False,
            },
            handler=create_model,
        ),
    )

