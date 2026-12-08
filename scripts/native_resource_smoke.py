#!/usr/bin/env python3
"""Actual isolated native lookup in a disposable resource register; no external fetches."""
from pathlib import Path
import json
import sys
import tempfile
import time
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
from fab_sync.project_registry import write_json
from fab_sync.web.workspace import Workspace
from fab_sync.web.agents import CodexProvider
from fab_sync.web.v3_runtime import V3Runtime


def main():
    result={'passed':False,'native':True,'synthetic_register':True,'started_at':time.time()}
    with tempfile.TemporaryDirectory(prefix='fabsync-native-resource-') as td:
        base=Path(td);app=base/'app';(app/'state').mkdir(parents=True);(app/'knowledge').mkdir()
        write_json(app/'state/v3.json',{});write_json(app/'state/project-locations.json',{'projects':{},'default_projects_root':str(base/'projects')})
        inventory={'schema_version':3,'internal_resources':{'equipment':{'printer':{'name':'Synthetic available-resource printer','category':'3d_printer',
            'quantity_owned':1,'availability':'unverified','configuration_status':'not_currently_verified'}},'consumables':{'items':{},'reservations':{},
            'sources':{'filament':{'name':'Canonical filament stock','url':'https://stock.invalid/source','canonical':True,'download_policy':'do_not_download',
            'instructions':'Consult online only. No local download, mirror or cached stock rows. Unknown if inaccessible.'}}}},'external_resources':{}}
        write_json(app/'state/inventory.json',inventory)
        w=Workspace(app);w.create('resource-probe','Read existing equipment and filament-stock source references. Digital lookup only.')
        runtime=V3Runtime(w,CodexProvider(ROOT,timeout=150,context_max_chars=64000),max_sessions=1,max_project_sessions=1)
        s={}
        try:
            runtime.submit('resource-probe','orchestrator',
                'Bounded integration probe: call search_resources for printer/filament, then read_resource for equipment/printer and stock_source/filament. '
                'Use these actual tool results, not assumptions. Save artifacts/coordination/resource-check.json with exact keys quantity_owned, availability, '
                'configuration_status, stock_url, download_policy, stock_quantities. Set stock_quantities to null when unknown. '
                'Do not fetch any external URL, run physical work, delegate, ask client questions or create Knowledge records. '
                'Finish this one turn with dispose_project deferred, goal_ids=[], wait_for=[], a useful wake condition and a reference to the saved check. '
                'The synthetic equipment register proves no actual hardware readiness.')
            deadline=time.monotonic()+220
            while time.monotonic()<deadline:
                s=w.snapshot('resource-probe')
                if s['jobs'] and all(j['status'] in {'complete','failed'} for j in s['jobs']):break
                time.sleep(.5)
            else:raise TimeoutError('Native resource probe did not settle.')
            result['jobs']=[{k:j.get(k) for k in ('id','status','error','model','context_stats','tool_isolation_diagnostic','runtime_release')} for j in s['jobs']]
            result['capability_events']=[json.loads(e['detail']) for e in s['activity'] if e.get('title')=='Isolated capability completed']
            assert len(s['jobs'])==1 and s['jobs'][0]['status']=='complete',[(j['status'],j.get('error')) for j in s['jobs']]
            actual=json.loads((w.location('resource-probe')/'artifacts/coordination/resource-check.json').read_text())
            assert actual=={'quantity_owned':1,'availability':'unverified','configuration_status':'not_currently_verified',
                'stock_url':'https://stock.invalid/source','download_policy':'do_not_download','stock_quantities':None},actual
            events=[json.loads(e['detail']) for e in s['activity'] if e.get('title')=='Isolated capability completed' and 'fabsync_resources' in e.get('detail','')]
            assert {'search_resources','read_resource'}<={e['tool'] for e in events},events
            assert not s['decisions'];assert not s.get('knowledge_outbox')
            assert json.loads((app/'state/inventory.json').read_text())==inventory
            result.update(passed=True,actual_lookup=actual,capability_events=events,client_questions=0,register_unchanged=True,
                jobs=[{k:j.get(k) for k in ('id','status','model','context_stats','tool_isolation_diagnostic','runtime_release')} for j in s['jobs']])
        except Exception as exc:result['error']=str(exc)
        finally:runtime.close()
    result['finished_at']=time.time();write_json(ROOT/'validation/physical-resources/native.json',result)
    print(json.dumps({k:v for k,v in result.items() if k in ('passed','error','client_questions')},indent=2),flush=True)
    return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
