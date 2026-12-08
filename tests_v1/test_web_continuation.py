"""Automatic coordination after manager batches, without real model turns."""
import threading
from unittest.mock import patch

from test_web import WebFixture, response
from fab_sync.web.agents import AgentTimeout


def assignment(channel='research', task='Inspect the evidence'):
    return {'task':task,'model':'fixture','model_reason':'Bounded test task'}


def report(**changes):
    return response(status='complete', decisions=[], **changes)


class ManagerContinuationTests(WebFixture):
    def test_design_result_starts_procuring_while_discovery_continues(self):
        discovery_done=threading.Event();procuring_done=threading.Event();procuring_started=threading.Event()
        self.addCleanup(discovery_done.set);self.addCleanup(procuring_done.set)
        reviews=[]
        def provider(state,job,emit,stop):
            if job['trigger']=='project_start':
                return report(assignments=[assignment('discovery','Determine part color'),
                                           assignment('designing','Pair the switch and light')])
            if job['channel']=='owner':discovery_done.wait(5)
            if job['channel']=='owner':procuring_started.set();procuring_done.wait(5)
            if job['trigger']=='manager_results':
                returned=[j for j in state['jobs'] if j['id'] in job['review_result_ids']]
                reviews.append([j['channel'] for j in returned])
                self.assertTrue(all(j['status']=='complete' for j in returned))
                self.assertTrue(all(j['summary']=='Saved manager evidence' for j in returned))
                if any(j['channel']=='owner' for j in returned):
                    return report(assignments=[assignment('procuring','Source the decided switch and light')])
                return report(summary='All currently authorized work is complete.' if any(j['channel']=='owner' for j in returned)
                              else 'Waiting for the independent color result.')
            return report(summary='Saved manager evidence')
        runtime=self.runtime(provider,max_sessions=3)
        runtime.start_project('lamp')
        self.assertTrue(procuring_started.wait(3),'Procuring must start before Discovery returns')
        s=self.workspace.snapshot('lamp')
        self.assertEqual(next(j for j in s['jobs'] if j['channel']=='owner')['status'],'running')
        procuring_done.set()
        self.wait_for(lambda s:s.get('coordination_outcome',{}).get('summary')=='Waiting for the independent color result.')
        self.assertEqual(self.workspace.snapshot('lamp')['project_status']['state'],'running')
        discovery_done.set()
        s=self.wait_for(lambda s:len(s['jobs'])==7 and all(j['status']=='complete' for j in s['jobs']))
        self.assertEqual(reviews,[['designing'],['procuring'],['discovery']])
        self.assertEqual(s['project_status']['detail'],'All currently authorized work is complete.')
        self.assertEqual(s['project_control']['last_action'],'start')
        for parent in [j for j in s['jobs'] if j.get('assignments')]:
            self.assertTrue(parent['review_job_id']);self.assertFalse(parent['review_pending'])
        for job in s['jobs']:
            messages=[m for m in s['chats'][job['channel']] if m.get('job_id')==job['id']]
            self.assertEqual(len(messages),2,'Each task links its incoming instructions and returned report')
            self.assertEqual(messages[-1]['role'],'assistant')
            self.assertEqual(messages[-1]['headline'],job['headline'])
        with runtime.lock:
            self.assertIsNone(self.workspace.mutate('lamp',runtime._queue_manager_review))
        self.assertEqual(len(self.workspace.snapshot('lamp')['jobs']),7)

    def test_result_arriving_during_review_gets_next_review_without_changing_current_context(self):
        a=threading.Event();b=threading.Event();review_done=threading.Event();review_started=threading.Event()
        for e in [a,b,review_done]:self.addCleanup(e.set)
        reviewed=[]
        def provider(state,job,emit,stop):
            if job['trigger']=='project_start':return report(assignments=[assignment('research'),assignment('planning')])
            if job['channel']=='owner':a.wait(5)
            if job['channel']=='owner':b.wait(5)
            if job['trigger']=='manager_results':
                ids=list(job['review_result_ids']);reviewed.append(ids)
                if len(reviewed)==1:
                    review_started.set();review_done.wait(5)
                    self.assertEqual(job['review_result_ids'],ids)
            return report()
        runtime=self.runtime(provider,max_sessions=3);runtime.start_project('lamp')
        self.wait_for(lambda s:sum(j['status']=='running' and j['channel']!='orchestrator' for j in s['jobs'])==2)
        a.set();self.assertTrue(review_started.wait(2));b.set()
        s=self.wait_for(lambda s:len([j for j in s['jobs'] if j['trigger']=='manager_results'])==2)
        self.assertEqual(sum(j['channel']=='orchestrator' and j['status']=='running' for j in s['jobs']),1)
        self.assertEqual(len(reviewed),1)
        review_done.set()
        s=self.wait_for(lambda s:all(j['status']=='complete' for j in s['jobs']))
        self.assertEqual(len(reviewed),2)
        self.assertTrue(set(reviewed[0]).isdisjoint(reviewed[1]))
        self.assertEqual(sum(map(len,reviewed)),2)

    def test_pause_holds_review_and_resume_survives_restart(self):
        release=threading.Event();self.addCleanup(release.set)
        def provider(state,job,emit,stop):
            if job['trigger']=='project_start':return report(assignments=[assignment()])
            release.wait(3)
            self.assertFalse(stop.is_set())
            return report()
        runtime=self.runtime(provider)
        runtime.start_project('lamp')
        self.wait_for(lambda s:any(j['channel']=='owner' and j['status']=='running' for j in s['jobs']))
        runtime.pause_project('lamp');release.set()
        s=self.wait_for(lambda s:s['project_status']['state']=='paused')
        reviews=[j for j in s['jobs'] if j['trigger']=='manager_results']
        self.assertEqual(len(reviews),1);self.assertEqual(reviews[0]['status'],'held')
        runtime.close()
        called=[]
        def resumed_provider(state,job,*args):
            called.append(job['id']);return report(summary='Review finished.')
        resumed=self.runtime(resumed_provider);resumed.recover()
        self.assertEqual(called,[])
        resumed.resume_project('lamp')
        self.wait_for(lambda s:all(j['status']=='complete' for j in s['jobs']))
        self.assertEqual(called,[reviews[0]['id']])

    def test_results_queue_behind_busy_orchestrator_and_coalesce_without_losing_batches(self):
        release=threading.Event();self.addCleanup(release.set)
        a=threading.Event();b=threading.Event();self.addCleanup(a.set);self.addCleanup(b.set)
        reviews=[]
        def provider(state,job,emit,stop):
            if job['prompt']=='First coordination':return report(assignments=[assignment('research')])
            if job['prompt']=='Second coordination':return report(assignments=[assignment('planning')])
            if job['prompt']=='Human direction':release.wait(3);return report()
            if job['channel']=='owner':a.wait(3);return report(summary='Research saved')
            if job['channel']=='owner':b.wait(3);return report(summary='Planning saved')
            if job['trigger']=='manager_results':reviews.append(job.copy());return report()
            return report()
        runtime=self.runtime(provider,max_sessions=3)
        first=runtime.submit('lamp','orchestrator','First coordination')
        self.wait_for(lambda s:s['jobs'][0]['status']=='complete')
        second=runtime.submit('lamp','orchestrator','Second coordination')
        self.wait_for(lambda s:next(j for j in s['jobs'] if j['id']==second['id'])['status']=='complete')
        human=runtime.submit('lamp','orchestrator','Human direction')
        self.wait_for(lambda s:next(j for j in s['jobs'] if j['id']==human['id'])['status']=='running')
        a.set();b.set()
        s=self.wait_for(lambda s:any(len(j.get('review_batches',[]))==2 for j in s['jobs']))
        queued=[j for j in s['jobs'] if j['trigger']=='manager_results']
        self.assertEqual(len(queued),1);self.assertEqual(queued[0]['status'],'queued')
        self.assertEqual(reviews,[])
        release.set()
        self.wait_for(lambda s:all(j['status']=='complete' for j in s['jobs']))
        self.assertEqual(len(reviews),1)
        self.assertCountEqual(reviews[0]['review_batches'],[first['id'],second['id']])

    def test_failed_manager_is_reported_once_and_blocker_is_visible(self):
        seen=[]
        def provider(state,job,emit,stop):
            if job['trigger']=='project_start':return report(assignments=[assignment()])
            if job['channel']=='owner':raise AgentTimeout('task_timeout','Hard time limit reached')
            seen.extend(j for j in state['jobs'] if j.get('parent') in job['review_batches'])
            return response(status='blocked',decisions=[],summary='Review the timed-out research task before continuing.')
        runtime=self.runtime(provider);runtime.start_project('lamp')
        s=self.wait_for(lambda s:s['project_status']['state']=='blocked')
        self.assertEqual(len(s['jobs']),3)
        self.assertEqual(seen[0]['error_kind'],'task_timeout')
        self.assertEqual(s['project_status']['label'],'Waiting on a prerequisite')
        self.assertIn('timed-out',s['project_status']['detail'])

    def test_project_stop_suppresses_continuation_and_does_not_resurrect_it(self):
        def provider(state,job,emit,stop):
            if job['trigger']=='project_start':return report(assignments=[assignment()])
            if job['channel']=='owner':stop.wait(3)
            return report()
        runtime=self.runtime(provider);runtime.start_project('lamp')
        self.wait_for(lambda s:any(j['channel']=='owner' and j['status']=='running' for j in s['jobs']))
        runtime.stop_project('lamp')
        self.wait_for(lambda s:s['project_status']['state']=='stopped')
        runtime.submit('lamp','owner','Unrelated human task')
        s=self.wait_for(lambda s:s['jobs'][-1]['status']=='complete')
        self.assertFalse(any(j['trigger']=='manager_results' for j in s['jobs']))

    def test_individual_stop_prevents_automatic_reassignment(self):
        def provider(state,job,emit,stop):
            if job['trigger']=='project_start':return report(assignments=[assignment()])
            stop.wait(3);return report()
        runtime=self.runtime(provider);runtime.start_project('lamp')
        s=self.wait_for(lambda s:any(j['channel']=='owner' and j['status']=='running' for j in s['jobs']))
        runtime.cancel('lamp',s['jobs'][-1]['id'])
        s=self.wait_for(lambda s:s['jobs'][-1]['status']=='cancelled')
        self.assertEqual(len(s['jobs']),2)
        self.assertFalse(s['jobs'][0]['review_pending'])

    def test_restart_never_replays_interrupted_batches_on_unrelated_work(self):
        self.workspace.mutate('lamp',lambda s:s['jobs'].extend([
            {'id':'parent','channel':'orchestrator','status':'complete','review_pending':True,'assignment_dispatch_complete':True},
            {'id':'child','channel':'owner','parent':'parent','status':'running'}]))
        runtime=self.runtime(lambda *args:report());runtime.recover()
        runtime.submit('lamp','owner','Unrelated task')
        s=self.wait_for(lambda s:s['jobs'][-1]['status']=='complete')
        self.assertEqual(len(s['jobs']),3)
        self.assertEqual(s['jobs'][1]['status'],'interrupted')
        self.assertFalse(s['jobs'][0]['review_pending'])

    def test_launch_failures_do_not_create_an_automatic_retry_loop(self):
        runtime=self.runtime(lambda *args:report(assignments=[assignment()]))
        original=runtime.submit
        def reject_child(slug,channel,prompt,**kwargs):
            if kwargs.get('parent'):raise ValueError('Manager unavailable')
            return original(slug,channel,prompt,**kwargs)
        with patch.object(runtime,'submit',side_effect=reject_child):
            runtime.start_project('lamp')
            s=self.wait_for(lambda s:s['project_status']['state']=='blocked')
        self.assertEqual(len(s['jobs']),1)
        self.assertEqual(s['jobs'][0]['assignment_errors'][0]['error'],'Manager unavailable')
        self.assertIn('could start',s['project_status']['detail'])

    def test_no_assignments_does_not_requeue_orchestrator(self):
        runtime=self.runtime(lambda *args:report(summary='Waiting for a real camera before the next test.'))
        runtime.start_project('lamp')
        s=self.wait_for(lambda s:s['jobs'][0]['status']=='complete')
        self.assertEqual(len(s['jobs']),1)
        self.assertEqual(s['project_status']['detail'],'Waiting for a real camera before the next test.')

    def test_human_continuation_of_failed_manager_returns_new_result_for_coordination(self):
        def provider(state,job,emit,stop):
            if job['trigger']=='project_start':return report(assignments=[assignment()])
            if job['channel']=='owner' and job['trigger']!='task_continue':raise RuntimeError('Needs a repaired input')
            if job['trigger']=='manager_results':
                result=next(j for j in state['jobs'] if j['id'] in job['review_result_ids'])
                return response(status='blocked' if result['status']=='failed' else 'complete',decisions=[],summary='Reviewed '+result['status'])
            return report()
        runtime=self.runtime(provider);runtime.start_project('lamp')
        s=self.wait_for(lambda s:s['project_status']['state']=='blocked')
        original=next(j for j in s['jobs'] if j['channel']=='owner')
        retry=runtime.continue_task('lamp',original['id'])
        s=self.wait_for(lambda s:len(s['jobs'])==5 and s['jobs'][-1]['status']=='complete')
        reviews=[j for j in s['jobs'] if j['trigger']=='manager_results']
        self.assertEqual(reviews[0]['review_result_ids'],[original['id']])
        self.assertEqual(reviews[1]['review_result_ids'],[retry['id']])
        self.assertEqual(s['project_status']['detail'],'Reviewed complete')

    def test_human_continuation_of_failed_review_retains_result_context(self):
        contexts=[]
        def provider(state,job,emit,stop):
            if job['trigger']=='project_start':return report(assignments=[assignment()])
            if job['trigger']=='manager_results':raise RuntimeError('Review service unavailable')
            if job['trigger']=='task_continue':contexts.append(job.copy())
            return report()
        runtime=self.runtime(provider);runtime.start_project('lamp')
        s=self.wait_for(lambda s:s['project_status']['state']=='failed')
        review=next(j for j in s['jobs'] if j['trigger']=='manager_results')
        runtime.continue_task('lamp',review['id'])
        self.wait_for(lambda s:s['jobs'][-1]['status']=='complete')
        self.assertEqual(contexts[0]['review_result_ids'],review['review_result_ids'])
        self.assertEqual(contexts[0]['review_batches'],review['review_batches'])

    def test_stopping_one_manager_does_not_block_independent_results(self):
        ready=threading.Event();self.addCleanup(ready.set)
        def provider(state,job,emit,stop):
            if job['trigger']=='project_start':return report(assignments=[assignment('discovery'),assignment('designing')])
            if job['channel']=='owner':stop.wait(5)
            if job['channel']=='owner':ready.wait(5)
            return report()
        runtime=self.runtime(provider);runtime.start_project('lamp')
        s=self.wait_for(lambda s:sum(j['status']=='running' and j['channel']!='orchestrator' for j in s['jobs'])==2)
        discovery=next(j for j in s['jobs'] if j['channel']=='owner')
        runtime.cancel('lamp',discovery['id']);ready.set()
        s=self.wait_for(lambda s:len(s['jobs'])==4 and s['jobs'][-1]['status']=='complete')
        review=s['jobs'][-1]
        self.assertEqual(len(review['review_result_ids']),1)
        self.assertEqual(next(j for j in s['jobs'] if j['id']==review['review_result_ids'][0])['channel'],'designing')
