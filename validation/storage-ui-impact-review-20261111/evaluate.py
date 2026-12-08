"""Evaluate proposed boundaries on disposable databases/files, with no model calls.

These experiments exercise existing readers plus small storage/UI prototypes.
They are evidence about design tradeoffs, not production integration acceptance.
No service restart, live project mutation, or session policy changes.
"""
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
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
from unittest.mock import patch

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests_v1')]
from fab_sync.web.workspace import Workspace, safe_file
from fab_sync.web import file_keys, records
from fab_sync.web.v3_protocol import context
from fab_sync.web.v3_results import stale_reason
from test_web import WebFixture

PROJECT=Path('/home/yucblob/src/fab_sync_v3_projects/auto-photo-booth-9')
SLUG='auto-photo-booth-9'
out={'captured_at':datetime.now(timezone.utc).isoformat(),'checks':[],
     'scope':'Read-only live SQLite backup; actual artifact/context/result readers and disposable SQLite/JS design prototypes. Production functions remain unchanged.'}


def check(name,passed,**details):
    row={'name':name,'passed':bool(passed),**details};out['checks'].append(row)
    assert passed,row


def ms_samples(fn,n=5):
    rows=[]
    for _ in range(n):
        start=time.perf_counter();fn();rows.append((time.perf_counter()-start)*1000)
    return {'median_ms':statistics.median(rows),'samples_ms':rows}


def ordered_shape(value):
    if isinstance(value,dict):return [(k,ordered_shape(v)) for k,v in value.items()]
    if isinstance(value,list):return [ordered_shape(v) for v in value]
    return value


def storage_experiments(folder,state,body):
    db=sqlite3.connect(folder/'structured.sqlite3');db.execute('PRAGMA journal_mode=WAL')
    db.executescript('''CREATE TABLE workspace(id INTEGER PRIMARY KEY,body TEXT NOT NULL);
    CREATE TABLE section(position INTEGER PRIMARY KEY,name TEXT UNIQUE,kind TEXT);
    CREATE TABLE record(section TEXT,position INTEGER,key TEXT,body TEXT,PRIMARY KEY(section,position));
    CREATE TABLE revision(id INTEGER PRIMARY KEY,content INTEGER,progress INTEGER);
    CREATE TABLE job(id TEXT PRIMARY KEY,attempt TEXT,status TEXT);
    CREATE TABLE progress(job_id TEXT,attempt TEXT,sequence INTEGER,last_seen INTEGER,PRIMARY KEY(job_id,attempt));
    CREATE TABLE usage_event(job_id TEXT,attempt TEXT,turn_id TEXT,response_id TEXT,tokens INTEGER,PRIMARY KEY(job_id,attempt,turn_id,response_id));
    CREATE TABLE receipt(id TEXT PRIMARY KEY,body TEXT);''')
    db.execute('INSERT INTO workspace VALUES(1,?)',(body,));db.execute('INSERT INTO revision VALUES(1,1,1)')
    for index,(name,value) in enumerate(state.items()):
        kind='dict' if isinstance(value,dict) else 'list' if isinstance(value,list) else 'scalar'
        db.execute('INSERT INTO section VALUES(?,?,?)',(index,name,kind))
        items=list(value.items()) if kind=='dict' else list(enumerate(value)) if kind=='list' else [('',value)]
        db.executemany('INSERT INTO record VALUES(?,?,?,?)',[(name,i,str(k),json.dumps(v,allow_nan=False)) for i,(k,v) in enumerate(items)])
    db.commit()
    def hydrate():
        rebuilt={}
        for name,kind in db.execute('SELECT name,kind FROM section ORDER BY position').fetchall():
            rows=db.execute('SELECT key,body FROM record WHERE section=? ORDER BY position',(name,)).fetchall()
            rebuilt[name]={k:json.loads(v) for k,v in rows} if kind=='dict' else [json.loads(v) for k,v in rows] if kind=='list' else json.loads(rows[0][1])
        return rebuilt
    restored=hydrate()
    check('structured round trip preserves all values',restored==state)
    check('structured round trip preserves map/list insertion order',ordered_shape(restored)==ordered_shape(state))
    check('structured round trip preserves serialized project bytes',json.dumps(restored,allow_nan=False)==body)
    latest=state['jobs'][-1];index=len(state['jobs'])-1
    def one_job():return json.loads(db.execute('SELECT body FROM record WHERE section=? AND position=?',('jobs',index)).fetchone()[0])
    check('targeted job read matches original record',one_job()==latest)
    out['structured_storage']={'rows':db.execute('SELECT COUNT(*) FROM record').fetchone()[0],
                               'monolithic_full_read':ms_samples(lambda:json.loads(db.execute('SELECT body FROM workspace').fetchone()[0])),
                               'structured_full_rehydration':ms_samples(hydrate),
                               'targeted_job_read':ms_samples(one_job),
                               'note':'Generic section/record prototype preserves order; real schema and validators have not been migrated.'}
    try:
        with db:
            db.execute('UPDATE revision SET content=2');db.execute('UPDATE workspace SET body=?',(json.dumps({'version':2}),))
            raise RuntimeError('Injected failure before commit')
    except RuntimeError:pass
    check('content and revision roll back together',db.execute('SELECT content FROM revision').fetchone()[0]==1 and db.execute('SELECT body FROM workspace').fetchone()[0]==body)
    db.execute('INSERT INTO job VALUES("j","a1","running")');db.execute('INSERT INTO progress VALUES("j","a1",0,0)');db.commit()
    def progress(attempt,seq):
        with db:
            job=db.execute('SELECT attempt,status FROM job WHERE id="j"').fetchone()
            if job!=(attempt,'running'):return False
            return bool(db.execute('UPDATE progress SET sequence=?,last_seen=? WHERE job_id="j" AND attempt=? AND sequence<?',(seq,seq,attempt,seq)).rowcount)
    check('current attempt progress accepted',progress('a1',2))
    check('out of order progress rejected',not progress('a1',1))
    check('duplicate progress rejected',not progress('a1',2))
    with db:
        db.execute('UPDATE job SET attempt="a2"');db.execute('INSERT INTO progress VALUES("j","a2",0,0)')
    check('late old-attempt progress fenced',not progress('a1',100))
    check('new attempt may restart sequence',progress('a2',1))
    def usage(turn,response,tokens):
        with db:
            prior=db.execute('SELECT tokens FROM usage_event WHERE job_id="j" AND attempt="a2" AND turn_id=? AND response_id=?',(turn,response)).fetchone()
            if prior:
                if prior[0]!=tokens:raise ValueError('Conflicting duplicate')
                return
            db.execute('INSERT INTO usage_event VALUES("j","a2",?,?,?)',(turn,response,tokens))
    usage('t1','r1',10);usage('t1','r1',10);usage('t1','r2',20);usage('t2','r1',7)
    check('usage deduplicates responses and separates correction turns',db.execute('SELECT SUM(tokens) FROM usage_event').fetchone()[0]==37)
    rejected=False
    try:usage('t1','r1',99)
    except ValueError:rejected=True
    check('conflicting duplicate usage is rejected',rejected)
    # Terminal transition, last progress and receipt must share the same commit.
    try:
        with db:
            db.execute('UPDATE progress SET sequence=3 WHERE job_id="j" AND attempt="a2"')
            db.execute('UPDATE job SET status="complete" WHERE id="j"');db.execute('INSERT INTO receipt VALUES("done","saved")')
            raise RuntimeError('Injected terminal-commit failure')
    except RuntimeError:pass
    check('failed terminal commit leaves no false completion or receipt',db.execute('SELECT status FROM job WHERE id="j"').fetchone()[0]=='running' and db.execute('SELECT COUNT(*) FROM receipt').fetchone()[0]==0)
    with db:
        db.execute('UPDATE progress SET sequence=3 WHERE job_id="j" AND attempt="a2"')
        db.execute('UPDATE job SET status="complete" WHERE id="j"');db.execute('INSERT INTO receipt VALUES("done","saved")')
    check('late progress cannot revive terminal task',not progress('a2',100))
    # Timings on the same SQLite file, retaining its large workspace/history rows.
    def tiny_write():
        with db:db.execute('UPDATE progress SET last_seen=last_seen+1 WHERE job_id="j" AND attempt="a2"')
    out['small_progress_row_write']=ms_samples(tiny_write,n=20)
    def monolithic_write():
        with db:
            current=json.loads(db.execute('SELECT body FROM workspace WHERE id=1').fetchone()[0])
            before=json.dumps(current,sort_keys=True,allow_nan=False)
            current['jobs'][-1]['last_activity']=datetime.now(timezone.utc).isoformat()
            assert before!=json.dumps(current,sort_keys=True,allow_nan=False)
            current['version']+=1
            db.execute('INSERT OR REPLACE INTO workspace VALUES(1,?)',(json.dumps(current,allow_nan=False),))
    out['monolithic_progress_write_same_database']=ms_samples(monolithic_write,n=5)
    backup=folder/'structured-backup.sqlite3'
    with sqlite3.connect(backup) as destination:db.backup(destination)
    db.close()
    with sqlite3.connect(backup) as recovered:
        check('backup restores terminal state and its receipt together',recovered.execute('SELECT status FROM job WHERE id="j"').fetchone()[0]=='complete' and recovered.execute('SELECT COUNT(*) FROM receipt WHERE id="done"').fetchone()[0]==1)


def sqlite_snapshot_experiment(folder):
    path=folder/'coherence.sqlite3';a=sqlite3.connect(path);a.execute('PRAGMA journal_mode=WAL')
    a.executescript('CREATE TABLE info(version INTEGER);INSERT INTO info VALUES(1);CREATE TABLE body(version INTEGER);INSERT INTO body VALUES(1);');a.commit()
    b=sqlite3.connect(path)
    older=a.execute('SELECT version FROM info').fetchone()[0]
    with b:b.execute('UPDATE info SET version=2');b.execute('UPDATE body SET version=2')
    newer=a.execute('SELECT version FROM body').fetchone()[0]
    check('separate reads can mix metadata and body generations',older==1 and newer==2)
    a.execute('BEGIN');v=a.execute('SELECT version FROM info').fetchone()[0]
    with b:b.execute('UPDATE info SET version=3');b.execute('UPDATE body SET version=3')
    payload=a.execute('SELECT version FROM body').fetchone()[0];a.rollback()
    check('short read transaction keeps metadata and body coherent',v==payload==2)
    check('fresh transaction observes newer committed state',a.execute('SELECT version FROM info').fetchone()[0]==3)
    with a:changed=a.execute('UPDATE info SET version=4 WHERE version=2').rowcount
    check('stale version guard rejects cached-state write',changed==0 and a.execute('SELECT version FROM info').fetchone()[0]==3)
    a.execute('PRAGMA wal_autocheckpoint=0');b.execute('PRAGMA wal_autocheckpoint=0')
    mtime=path.stat().st_mtime_ns;own_version=a.execute('PRAGMA data_version').fetchone()[0]
    other_version=b.execute('PRAGMA data_version').fetchone()[0]
    with a:a.execute('UPDATE info SET version=4');a.execute('UPDATE body SET version=4')
    check('main DB mtime can stay unchanged after a WAL commit',path.stat().st_mtime_ns==mtime and b.execute('SELECT version FROM info').fetchone()[0]==4)
    check('data_version does not change on its own connection commit',a.execute('PRAGMA data_version').fetchone()[0]==own_version)
    check('data_version detects another connection commit',b.execute('PRAGMA data_version').fetchone()[0]!=other_version)
    first=sqlite3.connect(path);clock1=first.execute('PRAGMA data_version').fetchone()[0];state1=first.execute('SELECT version FROM info').fetchone()[0]
    with a:a.execute('UPDATE info SET version=5');a.execute('UPDATE body SET version=5')
    second=sqlite3.connect(path);clock2=second.execute('PRAGMA data_version').fetchone()[0];state2=second.execute('SELECT version FROM info').fetchone()[0]
    check('data_version is not a global revision across new connections',clock1==clock2 and state1!=state2)
    first.close();second.close()
    a.close();b.close()


def registry_read_experiment(copy_db,state):
    wanted=set(state.get('artifact_metadata',{}))|set(file_keys._referenced_paths(state))
    wanted.update(v['path'] for doc in state.get('documents',{}).values() for v in doc.get('versions',[]))
    with sqlite3.connect(copy_db) as db:
        def all_rows():return {r[0]:r[1:] for r in db.execute('SELECT path,file_key,document_id,version FROM file_key_paths')}
        keys=list(wanted)
        def selected():
            found={}
            for offset in range(0,len(keys),500):
                batch=keys[offset:offset+500]
                if batch:
                    for row in db.execute('SELECT path,file_key,document_id,version FROM file_key_paths WHERE path IN ('+','.join('?' for _ in batch)+')',batch):found[row[0]]=row[1:]
            return found
        full=all_rows();small=selected()
        check('targeted registry lookup preserves selected IDs and document aliases',small=={k:v for k,v in full.items() if k in wanted})
        out['registry_reads']={'full_rows':len(full),'wanted_paths':len(wanted),'selected_rows':len(small),
                               'full_query':ms_samples(all_rows),'targeted_query':ms_samples(selected),
                               'note':'Lookup prototype only. New-ID allocation, adoption and concurrent registration still require the existing transaction rules.'}


def clock_sensitive_experiment():
    from datetime import timedelta
    from fab_sync.web import communications,v3_policy
    start=datetime(2026,1,1,tzinfo=timezone.utc)
    state={'version':1,'jobs':[{'id':'j','status':'running','started_at':start.isoformat(),'owner_label':'owner'}]}
    with patch('fab_sync.web.v3_policy.now',lambda:(start+timedelta(seconds=5)).isoformat()):earlier=v3_policy.resources(state)
    with patch('fab_sync.web.v3_policy.now',lambda:(start+timedelta(seconds=15)).isoformat()):later=v3_policy.resources(state)
    check('elapsed resource view changes without project writes',state['version']==1 and earlier['elapsed_session_seconds']==5 and later['elapsed_session_seconds']==15)
    remote={'version':1,'external_owner_jobs':{'x':{'task_id':'x','outcome_key':'design','owner':'remote','status':'awaiting_receipt','created_at':start.isoformat(),'receipt_timeout_seconds':10,'return_timeout_seconds':20}}}
    class Clock(datetime):
        moment=start+timedelta(seconds=5)
        @classmethod
        def now(cls,tz=None):return cls.moment
    with patch('fab_sync.web.communications.datetime',Clock):
        communications.check_deadlines(remote)
        check('external deadline stays quiet before due time',remote['external_owner_jobs']['x']['status']=='awaiting_receipt')
        Clock.moment=start+timedelta(seconds=15);communications.check_deadlines(remote)
        check('deadline check must still run without revision change',remote['version']==1 and remote['external_owner_jobs']['x']['status']=='status_unknown' and bool(remote.get('owner_returns')))


def catalog_experiment():
    fixture=WebFixture();fixture.setUp()
    try:
        root=fixture.project;runtime='artifacts/runtime/appimage_extracted_demo'
        for path,body in [(runtime+'/vendor.svg','<svg/>'),(runtime+'/corrected.md','Corrected result.'),('artifacts/working/old.md','Original result.')]:
            target=root/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(body)
        prior='artifacts/working/old.md';successor=runtime+'/corrected.md'
        sha=lambda p:hashlib.sha256((root/p).read_bytes()).hexdigest()
        metadata={successor:{'title':'Explicitly referenced corrected result','relationships':[{'kind':'artifact','target':prior,'relation':'supersedes','scope':'The complete finding','reason':'Corrected evidence','whole_artifact':True,'source_sha256':sha(successor),'target_sha256':sha(prior)}]}}
        fixture.workspace.mutate('lamp',lambda s:s.update(artifact_metadata=metadata))
        files=fixture.workspace.artifacts('lamp');mapping={f['path']:f for f in files}
        vendor=mapping[runtime+'/vendor.svg'];vendor_key=vendor['file_key']
        visible=[f for f in files if not f['path'].startswith(runtime+'/') or f['path'] in metadata]
        check('declared artifact remains visible inside runtime directory',successor in {f['path'] for f in visible})
        check('unreferenced runtime asset can be omitted',runtime+'/vendor.svg' not in {f['path'] for f in visible})
        resolved=file_keys.resolve(fixture.workspace,'lamp',vendor_key)
        check('omitted runtime file ID still resolves',resolved['target']==vendor['path'])
        check('omitted runtime file bytes remain on disk',(root/vendor['path']).read_text()=='<svg/>')
        check('stable IDs survive listing changes',{f['path']:f['file_key'] for f in fixture.workspace.artifacts('lamp')}[vendor['path']]==vendor_key)
        normal=mapping[prior]['currency']
        paged=records.annotate([deepcopy(mapping[prior])],metadata,root)[0]['currency']
        check('filtering before supersession analysis can change meaning',normal=='superseded' and paged=='current',full_catalog=normal,naively_paged=paged)
        check('filtering after supersession analysis retains meaning',next(f for f in visible if f['path']==prior)['currency']=='superseded')
        escaped=root.parent/'outside.txt';escaped.write_text('outside')
        link=root/'artifacts/working/escape.txt';link.symlink_to(escaped)
        rejected=False
        try:safe_file(root,str(link.relative_to(root)))
        except ValueError:rejected=True
        check('visibility policy cannot bypass path security',rejected)
    finally:fixture.doCleanups()


def semantic_reads_experiment(folder,copy_db,state):
    class Clone(Workspace):
        def _connect(self,slug):return sqlite3.connect(copy_db),PROJECT
    workspace=Clone(ROOT)
    # Elapsed resources are intentionally live-derived; compare both views at
    # the same instant instead of incorrectly requiring clock time to stand still.
    with patch('fab_sync.web.v3_policy.now',lambda:state['updated_at']):
        full=workspace.snapshot(SLUG)
        original=file_keys.enrich
        try:
            file_keys.enrich=lambda *args:None;lean=workspace.snapshot(SLUG)
        finally:file_keys.enrich=original
    job=next(j for j in reversed(state['jobs']) if j['role']=='orchestrator')
    a=context(full,job,[],[],str(ROOT/'knowledge'),record_history_source='fixed-records.json')
    b=context(lean,job,[],[],str(ROOT/'knowledge'),record_history_source='fixed-records.json')
    decorations={'file_key','canonical_title','document_id','document_version'}
    def canonical(value):
        if isinstance(value,dict):return {k:canonical(v) for k,v in value.items() if k not in decorations and k!='as_of'}
        if isinstance(value,list):return [canonical(v) for v in value]
        return value
    def differences(left,right,path=''):
        if type(left)!=type(right):return [path]
        if isinstance(left,dict):
            return [p for k in left.keys()|right.keys() for p in
                    ([path+'/'+k] if k not in left or k not in right else differences(left[k],right[k],path+'/'+k))]
        if isinstance(left,list):
            if len(left)!=len(right):return [path+'/length']
            return [p for i,(x,y) in enumerate(zip(left,right)) for p in differences(x,y,path+'/'+str(i))]
        return [] if left==right else [path]
    delta=differences(canonical(a),canonical(b))
    check('lean execution context preserves current non-display fields',not delta,different_paths=delta[:30])
    raw={**state,'path':str(PROJECT),'app_root':str(ROOT)}
    raw_context=context(raw,job,[],[],str(ROOT/'knowledge'),record_history_source='fixed-records.json')
    different=[k for k in a if canonical(a[k])!=canonical(raw_context[k])]
    check('raw database read is not a drop-in execution snapshot',bool(different),different_sections=different)
    # A shared mutable cached snapshot must not be handed to arbitrary readers.
    cached=deepcopy(full);reader=cached;reader['authority']['revision']+=1
    check('shared mutable cache allows reader contamination',cached['authority']['revision']!=full['authority']['revision'])
    isolated=deepcopy(full);deepcopy(isolated)['authority']['revision']+=1
    check('private read copy preserves canonical cache',isolated['authority']['revision']==full['authority']['revision'])
    # Existing result reader sees changed files even when DB version is unchanged.
    result=next((r for r in reversed(list(full['result_packages'].values())) if not stale_reason(full,r,PROJECT)),None)
    if result is None:
        out['result_file_probe']={'skipped':'No currently non-stale result package available'};return
    target=folder/'result-files';target.mkdir()
    refs=result['pinned_evidence']+[r for criterion in result['criteria'] for r in criterion.get('pinned_evidence',[])]
    copied=set()
    for ref in refs:
        for name in [ref.get('file_path'),ref.get('archived_path')]:
            if not name or name in copied:continue
            source=safe_file(PROJECT,name);dest=target/name
            assert dest.resolve().is_relative_to(target.resolve())
            dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,dest);copied.add(name)
    check('copied current result starts non-stale',not stale_reason(full,result,target))
    ref=next(r for r in refs if r.get('file_path'));path=target/ref['file_path'];before=path.read_bytes();stat=path.stat()
    changed=bytes([before[0]^1])+before[1:];path.write_bytes(changed);os.utime(path,ns=(stat.st_atime_ns,stat.st_mtime_ns))
    reason=stale_reason(full,result,target,display_cache=True)
    check('unchanged DB version does not imply unchanged evidence',bool(reason),result_id=result['id'],db_version=full['version'],reason=reason)
    check('same size and restored mtime do not hide evidence change',path.stat().st_size==stat.st_size and path.stat().st_mtime_ns==stat.st_mtime_ns and bool(reason))
    path.write_bytes(before);path.unlink()
    check('missing file invalidates result despite unchanged revision',bool(stale_reason(full,result,target)))
    out['result_file_probe']={'result_id':result['id'],'copied_files':len(copied),'live_files_modified':False}


def ui_ordering_experiment():
    source=r'''
const results=[];function test(name,ok){if(!ok)throw Error(name);results.push({name,passed:ok})}
let view={project:'A',generation:1,content:1,status:'waiting',catalog:1,files:['old'],fileError:null};
function state(project,generation,revision,status){if(project!==view.project||generation!==view.generation||revision<view.content)return false;Object.assign(view,{content:revision,status});return true;}
function catalog(project,generation,revision,files){if(project!==view.project||generation!==view.generation||revision<view.catalog)return false;Object.assign(view,{catalog:revision,files,fileError:null});return true;}
state('A',1,2,'running');test('status can be visible while catalog pending',view.status==='running'&&view.files[0]==='old');
catalog('A',1,3,['new']);test('older catalog cannot overwrite newer catalog',!catalog('A',1,2,['stale'])&&view.files[0]==='new');
Object.assign(view,{project:'B',generation:2,content:1,catalog:0,status:'waiting',files:[]});
test('late prior-project catalog rejected',!catalog('A',1,99,['wrong-project']));
test('late prior-project state rejected',!state('A',1,99,'running'));
view.fileError='Catalog unavailable';test('catalog error does not make healthy project disconnected',view.status==='waiting'&&view.fileError!==null);
const old={project:'B',serverEpoch:'one',content:1},restarted={project:'B',serverEpoch:'two',content:1};
test('restart epoch invalidates same-number revision',JSON.stringify(old)!==JSON.stringify(restarted));
let poolRevision=1;const content=1;poolRevision++;test('scheduler availability can change without content revision',content===1&&poolRevision===2);
let launches=0,flight=null,desired=0,installed=0;
function request(revision){desired=Math.max(desired,revision);if(flight===null){flight=desired;launches++;}}
function finish(){installed=Math.max(installed,flight);flight=null;if(installed<desired)request(desired);}
request(1);request(2);request(3);test('async catalog refresh is single flight',launches===1&&flight===1);
finish();test('single flight coalesces newer requested generations',launches===2&&flight===3);
finish();test('consistent older catalog can appear before latest refresh',installed===3&&flight===null&&launches===2);
console.log(JSON.stringify(results));'''
    result=subprocess.run(['node','-e',source],capture_output=True,text=True,check=True,timeout=10)
    out['ui_protocol_prototype']=json.loads(result.stdout)


def main():
    with tempfile.TemporaryDirectory(prefix='fabsync-impact-review-') as temp:
        folder=Path(temp);copy_db=folder/'live-copy.sqlite3'
        with sqlite3.connect('file:'+str(PROJECT/'artifacts/webui/workspace.sqlite3')+'?mode=ro',uri=True) as source:
            with sqlite3.connect(copy_db) as destination:source.backup(destination)
        with sqlite3.connect(copy_db) as db:body=db.execute('SELECT body FROM workspace WHERE id=1').fetchone()[0]
        state=json.loads(body);out['state_version']=state['version'];out['state_bytes']=len(body.encode())
        storage_experiments(folder,state,body);sqlite_snapshot_experiment(folder);catalog_experiment()
        registry_read_experiment(copy_db,state);clock_sensitive_experiment()
        semantic_reads_experiment(folder,copy_db,state);ui_ordering_experiment()
    out['passed']=all(r['passed'] for r in out['checks'])
    out['check_count']=len(out['checks'])+len(out['ui_protocol_prototype'])
    (HERE/'evidence.json').write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps(out,indent=2))


if __name__=='__main__':main()
