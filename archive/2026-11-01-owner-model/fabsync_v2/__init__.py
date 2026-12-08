"""FabSync v2 entry point for the v1-derived outcome workspace."""
from pathlib import Path
import sys

__version__ = "2.0.0"


def main():
    from fab_sync.web.server import main as serve
    root = Path(__file__).resolve().parents[2]
    serve(["--fabsync-root", str(root), *sys.argv[1:]])
