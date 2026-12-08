"""Execution parity and stale-monitor regressions, using disposable projects only."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import threading
from unittest.mock import Mock, patch

from test_web import WebFixture
from framework_fixture import aligned_fixture
from test_native_knowledge import content
from fab_sync.web import outcomes, communications
from fab_sync.web.administrative_actions import source_token
from fab_sync.web.context import build_v3_context, source_file
from fab_sync.web.knowledge import KnowledgeLibrary
from fab_sync.web.knowledge_actions import stage, deliver
from fab_sync.web.v3_context import prepare
from fab_sync.web.v3_protocol import context
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web.workspace import now


def semantic(value):
    if isinstance(value, list):return [semantic(v) for v in value]
    if isinstance(value, dict):
        decoration={'file_key','document_id','document_version','canonical_title'} if value.get('kind') in {'artifact','document'} else set()
        return {k:semantic(v) for k,v in value.items() if k not in decoration}
    return value


class ExecutionReadTests(WebFixture):
    def setUp(self):
        super().setUp()
        def baseline(s):
            aligned_fixture(s);s['requirements'][0]['status']='accepted'
            outcomes.create(s,{'key':'design','title':'Inspect useful design','purpose':'Deliver useful work.',
                'owner':'Design owner','success_criteria':'Saved, checked evidence.','goal_ids':['g1'],
                'requirement_ids':[s['requirements'][0]['id']]},actor='Orchestrator')
        self.workspace.mutate('lamp',baseline)
        (self.project/'artifacts/proof.txt').write_text('Exact saved evidence')
        self.ref={'kind':'artifact','target':'artifacts/proof.txt','label':'Checked proof'}

    def runtime(self):
        runtime=V3Runtime(self.workspace,Mock(spec=lambda *args:None,side_effect=AssertionError('No model calls expected')))
        runtime.communication_stop.set();runtime.communication_supervisor.join(2)
        self.addCleanup(runtime.close)
        return runtime

    def test_full_and_lean_owner_orchestrator_context_parity(self):
        def seed(s):
            row=s['outcomes']['design'];row['references']=[deepcopy(self.ref)]
            row['record_assessment']={'source_token':source_token(row),'exists':'Assessment of saved output.',
                'changed':'Reconciled the record.','uncertainties':[],'references':[deepcopy(self.ref)],
                'workflow_notes':[],'at':now()}
            s['chats']['guide']=[{'id':'private-guide','role':'human','text':'PRIVATE GUIDE SENTINEL','at':now()}]
            s['decisions'].append({'id':'request-1','channel':'orchestrator','status':'pending',
                'headline':'Observe the available interface','summary':'An exact observation is needed.',
                'detail':'Inspect only the named interface.','options':[],'references':[deepcopy(self.ref)]})
        self.workspace.mutate('lamp',seed)
        with patch('fab_sync.web.v3_policy.now',return_value='2026-01-01T00:00:00+00:00'):
            full=self.workspace.snapshot('lamp')
            with patch('fab_sync.web.file_keys.enrich',side_effect=AssertionError('UI enrichment in execution')):
                lean=self.workspace.execution_snapshot('lamp')
        self.assertNotIn('file_references',lean);self.assertNotIn('outcome_views',lean)
        self.assertIn('content_token',lean['requirements'][0])
        self.assertEqual(lean['v3_resources'],full['v3_resources'])
        self.assertTrue(lean['outcomes']['design']['record_assessment']['current'])
        self.assertEqual(lean['outcomes']['design']['exists'],'Assessment of saved output.')
        for key in (None,'design'):
            job={'id':'context-task','channel':'owner' if key else 'orchestrator','outcome_key':key,
                 'prompt':'Exact task: inspect the saved proof; preserve accepted scope.'}
            args=(job,[],[],str(self.repo/'knowledge'))
            self.assertEqual(semantic(context(full,*args)),semantic(context(lean,*args)))
            kwargs={'models':[],'skills':[],'knowledge_root':str(self.repo/'knowledge'),
                    'path':lambda n:'artifacts/webui/.context/context-task-000000000000/'+n+'.json','max_chars':200000}
            a=prepare(full,job,**kwargs);b=prepare(lean,job,**kwargs)
            self.assertEqual(semantic(a[0]),semantic(b[0]));self.assertEqual(semantic(a[1]),semantic(b[1]))
            self.assertNotIn('PRIVATE GUIDE SENTINEL',json.dumps(b))

    def test_frozen_exports_keep_exact_prompt_required_reads_and_hashes(self):
        job={'id':'export-task','channel':'orchestrator','prompt':'Exact large instruction. '*4000}
        state=self.workspace.execution_snapshot('lamp')
        built=build_v3_context(state,job,models=[],local_skills=[],knowledge_root=str(self.repo/'knowledge'))
        body=json.loads(built.text)
        required=body['required_reads'][0]
        jobs=json.loads(source_file(self.project,required['path']).read_text())
        self.assertEqual(jobs[job['id']]['prompt'],job['prompt'])
        manifest=json.loads((self.project/built.manifest_path).with_name('manifest.json').read_text())
        for item in manifest['sources'].values():
            path=source_file(self.project,item['path'])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),item['sha256'])

    def test_idle_supervisor_reads_canonical_state_once_and_writes_nothing(self):
        runtime=self.runtime()
        with patch.object(self.workspace,'state_snapshot',wraps=self.workspace.state_snapshot) as raw, \
             patch.object(self.workspace,'snapshot',side_effect=AssertionError('UI read in supervisor')), \
             patch.object(self.workspace,'mutate',side_effect=AssertionError('Idle supervisor wrote state')):
            runtime.check_communications('lamp')
            self.assertEqual(raw.call_count,1)
            runtime.check_communications('lamp')
            self.assertEqual(raw.call_count,2)  # New pass; no long-lived state cache.

    def test_pass_views_are_private_and_refresh_on_content_and_progress(self):
        job={'id':'live-job','channel':'orchestrator','status':'running','v3':True,'runtime_instance':{'id':'attempt'},'codex_turn_id':'turn'}
        self.workspace.mutate('lamp',lambda s:s['jobs'].append(deepcopy(job)))
        reads=self.workspace.read_pass('lamp')
        view=reads.view('authority','requirements')
        view['authority']['external_commitments'].append('Contamination')
        view['requirements'][0]['text']='Contamination'
        self.assertNotIn('Contamination',json.dumps(reads.view('authority','requirements')))
        version=self.workspace.state_snapshot('lamp')['version']
        self.workspace.record_progress('lamp',job,{'usage':{'last':{'totalTokens':17}}})
        self.assertEqual(reads.view(job_fields=('id','usage'))['jobs'][0]['usage']['last']['totalTokens'],17)
        self.assertEqual(self.workspace.state_snapshot('lamp')['version'],version)
        self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause'}))
        self.assertEqual(reads.view('project_control')['project_control']['last_action'],'pause')

    def test_stale_recovery_hint_cannot_clear_a_later_pause(self):
        runtime=self.runtime()
        self.workspace.mutate('lamp',lambda s:s.update(v3_recovery={'id':'restart-1','status':'checking_custody'}))
        original=self.workspace.mutate
        def pause_then_commit(slug, operation):
            original(slug,lambda s:s.update(project_control={'last_action':'pause'}))
            return original(slug,operation)
        with patch.object(self.workspace,'mutate',side_effect=pause_then_commit):runtime._recover_local('lamp')
        state=self.workspace.state_snapshot('lamp')
        self.assertEqual(state['v3_recovery']['status'],'checking_custody')
        self.assertEqual(state.get('outcome_outbox',[]),[])
        self.assertEqual(state['project_control']['last_action'],'pause')

    def test_recovery_rechecks_process_custody_inside_transaction(self):
        runtime=self.runtime()
        def seed(s):
            s['v3_recovery']={'id':'restart-1','status':'checking_custody'}
            s['jobs'].append({'id':'old-task','channel':'orchestrator','status':'interrupted','runtime_instance':{'pid':123}})
        self.workspace.mutate('lamp',seed)
        original=self.workspace.mutate
        def change_custody(slug,operation):
            original(slug,lambda s:s['jobs'][0].update(runtime_release={'process_exit_confirmed':True}))
            return original(slug,operation)
        with patch.object(self.workspace,'mutate',side_effect=change_custody),patch.object(runtime,'_deliver_outcome_followups'),patch('fab_sync.web.v3_runtime.os.kill') as kill:
            runtime._recover_local('lamp')
        kill.assert_not_called()
        self.assertEqual(self.workspace.state_snapshot('lamp')['v3_recovery']['status'],'dispatched')

    def stage_delivery(self):
        return self.workspace.mutate('lamp',lambda s:outcomes.stage(s,'Original exact assignment.',outcome_key='design',
            expected_scope_revision=1,identity='follow-up'))

    def test_changed_followup_payload_is_not_dispatched_from_stale_hint(self):
        runtime=self.runtime();self.stage_delivery();original=runtime.submit
        def edit_before_submit(*args,**kwargs):
            self.workspace.mutate('lamp',lambda s:s['outcome_outbox'][0].update(prompt='New exact assignment.'))
            return original(*args,**kwargs)
        with patch.object(runtime,'submit',side_effect=edit_before_submit),patch.object(runtime,'_dispatch'):
            runtime._deliver_outcome_followups('lamp')
        state=self.workspace.state_snapshot('lamp')
        self.assertEqual(state['jobs'],[])
        self.assertEqual(state['outcome_outbox'][0]['status'],'pending')
        self.assertEqual(state['outcome_outbox'][0]['prompt'],'New exact assignment.')

    def test_stop_between_selection_and_submission_preserves_cancellation(self):
        runtime=self.runtime();self.stage_delivery();original=runtime.submit
        def stop_before_submit(*args,**kwargs):
            runtime.stop_project('lamp')
            return original(*args,**kwargs)
        with patch.object(runtime,'submit',side_effect=stop_before_submit):runtime._deliver_outcome_followups('lamp')
        state=self.workspace.state_snapshot('lamp')
        self.assertEqual(state['jobs'],[])
        self.assertEqual(state['outcome_outbox'][0]['status'],'cancelled')

    def test_pause_after_selection_holds_assignment_without_model_start(self):
        runtime=self.runtime();self.stage_delivery();original=runtime.submit
        def pause_before_submit(*args,**kwargs):
            self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause'}))
            return original(*args,**kwargs)
        with patch.object(runtime,'submit',side_effect=pause_before_submit),patch.object(runtime,'_dispatch') as dispatch:
            runtime._deliver_outcome_followups('lamp')
        dispatch.assert_not_called()
        self.assertEqual(self.workspace.state_snapshot('lamp')['jobs'][0]['status'],'held')

    def test_scope_changed_after_selection_is_rejected_by_current_submit(self):
        runtime=self.runtime();self.stage_delivery();original=runtime.submit
        def change_scope(*args,**kwargs):
            self.workspace.mutate('lamp',lambda s:s['outcomes']['design'].update(scope_revision=2))
            return original(*args,**kwargs)
        with patch.object(runtime,'submit',side_effect=change_scope):runtime._deliver_outcome_followups('lamp')
        state=self.workspace.state_snapshot('lamp')
        self.assertEqual(state['jobs'],[])
        self.assertIn('scope changed',state['outcome_outbox'][0]['error'])

    def test_later_resume_hold_or_full_queue_keeps_followup_pending(self):
        for condition in ('resume_hold','full_queue'):
            with self.subTest(condition=condition):
                runtime=self.runtime()
                self.workspace.mutate('lamp',lambda s:(s.update(outcome_outbox=[],jobs=[]),s.pop('communication_control',None)))
                self.stage_delivery()
                self.workspace.mutate('lamp',lambda s:s['outcome_outbox'][0].update(communication_version=1))
                original=runtime.submit
                def change_before_submit(*args,**kwargs):
                    if condition=='resume_hold':
                        self.workspace.mutate('lamp',lambda s:s.update(communication_control={'resume_required':True}))
                    else:
                        self.workspace.mutate('lamp',lambda s:s['jobs'].extend(
                            {'id':str(n),'channel':'orchestrator','status':'held'} for n in range(32)))
                    return original(*args,**kwargs)
                with patch.object(runtime,'submit',side_effect=change_before_submit),patch.object(runtime,'_dispatch') as dispatch:
                    runtime._deliver_outcome_followups('lamp')
                dispatch.assert_not_called()
                saved=self.workspace.state_snapshot('lamp')['outcome_outbox'][0]
                self.assertEqual(saved['status'],'pending')
                self.assertNotIn('delivery_attempts',saved)

    def test_delivery_ack_cannot_revive_cancellation_after_acceptance(self):
        runtime=self.runtime();self.stage_delivery();original=runtime.submit
        def stop_after_submit(*args,**kwargs):
            result=original(*args,**kwargs);runtime.stop_project('lamp');return result
        with patch.object(runtime,'submit',side_effect=stop_after_submit),patch.object(runtime,'_dispatch'):
            runtime._deliver_outcome_followups('lamp')
        state=self.workspace.state_snapshot('lamp')
        self.assertEqual(state['outcome_outbox'][0]['status'],'cancelled')
        self.assertEqual(state['jobs'][0]['status'],'cancelled')

    def test_deadlines_wake_without_revision_change(self):
        runtime=self.runtime();moment=datetime(2026,1,1,tzinfo=timezone.utc)
        self.workspace.mutate('lamp',lambda s:s.update(external_owner_jobs={'external':{
            'task_id':'external','outcome_key':'design','owner':'Workshop','status':'awaiting_receipt',
            'created_at':moment.isoformat(),'receipt_timeout_seconds':1,'return_timeout_seconds':60}}))
        class Clock(datetime):
            @classmethod
            def now(cls,tz=None):return moment
        with patch('fab_sync.web.communications.datetime',Clock),patch.object(runtime,'_deliver_outcome_followups'):
            runtime.check_communications('lamp');version=self.workspace.state_snapshot('lamp')['version']
            moment+=timedelta(seconds=2)
            self.assertEqual(self.workspace.state_snapshot('lamp')['version'],version)
            runtime.check_communications('lamp')
        self.assertEqual(self.workspace.state_snapshot('lamp')['external_owner_jobs']['external']['status'],'status_unknown')

    def knowledge_intent(self):
        job={'id':'finished-task','status':'complete','channel':'orchestrator'}
        def seed(s):
            s['jobs'].append(job)
            stage(s,[{'kind':'knowledge_update','value':{'id':None,'expected_version':0,**content()}}],job)
        self.workspace.mutate('lamp',seed)

    def test_knowledge_revalidates_before_apply_and_replays_missing_ack_once(self):
        self.knowledge_intent();reads=self.workspace.read_pass('lamp');reads.view('knowledge_outbox')
        self.workspace.mutate('lamp',lambda s:next(iter(s['knowledge_outbox'].values())).update(status='needs_revision'))
        with patch.object(KnowledgeLibrary,'apply',side_effect=AssertionError('Stale intent applied')):
            self.assertEqual(deliver(self.workspace,'lamp',reads=reads),0)
        self.workspace.mutate('lamp',lambda s:next(iter(s['knowledge_outbox'].values())).update(status='pending'))
        with patch.object(self.workspace,'mutate',side_effect=OSError('Crash after library commit')):
            with self.assertRaises(OSError):deliver(self.workspace,'lamp')
        library=KnowledgeLibrary(self.repo);self.assertEqual(len(library.list()),1)
        self.assertEqual(deliver(self.workspace,'lamp'),1)
        self.assertEqual(deliver(self.workspace,'lamp'),0)
        self.assertEqual(library.list()[0]['version'],1)

    def test_dispatch_rechecks_pause_or_stop_without_reviving_ended_task(self):
        for control in ('pause','stop'):
            with self.subTest(control=control):
                runtime=self.runtime()
                with patch.object(runtime,'_dispatch'):
                    self.workspace.mutate('lamp',lambda s:s.pop('project_control',None))
                    job=runtime.submit('lamp','orchestrator','An exact authorized instruction.')
                self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':control}))
                runtime._run('lamp',job,threading.Event())
                saved=next(j for j in self.workspace.state_snapshot('lamp')['jobs'] if j['id']==job['id'])
                self.assertEqual(saved['status'],'held' if control=='pause' else 'cancelled')
                self.assertNotIn('turn_started_at',saved)
                runtime.provider.assert_not_called()

    def test_raw_resume_check_keeps_client_boundary_status_guard(self):
        runtime=self.runtime()
        def seed(s):
            s['project_control']={'last_action':'pause','paused_at':now()}
            s['jobs'].append({'id':'held-by-client','channel':'orchestrator','status':'held','client_bound_reached':True})
        self.workspace.mutate('lamp',seed)
        with self.assertRaises(ValueError):runtime.resume_project('lamp')
        self.assertEqual(self.workspace.state_snapshot('lamp')['project_control']['last_action'],'pause')
