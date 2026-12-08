"""Stage 1 acceptance: disposable projects, real scheduler and HTTP, scripted models.

Scripted responses establish application behavior, not model or design quality.
"""
import base64
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sys
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tests_v1'))
from test_web import WebFixture
from framework_fixture import aligned_fixture
from fab_sync.web.workspace import Workspace
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web.v3_protocol import normalize, schema
from fab_sync.web.v3_policy import resources, admission, available_effort
from fab_sync.web.v3_results import publish, feedback, stale_reason
from fab_sync.web.v3_reading import render as reading_html
from fab_sync.web.server import WebServer


def action(kind, **value):
    return {'kind': kind, 'value': value}


def report(*actions, status='complete', headline='Saved useful evidence'):
    return {'status': status, 'headline': headline, 'summary': 'A disposable Stage 1 verification response.', 'actions': list(actions)}


def reference(path='artifacts/outcomes/design/proposal.txt'):
    return {'kind': 'artifact', 'target': path, 'label': Path(path).name}


def update(*, attained='achieved', refs=None):
    return action('update_outcome', exists='An inspectable saved proposal.', changed='Saved and checked the current output.',
        next_step='Evaluate the result.' if attained=='achieved' else 'Finish the remaining useful work.',
        uncertainties=['No physical performance has been tested.'], references=refs or [reference()], goal_attainment=attained)


def disposition(state='complete'):
    return action('dispose_project', state=state, reason='Saved evidence supports the recorded next action.', wake_on='A useful new input.' if state in {'waiting','deferred'} else '',
        wait_for=[], references=[reference()], goal_ids=['g1'],
        economic_stop=economic_stop() if state=='deferred' else None)


def economic_stop():
    return {'independent_work_considered':'Inspect retained fixture outputs and consider another local correction.',
        'why_not_worthwhile':'The bounded synthetic check is finished; another unchanged attempt adds no evidence.'}


def request_scope_decision():
    return action('ask_client', request_kind='decision', area='material_scope',
        why_client='The proposed physical prototype would change the accepted digital scope.',
        headline='Consider adding a physical prototype',
        question='May we add one stationary fit prototype using existing stock to the project scope?',
        options=['Discuss the prototype','Keep the digital scope'],references=[reference()],scope_target=None)


def assign(key, revision=1, continues=''):
    return action('assign',  task='Complete and inspect the unchanged assigned result.',
        model='fixture-model', model_reason='A bounded disposable verification task.', workstream_keys=[key],
        continues_task_id=continues, effort_limit_seconds=120, expected_scope_revision=revision)


class Stage1Tests(WebFixture):
    def setUp(self):
        super().setUp()
        (self.repo/'state/v3.json').write_text('{}')
        self.workspace=Workspace(self.repo)
        def baseline(s):
            aligned_fixture(s)
            s['requirements'][0]['status']='accepted'
        self.workspace.mutate('lamp',baseline)
        self.output=self.project/'artifacts/outcomes/design/proposal.txt'
        self.output.parent.mkdir(parents=True)
        self.output.write_text('A disposable design proposal, version 1. Physical performance is unverified.')

    def owner(self,key='design'):
        s=self.workspace.snapshot('lamp')
        return self.workspace.action('lamp','outcome.create',{'key':key,'title':'Useful '+key,
            'purpose':'Deliver a useful, inspectable digital proposal.','success_criteria':'A saved output with an explicit evidence check.',
            'owner':key+' owner','tags':['Design'], 'goal_ids':['g1'],
            'requirement_ids':[s['requirements'][0]['id']]})

    def runtime(self,provider,**options):
        r=V3Runtime(self.workspace,provider,**options)
        self.addCleanup(r.close)
        return r

    def settled(self,s):
        return bool(s['jobs']) and not any(j['status'] in {'queued','running','stopping'} for j in s['jobs']) and not any(d['status']=='pending' for d in s.get('outcome_outbox',[])) and not any(j.get('v3_reserved_seconds') or j.get('execution_unsettled') for j in s['jobs'])

    def test_complete_mandate_execution_correction_result_feedback_and_reading(self):
        self.owner('design');self.owner('check')
        calls=[];owner_attempts=[]
        check_path='artifacts/outcomes/check/check.txt'
        def provider(s,j,emit,stop):
            calls.append(j.get('outcome_key') or j['channel'])
            if j['channel']=='guide':
                return {'title':'How the proposal developed','summary':'Captured '+j['reading_snapshot']['as_of'],
                    'blocks':[{'kind':'text','heading':'Saved result and limitations','body':'The proposal is saved; physical performance is unverified.','source_ids':['framework']}]}
            emit('phase',{'usage':{'last':{'totalTokens':50},'total':{'totalTokens':999}}})
            if j.get('outcome_key')=='design':
                owner_attempts.append(j['id'])
                # Routine invalid report is corrected by the same owner inside the same task.
                if len(owner_attempts)==1:return {'invalid':'report'}
                if s.get('result_feedback'):self.output.write_text('Version 2: the requested clearer proportions. Physical performance remains unverified.')
                return report(update())
            if j.get('outcome_key')=='check':
                p=self.project/check_path;p.parent.mkdir(parents=True,exist_ok=True)
                p.write_text('Independent check: '+hashlib.sha256(self.output.read_bytes()).hexdigest())
                return report(update(refs=[reference(check_path)]))
            design=s['outcomes']['design'];checker=s['outcomes']['check']
            if j.get('trigger')=='result_feedback':
                f=list(s['result_feedback'].values())[-1]
                return report(action('reopen_outcome',key='design',expected_scope_revision=1,feedback_id=f['id'],reason='Apply the client’s in-scope result feedback.'),
                    action('reopen_outcome',key='check',expected_scope_revision=1,feedback_id=f['id'],reason='Check the changed evidence with the same independent owner.'),
                    assign('design'),disposition('working'))
            accepted = []
            if j.get('review_for'):
                original = next(x for x in s['jobs'] if x['id'] == j['review_for'])
                accepted.append(action('review_handoff', task_id=original['id'],
                    expected_framework_revision=s['framework']['revision'],
                    expected_scope_revision=original['outcome_scope_revision'], disposition='accept_result',
                    reason='The saved digital result meets its assigned evidence checks.',
                    references=original['completion_result']['references']))
            if design.get('goal_attainment')!='achieved':return report(assign('design'),disposition('working'))
            if checker.get('goal_attainment')!='achieved':return report(*accepted,assign('check'),disposition('working'))
            checked=next(x for x in reversed(s['jobs']) if x.get('outcome_key')=='check' and x['status']=='complete')
            return report(*accepted,action('publish_result',title='Proposal for client evaluation',summary='An inspectable digital proposal with an independent evidence check.',
                outcome_keys=['design'], references=[reference()],criteria=[{'criterion':'Saved output consistency','assessment':'verified',
                    'finding':'The independent check records the hash of the delivered output.','references':[reference(check_path)]},
                    {'criterion':'Mechanical performance','assessment':'unverified','finding':'No physical test has been performed.','references':[]}],
                independent_check_task_ids=[checked['id']],limitations=['Digital evidence only; no fabricated object.']),disposition())
        r=self.runtime(provider)
        r.start_project('lamp')
        s=self.wait_for(lambda s:len(s.get('result_packages',{}))==1 and self.settled(s),seconds=10)
        self.assertFalse([j for j in s['jobs'] if j['status']=='failed'],s['jobs'])
        self.assertEqual(s['decisions'],[])
        self.assertEqual(owner_attempts[0],owner_attempts[1])
        first=next(iter(s['result_packages'].values()))
        data={'request_id':'feedback-1','result_id':first['id'],'expected_token':first['token'],
            'kind':'request_changes','comment':'Make the proportions clearer within the same goal.'}
        a=r.evaluate_result('lamp',data);b=r.evaluate_result('lamp',data)
        self.assertEqual(a,b)
        s=self.wait_for(lambda s:len(s.get('result_packages',{}))==2 and self.settled(s),seconds=10)
        self.assertEqual(len(s['result_feedback']),1)
        self.assertEqual(s['outcomes']['design']['scope_revision'],1)
        design_jobs=[j for j in s['jobs'] if j.get('outcome_key')=='design']
        self.assertEqual(len({j['effort_account_id'] for j in design_jobs}),1)
        self.assertGreater(design_jobs[-1]['budget_used'],0)
        self.assertEqual(len([j for j in s['jobs'] if j['trigger']=='result_feedback']),1)
        self.assertFalse(any(j['trigger']=='execution_reconciliation' for j in s['jobs']))
        before=deepcopy(s['jobs']);authority=deepcopy(s['authority']);framework=deepcopy(s['framework'])
        r.guide.submit('lamp','Explain the process.',kind='reading_document',request_id='reading-1')
        s=self.wait_for(lambda s:s.get('guide_jobs') and s['guide_jobs'][-1]['status']=='complete')
        self.assertEqual(before,s['jobs']);self.assertEqual(authority,s['authority']);self.assertEqual(framework,s['framework'])
        full=self.workspace.snapshot('lamp',include_reading_data=True)
        page=reading_html(full,s['guide_jobs'][-1]['id'])
        self.assertIn(b'READ ONLY',page)
        self.assertEqual(s['decisions'],[])
        self.assertIsNone(s['v3_resources']['cost_usd'])

    def test_internal_allowance_can_exceed_original_ceiling_without_client_request(self):
        self.owner();first=[]
        def provider(s,j,emit,stop):
            if j.get('outcome_key'):
                first.append(j['id'])
                if len(first)==1:
                    return report(update(attained='progress'),action('request_effort',additional_seconds=60,
                        estimate={'remaining_min_seconds':10,'remaining_max_seconds':60,'confidence':'medium','basis':'One saved correction remains.'},
                        remaining_work='Finish the saved correction.',expected_value='Complete the agreed inspectable result.',
                        missing_inputs=[],references=[reference()]),status='active')
                return report(update())
            pending=list(s.get('effort_requests',{}).values())
            if pending and pending[-1]['status']=='pending':
                old=next(x for x in s['jobs'] if x['id']==pending[-1]['task_id'])
                account=s['effort_accounts'][old['effort_account_id']]
                return report(action('revise_effort',task_id=old['id'],expected_revision=account['revision'],
                    authorized_total_seconds=account['authorized_total_seconds']+300,reason='The useful remaining result justifies more internal effort.',
                    remaining_work='Complete the same goal.',references=[reference()]),assign('design',continues=old['id']),disposition('working'))
            return report(disposition())
        r=self.runtime(provider)
        r.submit('lamp','owner','Complete the result.',outcome_key='design',effort_limit_seconds=120)
        s=self.wait_for(lambda s:len(first)==2 and self.settled(s),seconds=8)
        account=next(iter(s['effort_accounts'].values()))
        self.assertEqual(account['authorized_total_seconds'],420)
        self.assertEqual(account['policy']['revision_ceiling_seconds'],420)
        self.assertEqual(s['decisions'],[])
        self.assertIsNone(s['authority']['hard_effort_seconds'])

    def test_routine_owner_progress_does_not_create_coordination_turn(self):
        self.owner();calls=[]
        def provider(s,j,emit,stop):
            calls.append(j['channel'])
            if j['channel']=='orchestrator':return report(disposition())
            if calls.count('owner')==1:return report(update(attained='progress'),action('continue',prompt='Finish the current saved workflow.'),status='active')
            return report(update())
        r=self.runtime(provider);r.submit('lamp','owner','Save intermediate progress.',outcome_key='design')
        s=self.wait_for(self.settled)
        r.check_communications('lamp');r.check_communications('lamp')
        self.assertEqual(calls,['owner','owner','orchestrator'])
        self.assertEqual(len(s['jobs']),3)
        self.assertEqual(next(iter(s['owner_returns'].values()))['status'],'recorded')

    def test_explicit_client_bound_reserves_concurrent_sessions(self):
        self.workspace.mutate('lamp',lambda state:state['authority'].update(hard_effort_seconds=100))
        # Unit read-back of a queued reservation, without a synthetic executable job.
        sample=self.workspace.snapshot('lamp')
        sample['jobs'].append({'id':'reserved','channel':'orchestrator','status':'queued',
            'created_at':sample['updated_at'],'v3_reserved_seconds':70})
        self.assertEqual(available_effort(sample),30)
        self.owner('first');self.owner('second')
        release=threading.Event();self.addCleanup(release.set);started=set()
        def provider(state,job,emit,stop):
            started.add(job['outcome_key'])
            while not release.wait(.01):
                if stop.is_set():raise InterruptedError('Stopped')
            return report(update(attained='progress'),status='active')
        runtime=self.runtime(provider,max_sessions=2,max_project_sessions=2)
        first=runtime.submit('lamp','owner','Work within the client bound.',outcome_key='first',effort_limit_seconds=70)
        self.wait_for(lambda state:'first' in started)
        second=runtime.submit('lamp','owner','Work independently within the remaining bound.',outcome_key='second',effort_limit_seconds=70)
        state=self.wait_for(lambda state:started=={'first','second'} and all(j.get('v3_reserved_seconds') for j in state['jobs']))
        self.assertLessEqual(sum(j.get('v3_reserved_seconds',0) for j in state['jobs']),100)
        self.assertLessEqual(next(j for j in state['jobs'] if j['id']==second['id'])['v3_reserved_seconds'],30)
        release.set();self.wait_for(self.settled)

    def test_reading_pins_images_and_cannot_write_execution(self):
        self.owner()
        png=self.output.with_name('preview.png')
        png.write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='))
        self.workspace.mutate('lamp',lambda s:s['outcomes']['design'].update(references=[reference(str(png.relative_to(self.project)))]))
        before=self.workspace.snapshot('lamp');before_files={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in self.project.rglob('*') if p.is_file() and 'webui' not in p.parts}
        def provider(s,j,emit,stop):
            snap=j['reading_snapshot'];sid=next(k for k,v in snap['sources'].items() if v.get('image'))
            return {'title':'An illustrated explanation','summary':'Captured '+snap['as_of'],
                'blocks':[{'kind':'figure','source_id':sid,'caption':'Existing captured preview.','source_ids':[sid]}]}
        r=self.runtime(provider);a=r.guide.submit('lamp','Show the saved preview.',kind='reading_document',request_id='one')
        b=r.guide.submit('lamp','Show the saved preview.',kind='reading_document',request_id='one')
        self.assertEqual(a['id'],b['id'])
        s=self.wait_for(lambda s:s.get('guide_jobs') and s['guide_jobs'][-1]['status']=='complete')
        for field in ('jobs','outcomes','framework','authority','decisions'):
            self.assertEqual(before[field],s[field])
        after_files={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in self.project.rglob('*') if p.is_file() and 'webui' not in p.parts}
        self.assertEqual(before_files,after_files)
        self.assertNotIn('reading_snapshot',s['guide_jobs'][-1])
        png.write_bytes(b'changed after capture')
        full=self.workspace.snapshot('lamp',include_reading_data=True)
        self.assertIn(b'data:image/png;base64,',reading_html(full,a['id']))

    def test_guide_rejects_work_producing_document_payload(self):
        r=self.runtime(lambda *args: {'title':'Bad','summary':'Bad','blocks':[], 'assignments':[{}]})
        r.guide.submit('lamp','Explain.',kind='reading_document',request_id='reject')
        s=self.wait_for(lambda s:s.get('guide_jobs') and s['guide_jobs'][-1]['status']=='failed')
        self.assertEqual(s['jobs'],[])

    def test_protocol_role_and_client_authority_guards(self):
        with self.assertRaises(ValueError):normalize(report(assign('design')),{'channel':'owner'})
        with self.assertRaises(ValueError):normalize(report(action('ask_client',area='execution_plan',why_client='Approve my plan.',headline='Plan?',question='Approve?',options=[],references=[])),{'channel':'orchestrator'})
        with self.assertRaises(ValueError):normalize(report(action('continue',prompt='Check again without a changed input.')),{'channel':'orchestrator'})
        self.assertEqual(set(schema('designing')['properties']),{'status','headline','summary','actions'})

    def test_causal_admission_is_idempotent_and_conflicting_reuse_rejects(self):
        def save(s):
            a,fresh=admission(s,cause='exact-input-v1',recipient='design',payload={'version':1})
            b,again=admission(s,cause='exact-input-v1',recipient='design',payload={'version':1})
            return a,b,fresh,again
        a,b,fresh,again=self.workspace.mutate('lamp',save)
        self.assertEqual(a['id'],b['id']);self.assertTrue(fresh);self.assertFalse(again)
        with self.assertRaises(ValueError):self.workspace.mutate('lamp',lambda s:admission(s,cause='exact-input-v1',recipient='design',payload={'version':2}))

    def test_resource_unknowns_and_per_turn_usage_do_not_invent_costs(self):
        s=self.workspace.snapshot('lamp')
        s['jobs']=[{'id':'one','channel':'owner','outcome_key':'design','status':'complete',
            'usage':{'last':{'totalTokens':50},'total':{'totalTokens':900}},'subagents':[{'id':'child','status':'complete'}]}]
        r=resources(s)
        self.assertEqual(r['known_turn_tokens'],50);self.assertEqual(r['observed_child_count'],1)
        self.assertFalse(r['token_coverage']['complete']);self.assertIsNone(r['cost_usd']);self.assertIsNone(r['children'][0]['usage'])

    def test_frozen_booth7_conditional_wait_does_not_generate_an_idle_loop(self):
        history=json.loads((Path(__file__).parent/'fixtures/v3-histories.json').read_text())
        case=history['conditional_wait']
        self.assertEqual(case['historical_response_count'],188)
        q=deepcopy(case['request']);q.pop('component',None);q['channel']='orchestrator';q.update(status='pending',responses=[case['last_response']])
        self.workspace.mutate('lamp',lambda s:s['decisions'].append(q))
        calls=[]
        r=self.runtime(lambda *args:calls.append(args))
        for _ in range(10):r.check_communications('lamp')
        s=self.workspace.snapshot('lamp')
        self.assertEqual(s['jobs'],[]);self.assertEqual(calls,[])
        self.assertEqual(s['decisions'][-1]['request_revision'],q['request_revision'])

    def test_unchanged_local_continuation_gets_one_judgment_instead_of_looping(self):
        self.owner();calls=[]
        def provider(s,j,emit,stop):
            calls.append(j.get('outcome_key') or j['trigger'])
            if j.get('outcome_key'):return report(update(attained='progress'),action('continue',prompt='Continue toward the same result.'),status='active')
            return report(request_scope_decision(),status='needs_input')
        r=self.runtime(provider);r.submit('lamp','owner','Complete useful work.',outcome_key='design')
        s=self.wait_for(self.settled,seconds=8)
        self.assertEqual(calls,['design','design','stalled_owner'])
        for _ in range(3):r.check_communications('lamp')
        self.assertEqual(len(self.workspace.snapshot('lamp')['jobs']),3)

    def test_stale_affected_owner_result_is_preserved_and_rejected(self):
        self.owner();began=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,emit,stop):
            if j.get('outcome_key'):
                began.set();release.wait(3);return report(update())
            return report(request_scope_decision(),status='needs_input')
        r=self.runtime(provider);job=r.submit('lamp','owner','Prepare an outcome.',outcome_key='design')
        self.assertTrue(began.wait(3))
        self.workspace.mutate('lamp',lambda s:s['requirements'][0].update(verification='A different affected verification method.'))
        release.set();s=self.wait_for(self.settled,seconds=8)
        self.assertNotEqual(s['outcomes']['design'].get('goal_attainment'),'achieved')
        self.assertTrue((self.project/'artifacts/webui/reports'/(job['id']+'.json')).is_file())
        self.assertTrue(next(j for j in s['jobs'] if j['id']==job['id']).get('error'))

    def test_pause_holds_execution_but_guide_remains_available(self):
        self.owner();self.owner('second');began=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,emit,stop):
            if j['channel']=='guide':return {'headline':'Saved project state','answer':'Read-only information while paused.'}
            if j.get('outcome_key'):
                began.set()
                while not release.wait(.01):
                    if stop.is_set():raise InterruptedError('Stopped')
                return report(update())
            return report(disposition())
        r=self.runtime(provider,max_sessions=1)
        r.submit('lamp','owner','First result.',outcome_key='design');self.assertTrue(began.wait(3))
        second=r.submit('lamp','owner','Second result.',outcome_key='second')
        r.pause_project('lamp');r.guide.submit('lamp','What is saved?')
        self.wait_for(lambda s:s.get('guide_jobs') and s['guide_jobs'][-1]['status']=='complete')
        s=self.workspace.snapshot('lamp')
        self.assertEqual(next(j for j in s['jobs'] if j['id']==second['id'])['status'],'held')
        release.set();self.wait_for(lambda s:not any(j['status']=='running' for j in s['jobs']))
        r.stop_project('lamp')
        self.assertEqual(self.workspace.snapshot('lamp')['project_control']['last_action'],'stop')

    def test_confirmed_interruption_recovers_autonomously_once(self):
        self.owner()
        stamp=datetime.now(timezone.utc).isoformat()
        def interrupted(s):
            s['jobs'].append({'id':'interrupted-owner','channel':'owner','outcome_key':'design','status':'running',
                'created_at':stamp,'started_at':stamp,'prompt':'Saved partial digital work.','trigger':'chat','role':'manager',
                'communication_version':1,'runtime_release':{'process_exit_confirmed':True}})
        self.workspace.mutate('lamp',interrupted)
        calls=[]
        def provider(s,j,emit,stop):
            calls.append(j['trigger'])
            return report(disposition())
        r=self.runtime(provider);r.recover();s=self.wait_for(self.settled,seconds=8)
        r.recover();r.check_communications('lamp')
        self.assertEqual(calls,['restart_reconciliation'])
        self.assertEqual(s['v3_recovery']['status'],'dispatched')
        self.assertFalse(s['decisions'])

    def test_exact_achieved_checkpoint_acceptance_needs_no_plan_rewrite(self):
        self.owner();calls=[]
        def provider(s,j,emit,stop):
            calls.append(j.get('outcome_key') or 'orchestrator')
            if j.get('outcome_key'):return report(update())
            return report(action('review_handoff',task_id=j['review_for'],expected_framework_revision=1,
                expected_scope_revision=1,disposition='accept_result',reason='The saved output meets the unchanged digital criteria.',
                references=[reference()]),disposition())
        r=self.runtime(provider)
        r.submit('lamp','owner','Deliver the checked result.',outcome_key='design',
            on_completion={'action':'orchestrator_review','reason':'Accept the meaningful result boundary.','boundary':'outcome_acceptance'})
        s=self.wait_for(self.settled,seconds=8)
        self.assertEqual(calls,['design','orchestrator'])
        self.assertEqual(s['jobs'][0]['completion_handoff']['status'],'reviewed')
        self.assertEqual(s['outcomes']['design']['status'],'complete')
        self.assertIsNone(s.get('coordination_plan'))

    def test_material_scope_approval_binds_exact_proposal_and_returns_once(self):
        calls=[]
        def provider(s,j,emit,stop):
            calls.append(j['trigger'])
            if j['trigger']=='framework_accepted':
                return report(disposition())
            content=deepcopy(s['framework']['content']);content['scope']='The client’s broader desired digital proposal, still without physical execution.'
            return report(action('propose_framework',expected_revision=1,expected_proposal='',reason='A material desired-outcome change needs the client’s exact decision.',content=content),
                action('ask_client',area='material_scope',why_client='Only the client chooses the broader desired outcome.',
                    headline='Review the broader desired outcome',question='Does this exact proposed scope express your desired result?',options=['Approve','Revise'],
                    references=[reference()],scope_target={'kind':'framework_proposal','token':'submitted'}),status='needs_input')
        r=self.runtime(provider);r.submit('lamp','orchestrator','Prepare my proposed outcome change for review.')
        s=self.wait_for(self.settled,seconds=8)
        token=s['framework']['proposal']['token']
        self.assertEqual(s['decisions'][0]['review_target'],{'kind':'framework_proposal','token':token})
        data={'operation':'approve-proposal','expected_revision':1,'expected_proposal':token}
        self.workspace.action('lamp','framework',data);r._deliver_outcome_followups('lamp')
        self.wait_for(self.settled,seconds=8)
        self.workspace.action('lamp','framework',data);r._deliver_outcome_followups('lamp')
        self.assertEqual(calls,['chat','framework_accepted'])
        self.assertEqual(self.workspace.snapshot('lamp')['framework']['aligned_revision'],2)

    def test_saving_unchanged_client_bound_does_not_cancel_its_reserved_turn(self):
        self.owner();self.workspace.mutate('lamp',lambda s:s['authority'].update(hard_effort_seconds=100))
        began=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,emit,stop):
            if not j.get('outcome_key'):return report(disposition())
            began.set()
            while not release.wait(.01):
                if stop.is_set():raise InterruptedError('Unexpected cancellation')
            return report(update())
        r=self.runtime(provider);job=r.submit('lamp','owner','Use the delegated client bound.',outcome_key='design')
        self.assertTrue(began.wait(3))
        r.set_authority('lamp',{'expected_revision':1,'hard_effort_seconds':100,'stop_at':None,'external_commitments':[]})
        self.assertEqual(next(j for j in self.workspace.snapshot('lamp')['jobs'] if j['id']==job['id'])['status'],'running')
        release.set();self.wait_for(self.settled,seconds=8)

    def test_expanding_explicit_client_bound_releases_only_bound_held_work(self):
        self.owner();stamp=datetime.now(timezone.utc)
        def spent(s):
            s['authority']['hard_effort_seconds']=1
            s['jobs'].append({'id':'prior-consumption','channel':'orchestrator','status':'complete','role':'orchestrator','trigger':'fixture',
                'created_at':(stamp-timedelta(seconds=2)).isoformat(),'started_at':(stamp-timedelta(seconds=2)).isoformat(),'finished_at':stamp.isoformat()})
        self.workspace.mutate('lamp',spent)
        calls=[]
        def provider(s,j,emit,stop):calls.append(j.get('outcome_key') or 'orchestrator');return report(update()) if j.get('outcome_key') else report(disposition())
        r=self.runtime(provider);job=r.submit('lamp','owner','Continue the already delegated work.',outcome_key='design')
        s=self.wait_for(lambda s:s['jobs'][-1]['status']=='held')
        self.assertTrue(s['jobs'][-1]['client_bound_reached']);self.assertEqual(calls,[])
        r.set_authority('lamp',{'expected_revision':1,'hard_effort_seconds':100,'stop_at':None,'external_commitments':[]})
        s=self.wait_for(self.settled,seconds=8)
        self.assertEqual(calls,['design','orchestrator']);self.assertEqual(s['decisions'],[])


    def test_fresh_project_has_no_departments_or_implicit_legacy_import(self):
        state=self.workspace.create('fresh-owner-project','Start from a clean client brief.')
        self.assertNotIn('components',state)
        self.assertEqual(set(state['chats']),{'owner','orchestrator','guide'})
        self.assertEqual(state['outcomes'],{})
        self.assertEqual(state['requirements'],[])
        self.assertEqual(state['parts'],[])
        # A saved v2-style plan is just a file; initialization never imports it.
        project=self.workspace.location('fresh-owner-project')
        self.assertEqual(json.loads((project/'.fabsync-project.json').read_text())['app_version'],3)
        self.assertNotIn('components',self.workspace.snapshot('lamp'))
        self.assertNotIn('v2',self.workspace.snapshot('lamp'))

    def test_native_assignment_and_plan_have_no_department_or_routing_choice(self):
        variants=schema('orchestrator')['properties']['actions']['items']['anyOf']
        records={v['properties']['kind']['enum'][0]:v['properties']['value'] for v in variants}
        forbidden={'component','channel','department','primary_discipline'}
        self.assertFalse(forbidden & records['assign']['properties'].keys())
        work=records['plan']['properties']['workstreams']['items']
        self.assertFalse(forbidden & work['properties'].keys())
        self.assertEqual(work['properties']['tags']['type'],'array')
        for field in forbidden:
            value=assign('design');value['value'][field]='research'
            with self.assertRaises(ValueError):normalize(report(value),{'channel':'orchestrator'})
            with self.assertRaises(ValueError):
                self.workspace.action('lamp','outcome.create',{'key':'invalid','title':'Useful result','purpose':'One owner.',
                    'success_criteria':'A checked output.',field:'research'})

    def test_same_owner_crosses_activities_and_retags_without_scope_or_account_reset(self):
        self.owner();entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        seen=[]
        activities=['investigate','design','implement','verify']
        def provider(state,job,emit,stop):
            if not job.get('outcome_key'):return report(disposition())
            index=len(seen);seen.append(deepcopy(job));emit('phase',{'session_id':'one-owner-session'})
            if index==0:
                entered.set()
                while not release.wait(.01):
                    if stop.is_set():raise InterruptedError('Stopped')
            workflow=action('update_workflow',expected_revision=index,independent_work='The same owner selects and checks the next useful activity.',
                activities=[{'key':key,'title':key.title(),'status':'complete' if n<=index else 'ready',
                    'depends_on':[],'waiting_for':'','references':[reference()] if n<=index else []} for n,key in enumerate(activities)])
            if index<3:return report(workflow,update(attained='progress'),action('continue',prompt='Continue with '+activities[index+1]+' toward the same result.'),status='active')
            return report(workflow,update())
        runtime=self.runtime(provider)
        runtime.submit('lamp','owner','Investigate, design, implement and verify the useful result.',outcome_key='design')
        self.assertTrue(entered.wait(3))
        before=self.workspace.snapshot('lamp');owner=before['outcomes']['design']
        from fab_sync.web.ownership import boundary
        original=boundary(owner)
        self.workspace.action('lamp','outcome.edit',{'key':'design','expected_revision':1,'tags':['A free-form label','Another useful label']})
        after=self.workspace.snapshot('lamp')
        self.assertEqual(boundary(after['outcomes']['design']),original)
        self.assertEqual(after['outcomes']['design']['scope_revision'],1)
        release.set();state=self.wait_for(self.settled,seconds=10)
        self.assertEqual(len(seen),4,state['jobs'])
        self.assertEqual(len({j['effort_account_id'] for j in seen}),1)
        self.assertTrue(all(j['outcome_scope_revision']==1 for j in seen))
        self.assertTrue(all(j['session_id']=='one-owner-session' for j in seen[1:]))
        self.assertEqual(state['outcomes']['design']['workflow']['revision'],4)
        self.assertEqual(state['outcomes']['design']['scope_revision'],1)
        self.assertEqual(state['decisions'],[])
        self.assertEqual(len([j for j in state['jobs'] if j['channel']=='orchestrator']),1)

    def test_independent_owners_with_identical_or_no_tags_run_concurrently(self):
        for tags in ([],['Any shared label']):
            keys=['a'+str(len(tags)),'b'+str(len(tags))]
            for key in keys:
                self.owner(key)
                self.workspace.action('lamp','outcome.edit',{'key':key,'expected_revision':1,'tags':tags})
            release=threading.Event();self.addCleanup(release.set);started=set()
            def provider(state,job,emit,stop):
                if not job.get('outcome_key'):return report(disposition())
                started.add(job['outcome_key'])
                while not release.wait(.01):
                    if stop.is_set():raise InterruptedError('Stopped')
                return report(update())
            runtime=self.runtime(provider,max_sessions=2,max_project_sessions=2)
            for key in keys:runtime.submit('lamp','owner','Deliver the assigned result.',outcome_key=key)
            self.wait_for(lambda state:set(keys)<=started and sum(j['status']=='running' for j in state['jobs'] if j.get('outcome_key') in keys)==2)
            release.set();self.wait_for(self.settled)
            runtime.close()

    def test_milestones_optionally_link_to_an_outcome_without_a_department(self):
        self.owner()
        self.workspace.action('lamp','milestone',{'title':'Result evaluation','outcome_key':'design'})
        self.workspace.action('lamp','milestone',{'title':'Whole project review'})
        rows=self.workspace.snapshot('lamp')['milestones']
        self.assertEqual([r['outcome_key'] for r in rows],['design',''])
        self.assertTrue(all('channel' not in r and 'component' not in r for r in rows))
        self.workspace.action('lamp','milestone',{'id':rows[0]['id']})
        self.assertTrue(self.workspace.snapshot('lamp')['milestones'][0]['done'])


if __name__=='__main__':unittest.main()
