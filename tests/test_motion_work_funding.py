"""Candidate-only checks: immutable snapshots, disposable memory/workspaces, no live calls."""
import copy
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fab_sync.web import motion_work_funding as grant, effort
from fab_sync.web.server import Handler
from fab_sync.web.workspace import Workspace
from fab_sync.web.outcome_runtime import OutcomeRuntime

C = Path(os.environ['BOOTH6_CONTEXT'])

def seed():
    d=lambda n:json.loads((C/(n+'.json')).read_text())
    s=d('project')
    for n in ['framework','requirements','jobs','outcomes','decisions','coordination_plan','chats']:s[n]=d(n)
    s['effort_accounts']=d('effort_history')['accounts'];s['effort_requests']=d('effort_history')['requests']
    s.update(d('communication_history'))
    return s

def payload(s):
    q=next(x for x in s['decisions'] if x['id']==grant.REQUEST)
    return dict(account_id=grant.MOTION_TASK, expected_account_revision=1,
        latest_task_id=grant.LATEST_TASK, expected_scope_revision=1,
        expected_framework_revision=4, expected_consumed_seconds=grant.CONSUMED,
        approval_request_id=grant.REQUEST, approval_response_id=grant.APPROVAL,
        expected_request_revision=q['request_revision'], expected_latest_response_id=q['responses'][-1]['id'])

class FundingTests(unittest.TestCase):
    def setUp(self):self.s=seed();self.d=payload(self.s)
    def account(self,s=None):return (s or self.s)['effort_accounts'][grant.MOTION_TASK]
    def task(self,s=None):return next(x for x in (s or self.s)['jobs'] if x['id']==grant.LATEST_TASK)
    def q(self,s=None):return next(x for x in (s or self.s)['decisions'] if x['id']==grant.REQUEST)
    def reject(self,mutate=lambda s:None,changes=None,maximum=10800):
        s=copy.deepcopy(self.s);mutate(s);before=copy.deepcopy(s)
        with self.assertRaises((ValueError,KeyError)):grant.apply(s,{**self.d,**(changes or {})},maximum=maximum)
        self.assertEqual(before,s)

    def test_apply_changes_only_account_audit_and_activity(self):
        before=copy.deepcopy(self.s);result=grant.apply(self.s,self.d);rec=result['record'];a=self.account()
        self.assertTrue(result['applied']);self.assertFalse(result['dispatch_created'])
        self.assertEqual(a['revision'],2);self.assertEqual(a['authorized_total_seconds'],5278)
        self.assertEqual(a['policy']['revision_ceiling_seconds'],5278)
        self.assertAlmostEqual(rec['effective_remaining_seconds'],2399.213321)
        self.assertLessEqual(rec['effective_remaining_seconds'],2400)
        self.assertEqual(a['consumed_at_decision'],2878.786679)
        for k in ['restricted_stage','restricted_cumulative_limit_seconds','max_turn_seconds']:self.assertNotIn(k,a)
        self.assertEqual(a['history'][-1],{k:v for k,v in before['effort_accounts'][grant.MOTION_TASK].items() if k!='history'})
        self.assertEqual(rec['approval']['id'],grant.APPROVAL)
        self.assertEqual(rec['owner'],grant.OWNER);self.assertEqual(rec['session_id'],grant.SESSION)
        for key in set(before)|set(self.s):
            if key not in {'effort_accounts','motion_work_funding','activity'}:self.assertEqual(before.get(key),self.s.get(key),key)
        self.assertEqual(before['effort_accounts']['84454db400c94791'],self.s['effort_accounts']['84454db400c94791'])

    def test_idempotence_and_defensive_return(self):
        one=grant.apply(self.s,self.d);before=copy.deepcopy(self.s)
        self.assertEqual(grant.apply(self.s,self.d),one);self.assertEqual(before,self.s)
        one['account']['revision']=99;self.assertEqual(self.account()['revision'],2)
        self.assertEqual(grant.read(self.s)['record']['id'],grant.apply(self.s,self.d)['record']['id'])

    def test_replay_after_later_work_is_readback_not_new_funding(self):
        first=grant.apply(self.s,self.d)
        self.s['jobs'].append({'id':'later-only-fixture','outcome_key':grant.MOTION_KEY,'status':'running','effort_account_id':grant.MOTION_TASK})
        before=copy.deepcopy(self.s);again=grant.apply(self.s,self.d)
        self.assertEqual(first['record'],again['record']);self.assertEqual(self.s,before)
        with self.assertRaises(ValueError):grant.apply(self.s,{**self.d,'expected_account_revision':2})
        self.assertEqual(self.s,before)

    def test_read_before_funding_is_pure_and_honest(self):
        before=copy.deepcopy(self.s);r=grant.read(self.s)
        self.assertFalse(r['applied']);self.assertIsNone(r['record']);self.assertEqual(before,self.s)

    def test_payload_guards(self):
        for key,value in [('account_id','other'),('latest_task_id','other'),('expected_account_revision',2),
            ('expected_account_revision',True),('expected_scope_revision',2),('expected_framework_revision',5),
            ('expected_request_revision',0),('expected_request_revision',True),('expected_request_revision',99),
            ('expected_consumed_seconds',0),('expected_consumed_seconds',float('nan')),
            ('expected_consumed_seconds',True),('expected_latest_response_id','newer'),('approval_response_id','approve')]:
            with self.subTest(key=key,value=value):self.reject(changes={key:value})
        self.reject(changes={'extra':'unexpected'})
        for maximum in [5277,True,10800.0]:self.reject(maximum=maximum)

    def test_authority_guards(self):
        for mutate in [lambda s:s.update(slug='other'),lambda s:self.q(s).update(request_state='withdrawn'),
            lambda s:self.q(s)['responses'][-1].update(answer='stop'),
            lambda s:self.q(s)['responses'][-1].update(actor='Agent'),
            lambda s:next(x for x in self.q(s)['responses'] if x['id']==grant.APPROVAL).update(answer='Keep paused'),
            lambda s:next(x for x in self.q(s)['responses'] if x['id']==grant.APPROVAL).update(at='later')]:
            with self.subTest(mutate=mutate):self.reject(mutate)

    def test_scope_owner_requirements_and_prior_account_guards(self):
        for mutate in [lambda s:s['framework'].update(aligned_revision=3),
            lambda s:s['outcomes'][grant.MOTION_KEY].update(owner='Replacement'),
            lambda s:s['outcomes'][grant.MOTION_KEY].update(session_id='other'),
            lambda s:s['outcomes'][grant.MOTION_KEY].update(goal_attainment='achieved'),
            lambda s:s['outcomes'][grant.MOTION_KEY].update(constraints='different'),
            lambda s:s['requirements'][0].update(status='proposed'),
            lambda s:s['requirements'][0].update(text='different'),
            lambda s:self.account(s).update(restricted_stage='work'),
            lambda s:self.account(s).update(funding_record_id='other'),
            lambda s:self.account(s)['policy'].update(revision_ceiling_seconds=9999)]:
            with self.subTest(mutate=mutate):self.reject(mutate)

    def test_execution_and_consumption_guards(self):
        for mutate in [lambda s:self.task(s).update(status='running'),lambda s:self.task(s).update(execution_unsettled=True),
            lambda s:self.task(s).pop('execution_unsettled'),lambda s:self.task(s).update(budget_used=0),
            lambda s:self.task(s).update(thread_id='other'),lambda s:self.task(s).update(assigned_boundary={}),
            lambda s:s['jobs'].append({'id':'competing','outcome_key':grant.MOTION_KEY,'status':'held'}),
            lambda s:s['jobs'].append({'id':'newbranch','outcome_key':grant.MOTION_KEY,'effort_account_id':grant.MOTION_TASK,'status':'complete'}),
            lambda s:s['outcome_outbox'].append({'id':'pending','outcome_key':grant.MOTION_KEY,'status':'pending'}),
            lambda s:s['external_owner_jobs'].update(remote={'outcome_key':grant.MOTION_KEY,'status':'status_unknown'})]:
            with self.subTest(mutate=mutate):self.reject(mutate)

    def test_normal_carry_removes_estimate_stage_and_preserves_cumulative_limit(self):
        grant.apply(self.s,self.d);new={'budget_used':grant.CONSUMED,'turn_limit_seconds':2400}
        effort.carry(self.s,new,self.task());self.assertEqual(new['effort_account_revision'],2)
        for k in ['restricted_stage','restricted_cumulative_limit_seconds']:self.assertNotIn(k,new)
        runtime=object.__new__(OutcomeRuntime);runtime.provider=SimpleNamespace(timeout=10800)
        self.assertAlmostEqual(runtime._remaining_allowance(new),2399.213321)
        self.assertEqual(new['budget_used'],grant.CONSUMED)
        # No further assigner envelope beyond this explicit human grant.
        with self.assertRaisesRegex(ValueError,'ceiling'):
            effort.review(self.s,{'effort_revisions':[dict(task_id=grant.LATEST_TASK,expected_revision=2,authorized_total_seconds=5279)]},
                          {'id':'reviewer','channel':'orchestrator'},Path('.'))

    def test_workspace_transaction_and_readback_no_live_database(self):
        with tempfile.TemporaryDirectory() as t:
            workspace=object.__new__(Workspace);workspace.location=lambda slug:Path(t)
            workspace._initial=lambda slug,path:copy.deepcopy(self.s)
            first=workspace.mutate(grant.SLUG,lambda s:grant.apply(s,self.d))
            again=workspace.mutate(grant.SLUG,lambda s:grant.apply(s,self.d))
            saved=workspace.mutate(grant.SLUG,grant.read)
            self.assertEqual(first,again);self.assertEqual(saved,first)
            self.assertEqual(len(saved['account']['history']),len(self.account()['history'])+1)

    def test_runtime_continuation_held_fixture_preserves_session_and_work_stage(self):
        grant.apply(self.s,self.d);self.s['project_control']={'last_action':'pause'}
        self.s['outcomes'][grant.MOTION_KEY]['status']='ready'
        with tempfile.TemporaryDirectory() as t:
            class MemoryWorkspace:
                def location(inner,slug):return Path(t)
                def mutate(inner,slug,fn):return fn(self.s)
            runtime=object.__new__(OutcomeRuntime);runtime.workspace=MemoryWorkspace();runtime.lock=threading.RLock();runtime.closed=False
            runtime.provider=SimpleNamespace(timeout=10800);runtime.communication_projects=set()
            runtime._enqueue_job=lambda s,j:(s['jobs'].append(j) or j)
            runtime._dispatch=lambda *a:self.fail('No model dispatch in fixture')
            j=runtime.submit(grant.SLUG,'owner','Approved digital update; retain uncertainty.',outcome_key=grant.MOTION_KEY,
                budget_from_task_id=grant.LATEST_TASK,effort_limit_seconds=2400,
                on_completion={'action':'orchestrator_review','reason':'Assess bounded digital update.','boundary':'outcome_acceptance'})
            self.assertEqual(j['status'],'held');self.assertEqual(j['effort_account_revision'],2)
            self.assertNotIn('restricted_stage',j);self.assertFalse(j['prompt'].startswith('HUMAN-AUTHORIZED ESTIMATE ONLY'))
            self.assertAlmostEqual(runtime._remaining_allowance(j),2399.213321)
            self.assertEqual(self.s['outcomes'][grant.MOTION_KEY]['session_id'],grant.SESSION)

    def test_http_write_guards_idempotence_and_get_readback_without_socket(self):
        state=self.s
        class WS:
            v2=True
            def snapshot(inner,slug):return copy.deepcopy(state)
            def mutate(inner,slug,fn):return fn(state)
        class Headers(dict):
            def get_content_type(inner):return 'application/json'
        h=object.__new__(Handler);h.server=SimpleNamespace(workspace=WS(),server_address=('127.0.0.1',8766),token='fixture-token',runtime=SimpleNamespace(lock=threading.RLock(),provider=SimpleNamespace(timeout=10800)))
        captured=[];h._send=lambda status,body,*a,**kw:captured.append((status,body))
        h.path='/api/projects/'+grant.SLUG+'/platform/motion-work-grant'
        raw=json.dumps(self.d).encode();h.headers=Headers({'Host':'127.0.0.1:8766','Content-Length':str(len(raw))});h.rfile=io.BytesIO(raw)
        before=copy.deepcopy(state);h._route(True);self.assertEqual(captured[-1][0],403);self.assertEqual(before,state)
        h.headers['X-FabSync-Token']='fixture-token';h.headers['Origin']='http://evil.example';h.rfile=io.BytesIO(raw)
        h._route(True);self.assertEqual(captured[-1][0],403);self.assertEqual(before,state)
        del h.headers['Origin'];h.rfile=io.BytesIO(raw);h._route(True);self.assertEqual(captured[-1][0],200)
        result=captured[-1][1];before=copy.deepcopy(state);h.rfile=io.BytesIO(raw);h._route(True)
        self.assertEqual(captured[-1][1],result);self.assertEqual(before,state)
        h._route(False);self.assertEqual(captured[-1][1],result);self.assertEqual(before,state)

if __name__=='__main__':unittest.main(verbosity=2)
