from copy import deepcopy
import threading
import time
from unittest.mock import patch

from test_web import WebFixture
import test_web
from test_outcomes import report
from framework_fixture import aligned_fixture
from fab_sync.app_server import AppServerError
from fab_sync.web.agents import CodexProvider
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web.runtime_wait import ThreadWriterBusy
from fab_sync.web.workspace import Workspace, now


class WriterClassificationTests(WebFixture):
    def check_error(self, method, error, expected):
        client=test_web.AgentAccessTests.fake_client(self)
        original=client.request
        def request(name,params,**kwargs):
            if name==method:
                client.calls.append((name,params));raise AppServerError(error)
            if name=='thread/resume':
                client.calls.append((name,params));return {'thread':{'id':'original-session'}}
            return original(name,params,**kwargs)
        client.request=request
        with self.assertRaises(expected) as caught:
            CodexProvider(self.repo)._turn(client,self.workspace.snapshot('lamp'),
                {'channel':'orchestrator','role':'orchestrator','prompt':'Continue authorized work.',
                 'session_id':'original-session'},lambda *args:None,threading.Event())
        if expected is AppServerError:self.assertNotIsInstance(caught.exception,ThreadWriterBusy)
        return [name for name,_ in client.calls]

    def test_only_exact_resume_writer_conflict_is_recoverable_before_turn(self):
        calls=self.check_error('thread/resume',
            'thread/resume failed: thread original-session already has an active writer',ThreadWriterBusy)
        self.assertNotIn('turn/start',calls)

    def test_other_thread_or_setup_error_is_not_reclassified(self):
        for message in ('thread/resume failed: thread other-session already has an active writer',
                        'thread/resume failed: no rollout found for thread id original-session'):
            with self.subTest(message=message):
                calls=self.check_error('thread/resume',message,AppServerError)
                self.assertNotIn('turn/start',calls)
        # A matching-looking error from turn/start is never safe to retry here.
        calls=self.check_error('turn/start',
            'thread/resume failed: thread original-session already has an active writer',AppServerError)
        self.assertIn('turn/start',calls)


class RuntimeWaitTests(WebFixture):
    def setUp(self):
        super().setUp();(self.repo/'state/v3.json').write_text('{}');self.workspace=Workspace(self.repo)
        def baseline(s):
            aligned_fixture(s);s['requirements'][0]['status']='accepted'
        self.workspace.mutate('lamp',baseline)
        for key in ('alpha','beta'):
            self.workspace.action('lamp','outcome.create',{'key':key,'title':'Useful '+key,
                'purpose':'Deliver a useful result.','owner':key+' owner','success_criteria':'Inspect saved evidence.',
                'goal_ids':['g1'],'requirement_ids':[self.workspace.snapshot('lamp')['requirements'][0]['id']],'tags':[]})
        self.workspace.mutate('lamp',lambda s:s['outcomes']['alpha'].update(session_id='original-session'))
        self.calls=[];self.busy=True

    def runtime(self,provider=None,**options):
        def default(s,j,emit,stop):
            self.calls.append(deepcopy(j))
            if j.get('outcome_key')=='alpha' and self.busy:
                time.sleep(.015)
                raise ThreadWriterBusy(j['session_id'],'thread/resume failed: thread '+j['session_id']+' already has an active writer')
            emit('phase',{'turn_started_at':now()})
            return report()
        r=OutcomeRuntime(self.workspace,provider or default,**options)
        # Exercise due-time pumping explicitly, without wall-clock backoff delays.
        r.communication_stop.set();r.communication_supervisor.join(timeout=2)
        self.addCleanup(r.close);return r

    def submit(self,r,key='alpha',**extra):
        return r.submit('lamp','owner','Deliver only the authorized result.',outcome_key=key,**extra)

    def wait(self,r,job_id,attempts=1,state='backoff'):
        result=self.wait_for(lambda s:any(j['id']==job_id and j['status']=='queued'
            and j.get('runtime_wait',{}).get('attempts')==attempts and j['runtime_wait']['state']==state for j in s['jobs']))
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            if any(j['id']==job_id for j in r.work_pool()['queued']):return result
            time.sleep(.01)
        self.fail('Waiting job was not returned to the scheduler')

    def due(self,r,job_id):
        with r.lock:
            def update(s):
                j=next(j for j in s['jobs'] if j['id']==job_id)
                j['runtime_wait']['retry_at']='2000-01-01T00:00:00+00:00'
                return deepcopy(j)
            current=self.workspace.mutate('lamp',update)
            r._dispatch('lamp',current)

    def test_wait_releases_slot_preserves_account_and_prevents_same_owner_overtake(self):
        r=self.runtime(max_sessions=1)
        r.pause_project('lamp')
        plan={'purpose':'initial_allowance','reason':'Bound useful work.',
              'estimate':{'remaining_min_seconds':30,'remaining_max_seconds':180,'confidence':'medium','basis':'Existing result.'},
              'revision_ceiling_seconds':600,'review_after_seconds':0}
        job=self.submit(r,effort_limit_seconds=180,effort_plan=plan)
        self.workspace.mutate('lamp',lambda s:next(j for j in s['jobs'] if j['id']==job['id']).update(budget_used=40,turn_limit_seconds=90,turn_used_seconds=10))
        before=self.workspace.snapshot('lamp');r.resume_project('lamp');s=self.wait(r,job['id'])
        j=next(j for j in s['jobs'] if j['id']==job['id'])
        self.assertEqual((j['budget_used'],j['turn_used_seconds'],j['effort_account_id']),(40,10,job['id']))
        self.assertEqual(j['session_id'],'original-session');self.assertNotIn('started_at',j);self.assertNotIn('finished_at',j)
        self.assertNotIn('error',j);self.assertGreater(j['runtime_wait']['setup_seconds'],0)
        self.assertEqual(s['effort_accounts'],before['effort_accounts']);self.assertEqual(s.get('owner_returns',{}),{})
        self.assertFalse(s.get('communication_alerts'));self.assertEqual(r.work_pool()['running'],[])
        self.assertIn('Another Codex runtime',r.work_pool()['queued'][0]['queue_reason'])
        self.assertEqual(s['project_status']['label'],'Waiting for session access')
        later=self.submit(r,'alpha');beta=self.submit(r,'beta')
        self.wait_for(lambda s:next(j for j in s['jobs'] if j['id']==beta['id'])['status']=='complete')
        self.assertEqual(sum(j.get('outcome_key')=='alpha' for j in self.calls),1)
        self.busy=False;self.due(r,job['id'])
        s=self.wait_for(lambda s:next(j for j in s['jobs'] if j['id']==later['id'])['status']=='complete')
        owners=[j for j in self.calls if j.get('outcome_key')=='alpha']
        self.assertEqual([j['id'] for j in owners[:2]],[job['id'],job['id']])
        self.assertEqual(owners[1]['session_id'],'original-session')
        self.assertEqual((owners[1]['budget_used'],owners[1]['turn_used_seconds']),(40,10))
        self.assertEqual(next(j for j in s['jobs'] if j['id']==job['id'])['runtime_wait']['state'],'resolved')

    def test_persistent_contention_escalates_once_and_manual_retry_reuses_job(self):
        with patch('fab_sync.web.runtime_wait.MAX_ATTEMPTS',3):
            r=self.runtime();job=self.submit(r);self.wait(r,job['id'])
            self.due(r,job['id']);self.wait(r,job['id'],2)
            self.due(r,job['id']);s=self.wait(r,job['id'],3,'attention')
            self.assertEqual(s['decisions'],[]);self.assertEqual(len(s['communication_alerts']),1)
            self.assertEqual(s.get('owner_returns',{}),{})
            with r.lock:r._pump()
            self.assertEqual(len(self.calls),3)
            self.busy=False;retried=r.continue_task('lamp',job['id'])
            self.assertEqual(retried['id'],job['id'])
            s=self.wait_for(lambda s:next(j for j in s['jobs'] if j['id']==job['id'])['status']=='complete')
            record=next(j for j in s['jobs'] if j['id']==job['id'])
            self.assertEqual(record['runtime_wait']['total_attempts'],3)
            self.assertEqual(s['communication_alerts']['runtime-writer:'+job['id']]['status'],'resolved')
            self.assertEqual(s['decisions'],[])

    def test_runtime_attempt_identity_and_exit_evidence_survive_repeated_contention(self):
        sequence=[]
        def provider(s,j,emit,stop):
            identity='instance-'+str(len(sequence));sequence.append(identity)
            emit('phase',{'runtime_instance':{'id':identity,'pid':100+len(sequence),'managed_by':'FabSync','transport':'isolated_stdio'}})
            emit('phase',{'runtime_release':{'instance_id':identity,'process_exit_confirmed':True,'exit_code':0,'at':now()}})
            raise ThreadWriterBusy(j['session_id'],'Existing owner writer remains unavailable.')
        r=self.runtime(provider);job=self.submit(r);self.wait(r,job['id'])
        self.due(r,job['id']);s=self.wait(r,job['id'],2)
        saved=next(j for j in s['jobs'] if j['id']==job['id'])
        self.assertEqual([a['id'] for a in saved['runtime_attempts']],sequence)
        self.assertTrue(all(a['release']['process_exit_confirmed'] for a in saved['runtime_attempts']))
        self.assertEqual(saved['runtime_wait']['state'],'backoff')

    def test_wait_survives_idle_restart_without_duplicating_execution(self):
        r=self.runtime();job=self.submit(r);self.wait(r,job['id']);r.close()
        recovered=self.runtime();recovered.recover()
        self.assertEqual(len(self.calls),1)
        pool=recovered.work_pool();self.assertEqual([j['id'] for j in pool['queued']],[job['id']])
        self.busy=False;self.due(recovered,job['id'])
        self.wait_for(lambda s:next(j for j in s['jobs'] if j['id']==job['id'])['status']=='complete')
        self.assertEqual(len([j for j in self.calls if j.get('outcome_key')=='alpha']),2)

    def test_pause_and_stop_prevent_automatic_access_retry(self):
        r=self.runtime();job=self.submit(r);self.wait(r,job['id'])
        r.pause_project('lamp')
        with r.lock:r._pump()
        s=self.workspace.snapshot('lamp');self.assertEqual(s['jobs'][0]['status'],'held')
        self.assertFalse(r.work_pool()['queued']);self.assertEqual(len(self.calls),1)
        r.resume_project('lamp');self.due(r,job['id']);self.wait(r,job['id'],2)
        r.cancel('lamp',job['id'])
        with r.lock:r._pump()
        self.assertFalse(r.work_pool()['queued'])
        self.assertEqual(self.workspace.snapshot('lamp')['jobs'][0]['runtime_wait']['state'],'cancelled')

    def test_retry_rechecks_scope_framework_and_session_identity_before_provider(self):
        for field in ('scope','framework','session','requirements'):
            with self.subTest(field=field):
                r=self.runtime();job=self.submit(r);self.wait(r,job['id'])
                before=len(self.calls)
                def change(s):
                    if field=='scope':s['outcomes']['alpha']['scope_revision']+=1
                    elif field=='framework':s['framework']['revision']+=1
                    elif field=='session':s['outcomes']['alpha']['session_id']='replacement-session'
                    else:s['requirements'][0]['text']='Changed accepted requirement.'
                self.workspace.mutate('lamp',change);self.due(r,job['id'])
                s=self.wait_for(lambda s:next(j for j in s['jobs'] if j['id']==job['id'])['status']=='failed')
                self.assertEqual(len([j for j in self.calls[before:] if j.get('outcome_key')=='alpha']),0)
                self.assertEqual(next(j for j in s['jobs'] if j['id']==job['id'])['runtime_wait']['state'],'blocked')
                r.close()
                # Restore a baseline for the next independently rejected retry.
                self.workspace.mutate('lamp',lambda s:(s['outcomes']['alpha'].update(scope_revision=1,session_id='original-session'),
                    s['framework'].update(revision=1),s['requirements'][0].update(text='Beautiful')))

    def test_post_turn_error_is_never_automatically_retried(self):
        def provider(s,j,emit,stop):
            if not j.get('outcome_key'):return report()
            emit('phase',{'turn_started_at':now()})
            raise ThreadWriterBusy(j['session_id'],'A writer message after model start is not a retryable startup failure.')
        r=self.runtime(provider);job=self.submit(r)
        s=self.wait_for(lambda s:next(j for j in s['jobs'] if j['id']==job['id'])['status']=='failed')
        record=next(j for j in s['jobs'] if j['id']==job['id'])
        self.assertNotIn('runtime_wait',record)

    def test_pause_during_resume_setup_holds_wait_and_finishes_pause(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,emit,stop):
            entered.set();release.wait(3)
            raise ThreadWriterBusy(j['session_id'],'Owner runtime is holding the writer.')
        r=self.runtime(provider);job=self.submit(r);self.assertTrue(entered.wait(2))
        r.pause_project('lamp');release.set()
        s=self.wait_for(lambda s:s['project_status']['state']=='paused')
        record=next(j for j in s['jobs'] if j['id']==job['id'])
        self.assertEqual(record['status'],'held');self.assertNotIn('started_at',record)
        self.assertEqual(record['runtime_wait']['attempts'],1)
        self.assertFalse(r.work_pool()['queued'])
