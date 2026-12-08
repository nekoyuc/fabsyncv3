"""Profile actual FabSync storage paths on a disposable SQLite copy.

Never alters the live project, starts a model, or changes application source.
The only live HTTP requests are three ordinary GETs. Browser parsing is estimated
using Node/V8, not measured browser rendering. All full-state counts below refer
to this isolated experiment; historical call counts are not available.
"""
from collections import Counter
from copy import deepcopy
import cProfile
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import pstats
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'src'))
from fab_sync.web.workspace import Workspace, now
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web.context import build_v3_context

SLUG='auto-photo-booth-9'
PROJECT=Path('/home/yucblob/src/fab_sync_v3_projects')/SLUG
DB=PROJECT/'artifacts/webui/workspace.sqlite3'


def elapsed(start):return time.perf_counter()-start


def main():
    captured=datetime.now(timezone.utc).isoformat()
    with tempfile.TemporaryDirectory(prefix='fabsync-storage-profile-') as folder:
        scratch=Path(folder);copy_db=scratch/'workspace.sqlite3'
        with sqlite3.connect('file:'+str(DB)+'?mode=ro',uri=True) as source:
            with sqlite3.connect(copy_db) as destination:source.backup(destination)
        with sqlite3.connect(copy_db) as db:body=db.execute('SELECT body FROM workspace WHERE id=1').fetchone()[0]
        state=json.loads(body)
        evidence={'captured_at':captured,'state_version':state['version'],'state_updated_at':state['updated_at'],
                  'state_bytes':len(body.encode()),'state_sha256':hashlib.sha256(body.encode()).hexdigest(),
                  'job_count':len(state['jobs']),'guide_jobs':len(state.get('guide_jobs',[])),
                  'historical_write_parse_lower_bound':state['version']-1,
                  'lower_bound_assumption':'Normal Workspace writer from version 0; first write creates state without decoding an existing row. Manual imports or version resets would invalidate this inference. Reads, no-op mutations and failed transactions are additional uncounted parses.',
                  'field_chars':sorted([(k,len(json.dumps(v))) for k,v in state.items()],key=lambda x:-x[1]),
                  'cases':{},'method':'Actual storage/supervisor/context functions run against a SQLite backup; no model turns or live mutations. Timings are local samples, not a controlled inference experiment.'}
        counts=Counter();timings=Counter();real_loads=json.loads;real_dumps=json.dumps

        def loads(value,*args,**kwargs):
            start=time.perf_counter();result=real_loads(value,*args,**kwargs)
            if isinstance(result,dict) and result.get('owner_model_version')==1 and result.get('slug')==SLUG:
                counts['full_state_decodes']+=1;timings['full_state_decode_seconds']+=elapsed(start)
                caller=sys._getframe(1);counts['decode_caller:'+Path(caller.f_code.co_filename).name+':'+caller.f_code.co_name]+=1
            return result

        def dumps(value,*args,**kwargs):
            full=isinstance(value,dict) and value.get('owner_model_version')==1 and value.get('slug')==SLUG
            start=time.perf_counter();result=real_dumps(value,*args,**kwargs)
            if full:
                counts['full_state_encodes']+=1;timings['full_state_encode_seconds']+=elapsed(start)
            return result

        def trace(statement):
            upper=statement[:120].upper()
            if upper.startswith('SELECT BODY FROM WORKSPACE'):counts['full_state_sql_reads']+=1
            elif upper.startswith('INSERT OR REPLACE INTO WORKSPACE'):counts['full_state_sql_writes']+=1
            elif upper.startswith('BEGIN IMMEDIATE'):counts['write_transactions']+=1

        class CloneWorkspace(Workspace):
            def _connect(self,slug):
                assert slug==SLUG
                db=sqlite3.connect(copy_db,timeout=15);db.set_trace_callback(trace)
                return db,PROJECT

            def snapshot(self,*args,**kwargs):
                counts['snapshot_calls']+=1
                return super().snapshot(*args,**kwargs)

            def mutate(self,*args,**kwargs):
                counts['mutation_calls']+=1
                return super().mutate(*args,**kwargs)

        workspace=CloneWorkspace(ROOT)

        def run(name,function,repeats=3):
            results=[]
            for _ in range(repeats):
                counts.clear();timings.clear();start=time.perf_counter();value=function()
                results.append({'elapsed_seconds':elapsed(start),'counts':dict(counts),'timings':dict(timings)})
            evidence['cases'][name]=results
            return value

        json.loads=loads;json.dumps=dumps
        try:
            snapshot=run('full_snapshot',lambda:workspace.snapshot(SLUG))
            # Attribution experiment only: quantify decoration cost; omitting
            # reference identities is not an implementation proposal.
            from fab_sync.web import file_keys
            original_enrich=file_keys.enrich
            try:
                file_keys.enrich=lambda *args:None
                run('snapshot_without_reference_enrichment_attribution_only',lambda:workspace.snapshot(SLUG))
            finally:file_keys.enrich=original_enrich
            run('no_op_mutation',lambda:workspace.mutate(SLUG,lambda s:None))
            run('one_telemetry_update',lambda:workspace.mutate(SLUG,lambda s:s['jobs'][-1].update(last_activity=now())))
            run('ten_telemetry_updates',lambda:[workspace.mutate(SLUG,lambda s:s['jobs'][-1].update(last_activity=now())) for _ in range(10)],repeats=1)
            # No project enrollment and no provider calls; run just the inherited
            # supervisor's check once, synchronously. Fail if it tries a model turn.
            def reject_provider(*args):raise AssertionError('No model execution permitted in this audit')
            runtime=V3Runtime(workspace,reject_provider)
            try:
                assert not runtime.communication_projects
                run('one_supervisor_check',lambda:runtime.check_communications(SLUG))
            finally:runtime.close()
            context_project=scratch/'context-project';(context_project/'artifacts/webui').mkdir(parents=True)
            context_state={**snapshot,'path':str(context_project)}
            source_job=next(j for j in reversed(snapshot['jobs']) if j['role']=='orchestrator')
            job={**deepcopy(source_job),'id':'profile-context-only','prompt':'Inspect exact current project evidence in this disposable audit.'}
            built=run('context_export_from_already_loaded_state',lambda:build_v3_context(context_state,job,models=[],local_skills=[],knowledge_root=str(ROOT/'knowledge')))
            evidence['context_export']={'sent_chars':built.stats['sent_chars'],
                                        'source_file_count':len(list((context_project/'artifacts/webui/.context').rglob('*.json'))),
                                        'note':'Uses an already loaded snapshot; exports only to temporary storage, with empty model/skill catalogs.'}
            profiler=cProfile.Profile();counts.clear();timings.clear();profiler.runcall(workspace.snapshot,SLUG)
            ps=pstats.Stats(profiler)
            rows=[]
            for (filename,line,function),(primitive,calls,self_seconds,cumulative,callers) in ps.stats.items():
                rows.append({'function':str(Path(filename).name)+':'+str(line)+':'+function,'calls':calls,
                             'self_seconds':self_seconds,'cumulative_seconds':cumulative})
            evidence['snapshot_profile_by_cumulative']=sorted(rows,key=lambda r:-r['cumulative_seconds'])[:25]
            evidence['snapshot_profile_by_self']=sorted(rows,key=lambda r:-r['self_seconds'])[:25]
        finally:json.loads=real_loads;json.dumps=real_dumps

        # Compare extracting a version from the large JSON row with a separate
        # scalar version column in the disposable copy, without changing production.
        with sqlite3.connect(copy_db) as db:
            db.execute('ALTER TABLE workspace ADD COLUMN scalar_version INTEGER')
            db.execute('UPDATE workspace SET scalar_version=? WHERE id=1',(state['version'],));db.commit()
            db.execute('CREATE TABLE project_meta(id INTEGER PRIMARY KEY, version INTEGER NOT NULL)')
            db.execute('INSERT INTO project_meta VALUES(1,?)',(state['version'],));db.commit()
            version_cases={}
            for name,sql,convert in [('read_and_decode_full_state','SELECT body FROM workspace WHERE id=1',lambda b:json.loads(b)['version']),
                                     ('sqlite_json_extract','SELECT json_extract(body,"$.version") FROM workspace WHERE id=1',lambda v:v),
                                     ('scalar_version_column','SELECT scalar_version FROM workspace WHERE id=1',lambda v:v),
                                     ('small_metadata_table','SELECT version FROM project_meta WHERE id=1',lambda v:v)]:
                samples=[]
                for _ in range(10):
                    start=time.perf_counter();convert(db.execute(sql).fetchone()[0]);samples.append(elapsed(start))
                version_cases[name]=samples
            evidence['version_check_microbenchmark']=version_cases

        api=[];api_body=None
        for _ in range(3):
            start=time.perf_counter()
            with urllib.request.urlopen('http://127.0.0.1:8767/api/projects/'+SLUG,timeout=20) as response:
                api_body=response.read();headers=dict(response.headers)
            api.append({'seconds':elapsed(start),'bytes':len(api_body),'content_encoding':headers.get('Content-Encoding'),'version':json.loads(api_body)['version']})
        evidence['live_get_samples']=api
        api_file=scratch/'api-snapshot.json';api_file.write_bytes(api_body)
        compression=[]
        for level in (1,6):
            start=time.perf_counter();compressed=gzip.compress(api_body,compresslevel=level)
            compression.append({'level':level,'seconds':elapsed(start),'bytes':len(compressed),'ratio':len(compressed)/len(api_body)})
        evidence['offline_compression']=compression
        node_source=r'''
const fs=require('fs'),{performance}=require('perf_hooks');const text=fs.readFileSync(process.argv[1],'utf8');
const parsed=[];for(let i=0;i<5;i++){if(global.gc)global.gc();let t=performance.now();let s=JSON.parse(text);parsed.push({milliseconds:performance.now()-t,version:s.version});}
const previous=JSON.parse(text),next=JSON.parse(text),comparisons=[];
for(let i=0;i<5;i++){let t=performance.now();const resultViewsChanged=JSON.stringify(next.result_views?.map(r=>[r.id,r.stale_reason]))!==JSON.stringify(previous.result_views?.map(r=>[r.id,r.stale_reason]));const newEvidence=JSON.stringify(next.external_records)!==JSON.stringify(previous.external_records)||JSON.stringify(next.documents)!==JSON.stringify(previous.documents)||JSON.stringify(next.artifact_organization)!==JSON.stringify(previous.artifact_organization)||JSON.stringify(next.artifact_metadata)!==JSON.stringify(previous.artifact_metadata)||JSON.stringify(next.jobs.map(j=>[j.id,j.status]))!==JSON.stringify(previous.jobs.map(j=>[j.id,j.status]));comparisons.push({milliseconds:performance.now()-t,resultViewsChanged,newEvidence});}
console.log(JSON.stringify({node:process.version,parse_samples:parsed,changed_poll_comparison_samples:comparisons,note:'V8 parsing/comparison proxy only; excludes DOM, layout, paint, network and browser scheduling.'}));
'''
        result=subprocess.run(['node','--expose-gc','-e',node_source,str(api_file)],text=True,capture_output=True,check=True,timeout=30)
        evidence['v8_proxy']=json.loads(result.stdout)
        evidence['official_sources']=['https://learn.chatgpt.com/docs/app-server','https://developers.openai.com/api/docs/guides/prompt-caching']
        (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
        print(json.dumps({k:evidence[k] for k in ['captured_at','state_version','state_bytes','historical_write_parse_lower_bound','cases','context_export','live_get_samples','offline_compression','v8_proxy']},indent=2))


if __name__=='__main__':main()
