"""Simulated 3D-print preparation and submission."""

from __future__ import annotations

import re
from pathlib import Path

from .common import JsonObject, completed, identifier


class ThreeDPrintingService:
    def slice_model(self, *, model_path: str, material: str, profile: str) -> JsonObject:
        source = Path(model_path)
        safe_stem = re.sub(r"[^A-Za-z0-9_.-]+", "-", source.stem).strip("-") or "model"
        gcode_path = str(source.with_name(f"{safe_stem}.h2d.gcode"))
        return completed(
            execution_mode="simulated",
            external_effect=False,
            slice_id=identifier("SLICE", model_path, material, profile),
            model_path=model_path,
            gcode_path=gcode_path,
            material=material,
            printer_profile=profile,
            validation="printable",
        )

    def check_status(self, *, printer: str = "Bambu H2D") -> JsonObject:
        return completed(
            execution_mode="simulated",
            external_effect=False,
            printer=printer,
            state="idle",
            ready=True,
        )

    def send_to_printer(self, *, gcode_path: str, material: str | None) -> JsonObject:
        return completed(
            execution_mode="simulated",
            external_effect=False,
            print_job_id=identifier("H2D", gcode_path, material),
            printer="Bambu H2D",
            gcode_path=gcode_path,
            material=material,
            outcome="print_finished",
        )

