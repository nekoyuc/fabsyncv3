from copy import deepcopy
import json
from pathlib import Path
import sys
import threading
import time
import unittest
from urllib.request import Request,urlopen
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests_v1'))
from test_web import WebFixture,response
from framework_fixture import aligned_fixture
from fab_sync.web.workspace import Workspace
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web.outcomes import create,can_run,edit,get,stage
from fab_sync.web.framework import save as save_framework,context_record
from fab_sync.web.requests import create as request
from fab_sync.web.outcome_contract import schema
from fab_sync.web.agents import CodexProvider
from fab_sync.web.server import WebServer


def report(**extra):
    return response(**dict({'status':'complete','decisions':[],'outcome_update':{'exists':'A working output and saved check.',
        'changed':'Implemented and checked the useful result.','uncertainties':['Physical performance is unverified.'],
        'next_step':'Review the saved output.','references':[]},'information_reviews':[],'coordination_issue':None,
        'continue_work':False,'continuation_prompt':''},**extra))


class OutcomeTests(WebFixture):
    def setUp(self):
        super().setUp();(self.repo/'state/v3.json').write_text('{}')
        self.workspace=Workspace(self.repo)
        def baseline(s):
            aligned_fixture(s);s['requirements'][0]['status']='accepted'
        self.workspace.mutate('lamp',baseline)

    def owner(self,key='capture',**extra):
        s=self.workspace.snapshot('lamp')
        return self.workspace.action('lamp','outcome.create',{'key':key,'title':'Useful '+key,'purpose':'Create and inspect a useful output.',
            'success_criteria':'A real output with a declared input and useful check.','owner':key+' owner',
            'tags':['Research','Design','Software'],'goal_ids':['g1'],
            'requirement_ids':[s['requirements'][0]['id']],**extra})

    def runtime(self,provider,**options):
        r=OutcomeRuntime(self.workspace,provider,**options);self.addCleanup(r.close);return r

    def submit(self,r,key,prompt='Produce and verify the output.'):
        return r.submit('lamp','owner',prompt,outcome_key=key)

    def done(self,s):return bool(s['jobs']) and all(j['status'] not in {'queued','running'} for j in s['jobs']) and not any(d['status']=='pending' for d in s.get('outcome_outbox',[]))

    def test_full_framework_and_accepted_requirements_remain_canonical(self):
        o=self.owner();s=self.workspace.snapshot('lamp');can_run(s,o)
        f=context_record(s)
        self.assertEqual(set(f['content']),{'purpose','scope','priorities','resources','checkpoint','goals','sources'})
        self.assertEqual(f['working_baseline']['revision'],1)
        self.assertEqual(f['content']['goals'][0]['requirement_ids'],o['requirement_ids'])
        self.assertEqual(s['requirements'][0]['verification'],'Human review')

    def test_pending_framework_draft_keeps_unchanged_accepted_scope_workable(self):
        o=self.owner();s=self.workspace.snapshot('lamp');content=deepcopy(s['framework']['content']);content['resources']='An unagreed resource-policy draft.'
        self.workspace.mutate('lamp',lambda s:save_framework(s,{'expected_revision':1,'content':content},self.project))
        s=self.workspace.snapshot('lamp');self.assertEqual(s['framework']['aligned_revision'],None)
        self.assertEqual(context_record(s)['working_baseline']['revision'],1);can_run(s,get(s,o['key']))

    def test_delivery_needs_accepted_scope_but_bounded_exploration_can_resolve_it(self):
        o=self.owner();self.workspace.mutate('lamp',lambda s:s['requirements'][0].update(status='proposed'))
        with self.assertRaises(ValueError):can_run(self.workspace.snapshot('lamp'),o)
        exploration=self.owner('question',work_kind='exploration',requirement_ids=[])
        can_run(self.workspace.snapshot('lamp'),exploration)

    def test_two_outcome_owners_in_one_discipline_run_independently(self):
        a=self.owner('a');b=self.owner('b');started=[];release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,emit,stop):
            started.append(j['outcome_key'])
            while not release.wait(.01):
                if stop.is_set():raise InterruptedError('Stopped')
            return report()
        r=self.runtime(provider,max_sessions=2);self.submit(r,a['key']);self.submit(r,b['key'])
        self.wait_for(lambda s:sum(j['status']=='running' for j in s['jobs'])==2 and set(started)=={'a','b'})
        self.assertEqual(set(started),{'a','b'});release.set();self.wait_for(self.done)

    def test_same_owner_queues_new_direction_and_reuses_its_latest_session(self):
        self.owner();calls=[]
        def provider(s,j,emit,stop):
            calls.append(deepcopy(j));emit('phase',{'session_id':'owner-session'});return report()
        r=self.runtime(provider);self.submit(r,'capture');self.submit(r,'capture','Continue the next bounded task.')
        self.wait_for(lambda s:len(s['jobs'])>=2 and self.done(s))
        owners=[j for j in calls if j.get('outcome_key')]
        self.assertEqual(owners[1]['session_id'],'owner-session')
        self.assertEqual(self.workspace.snapshot('lamp')['outcomes']['capture']['session_id'],'owner-session')


    def test_routine_progress_stays_with_owner_without_coordination(self):
        self.owner();calls=[]
        def provider(s,j,emit,stop):calls.append(j['channel']);return report()
        r=self.runtime(provider);self.submit(r,'capture');s=self.wait_for(self.done)
        self.assertEqual(calls,['owner']);self.assertEqual(len(s['jobs']),1)
        self.assertEqual(s['outcomes']['capture']['status'],'complete')


    def test_meaningful_issue_is_delivered_once_with_a_specific_reason(self):
        self.owner();calls=[]
        def provider(s,j,emit,stop):
            calls.append(j['channel'])
            if j.get('outcome_key'):
                return report(coordination_issue={'kind':'shared_resource','summary':'Two outcomes need the same physical fixture.','references':[]})
            return report(status='needs_input',decisions=[{'authority_area':'personal_preference','headline':'Which outcome uses the fixture first?',
                'summary':'Choose the priority for the shared fixture.','detail':'The other outcome can wait safely.',
                'options':['Capture first','Other outcome first']}])
        r=self.runtime(provider);self.submit(r,'capture')
        s=self.wait_for(lambda s:len(s['jobs'])==2 and self.done(s))
        r._deliver_outcome_followups('lamp');s=self.workspace.snapshot('lamp')
        self.assertEqual(calls,['owner','orchestrator'])
        self.assertEqual([j['status'] for j in s['jobs']],['complete','complete'])
        self.assertEqual(s['jobs'][1]['parent'],s['jobs'][0]['id'])
        self.assertEqual(s['jobs'][1]['trigger'],'outcome_issue')
        self.assertEqual(len(s['decisions']),1)
        self.assertEqual(s['decisions'][0]['headline'],'Which outcome uses the fixture first?')
        self.assertEqual(s['decisions'][0]['status'],'pending')
        self.assertEqual(len([m for m in s['chats']['orchestrator'] if m['role']=='assistant']),1)
        self.assertEqual(len([a for a in s['activity'] if a['title']=='Orchestrator reported back']),1)
        self.assertEqual(len(s['outcome_outbox']),1)
        self.assertEqual(s['outcome_outbox'][0]['status'],'delivered')

    def test_parented_orchestrator_commits_and_dispatches_its_assignment_once(self):
        self.owner('capture');self.owner('followup');calls=[]
        def provider(s,j,emit,stop):
            calls.append(j['outcome_key'] or 'orchestrator')
            if j.get('outcome_key')=='capture':
                return report(coordination_issue={'kind':'checkpoint','summary':'A separate owner can now check the saved sample.','references':[]})
            if j['channel']=='orchestrator' and j['trigger']!='owner_returns':
                return report(assignments=[{'workstream_keys':['followup'],
                    'expected_scope_revision':1,'task':'Check the saved sample once.',
                    'model':'fixture-model','model_reason':'A bounded independent check.'}])
            return report()
        r=self.runtime(provider);self.submit(r,'capture')
        # A delivery failure is terminal too; observe it promptly rather than time out.
        s=self.wait_for(lambda s:any(j['status']=='failed' for j in s['jobs']) or (len(s['jobs'])==3 and self.done(s)))
        r._deliver_outcome_followups('lamp');s=self.workspace.snapshot('lamp')
        self.assertEqual([j['status'] for j in s['jobs']],['complete']*3)
        self.assertEqual(calls,['capture','orchestrator','followup'])
        self.assertEqual(s['jobs'][2]['parent'],s['jobs'][1]['id'])
        self.assertEqual(s['outcomes']['followup']['status'],'complete')
        self.assertEqual(len(s['outcome_outbox']),2)
        self.assertTrue(all(d['status']=='delivered' for d in s['outcome_outbox']))
        titles=[a['title'] for a in s['activity']]
        self.assertEqual(titles.count('Orchestrator reported back'),1)
        self.assertEqual(titles.count('followup owner reported back'),1)


    def test_human_questions_from_concurrent_owners_keep_their_owner(self):
        self.owner('a');self.owner('b')
        def provider(s,j,emit,stop):return report(decisions=[{'authority_area':'personal_preference','headline':j['outcome_key']+' question','summary':'Choose a source.','detail':'This choice affects only this output.','options':[],'action_type':'input'}])
        r=self.runtime(provider,max_sessions=2);self.submit(r,'a');self.submit(r,'b');s=self.wait_for(lambda s:len(s['jobs'])==2 and self.done(s))
        self.assertEqual({d['headline']:d['outcome_key'] for d in s['decisions']},{'a question':'a','b question':'b'})

    def test_information_updates_never_become_answerable_requests(self):
        self.owner()
        def provider(s,j,emit,stop):return report(information_reviews=[] if not j.get('outcome_key') else [{'headline':'A useful result exists','summary':'The sample is saved.','detail':'Its limitations remain explicit.','references':[]}])
        r=self.runtime(provider);self.submit(r,'capture');s=self.wait_for(self.done)
        self.assertEqual(len(s['information_reviews']),1);self.assertEqual(s['decisions'],[])
        with self.assertRaises(ValueError):r.answer_decisions('lamp',[{'id':s['information_reviews'][0]['id'],'revision':1,'answer':'Seen'}],'info-reply')

    def test_partial_answers_save_atomically_and_route_to_affected_owner(self):
        self.owner('a');self.owner('b')
        def make(s):
            for k in ('a','b'):request(s,{'authority_area':'personal_preference','headline':k+' input','summary':'Provide a saved sample.','detail':'Only this owner needs it.','options':[],'outcome_key':k},'designing')
        self.workspace.mutate('lamp',make);calls=[]
        def provider(s,j,emit,stop):calls.append(j['outcome_key']);return report()
        r=self.runtime(provider);a,b=self.workspace.snapshot('lamp')['decisions']
        answers=[{'id':a['id'],'revision':1,'answer':'Use sample A.'}]
        r.answer_decisions('lamp',answers,'partial');r.answer_decisions('lamp',answers,'partial')
        s=self.wait_for(self.done);self.assertEqual([k for k in calls if k],['a'])
        self.assertEqual([d['status'] for d in s['decisions']],['answered','pending'])
        with self.assertRaises(ValueError):r.answer_decisions('lamp',[{'id':b['id'],'revision':99,'answer':'B'}],'stale')
        self.assertEqual(self.workspace.snapshot('lamp')['decisions'][1]['status'],'pending')

    def test_unrunnable_followup_does_not_lose_the_human_answer(self):
        self.owner();self.workspace.mutate('lamp',lambda s:request(s,{'authority_area':'personal_preference','headline':'Input','summary':'Provide a saved sample.','detail':'Needed for the output.','options':[],'outcome_key':'capture'},'designing'))
        self.workspace.mutate('lamp',lambda s:s['requirements'][0].update(status='needs_review'))
        r=self.runtime(lambda *args:report());d=self.workspace.snapshot('lamp')['decisions'][0]
        r.answer_decisions('lamp',[{'id':d['id'],'revision':1,'answer':'Sample A'}],'saved-response')
        s=self.workspace.snapshot('lamp');self.assertEqual(s['decisions'][0]['status'],'answered')
        self.assertEqual(s['outcome_outbox'][0]['status'],'pending');self.assertTrue(s['outcome_outbox'][0]['error'])

    def test_pending_delivery_survives_restart_and_is_idempotent(self):
        self.owner();self.workspace.mutate('lamp',lambda s:stage(s,'Continue useful work.',outcome_key='capture',identity='once'))
        calls=[]
        def provider(s,j,emit,stop):calls.append(j['id']);return report()
        r=self.runtime(provider);r.recover();r._deliver_outcome_followups('lamp');self.wait_for(self.done)
        self.assertEqual(len(calls),1)
        self.assertEqual(len([j for j in self.workspace.snapshot('lamp')['jobs'] if j.get('outcome_key')]),1)


    def test_scope_change_does_not_publish_old_work_as_complete(self):
        self.owner();entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,emit,stop):entered.set();release.wait(2);return report()
        r=self.runtime(provider);self.submit(r,'capture');self.assertTrue(entered.wait(2))
        self.workspace.action('lamp','outcome.edit',{'key':'capture','expected_revision':1,'success_criteria':'A newly agreed kind of output.'})
        release.set();s=self.wait_for(self.done)
        self.assertNotEqual(s['outcomes']['capture']['status'],'complete');self.assertIn('outcome_delivery_error',s['jobs'][0])
        self.assertTrue((self.project/'artifacts/webui/reports'/(s['jobs'][0]['id']+'.json')).exists())

    def test_native_schema_retains_all_v1_delivery_fields_and_adds_owner_contract(self):
        p=schema('designing')['properties']
        for key in ('requirements','requirement_reviews','framework_proposals','external_updates','method_observations','method_revisions','artifact_descriptions','sketchbook_notes','outcome_update','information_reviews','coordination_issue'):
            self.assertIn(key,p)
        self.assertEqual(p['assignments']['maxItems'],0)
        self.assertEqual(schema('orchestrator')['properties']['coordination_plans']['minItems'],0)

    def test_owner_refreshes_its_existing_request_with_remaining_instructions(self):
        self.owner()
        self.workspace.mutate('lamp',lambda s:request(s,{'authority_area':'personal_preference','headline':'Saved sample','summary':'Provide a saved sample.','detail':'A precise unavailable report is also useful.','options':[],'outcome_key':'capture'},'designing'))
        r=self.runtime(lambda s,j,e,stop:report());d=self.workspace.snapshot('lamp')['decisions'][0]
        r.pause_project('lamp')
        r.answer_decisions('lamp',[{'id':d['id'],'revision':1,'answer':'Sample A saved; dimensions missing.'}],'answer')
        d=self.workspace.snapshot('lamp')['decisions'][0]
        update={'authority_area':'personal_preference','id':d['id'],'expected_revision':1,'expected_response_at':d['answered_at'],'action':'refresh',
            'reason':'The sample is received; only its dimensions remain missing.','headline':'Provide the sample dimensions',
            'summary':'Share the existing dimensions, or a precise unavailable report.','detail':'Keep the saved sample. Do not repeat the capture.',
            'timing':'now','when':'When you can inspect the saved sample.','options':[],'references':[]}
        r.provider=lambda s,j,e,stop:report(request_updates=[update]);r.resume_project('lamp')
        s=self.wait_for(self.done);self.assertEqual(len(s['decisions']),1)
        d=s['decisions'][0];self.assertEqual(d['request_revision'],2);self.assertEqual(len(d['responses']),1)
        self.assertEqual(d['status'],'pending')

    def test_task_deadline_preserves_outputs_and_notifies_coordination(self):
        self.owner()
        class Provider:
            timeout=.1
            def __call__(this,s,j,emit,stop):
                (Path(j['writable_directory'])/'checkpoint.txt').write_text('Saved useful progress')
                stop.wait(3);raise InterruptedError('Stopped')
        r=self.runtime(Provider());self.submit(r,'capture');s=self.wait_for(lambda s:len(s['jobs'])==2 and self.done(s))
        self.assertEqual(s['jobs'][0]['status'],'failed');self.assertTrue(s['jobs'][0]['hard_limit_reached'])
        self.assertEqual(len(s['jobs']),2);self.assertTrue((self.project/'artifacts/outcomes/capture/checkpoint.txt').is_file())

    def test_provider_keeps_full_framework_context_and_narrow_writable_roots(self):
        from test_web import AgentAccessTests
        self.owner();s=self.workspace.snapshot('lamp');cwd=self.project/'artifacts/outcomes/capture';cwd.mkdir(parents=True)
        from capability_fixture import with_catalog
        client=with_catalog(AgentAccessTests.fake_client(self),'fabsync_web','fabsync_blender','fabsync_bambu','fabsync_knowledge','fabsync_resources','workshop')
        original_request=client.request
        def request(method,params,**kwargs):
            if method=='plugin/list':
                client.calls.append((method,params))
                return {'marketplaces':[{'plugins':[{'id':'fixture-remote@catalog','installed':True,'enabled':True}]}]}
            return original_request(method,params,**kwargs)
        client.request=request
        phases=[]
        CodexProvider(self.repo)._turn(client,s,{'id':'scoped','channel':'owner','role':'manager','prompt':'Build and check this output.',
            'outcome_key':'capture','v3':True,'writable_directory':str(cwd),'task_time_limit':30},lambda k,d:phases.append((k,d)),threading.Event())
        calls=dict(client.calls);turn=calls['turn/start'];context=json.loads(turn['input'][0]['text'])
        self.assertEqual(turn['sandboxPolicy']['writableRoots'],[str(cwd)]);self.assertEqual(turn['cwd'],str(cwd))
        self.assertEqual(context['framework']['content']['goals'][0]['requirement_ids'],s['framework']['content']['goals'][0]['requirement_ids'])
        self.assertEqual(context['outcomes'][0]['key'],'capture');self.assertEqual(context['requirements'][0]['id'],s['requirements'][0]['id'])
        self.assertFalse(calls['thread/start']['ephemeral']);self.assertTrue(calls['thread/start']['config']['agents.enabled'])
        self.assertIn(('phase',{'thread_id':'fixture-thread'}),phases)
        self.assertIs(calls['thread/start']['config']['plugins.fixture-remote@catalog.enabled'],False)

    def test_orchestrator_establishes_and_assigns_an_outcome_without_a_category_handoff(self):
        s=self.workspace.snapshot('lamp');rid=s['requirements'][0]['id'];calls=[]
        def provider(s,j,emit,stop):
            calls.append(j['channel'])
            if j['channel']=='orchestrator' and j['trigger']!='owner_returns':
                return report(coordination_plans=[{'expected_revision':0,'summary':'Deliver the agreed sample.','prerequisites':[],
                    'workstreams':[{'key':'sample','title':'A usable sample','reason':'Needed for the agreed result.','next_step':'Build and inspect it.',
                        'status':'ready','prerequisite_keys':[],'owner':'Sample owner','success_criteria':'A saved sample and its check.',
                        'goal_ids':['g1'],'requirement_ids':[rid],'tags':['Design','Software'],'work_kind':'delivery','expected_scope_revision':0}]}],
                    assignments=[{'workstream_keys':['sample'],'expected_scope_revision':1,'task':'Investigate, implement and check the sample.',
                        'model':'specific-model','model_reason':'Suitable for bounded implementation.'}])
            return report()
        r=self.runtime(provider);r.submit('lamp','orchestrator','Find the missing useful outcome and deliver it.')
        s=self.wait_for(lambda s:len(s['jobs'])==2 and self.done(s))
        self.assertEqual(s['outcomes']['sample']['status'],'complete')
        self.assertEqual(s['jobs'][1]['model'],'specific-model');self.assertEqual(len(s['outcome_outbox']),1)
        self.assertFalse(s['jobs'][0]['review_pending']);self.assertNotEqual(s['project_status']['state'],'coordination_needed')


    def test_stop_cancels_undelivered_followups_without_erasing_answers(self):
        self.owner();self.workspace.mutate('lamp',lambda s:stage(s,'A saved follow-up.',outcome_key='capture'))
        r=self.runtime(lambda *args:report());r.stop_project('lamp');r.recover()
        s=self.workspace.snapshot('lamp');self.assertEqual(s['jobs'],[])
        self.assertEqual(s['outcome_outbox'][0]['status'],'cancelled')

    def revised_assignment(self, expected):
        o=self.owner();calls=[]
        def provider(s,j,emit,stop):
            calls.append(j['channel'])
            if j['channel']!='orchestrator':return report()
            return report(coordination_plans=[{'expected_revision':0,'summary':'Refine and assign the existing outcome.',
                'prerequisites':[],'workstreams':[{'key':o['key'],'title':o['title'],'reason':o['purpose'],
                    'next_step':'Inspect the revised result.','status':'ready',
                    'prerequisite_keys':[],'owner':'Revised owner','success_criteria':'A revised, inspectable sample.',
                    'goal_ids':o['goal_ids'],'requirement_ids':o['requirement_ids'],'tags':o['tags'],
                    'work_kind':o['work_kind'],'expected_scope_revision':1}]}],
                assignments=[{'workstream_keys':[o['key']],
                    'expected_scope_revision':expected,'task':'Produce the revised sample.',
                    'model':'specific-model','model_reason':'Bounded sample work.'}])
        r=self.runtime(provider);r.submit('lamp','orchestrator','Refine and assign the sample.')
        return calls

    def test_routine_plan_cannot_rewrite_assigned_goal_and_dispatch_new_scope(self):
        calls=self.revised_assignment(1)
        s=self.wait_for(self.done)
        self.assertEqual(s['jobs'][0]['status'],'failed')
        self.assertIn('boundary is stable',s['jobs'][0]['error'])
        self.assertEqual(s['outcomes']['capture']['scope_revision'],1)
        self.assertEqual(s['outcomes']['capture']['owner'],'capture owner')
        self.assertEqual(len(calls),1)

    def test_same_report_plan_does_not_authorize_an_unrelated_stale_assignment(self):
        calls=self.revised_assignment(0)
        s=self.wait_for(self.done)
        self.assertEqual(s['jobs'][0]['status'],'failed')
        self.assertEqual(s['outcomes']['capture']['scope_revision'],1)
        self.assertFalse(s.get('coordination_plan'))
        self.assertEqual(len(calls),1)

    def test_bounded_exploration_can_clarify_the_initial_framework(self):
        def reset(s):s['framework'].update(revision=0,aligned_revision=None,history=[])
        self.workspace.mutate('lamp',reset);o=self.owner('question',work_kind='exploration',requirement_ids=[])
        r=self.runtime(lambda *args:report());self.submit(r,o['key'],'Resolve one named scope question and save the finding.');s=self.wait_for(self.done)
        self.assertEqual(s['jobs'][0]['status'],'complete')
        self.assertEqual(s['framework']['revision'],0);self.assertEqual(s['requirements'][0]['status'],'accepted')

    def test_existing_requirement_review_workflow_uses_the_v2_contract_and_scope(self):
        s=self.workspace.snapshot('lamp');rid=s['requirements'][0]['id'];seen=[]
        def provider(s,j,emit,stop):seen.append(j);return report()
        r=self.runtime(provider)
        r.review_requirement('lamp',{'id':rid,'choice':'needs_review','expected_status':'accepted','expected_readiness_at':'',
            'request_id':'scope-review','note':'Clarify the quality criterion.',
            'expected_content_token':__import__('fab_sync.web.requirement_amendments',fromlist=['token']).token(s['requirements'][0])})
        self.wait_for(self.done)
        self.assertTrue(seen[0]['v3'])
        self.assertEqual(seen[0]['writable_directory'],str(self.project/'artifacts/coordination'))
        self.assertEqual(self.workspace.snapshot('lamp')['requirements'][0]['status'],'needs_review')


class OutcomeHTTPTests(WebFixture):
    def setUp(self):
        super().setUp();(self.repo/'state/v3.json').write_text('{}');self.workspace=Workspace(self.repo)
        def baseline(s):aligned_fixture(s);s['requirements'][0]['status']='accepted'
        self.workspace.mutate('lamp',baseline)
        runtime=OutcomeRuntime(self.workspace,lambda *args:report());self.addCleanup(runtime.close)
        self.server=WebServer(('127.0.0.1',0),self.workspace,runtime)
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.addCleanup(self.server.server_close);self.addCleanup(self.server.shutdown)
        self.base='http://127.0.0.1:'+str(self.server.server_address[1])

    def call(self,path,data=None,token=True):
        headers={'Content-Type':'application/json'}
        if token:headers['X-FabSync-Token']=self.server.token
        with urlopen(Request(self.base+path,data=json.dumps(data).encode() if data is not None else None,headers=headers),timeout=3) as r:return r.status,json.load(r)

    def test_http_preserves_features_and_runs_an_owned_outcome(self):
        _,bootstrap=self.call('/api/bootstrap');self.assertEqual(bootstrap['execution_model'],'outcomes')
        for feature in ('project_framework','external_records','project_documents','native_knowledge'):self.assertTrue(bootstrap['features'][feature])
        for feature in ('human_learning','method_revisions','method_workshop'):self.assertFalse(bootstrap['features'][feature])
        s=self.workspace.snapshot('lamp')
        status,_=self.call('/api/projects/lamp/actions',{'action':'outcome.create','key':'http-check','title':'Useful result',
            'purpose':'A complete outcome.','success_criteria':'A declared useful check.','owner':'HTTP outcome owner','goal_ids':['g1'],
            'requirement_ids':[s['requirements'][0]['id']]})
        self.assertEqual(status,200)
        status,_=self.call('/api/projects/lamp/chat',{'outcome_key':'http-check','message':'Complete the useful result.'})
        self.assertEqual(status,202)
        s=self.wait_for(lambda s:len(s['jobs'])==1 and all(j['status']=='complete' for j in s['jobs']))
        self.assertEqual(s['outcomes']['http-check']['status'],'complete')
        self.assertEqual(s['framework']['content']['goals'][0]['validation'],'Human review in the intended room.')


    def test_http_new_assets_are_served_and_writes_keep_origin_protection(self):
        for path in ('/outcomes.js','/outcomes.css','/framework.js','/learning.js','/external.js'):
            with urlopen(self.base+path,timeout=3) as response:self.assertEqual(response.status,200)
        with self.assertRaises(HTTPError) as denied:self.call('/api/projects/lamp/actions',{'action':'outcome.create','title':'Unsafe'},token=False)
        self.assertEqual(denied.exception.code,403)


    def test_human_goal_amendment_uses_exact_origin_protected_decision(self):
        from fab_sync.web.ownership import propose
        s=self.workspace.snapshot('lamp');rid=s['requirements'][0]['id']
        self.workspace.action('lamp','outcome.create',{'key':'human-goal','title':'Human assigned result',
            'purpose':'Deliver the requested result.','success_criteria':'The original criterion.','owner':'Owner',
            'goal_ids':['g1'],'requirement_ids':[rid]})
        path=self.project/'artifacts/amendment-proof.txt';path.parent.mkdir(exist_ok=True);path.write_text('Executed alternatives and measured limits.')
        p=self.workspace.mutate('lamp',lambda s:propose(s,{'outcome_key':'human-goal','expected_scope_revision':1,
            'options_exhausted':True,'reason':'The evidence supports infeasibility within the assigned limit.',
            'alternatives':[{'option':'Original approach','conclusion':'The observed limit prevents the target.',
                'references':[{'kind':'artifact','target':'artifacts/amendment-proof.txt','label':'Executed alternatives'}]}],
            'changes':{'success_criteria':'The proposed supported criterion.'}},
            {'id':'owner-report','outcome_key':'human-goal'},self.project))
        data={'action':'outcome.amendment.review','id':p['id'],'expected_scope_revision':1,'decision':'accept','reason':'I accept the reviewed proposal.'}
        with self.assertRaises(HTTPError) as denied:self.call('/api/projects/lamp/actions',data,token=False)
        self.assertEqual(denied.exception.code,403)
        with self.assertRaises(HTTPError) as stale:self.call('/api/projects/lamp/actions',{**data,'expected_scope_revision':0})
        self.assertEqual(stale.exception.code,400)
        status,_=self.call('/api/projects/lamp/actions',data);self.assertEqual(status,200)
        s=self.workspace.snapshot('lamp');self.assertEqual(s['outcomes']['human-goal']['scope_revision'],2)
        self.assertEqual(s['outcomes']['human-goal']['assigner'],'human')
        self.assertEqual(s['decisions'][0]['request_state'],'resolved')


if __name__=='__main__':unittest.main()
