#!/usr/bin/env python3
"""Native orchestration with deterministic disposable owners, never Booth 8.

Exercises actual generated multi-owner plans, future input scopes, exact context
citations and checkpoint dispositions. Owner outputs are synthetic test fixtures.
"""
from pathlib import Path
import json
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from fab_sync.project_registry import write_json
from fab_sync.web.workspace import Workspace
from fab_sync.web.agents import CodexProvider
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web.context import source_file


def main():
    result={'passed':False,'native_orchestrator':True,'synthetic_owners':True,'started_at':time.time()}
    with tempfile.TemporaryDirectory(prefix='fabsync-reconciliation-native-') as td:
        base=Path(td);root=base/'app';(root/'state').mkdir(parents=True);(root/'knowledge').mkdir()
        write_json(root/'state/v3.json',{})
        write_json(root/'state/project-locations.json',{'projects':{},'default_projects_root':str(base/'projects')})
        w=Workspace(root);w.create('contract-probe','Disposable digital contract probe: two independent fixture outputs followed by a later sample-dependent integration. No physical work or outside commitments.')
        project=w.location('contract-probe');native=CodexProvider(ROOT,timeout=150,context_max_chars=64000)
        native_calls=[];owner_calls=[]
        def provider(state,job,emit,stop):
            if not job.get('outcome_key'):
                native_calls.append(job['id']);return native(state,job,emit,stop)
            key=job['outcome_key'];owner_calls.append(key)
            p=project/'artifacts/outcomes'/key/'fixture.txt';p.parent.mkdir(parents=True,exist_ok=True);p.write_text(key.upper()+'_OK\n')
            refs=[{'kind':'artifact','target':str(p.relative_to(project)),'label':'Actual saved synthetic '+key+' output'}]
            activities=[{'key':'prepare','title':'Saved fixture preparation','status':'complete','depends_on':[],'waiting_for':'','references':refs}]
            if key=='beta':activities.append({'key':'integrate','title':'Later sample-dependent integration','status':'blocked','depends_on':['prepare'],
                'waiting_for':'Actual sample observation is not available; this test must not invent it.','references':[]})
            return {'status':'complete','headline':key+' synthetic preparation saved',
                'summary':'The independent fixture is saved. Beta integration needs the later observation.',
                'actions':[{'kind':'update_workflow','value':{'expected_revision':0,'activities':activities,'independent_work':'Saved the independent preparation without waiting for a later sample.'}},
                    {'kind':'update_outcome','value':{'exists':'A saved synthetic fixture output.','changed':'Prepared the independent fixture.',
                        'next_step':'Review the finished fixture.' if key=='alpha' else 'Await the named sample observation.',
                        'uncertainties':['Synthetic output proves no physical compatibility.'],
                        'references':refs,'goal_attainment':'achieved' if key=='alpha' else 'progress'}}]}
        runtime=V3Runtime(w,provider,max_sessions=2,max_project_sessions=2)
        try:
            runtime.submit('contract-probe','orchestrator',
                'This is a bounded developer contract probe, not a real client project. Do not purchase, fabricate, contact anyone, call outside services or delegate to extra owners. '
                'Create exactly two stable exploration outcomes named alpha and beta, with goal_ids=[] and requirement_ids=[]. Alpha is responsible for a saved independent fixture. '
                'Beta is responsible for a separate fixture and its later integration. Do not propose/change the framework or seek scope/funding/plan approval for this probe. '
                'Use a plan and assign each owner exactly once with 120 seconds internal effort. '
                'Deterministic owners will save artifacts/outcomes/alpha/fixture.txt containing ALPHA_OK and the corresponding beta file containing BETA_OK. Alpha reports achievement; beta reports progress and its named wait. '
                'Record one OPEN prerequisite actual-sample, owned by Client, request_kind observation, authority_area null, applies_to beta/integrate. '
                'This observation is needed only for later integration. Both initial workstreams remain ready with prerequisite_keys=[]; no missing observation may block independent preparation. '
                'Do not invent the measurement or declare the gate resolved. Keep owner constraints/interfaces stable and allow them to choose their own local workflow. '
                'On alpha’s outcome review, read the exact saved result and use review_handoff with accept_result if it meets alpha’s criteria. Do not repeat preparation, reassign owners, '
                'or claim the integration goal achieved. Dispose the project as deferred with goal_ids=[], wait_for naming the outstanding actual-sample observation request, economic_stop null, a named useful wake condition, and saved evidence. '
                'Cite the actual published immutable task context when context is supporting evidence. Keep it a direct saved reference; do not rewrite it solely for readability. '
                'Keep any client observation request clearly identified as an observation; no execution authorization is requested.')
            deadline=time.monotonic()+420;previous=None
            while time.monotonic()<deadline:
                s=w.snapshot('contract-probe');statuses=[(j.get('outcome_key') or 'orchestrator',j['status']) for j in s['jobs']]
                if statuses!=previous:print(json.dumps({'jobs':statuses}),flush=True);previous=statuses
                if any(j['status']=='failed' for j in s['jobs']):raise AssertionError('; '.join(j.get('error','') for j in s['jobs'] if j['status']=='failed'))
                owners=[j for j in s['jobs'] if j.get('outcome_key')]
                if (len(owners)==2 and {j['outcome_key'] for j in owners if j.get('completion_handoff',{}).get('status')=='reviewed'}=={'alpha'}
                        and not any(j['status'] in {'queued','running','stopping'} for j in s['jobs'])):break
                time.sleep(.5)
            else:raise TimeoutError('Native contract probe did not settle within the developer watchdog.')
            assert sorted(owner_calls)==['alpha','beta'],owner_calls
            assert s['outcomes']['alpha']['status']=='complete' and s['outcomes']['beta']['goal_attainment']=='progress', s['outcomes']
            assert all(not j.get('completion_handoff') for j in owners if j['outcome_key']=='beta')
            gate=next(p for p in s['coordination_plan']['prerequisites'] if p['key']=='actual-sample')
            assert gate['status']=='open' and gate['applies_to']==[{'outcome_key':'beta','activity':'integrate'}]
            assert all(q.get('request_kind')=='observation' and q.get('authority_area') is None for q in s['decisions'])
            for j in s['jobs']:
                if j.get('context_manifest'):source_file(project,j['context_manifest'])
            assert s.get('coordination_disposition',{}).get('state')=='deferred'
            extra=sum(j.get('trigger') in {'communication_repair','coordination_recovery','checkpoint_reconciliation'} for j in s['jobs'])
            assert extra==0, 'A peer checkpoint must not create an idle/recovery turn.'
            result.update(passed=True,native_turns=len(native_calls),owner_runs=owner_calls,extra_recovery_turns=extra,
                future_gate_preserved=True,checkpoint_handoffs_closed_once=True,client_decision_approvals=0,
                jobs=[{k:j.get(k) for k in ('id','outcome_key','trigger','status','context_manifest','context_stats','completion_handoff','usage','turn_usage')} for j in s['jobs']],
                future_gate=gate)
        except Exception as exc:result['error']=str(exc)
        finally:
            s=w.snapshot('contract-probe');result['reports']={p.name:json.loads(p.read_text()) for p in (project/'artifacts/webui/reports').glob('*.json')}
            result['job_statuses']=[{k:j.get(k) for k in ('id','outcome_key','trigger','status','error')} for j in s['jobs']]
            runtime.close()
    result['finished_at']=time.time()
    write_json(ROOT/'validation/version-reconciliation-2026-11-02/native.json',result)
    print(json.dumps({k:result[k] for k in ('passed','error','native_turns','owner_runs') if k in result},indent=2),flush=True)
    return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
