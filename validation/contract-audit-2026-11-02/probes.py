"""Disposable, model-free reproductions. Assertions confirm gaps, not fixes."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests_v1'),str(ROOT/'tests')]
from test_v3_stage1 import Stage1Tests,action,report,reference
from test_v3_reconciliation import ReconciliationTests
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web import requests,coordination
from fab_sync.web.v3_actions import partition
from fab_sync.web.v3_protocol import normalize
from fab_sync.web.contracts import human_input
from fab_sync.web.requirement_amendments import token


def runtime(f):
    r=V3Runtime(f.workspace,lambda *a:(_ for _ in ()).throw(AssertionError('No model invocation allowed')))
    r._dispatch=lambda *a:None
    return r


def question(f,kind='observation'):
    return f.workspace.mutate('lamp',lambda s:requests.create(s,{'headline':'Synthetic input','summary':'Provide the synthetic input.',
        'detail':'Only a disposable input.','options':[],'request_kind':kind,
        'authority_area':None if kind=='observation' else 'desired_outcome'},'orchestrator')['id'])


def followup_projection(f):
    q=question(f);f.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause'}));r=runtime(f)
    try:
        receipt=r.answer_decisions('lamp',[{'id':q,'revision':1,'answer':'Synthetic measurement provided.'}],'audit-answer')
        s=f.workspace.snapshot('lamp');row=next(x for x in s['decisions'] if x['id']==q)
        jobs=[j for j in s['jobs'] if j['trigger']=='decision_batch'];view=requests.view(s,row)
        assert jobs and jobs[0]['status']=='held' and row['continuation_job_id'] is None and view['assessment_needed']
        return {'receipt_status':receipt['status'],'actual_followup_status':jobs[0]['status'],
            'request_followup_id':row['continuation_job_id'],'view_incorrectly_says_assessment_missing':view['assessment_needed']}
    finally:r.close()


def stopped_answers(f):
    q=question(f);f.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'stop'}));r=runtime(f)
    try:
        receipt=r.answer_decisions('lamp',[{'id':q,'revision':1,'answer':'Synthetic input.'}],'audit-stop',preserve_control=True)
        s=f.workspace.snapshot('lamp');assert receipt['status']=='queued' and not s['jobs']
        return {'receipt_status':receipt['status'],'actual_jobs':len(s['jobs']),'outbox_status':s['outcome_outbox'][0]['status'],'control':s['project_control']['last_action']}
    finally:r.close()


def stopped_requirement(f):
    f.workspace.mutate('lamp',lambda s:(s.update(project_control={'last_action':'stop'}),s['requirements'][0].update(status='proposed',readiness='ready')))
    s=f.workspace.snapshot('lamp');row=s['requirements'][0];r=runtime(f)
    try:
        job=r.review_requirement('lamp',{'id':row['id'],'request_id':'audit-scope','choice':'accepted','expected_status':'proposed',
            'expected_readiness_at':row.get('readiness_at',''),'expected_content_token':token(row),'note':'Synthetic scope review.'})
        after=f.workspace.snapshot('lamp');assert after['project_control']['last_action']=='message' and job['status']=='queued'
        return {'control_before':'stop','control_after':after['project_control']['last_action'],'job_status':job['status']}
    finally:r.close()


def optional_scope_token(f):
    f.workspace.mutate('lamp',lambda s:(s.update(project_control={'last_action':'pause'}),s['requirements'][0].update(status='proposed',readiness='ready')))
    old=f.workspace.snapshot('lamp')['requirements'][0]
    f.workspace.mutate('lamp',lambda s:s['requirements'][0].update(text='A materially different synthetic product obligation.'))
    r=runtime(f)
    try:
        r.review_requirement('lamp',{'id':old['id'],'request_id':'audit-stale','choice':'accepted','expected_status':old['status'],
            'expected_readiness_at':old.get('readiness_at',''),'note':'Review based on the old wording; token omitted.'})
        current=f.workspace.snapshot('lamp')['requirements'][0]
        assert current['status']=='accepted' and token(current)!=token(old)
        return {'changed_wording_accepted_without_content_token':True,'stale_status_and_readiness_guards_passed':True}
    finally:r.close()


def independent_citation(f):
    raw=report(action('propose_requirement',text='Synthetic product obligation with an invalid source citation.',verification='Inspect output.',
        readiness='draft',review_reason='Prepare for review.',open_questions='',references=[reference(),
            {'kind':'knowledge','target':'K-0000000000000000@1','label':'Nonexistent native record'}]))
    job={'id':'citation-audit','channel':'orchestrator','created_at':'2026-11-02T00:00:00+00:00'}
    s=f.workspace.snapshot('lamp');normalize(raw,job)
    central,errors=partition(s,raw,job,f.project)
    assert not errors and not central['actions'] and s['requirements'][-1]['references'][-1]['target']=='K-0000000000000000@1'
    return {'invalid_citation_committed':True,'receipt_created':bool(s['action_receipts']),'remaining_central_actions':len(central['actions'])}


def authority_transition(f):
    f.owner();s=f.workspace.snapshot('lamp')
    gate=ReconciliationTests.gate(f,request_kind='decision',authority_area='desired_outcome')
    coordination.apply_plan(s,ReconciliationTests.coordination_plan(f,s,[gate]),{'id':'first','channel':'orchestrator'})
    gate.update(request_kind='observation',authority_area=None)
    coordination.apply_plan(s,ReconciliationTests.coordination_plan(f,s,[gate]),{'id':'second','channel':'orchestrator'})
    row=s['decisions'][-1]
    try:human_input(row)
    except ValueError as e:error=str(e)
    else:raise AssertionError('Expected retained invalid authority field')
    assert row['request_kind']=='observation' and row.get('authority_area')=='desired_outcome'
    return {'request_kind':row['request_kind'],'retained_authority_area':row['authority_area'],'violates_creation_contract':error}


results={}
for function in (followup_projection,stopped_answers,stopped_requirement,optional_scope_token,independent_citation,authority_transition):
    f=Stage1Tests('test_routine_owner_progress_does_not_create_coordination_turn');f.setUp()
    try:results[function.__name__]={'reproduced':True,'evidence':function(f)}
    except Exception as e:results[function.__name__]={'reproduced':False,'error':repr(e)}
    finally:f.doCleanups();f.tearDown()
print(json.dumps(results,indent=2))
Path(__file__).with_name('results.json').write_text(json.dumps(results,indent=2)+'\n')
