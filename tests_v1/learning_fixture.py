"""Real documentary library in isolation; no review writes reach the checkout."""
from pathlib import Path
import shutil
import tempfile
from fab_sync.project_registry import register_project
from fab_sync.web.agents import AgentRuntime
from fab_sync.web.server import WebServer
from fab_sync.web.workspace import Workspace

with tempfile.TemporaryDirectory(prefix='fabsync-learning-browser-') as directory:
    root=Path(directory)/'fab_sync'
    root.mkdir()
    shutil.copytree(Path(__file__).resolve().parents[1]/'knowledge',root/'knowledge',ignore=shutil.ignore_patterns('__pycache__'))
    project=Path(directory)/'projects/review-fixture'
    project.mkdir(parents=True)
    register_project(root,project,'review-fixture')
    class Provider:
        def run(self,*args):raise AssertionError('Human learning must not start an agent')
    runtime=AgentRuntime(Workspace(root),Provider())
    server=WebServer(('127.0.0.1',0),runtime.workspace,runtime)
    print('http://127.0.0.1:'+str(server.server_address[1]),flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close();runtime.close()
