#!/usr/bin/env python3
"""Verify explicit private revision and non-editing conversation with real native turns."""
from pathlib import Path
import hashlib
import json
import sqlite3
import sys
import tempfile
import time
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests_v1')]
from fab_sync.project_registry import write_json
from fab_sync.web.workspace import Workspace,now
from fab_sync.web.agents import CodexProvider
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web.discussion import REPORT_FIELDS
from framework_fixture import aligned_fixture


def main():
    result={'passed':False,'native':True,'disposable_data_only':True}
    with tempfile.TemporaryDirectory(prefix='fabsync-draft-revision-') as directory:
        base=Path(directory);app=base/'app';(app/'state').mkdir(parents=True);(app/'knowledge').mkdir()
        write_json(app/'state/v3.json',{});write_json(app/'state/project-locations.json',{'projects':{},'default_projects_root':str(base/'projects')})
        w=Workspace(app);w.create('revision-probe','A bounded synthetic private draft-revision check.');w.mutate('revision-probe',aligned_fixture)
        w.mutate('revision-probe',lambda s:s.update(project_control={'last_action':'pause','at':now(),'paused_at':now()}))
        def raw():
            with sqlite3.connect(w.location('revision-probe')/'artifacts/webui/workspace.sqlite3') as db:return db.execute('select body from workspace where id=1').fetchone()[0]
        before=raw();runtime=V3Runtime(w,CodexProvider(ROOT,timeout=150));discussion=runtime.discussion
        try:
            identity=discussion.create('revision-probe',{'request_id':'probe','title':'Revise a private report'})['id']
            def seed(r):
                r['rounds'].append({'id':'fixture-round','number':1,'kind':'message','status':'complete','created_at':now()})
                r['messages'].extend([
                    {'id':'fixture-user','round':1,'role':'human','participant':'client','text':'Cheap replaceable prints let us resolve fit by iteration rather than imposing unnecessary precision requirements.','at':now()},
                    {'id':'fixture-answer','round':1,'role':'assistant','participant':'orchestrator','text':'That reasoning favors inexpensive iteration, while keeping real outcome requirements clear.','at':now()}])
                report={k:'' for k in REPORT_FIELDS};report.update(title='Private design report',summary='Initial short summary.',preferences='Prefer simple maintenance.',suggestions='Consider replaceable printed parts.')
                r['reports'].append({'version':1,'report':report,'status':'draft','created_at':now(),'basis_round':1,'source_refs':[]})
            discussion.store.mutate(discussion.project('revision-probe'),identity,seed)
            original=discussion.get('revision-probe',identity)['reports'][0];digest=hashlib.sha256(json.dumps(original,sort_keys=True).encode()).hexdigest()
            def settle():
                deadline=time.monotonic()+180
                while time.monotonic()<deadline:
                    r=discussion.get('revision-probe',identity)
                    if all(x['status'] in {'complete','failed','cancelled','interrupted'} for x in r['rounds']):return r
                    time.sleep(.5)
                raise TimeoutError('Native draft revision did not settle.')
            discussion.submit('revision-probe',identity,{'request_id':'explicit-revision','expected_version':1,
                'instructions':'Include the discussion reasoning about inexpensive iterative prints in the summary, and the exact phrase REVISION_REASON_OK. Preserve preferences and suggestions exactly. This is a private draft only.'},kind='revision')
            row=settle();assert row['jobs'][-1]['status']=='complete',row['jobs'][-1].get('error')
            latest=row['reports'][-1]
            assert latest['version']==2 and latest['based_on_version']==1 and latest['status']=='draft'
            assert 'REVISION_REASON_OK' in latest['report']['summary'],latest['report']['summary']
            assert latest['report']['preferences']==original['report']['preferences']
            assert latest['report']['suggestions']==original['report']['suggestions']
            assert hashlib.sha256(json.dumps(row['reports'][0],sort_keys=True).encode()).hexdigest()==digest
            unchanged=json.dumps(row['reports'],sort_keys=True)
            discussion.submit('revision-probe',identity,{'request_id':'discussion-only','message':
                'I am only discussing future editing. Explain in one short paragraph how to revise the draft later with optional instructions. Do not modify any saved draft, create a report or look up external information.'})
            row=settle();assert row['jobs'][-1]['status']=='complete',row['jobs'][-1].get('error')
            assert json.dumps(row['reports'],sort_keys=True)==unchanged
            assert raw()==before and not w.snapshot('revision-probe')['jobs']
            result.update(passed=True,native_model_tasks=len(row['jobs']),explicit_revision_saved=True,original_version_preserved=True,
                chat_does_not_edit=True,project_state_unchanged=True,report_not_sent=True,usage=row['usage'],
                jobs=[{k:j.get(k) for k in ('phase','report_operation','status','model','report_version','tool_isolation_diagnostic')} for j in row['jobs']])
        except Exception as exc:result['error']=str(exc) or repr(exc)
        finally:runtime.close()
    write_json(ROOT/'validation/discussion-revision/native.json',result)
    print(json.dumps({k:v for k,v in result.items() if k in {'passed','error','native_model_tasks','explicit_revision_saved','chat_does_not_edit'}},indent=2))
    return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
