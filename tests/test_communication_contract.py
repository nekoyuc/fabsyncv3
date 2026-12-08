"""Owner autonomy with durable returns, exact receipts and owned coordination."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
import importlib.util
import json
from pathlib import Path
import sqlite3
import threading
from unittest.mock import patch

from test_web import WebFixture
from test_outcomes import report
from framework_fixture import aligned_fixture
from fab_sync.web.workspace import Workspace
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web import communications as comm,outcomes
from fab_sync.web.context import build_context


class CommunicationContractTests(WebFixture):
    def setUp(self):
        super().setUp();(self.repo/'state/v3.json').write_text('{}');self.workspace=Workspace(self.repo)
        def baseline(s):
            aligned_fixture(s);s['requirements'][0]['status']='accepted'
            outcomes.create(s,{'key':'a','title':'Useful result','purpose':'Deliver useful work.',
                'success_criteria':'A saved and checked result.','owner':'Owner A',
                'goal_ids':['g1'],'requirement_ids':[s['requirements'][0]['id']]},actor='Orchestrator')
        self.workspace.mutate('lamp',baseline)
        p=self.project/'artifacts/proof.txt';p.parent.mkdir(exist_ok=True);p.write_text('Inspected result.')
        self.refs=[{'kind':'artifact','target':'artifacts/proof.txt','label':'Saved check'}]

    def runtime(self,provider,**kw):
        r=OutcomeRuntime(self.workspace,provider,**kw);self.addCleanup(r.close);return r

    def done(self,s):return bool(s['jobs']) and all(j['status'] not in {'running','queued','stopping'} for j in s['jobs'])

    def disposition(self,state='deferred',**changes):
        return {'state':state,'reason':'The saved fixture result does not justify another unchanged attempt.',
            'wake_on':'Changed evidence or a materially different useful approach.','wait_for':[],'references':self.refs,'goal_ids':['g1'],
            'economic_stop':{'independent_work_considered':'Considered integration and another isolated local check.',
                'why_not_worthwhile':'The fixture contains no remaining useful digital work until its inputs change.'} if state=='deferred' else None,**changes}

    def test_answers_ignore_requestless_operational_alerts_and_retry_once(self):
        from fab_sync.web.requests import create
        def seed(s):
            question=create(s,{'authority_area':'desired_outcome','headline':'Choose the envelope',
                'summary':'What size should be covered?','detail':'','options':[]},'orchestrator')
            comm.attention(s,'internal-failure','An internal recovery notice has no client request.')
            comm.attention(s,'old-failure','An older notice has no client request either.')
            s['communication_alerts']['old-failure']['status']='resolved'
            s['project_control']={'last_action':'pause'}
            s['communication_control']={'resume_required':True}
            return question['id']
        identity=self.workspace.mutate('lamp',seed)
        r=self.runtime(lambda *a:self.fail('Paused answer follow-up must remain held.'))
        from fab_sync.web.server import WebServer
        from urllib.request import Request,urlopen
        server=WebServer(('127.0.0.1',0),self.workspace,r)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        answers=[{'id':identity,'revision':1,'answer':'Cover prints up to 250 mm.'}]
        def submit():
            request=Request(f'http://127.0.0.1:{server.server_port}/api/projects/lamp/answers',
                data=json.dumps({'answers':answers,'request_id':'same-answer-batch'}).encode(),
                headers={'Content-Type':'application/json','X-FabSync-Token':server.token})
            with urlopen(request) as response:
                self.assertEqual(response.status,202)
                return json.load(response)['job']
        receipt=submit()
        self.assertEqual(submit(),receipt)
        s=self.workspace.snapshot('lamp');question=next(q for q in s['decisions'] if q['id']==identity)
        self.assertEqual(question['answer'],answers[0]['answer'])
        self.assertEqual(len(question['responses']),1)
        self.assertEqual(receipt['status'],'held')
        self.assertEqual(len(s['answer_submissions']),1)
        self.assertEqual(len(s['outcome_outbox']),1)
        self.assertTrue(s['communication_control']['resume_required'])
        self.assertEqual(s['communication_alerts']['internal-failure']['status'],'open')
        with self.assertRaisesRegex(ValueError,'different answers'):
            r.answer_decisions('lamp',[{**answers[0],'answer':'A different size.'}],'same-answer-batch')

    def test_explicit_coordination_restart_resolves_requestless_alert(self):
        self.workspace.mutate('lamp',lambda s:comm.attention(s,'internal-failure','An operational failure.'))
        r=self.runtime(lambda *a:report(coordination_disposition=self.disposition()))
        r.submit('lamp','orchestrator','Continue authorized coordination.')
        s=self.wait_for(self.done)
        self.assertEqual(s['communication_alerts']['internal-failure']['status'],'resolved')
        self.assertEqual(s['decisions'],[])

    def test_answer_to_linked_alert_still_clears_interruption_control(self):
        from fab_sync.web.requests import create
        def seed(s):
            question=create(s,{'authority_area':'desired_outcome','headline':'A linked input',
                'summary':'Choose the intended outcome.','detail':'','options':[]},'orchestrator')
            s['communication_alerts']={'linked':{'id':'linked','request_id':question['id'],'status':'open'}}
            s['communication_control']={'resume_required':True}
            s['project_control']={'last_action':'pause'}
            return question['id']
        identity=self.workspace.mutate('lamp',seed)
        r=self.runtime(lambda *a:self.fail('Paused follow-up must remain held.'))
        r.answer_decisions('lamp',[{'id':identity,'revision':1,'answer':'Proceed with the stated outcome.'}],'linked-answer')
        self.assertNotIn('communication_control',self.workspace.snapshot('lamp'))

    def test_failed_response_notifies_once_without_rerunning_owner(self):
        calls=[]
        def provider(s,j,*args):
            calls.append(j['channel'])
            if j.get('outcome_key'):raise ValueError('Incomplete response: max_output_tokens')
            return report(coordination_disposition=self.disposition())
        r=self.runtime(provider);r.submit('lamp','owner','Produce the useful result.',outcome_key='a',
            on_completion={'action':'orchestrator_review','reason':'Decide the next stage.'})
        s=self.wait_for(lambda s:len(s['jobs'])==2 and self.done(s))
        self.assertEqual(calls,['owner','orchestrator'])
        m=next(iter(s['owner_returns'].values()));self.assertEqual(m['status'],'assessed')
        self.assertEqual(m['terminal_state'],'failed');self.assertFalse(m['result_available'])
        self.assertIn('max_output_tokens',s['jobs'][1]['prompt'])
        for _ in range(2):self.workspace.mutate('lamp',comm.reconcile);r._deliver_outcome_followups('lamp')
        self.assertEqual(len(self.workspace.snapshot('lamp')['jobs']),2)

    def test_routine_progress_has_receipt_without_coordination(self):
        r=self.runtime(lambda s,j,*a:report() if j.get('outcome_key') else report(coordination_disposition=self.disposition()))
        r.submit('lamp','owner','Produce result.',outcome_key='a')
        s=self.wait_for(lambda s:len(s['jobs'])==1 and self.done(s))
        self.assertEqual(s['jobs'][0]['communication_receipt']['state'],'context_checked')
        self.assertEqual(s['decisions'],[])
        self.assertEqual(next(iter(s['owner_returns'].values()))['status'],'recorded')


    def test_summary_only_coordinator_gets_one_repair_then_internal_notice(self):
        r=self.runtime(lambda *a:report(coordination_disposition=None))
        r.submit('lamp','orchestrator','Move the unfinished project forward.')
        s=self.wait_for(lambda s:len(s['jobs'])==2 and self.done(s))
        self.assertEqual(s['jobs'][1]['trigger'],'communication_repair')
        self.assertEqual(len(s['communication_alerts']),1);self.assertEqual(s['decisions'],[])
        self.workspace.mutate('lamp',comm.reconcile);r._deliver_outcome_followups('lamp')
        self.assertEqual(len(self.workspace.snapshot('lamp')['jobs']),2)

    def test_coordinator_failure_is_visible_without_an_automatic_model_retry(self):
        def provider(*a):raise ValueError('Server unavailable')
        r=self.runtime(provider);r.submit('lamp','orchestrator','Coordinate.')
        s=self.wait_for(self.done)
        self.assertEqual(len(s['jobs']),1);self.assertEqual(len(s['communication_alerts']),1)
        self.assertEqual(s['project_status']['label'],'Project coordination needs attention')

    def test_existing_human_question_does_not_implicitly_pause_the_project(self):
        def seed(s):
            from fab_sync.web.requests import create
            create(s,{'authority_area':'personal_preference','headline':'One local input','summary':'Only one activity needs this answer.',
                'detail':'Independent work should still be considered.','options':[],'outcome_key':'a'},'designing')
        self.workspace.mutate('lamp',seed)
        r=self.runtime(lambda *a:report(coordination_disposition=None))
        r.submit('lamp','orchestrator','Choose the next useful work.')
        s=self.wait_for(lambda s:len(s['jobs'])==2 and self.done(s))
        self.assertEqual(s['jobs'][1]['trigger'],'communication_repair')
        self.assertTrue(s['communication_alerts'])

    def test_waiting_requires_a_real_outstanding_record(self):
        s=self.workspace.snapshot('lamp')
        with self.assertRaisesRegex(ValueError,'actual outstanding'):
            comm.validate_disposition(s,self.disposition('waiting'),{})
        with self.assertRaisesRegex(ValueError,'outstanding owner'):
            comm.validate_disposition(s,self.disposition('waiting',wait_for=[{'kind':'owner_return','id':'invented'}]),{})
        s['decisions'].append({'id':'choice','status':'pending'})
        comm.validate_disposition(s,self.disposition('waiting',wait_for=[{'kind':'human_response','id':'choice'}]),{})

    def test_create_and_assign_new_outcome_binds_revision_zero_to_one(self):
        calls=[]
        def provider(s,j,*a):
            calls.append(j.get('outcome_key'))
            if j.get('outcome_key'):return report()
            if j['trigger']=='owner_returns':return report(coordination_disposition=self.disposition())
            o=deepcopy(s['outcomes']['a']);o.update(key='new',title='New useful result')
            work={k:o[k] for k in ('key','title','owner','success_criteria','goal_ids','requirement_ids','tags','work_kind')}
            work.update(status='ready',reason='Useful next work.',next_step='Produce it.',prerequisite_keys=[],expected_scope_revision=0)
            return report(coordination_plans=[{'expected_revision':0,'summary':'Assign a new result.','prerequisites':[],'workstreams':[work]}],
                assignments=[{'task':'Produce the new result.','model':'fixture','model_reason':'Useful work.',
                    'workstream_keys':['new'],'expected_scope_revision':0,'effort_limit_seconds':30,
                    'on_completion':{'action':'record_only','reason':''}}])
        r=self.runtime(provider);r.submit('lamp','orchestrator','Create and assign new work.')
        s=self.wait_for(lambda s:any(j.get('outcome_key')=='new' and j['status']=='complete' for j in s['jobs']) and self.done(s))
        self.assertFalse(any(j['status']=='failed' for j in s['jobs']))
        self.assertEqual(s['outcomes']['new']['scope_revision'],1)
        self.assertIn('new',calls)

    def external(self,s):
        return comm.external_assignment(s,{'task_id':'MAC-1','owner':'Mac owner','outcome_key':'a','expected_scope_revision':1,
            'instructions':'Carry the assigned result within the existing authority.','references':self.refs,
            'effort_limit_seconds':45},self.project)

    def test_external_receipt_return_deduplication_and_no_false_completion(self):
        s=self.workspace.snapshot('lamp');before=deepcopy(s['outcomes']);j=self.external(s)
        token=j['assignment_token']
        with self.assertRaisesRegex(ValueError,'acknowledge'):
            comm.external_event(s,{'task_id':'MAC-1','assignment_token':token,'event_id':'early','state':'complete','summary':'Done'})
        receipt={'task_id':'MAC-1','assignment_token':token,'event_id':'received','state':'received','summary':'Accepted exact context.'}
        comm.external_event(s,receipt);comm.external_event(s,receipt)
        terminal={**receipt,'event_id':'return','state':'failed','summary':'Response failed; files remain.','references':self.refs}
        comm.external_event(s,terminal);comm.external_event(s,terminal)
        self.assertEqual(len(s['owner_returns']),1);self.assertEqual(s['outcomes'],before)
        with self.assertRaisesRegex(ValueError,'different contents'):
            comm.external_event(s,{**terminal,'summary':'Different result'})

    def test_missing_receipt_means_unknown_and_late_receipt_can_resolve_it(self):
        s=self.workspace.snapshot('lamp');j=self.external(s)
        j['created_at']=(datetime.now(timezone.utc)-timedelta(minutes=4)).isoformat()
        comm.check_deadlines(s);self.assertEqual(j['status'],'status_unknown')
        self.assertIn('Do not resend',next(iter(s['owner_returns'].values()))['summary'])
        comm.external_event(s,{'task_id':j['task_id'],'assignment_token':j['assignment_token'],
            'event_id':'late','state':'received','summary':'Exact assignment is in the existing queue.'})
        self.assertEqual(j['status'],'received');self.assertEqual(len(s['external_owner_jobs']),1)

    def test_stale_external_context_gets_a_durable_rejection(self):
        s=self.workspace.snapshot('lamp');j=self.external(s);s['outcomes']['a']['scope_revision']=2
        comm.external_event(s,{'task_id':j['task_id'],'assignment_token':j['assignment_token'],
            'event_id':'stale','state':'received','summary':'Received.'})
        self.assertEqual(j['status'],'rejected');self.assertEqual(next(iter(s['owner_returns'].values()))['terminal_state'],'rejected')

    def test_external_return_wakes_orchestrator_while_local_work_is_busy(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,*a):
            if j.get('outcome_key'):entered.set();release.wait(3);return report()
            return report(coordination_disposition=self.disposition())
        r=self.runtime(provider,max_sessions=2)
        j=self.workspace.mutate('lamp',self.external)
        r.submit('lamp','owner','Work independently.',outcome_key='a');self.assertTrue(entered.wait(2))
        base={'task_id':'MAC-1','assignment_token':j['assignment_token']}
        r.external_owner_event('lamp',{**base,'event_id':'received','state':'received','summary':'Received.'})
        r.external_owner_event('lamp',{**base,'event_id':'failed','state':'failed','summary':'External worker failed.'})
        self.wait_for(lambda s:any(j['trigger']=='owner_returns' and j['status']=='complete' for j in s['jobs']))
        release.set();self.wait_for(self.done)

    def test_declared_runtime_allowance_is_applied_and_continuations_cannot_reset_it(self):
        r=self.runtime(lambda *a:report())
        j={'effort_limit_seconds':45,'budget_used':40}
        self.assertEqual(r._remaining_allowance(j),5)
        self.assertEqual(r._remaining_allowance({**j,'turn_limit_seconds':3,'turn_used_seconds':2}),1)
        self.assertEqual(r._remaining_allowance({**j,'budget_used':46}),-1)


    def test_compact_context_includes_pending_receipts_not_full_message_history(self):
        s=self.workspace.snapshot('lamp')
        for n in range(30):comm.publish(s,str(n),task_id=str(n),outcome_key='a',owner='Owner',terminal_state='failed',summary='Saved failure.')
        c=build_context(s,{'id':'review','v3':True,'channel':'orchestrator','role':'orchestrator','prompt':'Assess pending returns.'},
            writable_roots=[str(self.project)],local_skills=[],models=[])
        body=json.loads(c.text);self.assertLess(len(c.text),64000)
        self.assertEqual(len(body['communications']['owner_returns']),20)
        archive=json.loads((self.project/body['context_sources']['communication_history']['path']).read_text())
        self.assertEqual(len(archive['owner_returns']),30)

    def test_structured_recovery_carries_consumed_allowance(self):
        from fab_sync.web.ownership import boundary
        def seed(s):
            moment=datetime.now(timezone.utc)
            s['jobs'].append({'id':'first','channel':'owner','outcome_key':'a','status':'failed',
                'started_at':(moment-timedelta(seconds=4)).isoformat(),'finished_at':moment.isoformat(),
                'effort_limit_seconds':5,'outcome_scope_revision':1,'assigned_boundary':boundary(s['outcomes']['a'])})
            s['project_control']={'last_action':'pause','paused_at':moment.isoformat()}
        self.workspace.mutate('lamp',seed)
        r=self.runtime(lambda *a:self.fail('Held recovery must not execute.'))
        j=r.submit('lamp','owner','Inspect remaining authorized work.',outcome_key='a',
            budget_from_task_id='first',effort_limit_seconds=2)
        self.assertEqual(j['effort_limit_seconds'],5);self.assertEqual(j['budget_used'],4)
        self.assertEqual(r._remaining_allowance(j),1)

    def test_hard_timeout_creates_failure_return_without_valid_response(self):
        def provider(s,j,emit,stop):
            if j.get('outcome_key'):stop.wait(2);raise InterruptedError('Limit reached')
            return report(coordination_disposition=self.disposition())
        r=self.runtime(provider);r.submit('lamp','owner','Work within the grant.',outcome_key='a',effort_limit_seconds=1)
        s=self.wait_for(lambda s:len(s['jobs'])==2 and self.done(s))
        self.assertTrue(s['jobs'][0]['hard_limit_reached'])
        self.assertEqual(next(iter(s['owner_returns'].values()))['terminal_state'],'failed')

    def test_timeout_return_does_not_wait_for_unresponsive_provider(self):
        release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,emit,stop):
            if j.get('outcome_key'):release.wait(3);raise InterruptedError('Exited after stop')
            return report(coordination_disposition=self.disposition())
        r=self.runtime(provider,max_sessions=2)
        r.submit('lamp','owner','Work within the grant.',outcome_key='a',effort_limit_seconds=1)
        s=self.wait_for(lambda s:len(s['jobs'])==2 and s['jobs'][1]['status']=='complete',seconds=2.5)
        message=next(iter(s['owner_returns'].values()))
        self.assertTrue(message['execution_unsettled']);self.assertEqual(message['status'],'assessed')
        release.set()

    def test_rejected_saved_assignment_notifies_instead_of_staying_pending(self):
        def seed(s):
            d=outcomes.stage(s,'Stale work.',outcome_key='a',expected_scope_revision=0)
            d['communication_version']=1
        self.workspace.mutate('lamp',seed)
        r=self.runtime(lambda *a:report(coordination_disposition=self.disposition()))
        r._deliver_outcome_followups('lamp');r.check_communications('lamp')
        s=self.wait_for(lambda s:bool(s['jobs']) and self.done(s))
        self.assertEqual(s['outcome_outbox'][0]['status'],'rejected')
        self.assertEqual(next(iter(s['owner_returns'].values()))['status'],'assessed')
        self.assertFalse(any(j.get('outcome_key') for j in s['jobs']))

    def test_transient_notification_failure_retries_same_delivery(self):
        def seed(s):
            d=outcomes.stage(s,'Useful work.',outcome_key='a',expected_scope_revision=1,identity='stable')
            d['communication_version']=1
        self.workspace.mutate('lamp',seed)
        r=self.runtime(lambda s,j,*a:report() if j.get('outcome_key') else report(coordination_disposition=self.disposition()))
        with patch.object(r,'submit',side_effect=OSError('Temporary storage failure')):r._deliver_outcome_followups('lamp')
        self.assertEqual(self.workspace.snapshot('lamp')['outcome_outbox'][0]['status'],'pending')
        self.workspace.mutate('lamp',lambda s:s['outcome_outbox'][0].update(retry_at='2020-01-01T00:00:00+00:00'))
        r.check_communications('lamp')
        s=self.wait_for(lambda s:len(s['jobs'])==1 and self.done(s))
        r.check_communications('lamp')
        self.assertEqual(len([j for j in s['jobs'] if j.get('outcome_key')]),1)
        self.assertEqual(s['jobs'][0]['delivery_id'],'stable')



    def test_ambiguous_delivery_response_does_not_execute_work_twice(self):
        def seed(s):
            d=outcomes.stage(s,'Useful work.',outcome_key='a',expected_scope_revision=1,identity='ambiguous')
            d['communication_version']=1
        self.workspace.mutate('lamp',seed)
        r=self.runtime(lambda s,j,*a:report() if j.get('outcome_key') else report(coordination_disposition=self.disposition()))
        submit=r.submit
        def lost_response(*args,**kw):
            result=submit(*args,**kw)
            if kw.get('delivery_id')=='ambiguous':raise OSError('Response lost after acceptance')
            return result
        with patch.object(r,'submit',side_effect=lost_response):r._deliver_outcome_followups('lamp')
        self.wait_for(lambda s:len(s['jobs'])==1 and self.done(s))
        self.workspace.mutate('lamp',lambda s:s['outcome_outbox'][0].update(retry_at='2020-01-01T00:00:00+00:00'))
        r.check_communications('lamp');s=self.workspace.snapshot('lamp')
        self.assertEqual(s['outcome_outbox'][0]['status'],'delivered')
        self.assertEqual(len([j for j in s['jobs'] if j.get('outcome_key')]),1)


    def test_changed_external_attachment_is_rejected_at_receipt(self):
        s=self.workspace.snapshot('lamp');j=self.external(s)
        (self.project/'artifacts/proof.txt').write_text('Changed after dispatch.')
        comm.external_event(s,{'task_id':j['task_id'],'assignment_token':j['assignment_token'],
            'event_id':'changed-file','state':'received','summary':'Received.'},self.project)
        self.assertEqual(j['status'],'rejected')


class MacCommunicationTests(WebFixture):
    def setUp(self):
        super().setUp()
        path=Path(__file__).resolve().parents[2]/'fab_sync_v2_projects/auto-phone-booth-6/artifacts/coordination/mac-connector/remote_inbox.py'
        spec=importlib.util.spec_from_file_location('isolated_mac_connector',path)
        self.mac=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.mac)
        self.mac.BASE=self.base/'connector';self.mac.BASE.mkdir();self.mac.PROJECT=self.project;self.mac.SLUG='lamp'
        self.db=self.mac.connect();self.addCleanup(self.db.close)
        self.host={'id':'mac','routes':{'operations':{'outcomes':['capture']}}}
        with self.db:self.db.execute('INSERT INTO hosts VALUES (?,?,?)',('mac',json.dumps(self.host),0))
        self.calls=[];self.unavailable=False;self.registered={}
        def api(path,data=None):
            self.calls.append((path,deepcopy(data)))
            if data is None:return {'outcomes':{'capture':{'scope_revision':1}},'project_control':{'last_action':'message'},'external_owner_jobs':self.registered}
            if data.get('operation')=='assign':return {'assignment_token':'exact-context'}
            if self.unavailable:raise OSError('App unavailable')
            return {'id':data.get('event_id','note'),'version':1}
        self.mac.api=api
        self.body={'id':'MAC-1','host':'mac','route':'operations','outcome':'capture','message':'Inspect the saved result once.',
                   'effort_limit_seconds':45,'notify':False}

    def test_new_assignment_pins_receipt_and_same_id_does_not_resend(self):
        t=self.mac.submit(self.db,self.body);self.mac.submit(self.db,self.body)
        self.assertEqual(len([d for _,d in self.calls if d and d.get('operation')=='assign']),1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM deliveries').fetchone()[0],1)
        payload=json.loads(self.db.execute('SELECT body FROM deliveries').fetchone()[0])
        self.assertIn('exact-context',payload['message']);self.assertEqual(t['communication']['effort_limit_seconds'],45)
        with self.assertRaises(ValueError):self.mac.submit(self.db,{**self.body,'effort_limit_seconds':90})

    def test_new_task_requires_existing_authorized_allowance(self):
        with self.assertRaisesRegex(ValueError,'effort-seconds'):self.mac.submit(self.db,{**self.body,'effort_limit_seconds':None})
        self.assertEqual(self.db.execute('SELECT count(*) FROM tasks').fetchone()[0],0)

    def test_connector_uses_the_exact_envelope_registered_by_orchestrator(self):
        self.registered['MAC-1']={'instructions':self.body['message'],'outcome_key':'capture','scope_revision':1,
            'effort_limit_seconds':45,'references':[],'reference_versions':[],'assignment_token':'orchestrator-token',
            'status':'awaiting_receipt'}
        t=self.mac.submit(self.db,self.body)
        self.assertEqual(t['communication']['assignment_token'],'orchestrator-token')
        self.assertFalse(any(d and d.get('operation')=='assign' for _,d in self.calls))

    def test_receipts_and_failed_returns_retry_without_resending_remote_work(self):
        self.mac.submit(self.db,self.body);self.unavailable=True
        request={'host':self.host,'receipts':[{'id':'MAC-1.initial','status':'queued'}],
            'events':[{'id':'failed-1','task':'MAC-1','status':'failed','message':'No valid final response.','at':self.mac.now()}]}
        result=self.mac.sync(self.db,request)
        self.assertTrue(result['publish_errors']);self.assertEqual(result['pending'],[])
        self.assertEqual(self.db.execute('SELECT count(*) FROM communication_events WHERE sent IS NULL').fetchone()[0],2)
        self.unavailable=False;self.mac.sync(self.db,request)
        self.assertEqual(self.db.execute('SELECT count(*) FROM communication_events WHERE sent IS NULL').fetchone()[0],0)
        self.assertEqual(self.db.execute('SELECT count(*) FROM deliveries').fetchone()[0],1)
        self.assertFalse(any(path.endswith('/documents/notify') for path,_ in self.calls))
