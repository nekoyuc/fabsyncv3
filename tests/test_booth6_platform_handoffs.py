"""Snapshot/state-only maintenance tests. No live DB, model, device or sender."""
import copy
import io
import json
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from fab_sync.web import platform_handoffs as ph, effort, ownership
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web.server import Handler
from fab_sync.web.isolation import approved_tools, capability_overrides, validate_catalog
from fab_sync.connector_mcp import invoke, connector_tools, NoRedirect

CONTEXT = Path(os.environ.get('BOOTH6_CONTEXT', '/nonexistent'))
PROJECT = Path(os.environ.get('BOOTH6_PROJECT', '/nonexistent'))


def seed():
    state=json.loads((CONTEXT/'project.json').read_text())
    for n in ['framework','requirements','jobs','outcomes','decisions','coordination_plan','chats']:
        state[n]=json.loads((CONTEXT/(n+'.json')).read_text())
    funding=json.loads((CONTEXT/'effort_history.json').read_text())
    state['effort_accounts']=funding['accounts'];state['effort_requests']=funding['requests']
    state.setdefault('external_owner_jobs',{})
    state['delegation_plan']=json.loads((CONTEXT/'delegation.json').read_text())['plan']
    return state


def grant_data(state):
    q=next(d for d in state['decisions'] if d['id']==ph.APPROVAL_REQUEST)
    return {'task_id':ph.MOTION_TASK,'expected_scope_revision':1,'expected_framework_revision':4,
        'expected_consumed_seconds':2699.390527,'approval_request_id':ph.APPROVAL_REQUEST,
        'approval_response_id':ph.APPROVAL_RESPONSE,'expected_request_revision':q['request_revision'],
        'expected_latest_response_id':q['responses'][-1]['id']}


@unittest.skipUnless((CONTEXT/'project.json').is_file(), 'BOOTH6_CONTEXT immutable snapshot is required')
class LegacyFundingTests(unittest.TestCase):
    def setUp(self):self.s=seed();self.data=grant_data(self.s)

    def fund(self):return ph.reconcile_legacy_estimate(self.s,self.data)

    def test_exact_approval_preserves_history_owner_scope_and_no_dispatch(self):
        before=copy.deepcopy(self.s);record=self.fund()
        for k in ['jobs','outcomes','decisions','outcome_outbox']:
            self.assertEqual(self.s.get(k),before.get(k),k)
        self.assertEqual(record['consumed_seconds'],2699.390527)
        self.assertEqual(record['effective_remaining_seconds'],180)
        self.assertFalse(record['dispatch_created']);self.assertEqual(record['owner'],'Motion build-readiness owner')
        self.assertEqual(self.s['effort_accounts'][ph.MOTION_TASK]['policy']['estimate'],None)
        self.assertEqual(record['approval']['id'],ph.APPROVAL_RESPONSE)
        self.assertEqual(record['historical_requirement_tokens'],next(j for j in before['jobs'] if j['id']==ph.MOTION_TASK)['requirement_tokens'])

    def test_repeated_confirmations_do_not_add_another_grant(self):
        first=self.fund();n=len(self.s.get('activity',[]));self.assertEqual(self.fund(),first)
        self.assertEqual(n,len(self.s.get('activity',[])))
        self.assertEqual(len(self.s['legacy_estimate_funding']),1)
        self.assertEqual(self.s['effort_accounts'][ph.MOTION_TASK]['authorized_total_seconds'],2880)

    def test_plain_legacy_carry_is_unchanged_without_explicit_record(self):
        prior=next(j for j in self.s['jobs'] if j['id']==ph.MOTION_TASK)
        self.assertFalse(effort.carry(self.s,{},prior))

    def test_funding_survives_normal_workspace_transactions_without_duplicate_grant(self):
        from fab_sync.web.workspace import Workspace
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);project=Path(temp.name)
        workspace=object.__new__(Workspace)
        workspace.location=lambda slug:project
        workspace._initial=lambda slug,path:copy.deepcopy(self.s)
        first=workspace.mutate(ph.SLUG,lambda s:ph.reconcile_legacy_estimate(s,self.data))
        # Re-enter only via the normal Workspace API, never raw fixture SQL.
        again=workspace.mutate(ph.SLUG,lambda s:ph.reconcile_legacy_estimate(s,self.data))
        saved=workspace.mutate(ph.SLUG,lambda s:copy.deepcopy(s))
        self.assertEqual(first,again)
        self.assertEqual(saved['legacy_estimate_funding'][ph.MOTION_TASK],first)
        self.assertEqual(saved['effort_accounts'][ph.MOTION_TASK]['authorized_total_seconds'],2880)
        self.assertEqual(saved['jobs'],self.s['jobs'])

    def test_same_root_carry_enforces_180_not_180_point_609(self):
        self.fund();prior=next(j for j in self.s['jobs'] if j['id']==ph.MOTION_TASK)
        j={'budget_used':2699.390527,'turn_limit_seconds':900}
        self.assertTrue(effort.carry(self.s,j,prior));runtime=object.__new__(OutcomeRuntime);runtime.provider=SimpleNamespace(timeout=10800)
        self.assertEqual(j['turn_limit_seconds'],180)
        self.assertAlmostEqual(runtime._remaining_allowance(j),180)
        self.assertEqual(j['restricted_stage'],'estimate_only')

    def test_multiple_continuations_consume_one_cumulative_estimate_limit(self):
        self.fund();prior=next(j for j in self.s['jobs'] if j['id']==ph.MOTION_TASK)
        newer={'id':'continued-estimate','budget_used':2699.390527,'turn_limit_seconds':180}
        effort.carry(self.s,newer,prior)
        newer.update(status='complete',started_at='2026-10-30T22:00:00+00:00',finished_at='2026-10-30T22:01:00+00:00')
        self.s['jobs'].append(newer)
        with self.assertRaisesRegex(ValueError,'latest'):effort.carry(self.s,{},prior)
        next_job={'budget_used':2759.390527};effort.carry(self.s,next_job,newer)
        runtime=object.__new__(OutcomeRuntime);runtime.provider=SimpleNamespace(timeout=10800)
        self.assertAlmostEqual(runtime._remaining_allowance(next_job),120)
        next_job['budget_used']=2879.390527;self.assertAlmostEqual(runtime._remaining_allowance(next_job),0)

    def test_funding_guard_variants_reject_without_mutation(self):
        for field,value in [('task_id','other'),('expected_consumed_seconds',0),('expected_consumed_seconds',float('nan')),
            ('expected_consumed_seconds',True),('expected_request_revision',999),('expected_request_revision',True),
            ('expected_latest_response_id','newer'),('expected_scope_revision',2),('expected_framework_revision',5),('approval_response_id','approve')]:
            with self.subTest(field=field,value=value):
                s=copy.deepcopy(self.s);d={**self.data,field:value};before=copy.deepcopy(s)
                with self.assertRaises(ValueError):ph.reconcile_legacy_estimate(s,d)
                self.assertEqual(before,s)

    def test_running_unsettled_competing_scope_or_revoked_authority_reject(self):
        mutations=[lambda s:next(j for j in s['jobs'] if j['id']==ph.MOTION_TASK).update(status='running'),
            lambda s:next(j for j in s['jobs'] if j['id']==ph.MOTION_TASK).update(execution_unsettled=True),
            lambda s:s['jobs'].append({'id':'later','outcome_key':ph.MOTION_KEY,'status':'complete'}),
            lambda s:s['outcomes'][ph.MOTION_KEY].update(owner='Replacement'),
            lambda s:s['outcomes'][ph.MOTION_KEY].update(session_id='another-session'),
            lambda s:next(d for d in s['decisions'] if d['id']==ph.APPROVAL_REQUEST)['responses'][-1].update(answer='stop'),
            lambda s:next(d for d in s['decisions'] if d['id']==ph.APPROVAL_REQUEST).update(request_state='withdrawn')]
        for mutate in mutations:
            s=copy.deepcopy(self.s);mutate(s);before=copy.deepcopy(s)
            with self.assertRaises(ValueError):ph.reconcile_legacy_estimate(s,self.data)
            self.assertEqual(s,before)

    def test_new_extension_is_not_an_implementation_revision_envelope(self):
        self.fund();prior=next(j for j in self.s['jobs'] if j['id']==ph.MOTION_TASK)
        j={'id':'estimate-ended','outcome_key':ph.MOTION_KEY,'budget_used':2699.390527,
           'started_at':'2026-10-30T22:00:00+00:00','finished_at':'2026-10-30T22:01:00+00:00','status':'complete'}
        effort.carry(self.s,j,prior);self.s['jobs'].append(j)
        with self.assertRaisesRegex(ValueError,'ceiling'):
            effort.review(self.s,{'effort_revisions':[{'task_id':j['id'],'expected_revision':1,'authorized_total_seconds':3000}]},
                {'id':'reviewer','channel':'orchestrator'},PROJECT)

    def test_held_runtime_continuation_has_same_owner_session_and_estimate_instructions(self):
        self.fund();temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);project=Path(temp.name)
        s=self.s;s['project_control']={'last_action':'pause'}
        # Resolve only fixture tracking gates; no live record is changed.
        s['outcomes'][ph.MOTION_KEY]['prerequisite_keys']=[]
        s['outcomes'][ph.MOTION_KEY]['status']='ready'
        class MemoryWorkspace:
            def location(self,slug):return project
            def mutate(self,slug,fn):return fn(s)
        runtime=object.__new__(OutcomeRuntime);runtime.workspace=MemoryWorkspace();runtime.lock=threading.RLock();runtime.closed=False
        runtime.provider=SimpleNamespace(timeout=10800);runtime.communication_projects=set()
        runtime._enqueue_job=lambda state,job:job
        runtime._dispatch=lambda *args:self.fail('No fixture dispatch permitted')
        j=runtime.submit(ph.SLUG,'owner','Return the estimate.',outcome_key=ph.MOTION_KEY,
            budget_from_task_id=ph.MOTION_TASK,effort_limit_seconds=180)
        self.assertEqual(j['status'],'held');self.assertEqual(j['owner_label'],'Motion build-readiness owner')
        self.assertEqual(s['outcomes'][ph.MOTION_KEY]['session_id'],next(x for x in s['jobs'] if x['id']==ph.MOTION_TASK)['thread_id'])
        self.assertEqual(j['budget_used'],2699.390527);self.assertAlmostEqual(runtime._remaining_allowance(j),180)
        self.assertTrue(j['prompt'].startswith(ph.ESTIMATE_INSTRUCTIONS))
        self.assertEqual(j['on_completion']['boundary'],'authority_change')
        # No automatic local implementation continuation after an estimate return.
        from test_outcomes import report
        j['status']='running';s['jobs'].append(j)
        result=report(continue_work=True,outcome_update={'exists':'Saved estimate.', 'changed':'Estimate only.',
            'next_step':'Orchestrator judges further funding.', 'uncertainties':[], 'references':[], 'goal_attainment':'progress'})
        before=len(s.get('outcome_outbox',[]))
        runtime._after_outcome_result(s,result,j)
        self.assertFalse(any(x.get('trigger')=='local_continuation' and x.get('parent')==j['id'] for x in s.get('outcome_outbox',[])))


@unittest.skipUnless((CONTEXT/'project.json').is_file() and PROJECT.is_dir(), 'Snapshot/project evidence paths are required')
class ConnectorTests(unittest.TestCase):
    def setUp(self):
        self.s=seed();self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.project=Path(self.temp.name)
        self.connector=self.project/ph.CONNECTOR;self.connector.mkdir(parents=True)
        shutil.copy2(PROJECT/(ph.CONNECTOR+'remote_inbox.py'),self.connector/'remote_inbox.py')
        self.actor=next(j for j in reversed(self.s['jobs']) if j['channel']=='orchestrator' and j['status']=='running')
        self.work=self.project/'artifacts/coordination';self.actor['writable_directory']=str(self.work)
        self.projection={'updated_at':'2026-10-30T00:00:00Z','hosts':[{'id':'booth6-mac','last_seen':0,
            'routes':{'operations':{'thread_id':'01a183f7-112f-76b0-a5a1-6d35d5054180','outcomes':['automated-capture']}}}], 'tasks':[]}
        (self.connector/'status.json').write_text(json.dumps(self.projection))
        (self.work/'instructions.txt').write_text('PREPARATION ONLY: software compile; never transmit this fixture.')
        (self.work/'proof.txt').write_text('Synthetic attachment fixture.')
        self.data={'operation':'prepare','actor_task_id':self.actor['id'],'task_id':ph.REMOTE_TASK,
            'message_path':'artifacts/coordination/instructions.txt','message_sha256':hashlib.sha256((self.work/'instructions.txt').read_bytes()).hexdigest(),
            'attachments':['artifacts/coordination/proof.txt'],'effort_seconds':1050,'expected_scope_revision':1,'expected_account_revision':1}

    def call(self,data=None):return ph.connector_request(self.s,data or self.data,self.project)

    def test_status_is_bounded_and_not_queue_or_execution_proof(self):
        status=self.call({'operation':'status','actor_task_id':self.actor['id']})
        self.assertFalse(status['heartbeat_fresh']);self.assertFalse(status['transmitted'])
        self.assertIsNone(status['mailbox_status']);self.assertNotIn('tasks',status)

    def test_prepare_exact_packet_preserves_all_state_and_no_mailbox_creation(self):
        before=copy.deepcopy(self.s)
        with patch('subprocess.run',side_effect=AssertionError('No sender execution')),patch('urllib.request.urlopen',side_effect=AssertionError('No network')):
            result=self.call()
        self.assertEqual(self.s,before);self.assertFalse(result['registered']);self.assertFalse(result['transmitted'])
        packet=result['preparation'];self.assertEqual(packet['task_id'],ph.REMOTE_TASK)
        self.assertAlmostEqual(packet['remaining_seconds'],1379.586611);self.assertAlmostEqual(packet['integration_reserve_seconds'],329.586611)
        self.assertFalse(packet['transmission_allowed']);self.assertEqual(packet['outcome_status'],'deferred')
        self.assertFalse((self.connector/'.state').exists())

    def test_arbitrary_transmit_shell_url_or_actor_parameters_reject(self):
        for changed in [{'operation':'submit'},{'url':'http://example.com'},{'command':'echo x'},
                        {'task_id':'other'},{'actor_task_id':'missing'}]:
            with self.subTest(changed=changed),self.assertRaises(ValueError):self.call({**self.data,**changed})

    def test_stale_job_scope_funding_pin_or_overbudget_reject(self):
        for changed in [{'message_sha256':'0'*64},{'expected_scope_revision':99},{'expected_account_revision':99},
                        {'effort_seconds':1380},{'effort_seconds':True}]:
            with self.subTest(changed=changed),self.assertRaises(ValueError):self.call({**self.data,**changed})
        self.actor['status']='complete'
        with self.assertRaisesRegex(ValueError,'running'):self.call()

    def test_foreign_owner_cannot_prepare(self):
        self.actor.update(channel='designing',outcome_key='motion-build-readiness')
        with self.assertRaisesRegex(ValueError,'only'):self.call()

    def test_existing_mailbox_or_app_envelope_requires_reconciliation(self):
        self.projection['tasks']=[{'id':ph.REMOTE_TASK,'status':'delivery_uncertain'}]
        (self.connector/'status.json').write_text(json.dumps(self.projection))
        with self.assertRaisesRegex(ValueError,'Reconcile'):self.call()
        self.projection['tasks']=[];(self.connector/'status.json').write_text(json.dumps(self.projection))
        self.s['external_owner_jobs'][ph.REMOTE_TASK]={'status':'awaiting_receipt'}
        with self.assertRaisesRegex(ValueError,'Reconcile'):self.call()

    def test_changed_helper_route_and_symlink_inputs_fail_closed(self):
        (self.connector/'remote_inbox.py').write_text('changed')
        with self.assertRaisesRegex(ValueError,'helper changed'):self.call()
        shutil.copy2(PROJECT/(ph.CONNECTOR+'remote_inbox.py'),self.connector/'remote_inbox.py')
        (self.work/'alias.txt').symlink_to(self.work/'instructions.txt')
        with self.assertRaisesRegex(ValueError,'symbolic'):self.call({**self.data,'message_path':'artifacts/coordination/alias.txt'})
        with self.assertRaises(ValueError):self.call({**self.data,'message_path':'../escape'})
        self.projection['hosts'][0]['routes']['operations']['thread_id']='foreign'
        (self.connector/'status.json').write_text(json.dumps(self.projection))
        with self.assertRaisesRegex(ValueError,'route changed'):self.call()

    def test_http_handlers_guard_csrf_and_use_normal_state_api_without_dispatch(self):
        class WS:
            v2=True
            def snapshot(inner,slug):return copy.deepcopy(self.s)
            def location(inner,slug):return self.project
            def mutate(inner,slug,fn):return fn(self.s)
        class Headers(dict):
            def get_content_type(inner):return 'application/json'
        handler=object.__new__(Handler);handler.server=SimpleNamespace(workspace=WS(),server_address=('127.0.0.1',8766),token='fixture-token',runtime=SimpleNamespace(lock=threading.RLock(),provider=SimpleNamespace(timeout=10800)))
        captured=[];handler._send=lambda status,body,*a,**k:captured.append((status,body))
        handler.path='/api/projects/'+ph.SLUG+'/platform/connector';raw=json.dumps(self.data).encode()
        handler.rfile=io.BytesIO(raw);handler.headers=Headers({'Host':'127.0.0.1:8766','Content-Length':str(len(raw))})
        handler._route(True);self.assertEqual(captured[-1][0],403)
        handler.rfile=io.BytesIO(raw);handler.headers['X-FabSync-Token']='fixture-token'
        handler._route(True);self.assertEqual(captured[-1][0],200);self.assertFalse(captured[-1][1]['transmitted'])
        handler.headers['Origin']='http://evil.example';handler.rfile=io.BytesIO(raw)
        handler._route(True);self.assertEqual(captured[-1][0],403)
        del handler.headers['Origin'];raw=json.dumps(grant_data(self.s)).encode();handler.rfile=io.BytesIO(raw)
        handler.headers['Content-Length']=str(len(raw));handler.path='/api/projects/'+ph.SLUG+'/platform/legacy-estimate'
        handler._route(True);self.assertEqual(captured[-1][0],200);self.assertFalse(captured[-1][1]['dispatch_created'])


class ConnectorIpcTests(unittest.TestCase):
    def test_only_three_tools_and_actor_not_user_overridable(self):
        calls=[];tools=connector_tools('bound-job',ph.SLUG,caller=lambda *args:calls.append(args) or {})
        self.assertEqual([t.name for t in tools],['status','prepare_dispatch','submit_dispatch'])
        self.assertEqual(tools[0].handler({}),{})
        self.assertEqual(calls,[('bound-job',ph.SLUG,'status',{})])
        with self.assertRaises(ValueError):invoke('bound-job',ph.SLUG,'status',{'actor_task_id':'other'})
        with self.assertRaises(ValueError):invoke('bound-job','foreign','status',{})

    def test_clean_context_pinned_capability_inventory(self):
        self.assertNotIn('fabsync_connector',approved_tools({'channel':'orchestrator'},'other'))
        self.assertNotIn('fabsync_connector',approved_tools({'channel':'owner','outcome_key':ph.MOTION_KEY},ph.SLUG))
        allowed=approved_tools({'channel':'orchestrator'},ph.SLUG)
        with self.assertRaises(ValueError):capability_overrides(allowed)
        overrides=capability_overrides(allowed,capability_context={'slug':ph.SLUG,'actor_task_id':'bound-job'})
        args=overrides['mcp_servers.fabsync_connector.args'];self.assertIn('bound-job',args)
        self.assertTrue(any(str(x).endswith('connector_mcp.py') for x in args));self.assertEqual(overrides['mcp_servers.fabsync_connector.enabled_tools'],['status','prepare_dispatch','submit_dispatch'])
        from fab_sync.capability_mcp import WEB_SCHEMA,ASSIGNMENT_STATUS_SCHEMA
        tools=connector_tools('bound-job',ph.SLUG)
        catalog={'data':[{'name':'fabsync_web','tools':{n:{'inputSchema':s} for n,s in [('open_url',WEB_SCHEMA),('assignment_status',ASSIGNMENT_STATUS_SCHEMA)]}},
            {'name':'fabsync_connector','tools':{t.name:{'inputSchema':t.input_schema} for t in tools}}]}
        validate_catalog(catalog,allowed)
        catalog['data'][1]['tools']['submit']={'inputSchema':{}}
        with self.assertRaises(Exception):validate_catalog(catalog,allowed)

    def test_fixed_loopback_client_no_redirect_or_arbitrary_url(self):
        calls=[]
        class Reply(io.BytesIO):
            def __enter__(self):return self
            def __exit__(self,*a):self.close()
        class Opener:
            def open(self,request,timeout):
                calls.append(request)
                return Reply(json.dumps({'token':'fixture-token'} if len(calls)==1 else {'transmitted':False}).encode())
        self.assertFalse(invoke('bound-job',ph.SLUG,'status',{},opener=Opener())['transmitted'])
        self.assertEqual([r.full_url for r in calls],['http://127.0.0.1:8766/api/bootstrap','http://127.0.0.1:8766/api/projects/auto-phone-booth-6/platform/connector'])
        self.assertEqual(json.loads(calls[1].data)['actor_task_id'],'bound-job')
        with self.assertRaises(ValueError):NoRedirect().redirect_request(None,None,302,'',{},'http://evil.example')


if __name__=='__main__':unittest.main(verbosity=2)
