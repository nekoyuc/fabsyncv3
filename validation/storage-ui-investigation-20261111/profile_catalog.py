"""Measure artifact catalog construction on a DB copy; read live files only.

The pruning case is an attribution experiment, not a changed production policy.
Existing file IDs and files remain untouched in the live project.
"""
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'src'))
from fab_sync.web.workspace import Workspace
SLUG='auto-photo-booth-9'
PROJECT=Path('/home/yucblob/src/fab_sync_v3_projects')/SLUG
DB=PROJECT/'artifacts/webui/workspace.sqlite3'


def main():
    out={'captured_at':datetime.now(timezone.utc).isoformat(),'live_project_modified':False}
    with tempfile.TemporaryDirectory(prefix='fabsync-catalog-profile-') as folder:
        scratch=Path(folder)/'workspace.sqlite3'
        with sqlite3.connect('file:'+str(DB)+'?mode=ro',uri=True) as source:
            with sqlite3.connect(scratch) as destination:source.backup(destination)
        with sqlite3.connect(scratch) as db:
            out['state_version']=json.loads(db.execute('SELECT body FROM workspace WHERE id=1').fetchone()[0])['version']
            page_size=db.execute('PRAGMA page_size').fetchone()[0]
            out['db_size']={'page_size':page_size,'allocated_bytes':db.execute('PRAGMA page_count').fetchone()[0]*page_size,
                            'free_bytes':db.execute('PRAGMA freelist_count').fetchone()[0]*page_size}
            out['db_tables']=[{'table':name,'allocated_bytes':size,'payload_bytes':payload} for name,size,payload in
                              db.execute('SELECT name,sum(pgsize),sum(payload) FROM dbstat GROUP BY name ORDER BY sum(pgsize) DESC')]
            paths=[r[0] for r in db.execute('SELECT path FROM file_key_paths')]
        appimages=[p for p in paths if 'appimage_extracted_' in p]
        out['indexed_paths']=len(paths);out['appimage_runtime_indexed_paths']=len(appimages)
        out['indexed_path_top_prefixes']=Counter('/'.join(p.split('/')[:4]) for p in paths).most_common(10)

        class CloneWorkspace(Workspace):
            def _connect(self,slug):
                assert slug==SLUG
                return sqlite3.connect(scratch,timeout=15),PROJECT
        workspace=CloneWorkspace(ROOT)
        results=[]
        def run(name):
            start=time.perf_counter();files=workspace.artifacts(SLUG);built=time.perf_counter()
            body=json.dumps({'files':files},ensure_ascii=False).encode();end=time.perf_counter()
            row={'name':name,'catalog_seconds':built-start,'encode_seconds':end-built,'files':len(files),'json_bytes':len(body),
                 'appimage_entries':sum('appimage_extracted_' in f['path'] for f in files)}
            results.append(row);print(json.dumps(row),flush=True)
        run('normal_catalog_cold')
        run('normal_catalog_warm')
        walk=os.walk
        def prune(*args,**kwargs):
            for directory,dirs,files in walk(*args,**kwargs):
                dirs[:]=[name for name in dirs if not name.startswith('appimage_extracted_')]
                yield directory,dirs,files
        try:
            os.walk=prune
            run('skip_extracted_app_runtime_attribution_only')
        finally:os.walk=walk
        out['cases']=results
        out['note']='Instrumented catalog reads actual project files but allocates IDs and dates only in the disposable database. No live HTTP catalog request, deletion, registry migration or runtime-directory policy change. Files can change while live agents run; these are sampled timings.'
    (HERE/'catalog-evidence.json').write_text(json.dumps(out,indent=2)+'\n')


if __name__=='__main__':main()
