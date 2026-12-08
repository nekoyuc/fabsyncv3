"""3D-print MCP tools split at preparation, status, and physical-start boundaries."""

from __future__ import annotations

from fab_sync.mcp_protocol import Tool
from fab_sync.services.printing import ThreeDPrintingService

from .common import required_string


def build_tools(service: ThreeDPrintingService) -> tuple[Tool, ...]:
    def slice_model(arguments):
        return service.slice_model(
            model_path=required_string(arguments, "model_path"),
            material=required_string(arguments, "material"),
            profile=arguments.get("printer_profile", "Bambu H2D 0.4mm nozzle"),
        )

    def check_3d_printer_status(arguments):
        printer = arguments.get("printer", "Bambu H2D")
        if not isinstance(printer, str) or not printer.strip():
            raise ValueError("printer must be a non-empty string")
        return service.check_status(printer=printer.strip())

    def send_to_bambu_h2d(arguments):
        return service.send_to_printer(
            gcode_path=required_string(arguments, "gcode_path"),
            material=arguments.get("material"),
        )

    return (
        Tool(
            name="slice_model",
            description=(
                "Prepare a 3D model for printing with a material and printer profile. "
                "This prototype simulates slicing and returns the planned G-code path."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "model_path": {"type": "string"},
                    "material": {"type": "string"},
                    "printer_profile": {"type": "string"},
                },
                "required": ["model_path", "material"],
                "additionalProperties": False,
            },
            handler=slice_model,
        ),
        Tool(
            name="check_3d_printer_status",
            description="Check whether a configured 3D printer is ready. Read-only and simulated.",
            input_schema={
                "type": "object",
                "properties": {"printer": {"type": "string", "default": "Bambu H2D"}},
                "additionalProperties": False,
            },
            handler=check_3d_printer_status,
        ),
        Tool(
            name="send_to_bambu_h2d",
            description=(
                "Simulate starting a prepared print on a Bambu H2D. Post-processing is often "
                "required; use hire_human_shopkeeper when needed. No physical print is started."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "gcode_path": {"type": "string"},
                    "material": {"type": "string"},
                },
                "required": ["gcode_path"],
                "additionalProperties": False,
            },
            handler=send_to_bambu_h2d,
        ),
    )

