from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import threading
import time
from unittest.mock import patch

from test_web import WebFixture
from test_outcomes import report
from framework_fixture import aligned_fixture
from fab_sync.project_registry import register_project
from fab_sync.web.workspace import Workspace
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web.server import main


class SessionLimitTests(WebFixture):
    def setUp(self):
        super().setUp();(self.repo/'state/v3.json').write_text('{}')
        for slug in ('second','third'):
            path=self.base/'projects'/slug;path.mkdir();register_project(self.repo,path,slug)
        self.workspace=Workspace(self.repo)
        for slug in ('lamp','second','third'):
            def baseline(s):
                s['requirements']=[{'id':'R1','text':'Produce a useful fixture result.',
                    'verification':'Inspect its output.','status':'accepted','source':'Fixture'}]
                aligned_fixture(s)
            self.workspace.mutate(slug,baseline)
            for key in ('a','b','c','d'):
                self.workspace.action(slug,'outcome.create',{'key':key,'title':'Result '+key,'owner':key+' owner',
                    'purpose':'Produce an independent useful result.','success_criteria':'Inspect the saved result.',
                    'goal_ids':['g1'],'requirement_ids':['R1'],'tags':[]})
        self.gates={};self.active=Counter();self.peak=Counter();self.total_peak=0;self.guard=threading.Lock()

    def runtime(self,**options):
        def provider(s,j,emit,stop):
            slug=s['slug']
            with self.guard:
                self.active[slug]+=1;self.peak[slug]=max(self.peak[slug],self.active[slug])
                self.total_peak=max(self.total_peak,sum(self.active.values()))
            try:
                while not self.gates[j['prompt']].wait(.01):
                    if stop.is_set():break
                return report()
            finally:
                with self.guard:self.active[slug]-=1
        runtime=OutcomeRuntime(self.workspace,provider,**options)
        self.addCleanup(runtime.close)
        self.addCleanup(lambda:[gate.set() for gate in self.gates.values()])
        return runtime

    def submit(self,r,slug,key=None):
        prompt=slug+'-'+(key or 'orchestrator');self.gates[prompt]=threading.Event()
        return r.submit(slug,'owner' if key else 'orchestrator',prompt,outcome_key=key)

    def wait_pool(self,r,predicate):
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            pool=r.work_pool()
            if predicate(pool):return pool
            time.sleep(.01)
        self.fail('Scheduler did not reach the expected state: '+str(r.work_pool()))

    def release_all(self,r):
        for gate in self.gates.values():gate.set()
        self.wait_pool(r,lambda p:not p['running'] and not p['queued'])

    def test_three_per_project_includes_orchestrator_and_leaves_global_room(self):
        r=self.runtime()
        self.submit(r,'lamp');self.submit(r,'lamp','a');self.submit(r,'lamp','b');last=self.submit(r,'lamp','c')
        p=self.wait_pool(r,lambda p:len(p['running'])==3 and len(p['queued'])==1)
        self.assertEqual((p['limit'],p['project_limit']),(6,3))
        self.assertEqual(p['queued'][0]['id'],last['id'])
        self.assertIn('3 work-session slots for this project',p['queued'][0]['queue_reason'])
        for key in ('a','b','c'):self.submit(r,'second',key)
        p=self.wait_pool(r,lambda p:len(p['running'])==6)
        self.assertEqual(Counter(j['project_slug'] for j in p['running']),{'lamp':3,'second':3})
        self.release_all(r)
        self.assertLessEqual(self.total_peak,6);self.assertTrue(all(n<=3 for n in self.peak.values()))

    def test_six_total_and_free_slot_prefers_waiting_third_project(self):
        r=self.runtime()
        for slug in ('lamp','second'):
            for key in ('a','b','c'):self.submit(r,slug,key)
        fourth=self.submit(r,'lamp','d');third=self.submit(r,'third','a')
        p=self.wait_pool(r,lambda p:len(p['running'])==6 and len(p['queued'])==2 and self.total_peak==6)
        queued=next(j for j in p['queued'] if j['id']==third['id'])
        self.assertIn('All shared',queued['queue_reason'])
        self.gates['lamp-a'].set()
        p=self.wait_pool(r,lambda p:any(j['id']==third['id'] for j in p['running']))
        self.assertEqual(Counter(j['project_slug'] for j in p['running']),{'lamp':2,'second':3,'third':1})
        self.assertTrue(any(j['id']==fourth['id'] for j in p['queued']))
        self.release_all(r)
        self.assertEqual(self.total_peak,6);self.assertTrue(all(n<=3 for n in self.peak.values()))

    def test_stopped_task_releases_project_slot_for_queued_owner(self):
        r=self.runtime();jobs=[self.submit(r,'lamp',key) for key in ('a','b','c')]
        queued=self.submit(r,'lamp','d')
        self.wait_pool(r,lambda p:len(p['running'])==3 and len(p['queued'])==1)
        self.wait_for(lambda s:all(j['status']=='running' for j in s['jobs'][:3]))
        r.cancel('lamp',jobs[0]['id'])
        p=self.wait_pool(r,lambda p:any(j['id']==queued['id'] for j in p['running']))
        self.assertEqual(len(p['running']),3);self.assertFalse(p['queued'])
        self.release_all(r)
        self.assertLessEqual(self.peak['lamp'],3)

    def test_startup_defaults_and_explicit_limits(self):
        with patch('fab_sync.web.v3_runtime.V3Runtime') as runtime,patch('fab_sync.web.server.WebServer'),redirect_stdout(StringIO()):
            main(['--fabsync-root',str(self.repo)])
            self.assertEqual(runtime.call_args.kwargs,{'max_sessions':6,'max_project_sessions':3})
            main(['--fabsync-root',str(self.repo),'--max-agent-sessions','5','--max-project-agent-sessions','2'])
            self.assertEqual(runtime.call_args.kwargs,{'max_sessions':5,'max_project_sessions':2})
