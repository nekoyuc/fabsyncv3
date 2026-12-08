#!/usr/bin/env python3
"""Empty, disposable native library for browser verification; no model calls."""
import json
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from fab_sync.project_registry import write_json
from fab_sync.web.workspace import Workspace
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web.server import WebServer

with tempfile.TemporaryDirectory(prefix='fabsync-knowledge-ui-') as td:
    root=Path(td)/'app';(root/'state').mkdir(parents=True);(root/'knowledge').mkdir()
    write_json(root/'state/v3.json',{})
    if '--inventory' in sys.argv:
        write_json(root/'state/inventory.json',json.loads((ROOT/'state/inventory.json').read_text()))
    write_json(root/'state/project-locations.json',{'projects':{},'default_projects_root':str(Path(td)/'projects')})
    w=Workspace(root);runtime=V3Runtime(w,lambda *args:None)
    server=WebServer(('127.0.0.1',0),w,runtime)
    print(json.dumps({'url':'http://127.0.0.1:'+str(server.server_address[1]),'root':str(root)}),flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close();runtime.close()
