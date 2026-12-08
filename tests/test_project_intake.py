"""Ordinary intake and reported runtime evidence never acquire native sessions."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
import json
import threading
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from unittest.mock import patch

from test_web import WebFixture
import test_web
from framework_fixture import aligned_fixture
from fab_sync.web.workspace import Workspace,now
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web.server import WebServer
from fab_sync.web import requests,runtime_wait
from fab_sync.web.agents import CodexProvider
from fab_sync import intake_mcp


class ProjectIntakeTests(WebFixture):
    def setUp(self):
        super().setUp();(self.repo/'state/v3.json').write_text('{}');self.workspace=Workspace(self.repo)
        self.workspace.mutate('lamp',lambda s:aligned_fixture(s))
        self.runtime=OutcomeRuntime(self.workspace,lambda *a:self.fail('Fixture must not execute a model.'))
        self.addCleanup(self.runtime.close);self.runtime.pause_project('lamp')

    def state(self):return self.workspace.snapshot('lamp')

    def waiting(self):
        def seed(s):
            s['project_control']={'last_action':'message','at':now()}
            s['orchestrator_session_id']='existing-session'
            s['jobs'].extend([
                {'id':'previous','channel':'orchestrator','session_id':'existing-session','status':'complete',
                 'started_at':'2026-10-30T00:00:00+00:00','finished_at':'2026-10-30T00:05:00+00:00'},
                {'id':'first','channel':'orchestrator','session_id':'existing-session','status':'queued',
                 'created_at':'2026-10-31T00:00:00+00:00','runtime_wait':{'kind':'runtime_writer_busy',
                 'state':'attention','attempts':12,'total_attempts':12,'thread_id':'existing-session','retry_at':None}},
            ])
            q=requests.create(s,{'authority_area':'personal_preference','headline':'Session maintenance','summary':'Reconcile the holder.',
                'detail':'Preserve existing work.','options':[]},'orchestrator')
            s['jobs'][-1]['runtime_wait']['request_id']=q['id']
            s['communication_alerts']={'runtime-writer:first':{'id':'runtime-writer:first','request_id':q['id'],'status':'open'}}
            return deepcopy(s['jobs'][-1])
        first=self.workspace.mutate('lamp',seed);self.runtime._dispatch('lamp',first)

    def observation(self,identity='observation'):
        return {'id':identity,'task_id':'first','expected_session_id':'existing-session',
            'source':'Administrator report from supported Codex read_thread/wait_threads',
            'observed_at':now(),'status':'idle','latest_turn':{'id':'outside-turn','status':'completed',
            'started_at':'2026-10-30T01:00:00+00:00','completed_at':'2026-10-30T01:05:00+00:00'}}

    def test_message_receipt_is_atomic_idempotent_and_preserves_pause(self):
        data={'submission_id':'one-relay','message':'Use the accepted freestanding design.'}
        before=self.state();receipt=self.runtime.intake_message('lamp',data)
        self.assertEqual(receipt,self.runtime.intake_message('lamp',data))
        after=self.state();self.assertEqual(len(after['jobs']),1)
        self.assertEqual(after['project_control'],before['project_control'])
        self.assertEqual(after['jobs'][0]['status'],'held');self.assertNotIn('turn_started_at',after['jobs'][0])
        self.assertEqual(receipt['task_id'],after['jobs'][0]['id'])
        with self.assertRaisesRegex(ValueError,'different message'):
            self.runtime.intake_message('lamp',{**data,'message':'Changed instructions.'})
        self.assertEqual(len(self.state()['jobs']),1)

    def test_intake_does_not_restart_stopped_or_interrupted_coordination(self):
        for gate in ('stop','resume_required'):
            def seed(s):
                s['project_control']={'last_action':'stop' if gate=='stop' else 'message','at':now()}
                s['communication_control']={'resume_required':True,'at':now()}
            self.workspace.mutate('lamp',seed);before=self.state()
            receipt=self.runtime.intake_message('lamp',{'submission_id':gate,'message':'Preserve this input until coordination resumes.'})
            after=self.state();self.assertEqual(receipt['status'],'held')
            for field in ('project_control','communication_control'):self.assertEqual(after[field],before[field])

    def test_wait_predecessor_is_named_and_original_order_retained(self):
        self.waiting();receipt=self.runtime.intake_message('lamp',{'submission_id':'later','message':'Assess the saved answer.'})
        rows=self.runtime.work_pool()['queued'];second=next(r for r in rows if r['id']==receipt['task_id'])
        self.assertEqual(second['blocked_by_task_id'],'first');self.assertIn('Waiting behind task first',second['queue_reason'])
        self.assertEqual(self.runtime.work_pool()['running'],[])
        self.assertEqual(self.state()['communication_alerts']['runtime-writer:first']['status'],'open')

    def test_observation_reports_outside_turn_without_unlocking_or_applying_it(self):
        self.waiting();before=self.state();data=self.observation()
        record=self.runtime.record_runtime_observation('lamp',data)
        self.assertEqual(record,self.runtime.record_runtime_observation('lamp',data))
        after=self.state();job=after['jobs'][-1]
        self.assertEqual(record['turn_tracking'],'outside_recorded_application_execution')
        self.assertEqual(record['writer_holder'],'unknown');self.assertFalse(record['writer_release_verified'])
        self.assertFalse(record['execution_authority_granted'])
        self.assertEqual((job['status'],job['runtime_wait']['state'],job['runtime_wait']['attempts']),('queued','attention',12))
        self.assertIsNone(job['runtime_wait']['retry_at']);self.assertNotIn('turn_started_at',job)
        for field in ('project_control','decisions','effort_accounts','outcomes'):self.assertEqual(after.get(field),before.get(field))
        self.assertIn('Reported current conversation state: idle',self.runtime.work_pool()['queued'][0]['queue_reason'])
        with self.assertRaisesRegex(ValueError,'different evidence'):
            self.runtime.record_runtime_observation('lamp',{**data,'status':'notLoaded'})

    def test_old_observations_are_labeled_historical_and_cannot_override_newer_evidence(self):
        self.waiting();data=self.observation();self.runtime.record_runtime_observation('lamp',data)
        old={**data,'id':'older','observed_at':(datetime.now(timezone.utc)-timedelta(minutes=10)).isoformat()}
        self.runtime.record_runtime_observation('lamp',old)
        self.assertEqual(self.state()['jobs'][-1]['runtime_wait']['observation']['id'],data['id'])
        job=deepcopy(self.state()['jobs'][-1]);job['runtime_wait']['observation']['observed_at']=old['observed_at']
        self.assertFalse(runtime_wait.observation_view(job)['current'])
        self.assertIn('Previously reported',runtime_wait.reason(job))

    def test_observation_requires_existing_session_and_valid_source_times(self):
        self.waiting()
        for changes in ({'expected_session_id':'different'}, {'observed_at':'2026-10-31'},
                {'observed_at':(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()},
                {'status':'released'}, {'task_id':'unavailable'}, {'release':True}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                self.runtime.record_runtime_observation('lamp',{**self.observation(),**changes})
        self.assertNotIn('session_runtime_observations',self.state())

    def test_historical_missing_turn_id_does_not_falsely_establish_outside_execution(self):
        self.waiting();data=self.observation();data['latest_turn'].update(
            started_at='2026-10-30T00:01:00+00:00',completed_at='2026-10-30T00:04:00+00:00')
        record=self.runtime.record_runtime_observation('lamp',data)
        self.assertEqual(record['turn_tracking'],'unmatched_turn')

    def test_http_intake_guards_receipts_status_and_answer_gates(self):
        self.waiting();server=WebServer(('127.0.0.1',0),self.workspace,self.runtime)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        base='http://127.0.0.1:'+str(server.server_address[1])+'/api/projects/lamp'
        def post(route,data,token=server.token):
            return json.load(urlopen(Request(base+route,data=json.dumps(data).encode(),
                headers={'Content-Type':'application/json','X-FabSync-Token':token})))
        status=json.load(urlopen(base+'/intake'));self.assertEqual(status['execution_authority'],'FabSync application scheduler')
        self.assertFalse(status['native_execution_supported']);self.assertNotIn('token',status)
        data={'submission_id':'http-message','message':'Preserve the existing relay.'}
        with self.assertRaises(HTTPError) as caught:post('/intake/messages',data,token='')
        self.assertEqual(caught.exception.code,403)
        receipt=post('/intake/messages',data);self.assertEqual(receipt,post('/intake/messages',data))
        with self.assertRaises(HTTPError):post('/intake/messages',{**data,'release':True})
        q=self.workspace.mutate('lamp',lambda s:requests.create(s,{'authority_area':'personal_preference','headline':'Which tool?',
            'summary':'Record the factual answer.','detail':'No new operating authority.','options':[]},'orchestrator'))
        self.workspace.mutate('lamp',lambda s:s.update(communication_control={'resume_required':True,'at':now()}))
        before=self.state()
        answers={'submission_id':'http-answers','answers':[{'id':q['id'],'revision':1,'answer':'A soldering tool is available.'}]}
        result=post('/intake/answers',answers);self.assertEqual(result,post('/intake/answers',answers))
        self.assertEqual(self.state()['communication_control'],before['communication_control'])
        self.assertEqual(next(d for d in self.state()['decisions'] if d['id']==q['id'])['request_state'],'submitted')
        observation=post('/runtime-observations',self.observation())
        self.assertFalse(observation['writer_release_verified'])
        status=json.load(urlopen(base+'/intake'));self.assertEqual(status['session_waits'][0]['observation']['status'],'idle')

    def test_scoped_connector_has_no_native_or_maintenance_operations(self):
        calls=[]
        tools=intake_mcp.intake_tools('lamp',caller=lambda *args:calls.append(args) or {'saved':True})
        self.assertEqual({t.name for t in tools},{'project_status','submit_message','submit_answers'})
        self.assertTrue(tools[0].annotations['readOnlyHint'])
        for tool in tools:tool.handler({})
        self.assertTrue(all(call[0]=='lamp' for call in calls))
        for slug in ('../other','lamp/other','http://other'):
            with self.assertRaises(ValueError):intake_mcp.intake_tools(slug)

    def test_connector_invocation_reads_status_without_bootstrap_or_native_calls(self):
        class Response:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self,limit):return b'{"slug":"lamp"}'
        class Opener:
            def __init__(self):self.calls=[]
            def open(self,request,timeout):self.calls.append(request);return Response()
        opener=Opener();self.assertEqual(intake_mcp.invoke('lamp','project_status',{},opener=opener),{'slug':'lamp'})
        self.assertEqual(len(opener.calls),1);self.assertTrue(opener.calls[0].full_url.endswith('/lamp/intake'))
        self.assertTrue(opener.calls[0].full_url.startswith('http://127.0.0.1:8767/'))
        self.assertEqual(opener.calls[0].get_method(),'GET')
        with self.assertRaises(ValueError):intake_mcp.invoke('lamp','retry',{},opener=opener)


class RuntimeIdentityTests(WebFixture):
    def test_provider_retains_turn_identity_and_own_runtime_exit_evidence(self):
        client=test_web.AgentAccessTests.fake_client(self)
        from capability_fixture import with_catalog
        with_catalog(client,'fabsync_web','fabsync_knowledge','fabsync_resources','workshop',project_wait=True)
        class Process:
            pid=12345
            code=None
            def poll(self):return self.code
        request=client.request
        def fixture_request(method,params,**kwargs):
            if method=='plugin/list':return {'marketplaces':[]}
            return request(method,params,**kwargs)
        client.request=fixture_request
        client._process=Process()
        type(client).__enter__=lambda self:self
        def close(self,*args):self._process.code=0
        type(client).__exit__=close
        events=[]
        with patch('fab_sync.web.agents.CoordinationClient',return_value=client),patch('fab_sync.web.agents.GuideClient',return_value=client):
            CodexProvider(self.repo)(self.workspace.snapshot('lamp'),
                {'id':'identity-check','v3':True,'channel':'orchestrator','role':'orchestrator','prompt':'Return the bounded fixture result.'},
                lambda kind,data:events.append((kind,data)),threading.Event())
        phases=[data for kind,data in events if kind=='phase']
        instance=next(p['runtime_instance'] for p in phases if 'runtime_instance' in p)
        release=next(p['runtime_release'] for p in phases if 'runtime_release' in p)
        self.assertEqual(instance['pid'],12345);self.assertEqual(instance['id'],release['instance_id'])
        self.assertTrue(release['process_exit_confirmed'])
        self.assertEqual(next(p['codex_turn_id'] for p in phases if 'codex_turn_id' in p),'fixture-turn')
