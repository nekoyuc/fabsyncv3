"""Answer delivery and task lifetime regressions, without real Codex sessions."""
import threading
import os
import sys
import time
from unittest.mock import patch

from test_web import WebFixture, response
import test_web as fixtures
from fab_sync.app_server import AppServerError
from fab_sync.web.agents import AgentTimeout, CodexProvider, CoordinationClient


class AnswerDeliveryTests(WebFixture):
    def questions(self):
        self.workspace.mutate('lamp', lambda s:s['decisions'].extend([
            {'id':'size','channel':'orchestrator','status':'pending','headline':'Size?'},
            {'id':'finish','channel':'owner','status':'pending','headline':'Finish?'},
        ]))
        return [{'id':'size','answer':'Small prints first.'},{'id':'finish','answer':'Natural oak.'}]

    def test_batch_queues_behind_busy_orchestrator_without_consuming_other_slot(self):
        answers = self.questions()
        release = threading.Event()
        self.addCleanup(release.set)
        received = []
        def provider(state, job, emit, stop):
            if job['prompt'] == 'Existing work':
                release.wait(3)
            else:
                received.append((job, state['decisions']))
            return response(decisions=[])
        runtime = self.runtime(provider, max_sessions=2)
        runtime.submit('lamp', 'orchestrator', 'Existing work')
        self.wait_for(lambda s:s['jobs'][0]['status']=='running')
        batch = runtime.answer_decisions('lamp', answers, 'request-1')
        self.assertEqual(runtime.answer_decisions('lamp', answers, 'request-1')['id'], batch['id'])
        research = runtime.submit('lamp', 'owner', 'Independent research')
        self.wait_for(lambda s:next(j for j in s['jobs'] if j['id']==research['id'])['status']=='complete')
        state = self.workspace.snapshot('lamp')
        self.assertEqual(len(state['jobs']), 3)
        self.assertEqual(state['jobs'][1]['status'], 'queued')
        self.assertTrue(all(d['continuation_job_id']==batch['id'] for d in state['decisions']))
        release.set()
        self.wait_for(lambda s:all(j['status']=='complete' for j in s['jobs']))
        followup = next(item for item in received if item[0]['id']==batch['id'])
        self.assertEqual([d['answer'] for d in followup[1]], [a['answer'] for a in answers])
        self.assertIn('Small prints first.', followup[0]['prompt'])
        self.assertIn('Natural oak.', followup[0]['prompt'])

    def test_invalid_or_stale_batch_saves_nothing(self):
        answers=self.questions()
        runtime=self.runtime(lambda *args:response(decisions=[]))
        for invalid in [[], answers+[answers[0]], [answers[0],{'id':'missing','answer':'No'}]]:
            with self.assertRaises(ValueError):
                runtime.answer_decisions('lamp', invalid, 'invalid')
        state=self.workspace.snapshot('lamp')
        self.assertEqual(state['jobs'], [])
        self.assertTrue(all(d['status']=='pending' for d in state['decisions']))
        self.workspace.action('lamp','decision',answers[1])
        with self.assertRaises(ValueError):
            runtime.answer_decisions('lamp', answers, 'stale')
        self.assertEqual(self.workspace.snapshot('lamp')['decisions'][0]['status'],'pending')

    def test_paused_batch_survives_restart_and_runs_once_on_resume(self):
        answers=self.questions()
        called=[]
        runtime=self.runtime(lambda s,j,*args:(called.append(j['id']),response(decisions=[]))[1])
        runtime.pause_project('lamp')
        batch=runtime.answer_decisions('lamp', answers, 'held-batch')
        self.assertEqual(batch['status'],'held')
        self.assertEqual(called,[])
        runtime.close()
        resumed=self.runtime(lambda s,j,*args:(called.append(j['id']),response(decisions=[]))[1])
        resumed.recover()
        self.assertEqual(resumed.answer_decisions('lamp', answers,'held-batch')['id'],batch['id'])
        resumed.resume_project('lamp')
        self.wait_for(lambda s:s['jobs'][0]['status']=='complete')
        self.assertEqual(called,[batch['id']])

    def test_hard_limit_preserves_files_and_continuation_is_idempotent(self):
        partial=self.project/'partial.md'
        def failed(state,job,*args):
            partial.write_text('# Saved intermediate result')
            raise AgentTimeout('task_timeout','Hard time limit reached')
        runtime=self.runtime(failed)
        job=runtime.submit('lamp','owner','Build a plan')
        state=self.wait_for(lambda s:s['jobs'][0]['status']=='failed')
        self.assertEqual(state['jobs'][0]['error_kind'],'task_timeout')
        self.assertTrue(partial.exists())
        runtime.pause_project('lamp')
        follow=runtime.continue_task('lamp',job['id'])
        self.assertEqual(follow['status'],'held')
        self.assertIn('First inspect existing project files',follow['prompt'])
        self.assertEqual(runtime.continue_task('lamp',job['id'])['id'],follow['id'])
        runtime.provider=lambda *args:response(decisions=[])
        runtime.resume_project('lamp')
        self.wait_for(lambda s:s['jobs'][-1]['status']=='complete')
        self.assertEqual(partial.read_text(),'# Saved intermediate result')


class TaskLifetimeTests(WebFixture):
    def setup_turn(self):
        return fixtures.AgentAccessTests.fake_client(self), self.workspace.snapshot('lamp'), {
            'channel':'owner','role':'manager','prompt':'Make progress'}

    def test_long_and_quiet_notices_do_not_stop_or_message_the_agent(self):
        client,state,job=self.setup_turn()
        clock=[0.0]; polls=[0]; events=[]
        original=client._receive
        def receive(deadline):
            polls[0]+=1
            if polls[0]<=3:
                clock[0]=deadline
                raise AppServerError('Timed out waiting for Codex App Server')
            return original(deadline)
        client._receive=receive
        with patch('fab_sync.web.agents.time.monotonic',side_effect=lambda:clock[0]):
            result=CodexProvider(self.repo,timeout=10800,long_task_after=30,idle_warning_after=10)._turn(
                client,state,job,lambda kind,data:events.append((kind,data)),threading.Event())
        self.assertEqual(result['headline'],'Review the finish')
        self.assertTrue(any('long_running_at' in data for kind,data in events if kind=='phase'))
        self.assertTrue(any(data.get('quiet_since') for kind,data in events if kind=='phase'))
        self.assertTrue(any('quiet_since' in data and data['quiet_since'] is None for kind,data in events if kind=='phase'))
        self.assertEqual(sum(method=='turn/start' for method,_ in client.calls),1)
        self.assertFalse(any(method in {'turn/steer','turn/interrupt'} for method,_ in client.calls))

    def test_only_hard_limit_ends_a_silent_turn(self):
        client,state,job=self.setup_turn()
        clock=[0.0]; events=[]
        def receive(deadline):
            clock[0]=deadline
            raise AppServerError('Timed out waiting for Codex App Server')
        client._receive=receive
        with patch('fab_sync.web.agents.time.monotonic',side_effect=lambda:clock[0]):
            with self.assertRaises(AgentTimeout) as error:
                CodexProvider(self.repo,timeout=60,long_task_after=15,idle_warning_after=10)._turn(
                    client,state,job,lambda k,d:events.append((k,d)),threading.Event())
        self.assertEqual(error.exception.kind,'task_timeout')
        self.assertEqual(clock[0],60)
        self.assertIn('hard limit',str(error.exception))
        self.assertTrue(any('long_running_at' in d for k,d in events if k=='phase'))

    def test_exiting_session_stops_its_tool_process_group(self):
        if os.name != 'posix':
            self.skipTest('POSIX process-group cleanup')
        marker=self.project/'child-pid.txt'
        script=("import subprocess,sys,time; from pathlib import Path; "
                "child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
                f"Path({str(marker)!r}).write_text(str(child.pid)); time.sleep(60)")
        client=CoordinationClient(project_root=self.repo,run_root=self.project)
        client.command=lambda:[sys.executable,'-c',script]
        with client:
            deadline=time.monotonic()+3
            while not marker.exists() and time.monotonic()<deadline:
                time.sleep(.01)
            self.assertTrue(marker.exists())
            child=int(marker.read_text())
            self.assertEqual(os.getpgid(child),client._process.pid)
        self.assertIsNotNone(client._process.poll())
        def stopped():
            try:
                return fixtures.Path(f'/proc/{child}/stat').read_text().split()[2]=='Z'
            except FileNotFoundError:
                return True
        deadline=time.monotonic()+2
        while not stopped() and time.monotonic()<deadline:
            time.sleep(.01)
        self.assertTrue(stopped(),'Tool child must stop along with its session')

    def test_startup_timeout_is_distinct(self):
        client,state,job=self.setup_turn()
        client.initialize=lambda:(_ for _ in ()).throw(AppServerError('Timed out waiting for Codex App Server'))
        with self.assertRaises(AgentTimeout) as error:
            CodexProvider(self.repo)._turn(client,state,job,lambda *args:None,threading.Event())
        self.assertEqual(error.exception.kind,'startup_timeout')
