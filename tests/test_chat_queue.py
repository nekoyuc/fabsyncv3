"""Messages wait in order without overlapping an owner's or Guide's execution."""
import json
import threading

from test_web import WebFixture
from test_outcomes import report
from framework_fixture import aligned_fixture
from fab_sync.web.workspace import Workspace
from fab_sync.web.guide import GuideRuntime, build_guide_context
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.app_server import AppServerError


class ChatQueueTests(WebFixture):
    def setUp(self):
        super().setUp()
        (self.repo/'state/v3.json').write_text('{}')
        self.workspace=Workspace(self.repo)
        self.workspace.mutate('lamp',aligned_fixture)

    def test_thread_created_without_a_turn_is_not_saved_for_reuse(self):
        def provider(s,j,emit,stop):
            emit('phase',{'thread_id':'unpersisted-thread'})
            raise AppServerError('Startup inventory rejected before the first turn.')
        runtime=OutcomeRuntime(self.workspace,provider)
        self.addCleanup(runtime.close)
        runtime.submit('lamp','orchestrator','Start project')
        saved=self.wait_for(lambda s:s['jobs'] and all(j['status']=='failed' for j in s['jobs']))
        self.assertEqual(saved['jobs'][0]['thread_id'],'unpersisted-thread')
        self.assertFalse(saved.get('orchestrator_session_id'))

    def test_orchestrator_messages_wait_and_reuse_the_latest_session(self):
        entered=threading.Event();release=threading.Event();calls=[]
        def provider(s,j,emit,stop):
            calls.append((j['prompt'],j.get('session_id')))
            emit('phase',{'session_id':'same-orchestrator'})
            if len(calls)==1:entered.set();release.wait(5)
            return report()
        runtime=OutcomeRuntime(self.workspace,provider,max_sessions=3)
        self.addCleanup(runtime.close);self.addCleanup(release.set)
        first=runtime.submit('lamp','orchestrator','First message')
        self.assertTrue(entered.wait(2))
        later=[runtime.submit('lamp','orchestrator',m) for m in ('Second message','Third message')]
        self.assertEqual([j['status'] for j in later],['queued','queued'])
        self.assertEqual(len(calls),1)
        saved=self.workspace.snapshot('lamp')
        self.assertEqual([m['text'] for m in saved['chats']['orchestrator'] if m['role']=='human'],
                         ['First message','Second message','Third message'])
        release.set()
        self.wait_for(lambda s:all(j['status']=='complete' for j in s['jobs']))
        self.assertEqual([p for p,_ in calls],['First message','Second message','Third message'])
        self.assertEqual([session for _,session in calls[1:]],['same-orchestrator']*2)

    def test_guide_queue_is_serial_and_later_questions_do_not_leak_backwards(self):
        entered=threading.Event();release=threading.Event();contexts=[]
        def provider(s,j,emit,stop):
            contexts.append((j['prompt'],build_guide_context(s,j)))
            if len(contexts)==1:entered.set();release.wait(5)
            return {'headline':j['prompt'],'answer':'Answer to '+j['prompt']}
        runtime=GuideRuntime(self.workspace,provider)
        self.addCleanup(runtime.close);self.addCleanup(release.set)
        runtime.submit('lamp','First question');self.assertTrue(entered.wait(2))
        runtime.submit('lamp','Second question');runtime.submit('lamp','Third question')
        self.assertEqual(len(contexts),1)
        release.set()
        self.wait_for(lambda s:len(s['guide_jobs'])==3 and all(j['status']=='complete' for j in s['guide_jobs']))
        self.assertEqual([q for q,_ in contexts],['First question','Second question','Third question'])
        self.assertIn('Answer to First question',contexts[1][1])
        self.assertNotIn('Third question',contexts[1][1])
        self.assertEqual(self.workspace.snapshot('lamp')['jobs'],[])

    def test_cancelled_guide_queue_entry_frees_capacity_and_never_executes(self):
        entered=threading.Event();release=threading.Event();calls=[]
        def provider(s,j,emit,stop):
            calls.append(j['prompt']);entered.set();release.wait(5)
            return {'headline':'Answer','answer':j['prompt']}
        runtime=GuideRuntime(self.workspace,provider)
        self.addCleanup(runtime.close);self.addCleanup(release.set)
        runtime.submit('lamp','Running');self.assertTrue(entered.wait(2))
        queued=[runtime.submit('lamp','Queued '+str(i)) for i in range(7)]
        with self.assertRaisesRegex(ValueError,'8 pending'):runtime.submit('lamp','Overflow')
        runtime.cancel('lamp',queued[0]['id'])
        saved=self.workspace.snapshot('lamp')
        self.assertEqual(next(j for j in saved['guide_jobs'] if j['id']==queued[0]['id'])['status'],'cancelled')
        runtime.submit('lamp','Replacement')
        release.set()
        self.wait_for(lambda s:all(j['status'] in {'complete','cancelled'} for j in s['guide_jobs']))
        self.assertNotIn('Queued 0',calls)
        self.assertEqual(calls,['Running']+['Queued '+str(i) for i in range(1,7)]+['Replacement'])
