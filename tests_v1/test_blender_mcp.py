import shutil
import tempfile
import unittest
from pathlib import Path

import fab_sync.blender_mcp as blender_mcp


@unittest.skipUnless(shutil.which("blender"), "Blender is not installed")
class HeadlessBlenderMcpTests(unittest.TestCase):
    def test_creates_verified_stl_in_background_mode(self) -> None:
        prior_root = blender_mcp._project_root
        prior_binary = blender_mcp._blender_binary
        try:
            with tempfile.TemporaryDirectory() as directory:
                blender_mcp._project_root = Path(directory)
                blender_mcp._blender_binary = "blender"
                result = blender_mcp.create_model(
                    {
                        "model_name": "test-sphere",
                        "description": "A printable test sphere",
                        "python_code": (
                            "bpy.ops.mesh.primitive_uv_sphere_add(segments=16, "
                            "ring_count=8, radius=20, location=(0, 0, 20))"
                        ),
                    }
                )
                self.assertEqual(result["status"], "completed")
                self.assertEqual(result["mode"], "background")
                self.assertGreater(result["file_bytes"], 0)
                self.assertTrue(Path(result["model_path"]).is_file())
        finally:
            blender_mcp._project_root = prior_root
            blender_mcp._blender_binary = prior_binary


if __name__ == "__main__":
    unittest.main()

