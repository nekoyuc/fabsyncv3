"""FabSync MCP server assembled from capability-specific tools and services."""

from __future__ import annotations

import argparse
from pathlib import Path

from . import __version__
from .mcp_protocol import Tool, serve
from .tools import build_tools


_project_root = Path.cwd().resolve()
_inventory_path: Path | None = None
TOOLS: tuple[Tool, ...] = build_tools(_project_root)


def main() -> None:
    global _project_root, _inventory_path, TOOLS
    parser = argparse.ArgumentParser(description="Run the FabSync MCP server over stdio.")
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--inventory-file",
        type=Path,
        help="JSON inventory path; defaults to state/inventory.json under project root.",
    )
    args = parser.parse_args()
    _project_root = args.project_root.expanduser().resolve()
    _inventory_path = (
        args.inventory_file.expanduser().resolve() if args.inventory_file is not None else None
    )
    TOOLS = build_tools(_project_root, _inventory_path)
    serve(TOOLS, server_name="FabSync", version=__version__)


if __name__ == "__main__":
    main()
