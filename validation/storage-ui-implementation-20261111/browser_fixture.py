"""Isolated UI fixture: no live project state or model provider is used."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'tests_v1')]
from fab_sync.project_registry import register_project
from fab_sync.web.workspace import Workspace
from fab_sync.web.server import WebServer
from fab_sync.web.v3_runtime import V3Runtime

HERE = Path(__file__).resolve().parent
scratch = tempfile.TemporaryDirectory(prefix='fabsync-ui-fixture-')
base = Path(scratch.name)
root = base/'repo'
(root/'state').mkdir(parents=True)
(root/'state/v3.json').write_text('{}')
for slug in ('test-alpha', 'test-beta'):
    project = base/slug
    (project/'artifacts').mkdir(parents=True)
    (project/'artifacts'/f'{slug}-output.txt').write_text(f'This file belongs to {slug}.')
    register_project(root, project, slug)
workspace = Workspace(root)
for slug in ('test-alpha', 'test-beta'):
    workspace.mutate(slug, lambda s: None)
runtime = V3Runtime(workspace, lambda *_: (_ for _ in ()).throw(AssertionError('No model calls in UI fixture')))
original = workspace.catalog_cache.get
lock = threading.Lock()
def delayed(slug, **kwargs):
    with lock:
        with (HERE/'browser-requests.jsonl').open('a') as stream:
            stream.write(json.dumps({'slug': slug, 'started': time.time()})+'\n')
    while not (HERE/'release-catalog').exists():
        time.sleep(.05)
    if (HERE/'fail-catalog').exists():
        raise ValueError('Deliberate isolated catalog failure')
    result = original(slug, **kwargs)
    with (HERE/'browser-requests.jsonl').open('a') as stream:
        stream.write(json.dumps({'slug': slug, 'finished': time.time()})+'\n')
    return result
workspace.catalog_cache.get = delayed
server = WebServer(('127.0.0.1', 8769), workspace, runtime)
try:
    server.serve_forever()
finally:
    runtime.close()
    scratch.cleanup()
