"""Headless Blender MCP server backed by the modeling service."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

from . import __version__
from .mcp_protocol import Tool, serve
from .services.modeling import BlenderModelingService
from .tools.modeling import build_tools


JsonObject = dict[str, Any]
_project_root = Path.cwd().resolve()
_blender_binary = "blender"
_blender_timeout = 180.0
TOOLS: tuple[Tool, ...] = build_tools(
    BlenderModelingService(_project_root, _blender_binary, timeout=_blender_timeout)
)


def create_model(arguments: JsonObject) -> JsonObject:
    """Compatibility entry point used by direct callers and integration tests."""
    service = BlenderModelingService(_project_root, _blender_binary, timeout=_blender_timeout)
    return next(tool for tool in build_tools(service) if tool.name == "create_model").handler(
        arguments
    )


def main() -> None:
    global _project_root, _blender_binary, _blender_timeout, TOOLS
    parser = argparse.ArgumentParser(description="Run headless Blender MCP over stdio.")
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--blender", default=os.environ.get("BLENDER_BIN", "blender"))
    parser.add_argument("--timeout", type=float, default=180)
    args = parser.parse_args()
    _project_root = args.project_root.expanduser().resolve()
    _blender_binary = args.blender
    _blender_timeout = args.timeout
    TOOLS = build_tools(BlenderModelingService(_project_root, _blender_binary, timeout=_blender_timeout))
    serve(TOOLS, server_name="FabSync Headless Blender", version=__version__)


if __name__ == "__main__":
    main()
