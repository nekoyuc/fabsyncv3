"""Old/new execution and idle-monitor reads on copies of Booth 9; no model calls."""
from collections import Counter
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PROJECT=Path('/home/yucblob/src/fab_sync_v3_projects/auto-photo-booth-9')
SLUG=PROJECT.name


def semantic(value):
    if isinstance(value,list):return [semantic(v) for v in value]
    if isinstance(value,dict):
        omit={'file_key','document_id','document_version','canonical_title'} if value.get('kind') in {'artifact','document'} else set()
        return {k:semantic(v) for k,v in value.items() if k not in omit}
    return value


def worker(mode,copy_db,root):
    from unittest.mock import patch
    from fab_sync.web.workspace import Workspace
    from fab_sync.web.v3_runtime import V3Runtime
    from fab_sync.web.v3_context import prepare
    from fab_sync.web import file_keys
    from fab_sync.web.live_store import schema
    counts=Counter();loads=json.loads;enrich=file_keys.enrich
    def counted_loads(value,*args,**kwargs):
        result=loads(value,*args,**kwargs)
        if isinstance(result,dict) and result.get('owner_model_version')==1 and result.get('slug')==SLUG:
            counts['full_project_decodes']+=1
        return result
    def counted_enrich(*args,**kwargs):
        counts['file_display_enrichments']+=1
        return enrich(*args,**kwargs)
    def trace(sql):
        if sql[:80].upper().startswith('SELECT BODY FROM WORKSPACE '):counts['full_row_reads']+=1
    class Clone(Workspace):
        def location(self,slug):
            assert slug==SLUG;return PROJECT
        def _connect(self,slug):
            assert slug==SLUG
            db=sqlite3.connect(copy_db,timeout=15)
            db.execute('PRAGMA journal_mode=WAL')
            with db:schema(db)
            db.set_trace_callback(trace)
            return db,PROJECT
    w=Clone(Path(root))
    def provider(*args):raise AssertionError('No native turns in benchmark')
    runtime=V3Runtime(w,provider)
    runtime.communication_stop.set();runtime.communication_supervisor.join(2)
    cases={}
    def measure(name,fn,n=5):
        samples=[];counts.clear()
        for _ in range(n):
            start=time.perf_counter();result=fn();samples.append(time.perf_counter()-start)
        cases[name]={'median_seconds':statistics.median(samples),'samples':n,**counts}
        return result
    with sqlite3.connect(copy_db) as db:before=db.execute('SELECT body FROM workspace WHERE id=1').fetchone()[0]
    with patch('json.loads',counted_loads),patch.object(file_keys,'enrich',counted_enrich):
        full=measure('ui_snapshot',lambda:w.snapshot(SLUG))
        execution=measure('execution_read',lambda:w.snapshot(SLUG) if mode=='before' else w.execution_snapshot(SLUG))
        measure('idle_monitor_pass',lambda:runtime.check_communications(SLUG),10)
    # UI and execution semantics use a fixed resource clock for comparison.
    with patch('fab_sync.web.v3_policy.now',return_value='2026-11-11T22:00:00+00:00'):
        full=w.snapshot(SLUG)
        execution=w.snapshot(SLUG) if mode=='before' else w.execution_snapshot(SLUG)
    parity=[];layout=[]
    for key in [None,*list(full.get('outcomes',{}))]:
        job={'id':'read-parity-probe','channel':'owner' if key else 'orchestrator','outcome_key':key,
             'prompt':'Inspect the current saved evidence and exact scope without performing any operation.'}
        args={'models':[],'skills':[],'knowledge_root':str(w.root/'knowledge'),
              'path':lambda n:'artifacts/webui/.context/read-parity-probe-000000000000/'+n+'.json','max_chars':800000}
        a=prepare(full,job,**args);b=prepare(execution,job,**args)
        def differences(left,right,path=''):
            if left==right:return []
            if isinstance(left,dict) and isinstance(right,dict):
                return [item for k in sorted(set(left)|set(right)) for item in differences(left.get(k),right.get(k),path+'/'+k)]
            if isinstance(left,list) and isinstance(right,list) and len(left)==len(right):
                return [item for n,(x,y) in enumerate(zip(left,right)) for item in differences(x,y,path+'/'+str(n))]
            return [{'path':path,'before':str(left)[:160],'after':str(right)[:160]}]
        def restored(result):
            body=deepcopy(result[0])
            for name,value in list(body.items()):
                if isinstance(value,dict) and value.get('section')==name and value.get('read_from')==args['path']('details'):
                    body[name]=result[1][name]
            return body
        detail_diff=differences(semantic(a[1]),semantic(b[1]))
        inline_diff=differences(semantic(restored(a)),semantic(restored(b)))
        if detail_diff or inline_diff:
            (HERE/'parity-diagnostics.json').write_text(json.dumps({'role':key,'details':detail_diff[:30],
                'inline':inline_diff[:30],'before_externalized':a[2]['externalized_sections'],
                'after_externalized':b[2]['externalized_sections']},indent=2))
        assert not detail_diff and not inline_diff,key
        parity.append(key or 'orchestrator')
        layout.append({'role':key or 'orchestrator','full_view_sent_chars':a[2]['sent_chars'],
            'lean_view_sent_chars':b[2]['sent_chars'],'full_view_externalized':a[2]['externalized_sections'],
            'lean_view_externalized':b[2]['externalized_sections']})
    with sqlite3.connect(copy_db) as db:after=db.execute('SELECT body FROM workspace WHERE id=1').fetchone()[0]
    assert before==after,'Read-only benchmark changed canonical workflow state'
    runtime.close()
    result={'cases':cases,'canonical_state_bytes':len(before.encode()),'state_version':full['version'],
            'context_parity_roles':parity,'context_layout':layout,'canonical_row_unchanged':True,
            'source_project_files':'read only','native_turns':0,
            'method':'Same real-project database backup in isolated roots; median local samples, not model latency.'}
    print(json.dumps(result))


def main():
    if len(sys.argv)>1:
        worker(sys.argv[1],sys.argv[2],sys.argv[3]);return
    with tempfile.TemporaryDirectory(prefix='fabsync-lean-benchmark-') as folder:
        folder=Path(folder)
        with sqlite3.connect('file:'+str(PROJECT/'artifacts/webui/workspace.sqlite3')+'?mode=ro',uri=True) as source:
            with sqlite3.connect(folder/'source.sqlite3') as target:source.backup(target)
        previous=folder/'previous-src'
        shutil.copytree(ROOT/'src',previous,ignore=shutil.ignore_patterns('__pycache__'))
        for old in (HERE/'before/src/fab_sync/web').rglob('*'):
            if old.is_file():shutil.copy2(old,previous/'fab_sync/web'/old.name)
        results={}
        for mode in ('before','after'):
            db=folder/(mode+'.sqlite3');shutil.copy2(folder/'source.sqlite3',db)
            root=folder/mode;(root/'state').mkdir(parents=True);(root/'state/v3.json').write_text('{}')
            env=dict(os.environ,PYTHONPATH=str(previous if mode=='before' else ROOT/'src'))
            output=subprocess.check_output([sys.executable,str(Path(__file__).resolve()),mode,str(db),str(root)],env=env,text=True)
            results[mode]=json.loads(output)
            (HERE/'benchmark.json').write_text(json.dumps(results,indent=2)+'\n')
        print(json.dumps(results,indent=2))


if __name__=='__main__':main()
