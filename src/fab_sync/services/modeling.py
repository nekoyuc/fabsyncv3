"""Headless Blender service for generating printable model artifacts."""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .common import JsonObject


def _background_script(python_code: str, output_path: Path) -> str:
    return f'''import bpy
import json
from pathlib import Path

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
bpy.context.scene.unit_settings.system = "METRIC"
bpy.context.scene.unit_settings.length_unit = "MILLIMETERS"

# Geometry authored by the Codex executor.
{python_code}

mesh_objects = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
if not mesh_objects:
    raise RuntimeError("Model code did not create any mesh objects")
bpy.ops.object.select_all(action="DESELECT")
for obj in mesh_objects:
    obj.select_set(True)
bpy.context.view_layer.objects.active = mesh_objects[0]

output_path = Path({str(output_path)!r})
output_path.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.stl_export(filepath=str(output_path), export_selected_objects=True)
result = {{
    "objects": [obj.name for obj in mesh_objects],
    "triangle_count": sum(len(obj.data.loop_triangles) for obj in mesh_objects),
}}
print("FABSYNC_BLENDER_RESULT=" + json.dumps(result, sort_keys=True))
'''


class BlenderModelingService:
    def __init__(
        self, project_root: Path, blender_binary: str = "blender", *, timeout: float = 180
    ) -> None:
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Blender timeout must be a positive finite number of seconds")
        self.timeout = timeout
        self.project_root = project_root.resolve()
        self.blender_binary = blender_binary

    def create_model(
        self, *, model_name: str, description: str, python_code: str
    ) -> JsonObject:
        artifacts = (self.project_root / "artifacts").resolve()
        artifacts.mkdir(parents=True, exist_ok=True)
        output_path = artifacts / f"{model_name}.stl"
        blender = shutil.which(self.blender_binary)
        if blender is None:
            raise RuntimeError(f"Blender executable not found: {self.blender_binary}")

        script_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".py", prefix="fabsync-blender-", delete=False
            ) as script:
                script.write(_background_script(python_code, output_path))
                script_path = Path(script.name)
            completed = subprocess.run(
                [blender, "--background", "--factory-startup", "--python", str(script_path)],
                cwd=self.project_root,
                env=os.environ.copy(),
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )
        finally:
            if script_path is not None:
                script_path.unlink(missing_ok=True)

        if completed.returncode != 0 or not output_path.is_file():
            diagnostic = "\n".join(
                part
                for part in (
                    completed.stdout[-3000:].strip(),
                    completed.stderr[-3000:].strip(),
                )
                if part
            )
            raise RuntimeError(f"Headless Blender failed: {diagnostic}")

        details: JsonObject = {}
        for line in completed.stdout.splitlines():
            if line.startswith("FABSYNC_BLENDER_RESULT="):
                details = json.loads(line.split("=", 1)[1])
        version_line = next(
            (line for line in completed.stdout.splitlines() if line.startswith("Blender ")),
            "Blender",
        )
        return {
            "status": "completed",
            "execution_mode": "local",
            "external_effect": False,
            "mode": "background",
            "description": description,
            "model_path": str(output_path),
            "format": "STL",
            "file_bytes": output_path.stat().st_size,
            "blender": version_line,
            **details,
        }

