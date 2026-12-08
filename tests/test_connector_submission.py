"""No production sends: fixtures exercise actual sender + HTTP registration and guards."""
from copy import deepcopy
from datetime import datetime,timezone,timedelta
import hashlib
import json
from pathlib import Path
import shutil
import threading
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from urllib.request import Request,urlopen

import test_booth6_platform_handoffs as fixtures
CONTEXT,PROJECT=fixtures.CONTEXT,fixtures.PROJECT
from fab_sync.web import platform_handoffs as ph,connector_submission as sub,communications
from fab_sync.web.server import WebServer
from fab_sync import connector_sender
from fab_sync.connector_mcp import SUBMIT_SCHEMA,connector_tools,invoke


@unittest.skipUnless((CONTEXT/'project.json').is_file() and PROJECT.is_dir(),'Immutable Booth 6 snapshot required')
class SubmissionTests(unittest.TestCase):
    def setUp(self):
        fixtures.ConnectorTests.setUp(self)
        # The registered helper retains its real project-name/layout invariant.
        root=self.project;new=root/ph.SLUG;new.mkdir();shutil.move(str(root/'artifacts'),new/'artifacts')
        self.project=new;self.work=new/'artifacts/coordination';self.connector=new/ph.CONNECTOR
        original=next(j for j in self.s['jobs'] if j['id']==ph.NATIVE_ACCOUNT)
        actor=deepcopy(original);actor.update(id='native-active-fixture',status='running',
            budget_used=300.413389,started_at=(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat(),
            effort_account_revision=1,writable_directory=str(self.work),session_id=original.get('thread_id') or original.get('session_id'))
        actor.pop('finished_at',None);actor.pop('execution_unsettled',None)
        self.s['jobs'].append(actor);self.actor=actor;self.s['outcomes'][ph.NATIVE_KEY].update(status='active',prerequisite_keys=[],session_id=actor['session_id'])
        self.s['project_control']={'last_action':'resume'};self.s.pop('communication_control',None)
        self.data.update(actor_task_id=actor['id']);self.s.get('external_owner_jobs',{}).pop(ph.REMOTE_TASK,None)
        self.runtime=SimpleNamespace(lock=threading.RLock(),provider=SimpleNamespace(binary='fixture'),max_sessions=1,max_project_sessions=1)
        outer=self
        class Workspace:
            v2=True
            def snapshot(self,slug):return deepcopy(outer.s)
            def location(self,slug):return outer.project
            def projects(self):return []
            def mutate(self,slug,fn):
                candidate=deepcopy(outer.s);result=fn(candidate);outer.s.clear();outer.s.update(candidate);return result
        self.runtime.workspace=Workspace();self.runtime.work_pool=lambda:{'running':[],'queued':[]}
        def external(slug,data):
            with self.runtime.lock:return self.runtime.workspace.mutate(slug,lambda s:communications.external_assignment(s,data,self.project))
        self.runtime.external_owner_event=external

    def packet(self,**changes):
        prepared=ph.connector_request(self.s,self.data,self.project)
        return {**self.data,'operation':'submit','expected_submission_sha256':prepared['submission_sha256'],
                'integration_reserve_seconds':100,'dry_run':False,**changes}

    def call(self,data=None,sender=None):return sub.request(self.runtime,ph.SLUG,data or self.packet(),sender=sender)

    def fake_sender(self,project,payload):
        # Use the same existing registration contract without any remote mailbox.
        refs=[{'kind':'artifact','target':a['path'],'label':Path(a['path']).name} for a in payload['attachments']]
        body={'operation':'assign','task_id':ph.REMOTE_TASK,'owner':'booth6-mac/operations','outcome_key':ph.NATIVE_KEY,
            'expected_scope_revision':1,'instructions':payload['message'],'effort_limit_seconds':payload['effort_seconds'],
            'references':refs,'connector_submission_id':payload['submission_id']}
        record=self.runtime.external_owner_event(ph.SLUG,body)
        return {'task_id':ph.REMOTE_TASK,'assignment_token':record['assignment_token'],'mailbox_status':'pending'}

    def test_preflight_has_no_reservation_envelope_sender_or_grant_change(self):
        before=deepcopy(self.s)
        with patch('subprocess.run',side_effect=AssertionError('No sender in preflight')):
            result=self.call(self.packet(dry_run=True))
        self.assertTrue(result['eligible']);self.assertFalse(result['sender_invoked']);self.assertEqual(self.s,before)

    def test_pin_stable_while_elapsed_is_checked_at_submission(self):
        first=self.packet();actor=next(j for j in self.s['jobs'] if j['id']==self.actor['id'])
        actor['started_at']=(datetime.now(timezone.utc)-timedelta(seconds=2)).isoformat()
        self.assertEqual(first['expected_submission_sha256'],self.packet()['expected_submission_sha256'])
        actor['started_at']=(datetime.now(timezone.utc)-timedelta(seconds=500)).isoformat()
        with self.assertRaisesRegex(ValueError,'allowance|reserve'):self.call(first,self.fake_sender)
        self.assertNotIn('connector_submissions',self.s)

    def test_positive_submission_preserves_funding_and_original_owner(self):
        before=deepcopy(self.s);result=self.call(sender=self.fake_sender)
        self.assertEqual(result['state'],'mailbox_accepted');self.assertTrue(result['registered'])
        self.assertFalse(result['transmitted']);self.assertFalse(result['execution_confirmed'])
        self.assertEqual(self.s['effort_accounts'],before['effort_accounts']);self.assertEqual(self.s['jobs'],before['jobs'])
        self.assertEqual(self.s['outcomes'],before['outcomes']);self.assertEqual(len(self.s['external_owner_jobs']),1)

    def test_repeated_and_concurrent_requests_never_call_sender_twice(self):
        body=self.packet();entered=threading.Event();release=threading.Event();calls=[];results=[]
        def sender(project,payload):
            calls.append(payload);entered.set();self.assertTrue(release.wait(3));return self.fake_sender(project,payload)
        thread=threading.Thread(target=lambda:results.append(self.call(body,sender)));thread.start()
        try:
            self.assertTrue(entered.wait(3));second=self.call(body,lambda *a:self.fail('Duplicate sender'))
            self.assertEqual(second['state'],'submitting');self.assertFalse(second['sender_invoked'])
        finally:release.set();thread.join(3)
        third=self.call(body,lambda *a:self.fail('Repeated sender'));self.assertEqual(third['id'],results[0]['id']);self.assertEqual(len(calls),1)
        with self.assertRaisesRegex(ValueError,'different submission'):self.call({**body,'integration_reserve_seconds':101},sender)

    def test_timeout_after_registration_is_unknown_and_never_retried(self):
        body=self.packet()
        def sender(project,payload):self.fake_sender(project,payload);raise TimeoutError('Lost return')
        first=self.call(body,sender);self.assertEqual(first['state'],'unknown');self.assertTrue(first['registered'])
        second=self.call(body,lambda *a:self.fail('Uncertain work must never resend'));self.assertEqual(first['id'],second['id'])
        self.assertEqual(len(self.s['external_owner_jobs']),1)

    def test_malformed_or_failed_sender_return_is_uncertain(self):
        result=self.call(sender=lambda *a:{'task_id':ph.REMOTE_TASK,'assignment_token':'wrong','mailbox_status':'pending'})
        self.assertEqual(result['state'],'unknown');self.assertFalse(result['registered'])

    def test_orchestrator_can_preflight_but_never_submit(self):
        actor=next(j for j in reversed(self.s['jobs']) if j['channel']=='orchestrator' and j['status']=='running')
        actor['writable_directory']=str(self.work);self.s['jobs'].pop();self.data['actor_task_id']=actor['id']
        body=self.packet(dry_run=True);result=self.call(body);self.assertFalse(result['eligible'])
        with self.assertRaisesRegex(ValueError,'current native owner'):self.call({**body,'dry_run':False},self.fake_sender)

    def test_deferral_pause_scope_session_and_reserve_guards(self):
        body=self.packet();original=deepcopy(self.s)
        mutations=[lambda s:s['outcomes'][ph.NATIVE_KEY].update(status='deferred'),
            lambda s:s.update(project_control={'last_action':'pause'}),
            lambda s:s['framework'].update(revision=999),
            lambda s:s['outcomes'][ph.NATIVE_KEY].update(session_id='replacement'),
            lambda s:s['outcomes'][ph.NATIVE_KEY].update(constraints='Changed'),
            lambda s:s['effort_accounts'][ph.NATIVE_ACCOUNT].update(revision=2)]
        for mutate in mutations:
            self.s.clear();self.s.update(deepcopy(original));mutate(self.s)
            with self.subTest(mutate=mutate),self.assertRaises(ValueError):self.call(body,self.fake_sender)
            self.assertNotIn('connector_submissions',self.s)
        self.s.clear();self.s.update(original)
        for reserve in (0,-1,True,900):
            with self.subTest(reserve=reserve),self.assertRaises(ValueError):self.call({**body,'integration_reserve_seconds':reserve},self.fake_sender)

    def test_activity_dependency_cannot_be_bypassed(self):
        body=self.packet()
        for dependency in self.s.get('delegation_plan',{}).get('dependencies',{}).values():
            if dependency['consumer']==ph.NATIVE_KEY:
                dependency['status']='open'
        with self.assertRaisesRegex(ValueError,'input contract'):self.call(body,self.fake_sender)
        self.assertNotIn('connector_submissions',self.s)

    def test_source_pin_changes_and_existing_receipts_fail_before_reservation(self):
        body=self.packet();path=self.work/'instructions.txt';prior=path.read_bytes();path.write_text('Different instructions')
        with self.assertRaisesRegex(ValueError,'changed'):self.call(body,self.fake_sender)
        path.write_bytes(prior)
        (self.connector/'status.json').write_text(json.dumps({**self.projection,'tasks':[{'id':ph.REMOTE_TASK,'status':'queued'}]}))
        with self.assertRaisesRegex(ValueError,'Reconcile'):self.call(body,self.fake_sender)
        self.assertNotIn('connector_submissions',self.s)

    def test_callback_rechecks_owner_still_active_before_registration(self):
        def sender(project,payload):
            self.s['outcomes'][ph.NATIVE_KEY]['status']='deferred';return self.fake_sender(project,payload)
        result=self.call(sender=sender);self.assertEqual(result['state'],'unknown');self.assertFalse(result['registered'])
        self.assertNotIn(ph.REMOTE_TASK,self.s.get('external_owner_jobs',{}))

    def test_direct_registration_cannot_bypass_submission_intent(self):
        with self.assertRaisesRegex(ValueError,'owner-bound'):
            communications.external_assignment(self.s,{'task_id':ph.REMOTE_TASK},self.project)

    def test_real_http_route_and_registered_sender_callback_without_deadlock(self):
        server=WebServer(('127.0.0.1',0),self.runtime.workspace,self.runtime)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        endpoint='http://127.0.0.1:'+str(server.server_address[1])
        original_loader=connector_sender._registered
        def load(project):
            ns=original_loader(project);ns['API']=endpoint;return ns
        # HTTP -> production handler -> sender implementation -> HTTP callback.
        # Only a disposable helper-owned mailbox is opened. No live project/API.
        def sender(project,payload):
            with patch.object(connector_sender,'_registered',side_effect=load):return connector_sender.run(project,payload)
        ns=load(self.project);db=ns['connect']()
        try:ns['sync'](db,{'host':self.projection['hosts'][0],'receipts':[],'events':[]})
        finally:db.close()
        request=Request(endpoint+'/api/projects/'+ph.SLUG+'/platform/connector',
            data=json.dumps(self.packet()).encode(),headers={'Content-Type':'application/json','X-FabSync-Token':server.token})
        with patch.object(sub,'send',side_effect=sender):
            with urlopen(request,timeout=8) as response:result=json.load(response)
        self.assertEqual(result['state'],'mailbox_accepted');self.assertFalse(result['execution_confirmed'])
        self.assertTrue((self.connector/'.state/mailbox.sqlite3').is_file())
        projection=json.loads((self.connector/'status.json').read_text())
        self.assertEqual(projection['tasks'][0]['id'],ph.REMOTE_TASK);self.assertEqual(projection['tasks'][0]['status'],'pending')
        self.assertEqual(len(self.s['external_owner_jobs']),1)

    def test_verified_helper_bytes_and_attachment_pins_are_enforced(self):
        (self.connector/'remote_inbox.py').write_text('raise SystemExit("untrusted")')
        with self.assertRaisesRegex(ValueError,'sender bytes'):connector_sender._registered(self.project)

    def test_remote_reservation_carries_once_and_preserves_overlap(self):
        result=self.call(sender=self.fake_sender);record=self.s['connector_submissions'][ph.REMOTE_TASK]
        prior=self.s['jobs'][-1];moment=datetime.now(timezone.utc)
        prior.update(status='complete',started_at=(moment-timedelta(seconds=20)).isoformat(),finished_at=moment.isoformat())
        record['created_at']=prior['started_at']
        child={'budget_used':320.413389}
        from fab_sync.web import effort
        self.assertTrue(effort.carry(self.s,child,prior))
        self.assertEqual(child['connector_reserved_seconds_carried'],1030)
        self.assertAlmostEqual(child['budget_used'],1350.413389)
        self.assertAlmostEqual(child['effort_limit_seconds']-child['budget_used'],329.586611)
        # Another ended continuation retains the reservation; it cannot be charged
        # again or refunded merely because the earlier owner session ended.
        child.update(id='next',outcome_key=ph.NATIVE_KEY,status='complete',started_at=moment.isoformat(),finished_at=moment.isoformat())
        self.s['jobs'].append(child);later={'budget_used':child['budget_used']}
        effort.carry(self.s,later,child)
        self.assertEqual(later['budget_used'],child['budget_used'])
        self.assertEqual(later['connector_reservations_charged'],[result['id']])
        self.assertEqual(self.s['effort_accounts'][ph.NATIVE_ACCOUNT]['authorized_total_seconds'],1680)

    def test_sender_rejects_attachment_changes_before_registration(self):
        prepared=ph.connector_request(self.s,self.data,self.project)
        payload={'submission_id':'fixture','message':'Pinned software-only fixture.',
                 'attachments':prepared['preparation']['attachments'],'effort_seconds':1050}
        ns=connector_sender._registered(self.project);ns['project_control']=lambda:'pause'
        db=ns['connect']()
        try:ns['sync'](db,{'host':self.projection['hosts'][0],'receipts':[],'events':[]})
        finally:db.close()
        (self.work/'proof.txt').write_text('Changed after preparation')
        with patch.object(connector_sender,'_registered',return_value=ns):
            with self.assertRaisesRegex(ValueError,'Attachment changed'):connector_sender.run(self.project,payload)
        self.assertNotIn(ph.REMOTE_TASK,self.s.get('external_owner_jobs',{}))

    def test_route_readiness_has_no_state_effect_or_dispatch(self):
        before=deepcopy(self.s);result=sub.route(self.s,self.project)
        self.assertEqual(result['tool'],'fabsync_connector.submit_dispatch');self.assertFalse(result['registered']);self.assertEqual(self.s,before)


class SubmissionSchemaTests(unittest.TestCase):
    def test_only_bound_submit_parameters_and_explicit_dry_run(self):
        tools=connector_tools('bound',ph.SLUG,caller=lambda *a:a)
        submit=next(t for t in tools if t.name=='submit_dispatch')
        self.assertEqual(submit.input_schema,SUBMIT_SCHEMA)
        self.assertNotIn('actor_task_id',SUBMIT_SCHEMA['properties']);self.assertNotIn('command',SUBMIT_SCHEMA['properties'])
        self.assertIn('dry_run',SUBMIT_SCHEMA['required']);self.assertIn('integration_reserve_seconds',SUBMIT_SCHEMA['required'])
        self.assertEqual(submit.handler({'fixture':True}),('bound',ph.SLUG,'submit',{'fixture':True}))
        with self.assertRaises(ValueError):invoke('bound',ph.SLUG,'submit',{})
