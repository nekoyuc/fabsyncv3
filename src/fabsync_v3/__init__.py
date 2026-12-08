"""Isolated FabSync v3 application."""
from pathlib import Path
import sys
__version__ = "3.0.0"
def main():
    from fab_sync.web.server import main as serve
    root = Path(__file__).resolve().parents[2]
    serve(["--fabsync-root", str(root), "--port", "8767", *sys.argv[1:]])
