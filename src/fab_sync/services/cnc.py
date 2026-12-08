"""Simulated CNC machine operations."""

from __future__ import annotations

from .common import JsonObject, completed, identifier


class CncService:
    def check_status(self, *, machine: str) -> JsonObject:
        return completed(
            execution_mode="simulated",
            external_effect=False,
            machine=machine,
            state="idle",
            ready=True,
        )

    def send_file(
        self, *, machine: str, file_path: str, material: str, setup_notes: str | None
    ) -> JsonObject:
        return completed(
            execution_mode="simulated",
            external_effect=False,
            cnc_job_id=identifier("CNC", machine, file_path, material, setup_notes),
            machine=machine,
            file_path=file_path,
            material=material,
            setup_notes=setup_notes,
            outcome="file_uploaded",
            machine_motion_started=False,
            next_step="qualified human setup review and explicit machine start",
        )

