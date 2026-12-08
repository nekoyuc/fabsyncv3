"""Read-only audit of application code; mutations use disposable project fixtures only.

Run from the v3 repository: python validation/legacy-audit-2026-11-01/probes.py
Scripted providers test rules, not model behavior or real design quality.
"""
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import threading
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests'),str(ROOT/'tests_v1')]
from test_v3_stage1 import Stage1Tests,report,action,assign,reference
from test_effort_policy import EffortPolicyTests
from fab_sync.web.v3_protocol import context,schema,normalize,INSTRUCTIONS
from fab_sync.web.v3_results import publish,stale_reason
from fab_sync.web.skills import SkillCatalog
from fab_sync.web.ownership import boundary
from fab_sync.web.effort import check_scope
from fab_sync.web.server import WebServer

OUTPUT=Path(__file__).parent
observations=[]

@contextmanager
def fixture(cls=Stage1Tests):
    test=cls('runTest')
    try:
        test.setUp();yield test
    finally:test.doCleanups()

def record(name,**data):
    observations.append({'probe':name,**data});print(name,flush=True)

# Native protocol guard does not govern application-created requests.
with fixture() as t:
    calls=[]
    def invalid(*args):calls.append(1);return {'malformed':'response'}
    runtime=t.runtime(invalid)
    runtime.submit('lamp','orchestrator','Coordinate this disposable test.')
    state=t.wait_for(lambda s:s['jobs'] and s['jobs'][0]['status']=='failed' and s['decisions'])
    record('internal_failure_becomes_client_request',provider_attempts=len(calls),
        job_status=state['jobs'][0]['status'],format_invalid_report_saved=(t.project/'artifacts/webui/reports'/str(state['jobs'][0]['id']+'.json')).exists(),client_requests=[{k:d.get(k) for k in ('headline','action_type','authority_area','status','summary')} for d in state['decisions']])

# Current context includes raw historical fields and unrelated answered requests.
with fixture() as t:
    t.owner();s=t.workspace.snapshot('lamp');job={'id':'context-probe','channel':'owner','outcome_key':'design','prompt':'Continue the current useful result.'}
    skills=SkillCatalog(ROOT).list()
    baseline=len(json.dumps(context(s,job,[],skills)))
    s['requirements'][0]['content_history']=[{'text':'SUPERSEDED_CONTENT '+('x'*4000)} for _ in range(60)]
    history_body=json.dumps(context(s,job,[],skills))
    s['requirements'][0].pop('content_history')
    s['decisions']=[{'id':str(i),'status':'answered','answered_at':'2026-01-01T00:00:00Z',
        'headline':'Settled input for another outcome','summary':'y'*4000,'outcome_key':'unrelated'} for i in range(60)]
    requests_body=json.dumps(context(s,job,[],skills))
    record('mature_context_growth',baseline_characters=baseline,with_requirement_history=len(history_body),
        raw_superseded_text_present='SUPERSEDED_CONTENT' in history_body,with_unrelated_answered_requests=len(requests_body),
        default_context_guard=200000,skill_catalog_characters=len(json.dumps(skills)),skill_count=len(skills))

# An unrelated goal changes the global framework counter and strands an unchanged account.
with fixture(EffortPolicyTests) as t:
    t.seed_account();before=t.workspace.snapshot('lamp');original=boundary(before['outcomes']['a'])
    content=deepcopy(before['framework']['content']);content['goals'].append({'id':'unrelated','title':'Another result',
        'outcome':'A separate future result.','validation':'Independent client evaluation.','requirement_ids':[]})
    t.workspace.action('lamp','framework',{'operation':'save-and-approve','expected_revision':1,'expected_proposal':'','content':content})
    after=t.workspace.snapshot('lamp');error=None
    try:check_scope(after,after['effort_accounts']['owner'])
    except ValueError as exc:error=str(exc)
    record('unrelated_framework_change_invalidates_account',owner_boundary_unchanged=boundary(after['outcomes']['a'])==original,
        requirements_unchanged=before['requirements']==after['requirements'],before_revision=before['framework']['revision'],
        after_revision=after['framework']['revision'],continuation_scope_error=error)

# The old budget adapter still gives a smaller V3 continuation an extra stage cap.
with fixture(EffortPolicyTests) as t:
    t.seed_account()
    # Use Stage 1 runtime with pause to observe admission without model execution.
    from fab_sync.web.v3_runtime import V3Runtime
    t.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause'}))
    runtime=V3Runtime(t.workspace,lambda *a:None);t.addCleanup(runtime.close)
    job=runtime.submit('lamp','owner','Continue the same authorized result.',outcome_key='a',
        budget_from_task_id='owner',effort_limit_seconds=20)
    record('legacy_continuation_cap_on_fresh_v3',account_total=job['effort_limit_seconds'],
        turn_limit_seconds=job.get('turn_limit_seconds'),turn_limit_source=job.get('turn_limit_source'))

# A larger revision is accepted, but restating it on assign is rejected by another layer.
with fixture(EffortPolicyTests) as t:
    t.seed_account();t.revise(authorized_total_seconds=90000)
    state=t.workspace.snapshot('lamp')
    from fab_sync.web.v3_runtime import V3Runtime
    runtime=V3Runtime(t.workspace,lambda *a:None);t.addCleanup(runtime.close)
    value=assign('a',continues='owner');value['value']['effort_limit_seconds']=90000
    error=None
    try:runtime._validate(normalize(report(value),{'channel':'orchestrator'}),{'channel':'orchestrator','v3':True})
    except ValueError as exc:error=str(exc)
    record('inconsistent_resource_limits',accepted_account_total=state['effort_accounts']['owner']['authorized_total_seconds'],
        configured_account_maximum=86400,assignment_error=error,
        note='Using null for the continuation allowance can carry the larger account; the declared-number path is inconsistent.')

# Hash pinning protects against accepting changed bytes, but does not archive the earlier bytes.
with fixture() as t:
    t.owner();t.output.write_text('AUDIT_ORIGINAL_RESULT_BYTES_7eb2b193')
    old=t.output.read_bytes();old_hash=hashlib.sha256(old).hexdigest()
    def save(s):return publish(s,{'title':'A saved proposal','summary':'A disposable evidence package.',
        'outcome_keys':['design'],'references':[reference()],
        'criteria':[{'criterion':'Digital output','assessment':'provisional','finding':'A saved file only.','references':[]}],
        'independent_check_task_ids':[],'limitations':['Not independently verified.']},{'id':'publisher','channel':'orchestrator'},t.project)
    result=t.workspace.mutate('lamp',save);t.output.write_text('AUDIT_REVISED_RESULT_BYTES_140baad0')
    runtime=t.runtime(lambda *args:report())
    server=WebServer(('127.0.0.1',0),t.workspace,runtime);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    t.addCleanup(server.server_close);t.addCleanup(server.shutdown)
    url=f'http://127.0.0.1:{server.server_address[1]}/api/projects/lamp/file?path='+quote(str(t.output.relative_to(t.project)))+'&sha256='+old_hash
    try:
        response=urlopen(url);status=response.status;body=response.read().decode()
    except HTTPError as exc:status=exc.code;body=exc.read().decode()
    record('result_evidence_not_version_preserved',old_result_link_status=status,response=body,
        stale_reason=stale_reason(t.workspace.snapshot('lamp'),result,t.project),
        original_bytes_found_in_project=any(old in p.read_bytes() for p in t.project.rglob('*') if p.is_file()))

# Even a snapshot read acquires a write transaction for the readable-file registry.
with fixture() as t:
    t.owner();trace=[];connect=t.workspace._connect
    def traced(slug):
        db,project=connect(slug);db.set_trace_callback(trace.append);return db,project
    t.workspace._connect=traced
    t.workspace.snapshot('lamp')
    read_transactions=sum('BEGIN IMMEDIATE' in q for q in trace)
    for i in range(120):(t.output.parent/f'scratch-{i}.txt').write_text('Unpublished working data.')
    files=t.workspace.artifacts('lamp')
    db,_=connect('lamp')
    try:key_count=db.execute('SELECT COUNT(*) FROM file_keys').fetchone()[0]
    finally:db.close()
    record('read_and_working_file_administration',snapshot_write_transactions=read_transactions,
        scratch_files=120,visible_files=len(files),readable_keys=key_count,
        manually_described_files=len(t.workspace.snapshot('lamp').get('artifact_metadata',{})))

# A public schema advertises an action the runtime explicitly prohibits.
variants=schema('orchestrator')['properties']['actions']['items']['anyOf'];error=None
try:normalize(report(action('continue',prompt='Finish this coordination result.')),{'channel':'orchestrator'})
except ValueError as exc:error=str(exc)
record('orchestrator_schema_runtime_disagreement',schema_advertises_continue=any(v['properties']['kind']['enum']==['continue'] for v in variants),runtime_error=error)

# Installed guidance includes fixed creative quotas and out-of-surface workflows.
skills=SkillCatalog(ROOT).list();quota=next(s for s in skills if s['name']=='explore-design-options')
record('unfiltered_skill_policy',catalog_count=len(skills),catalog_characters=len(json.dumps(skills)),
    fixed_quota_skill={k:quota[k] for k in ('name','scope','source_path','source_hash','description')},
    owner_policy=__import__('fab_sync.web.execution_policy',fromlist=['BODY']).BODY)


# Independent actions still share the old whole-report transaction.
with fixture(EffortPolicyTests) as t:
    t.seed_account();calls=[]
    def mixed(state,job,emit,stop):
        calls.append(job['id'])
        return report(action('propose_requirement',record_type='product_requirement',text='A useful independent proposed constraint.',
            verification='Inspect the saved digital output.',readiness='draft',review_reason='A newly observed need.',open_questions='',references=[]),
            action('revise_effort',task_id='owner',expected_revision=999,authorized_total_seconds=100,
                reason='A stale allowance decision.',remaining_work='Finish the original result.',references=t.refs))
    from fab_sync.web.v3_runtime import V3Runtime
    runtime=V3Runtime(t.workspace,mixed);t.addCleanup(runtime.close)
    runtime.submit('lamp','orchestrator','Record the independent proposal and review effort.')
    state=t.wait_for(lambda state:state['jobs'][-1]['status']=='failed')
    job=state['jobs'][-1]
    record('whole_report_failure_rolls_back_independent_action',provider_attempts=len(calls),error=job.get('error'),
        independent_requirement_committed=any(r['text']=='A useful independent proposed constraint.' for r in state['requirements']),
        adapted_report_retained=(t.project/'artifacts/webui/reports'/str(job['id']+'.json')).exists(),
        client_requests=len(state['decisions']))

# Every ready correction takes the human route, even an explicitly editorial correction.
with fixture() as t:
    from fab_sync.web.requirement_amendments import propose,token
    state=t.workspace.snapshot('lamp');requirement=state['requirements'][0]
    data={'id':requirement['id'],'expected_content_token':token(requirement),'text':requirement['text']+'.',
        'verification':requirement['verification'],'reason':'Punctuation correction only; meaning and verification are unchanged.',
        'readiness':'ready','open_questions':'','references':[]}
    t.workspace.mutate('lamp',lambda state:propose(state,data,t.project,actor='Orchestrator'))
    request=t.workspace.snapshot('lamp')['decisions'][-1]
    record('editorial_requirement_correction_becomes_client_request',headline=request['headline'],
        authority_area=request.get('authority_area'),client_action=request['human_action'])

# The illustrated-document model receives image flags, but no captured pixels.
with fixture() as t:
    import base64
    from fab_sync.web.v3_reading import snapshot,model_snapshot
    t.owner();path=t.output.parent/'image.png'
    path.write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII='))
    t.workspace.mutate('lamp',lambda state:state['outcomes']['design'].update(references=[{'kind':'artifact','target':str(path.relative_to(t.project)),'label':'Saved geometry image'}]))
    snap=snapshot(t.workspace.snapshot('lamp'),t.project,'Explain the existing image.')
    model=model_snapshot(snap)
    record('reading_model_does_not_see_images',captured_images=sum(bool(r.get('image')) for r in snap['sources'].values()),
        image_flags_sent=sum(bool(r.get('available_image')) for r in model['sources'].values()),
        pixel_payloads_sent=sum(bool(r.get('image')) for r in model['sources'].values()),native_input_type='text only (guide.py:155)')

# The historical adapter routes really are disabled on the normal V3 HTTP surface.
with fixture() as t:
    runtime=t.runtime(lambda *args:report())
    server=WebServer(('127.0.0.1',0),t.workspace,runtime);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    t.addCleanup(server.server_close);t.addCleanup(server.shutdown)
    statuses={}
    for suffix in ('platform/connector-route','administrative-actions','owner-communications'):
        try:response=urlopen(f'http://127.0.0.1:{server.server_address[1]}/api/projects/lamp/'+suffix);statuses[suffix]=response.status
        except HTTPError as exc:statuses[suffix]=exc.code
    record('legacy_http_routes_disabled',statuses=statuses)

(OUTPUT/'probe-results.json').write_text(json.dumps(observations,indent=2)+'\n')
print(json.dumps({'probes':len(observations),'completed':True}),flush=True)
