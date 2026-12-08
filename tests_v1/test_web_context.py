"""Context-size regressions and recovery, without real model calls."""
from concurrent.futures import ThreadPoolExecutor
import json
import threading

from fab_sync.app_server import AppServerError
from fab_sync.web.agents import CodexProvider
from fab_sync.web.context import build_context, ContextLimitError, validate_budget
import test_web
from test_web import WebFixture, response


class ContextTests(WebFixture):
    def build(self, state=None, job=None, **options):
        return build_context(state or self.workspace.snapshot('lamp'), job or self.job(),
                             writable_roots=[str(self.project)], local_skills=[],
                             models=[{'model': 'fixture-model', 'isDefault': True}], **options)

    def job(self, **changes):
        return {'id': 'current', 'channel': 'orchestrator', 'role': 'orchestrator',
                'prompt': 'Review the saved camera work.', **changes}

    def source(self, result, name):
        context = json.loads(result.text)
        return json.loads((self.project / context['context_sources'][name]['path']).read_text())

    def oversized_state(self):
        state = self.workspace.snapshot('lamp')
        state['artifact_metadata'] = {
            f'artifacts/research/camera-{i}.md': {'title': f'Camera {i}', 'summary': 'evidence ' * 300}
            for i in range(700)}
        state['chats']['orchestrator'] = [
            {'id': f'chat-{i}', 'job_id': f'old-{i}', 'role': 'assistant', 'text': 'Old saved report ' * 3000}
            for i in range(25)]
        state['chats']['research'].append({'id': 'human-1', 'role': 'human', 'text': 'Use the existing camera. 保留原文件。'})
        state['decisions'].append({'id': 'answer-1', 'status': 'answered', 'answer': 'Only warm light.',
                                   'headline': 'Light color', 'detail': 'Human constraint'})
        state['jobs'].append({'id': 'result-1', 'channel': 'owner', 'status': 'complete',
                              'parent': 'batch', 'headline': 'Camera checked', 'summary': 'Compatible',
                              'detail': 'UNIQUE_NEW_REPORT\n' + 'Detailed findings. ' * 100})
        state['chats']['research'].append({'id': 'report-chat', 'role': 'assistant', 'job_id': 'result-1',
                                          'text': state['jobs'][-1]['detail']})
        return state

    def test_megabyte_history_is_bounded_without_losing_source_records_or_human_direction(self):
        state = self.oversized_state()
        self.assertGreater(len(json.dumps(state)), 1_048_576)
        result = self.build(state, self.job(review_result_ids=['result-1'], review_batches=['batch']))
        context = json.loads(result.text)
        self.assertLessEqual(len(result.text), 200_000)
        self.assertEqual(context['context_budget']['sent_chars'], len(result.text))
        self.assertEqual(result.stats['sent_chars'], len(result.text))
        self.assertEqual(context['task'], 'Review the saved camera work.')
        self.assertIn('Use the existing camera. 保留原文件。', [m['text'] for m in context['human_direction']])
        self.assertEqual(next(d for d in context['decisions'] if d['id']=='answer-1')['answer'], 'Only warm light.')
        self.assertEqual(result.text.count('UNIQUE_NEW_REPORT'), 1)
        self.assertEqual(self.source(result, 'artifact_descriptions'), state['artifact_metadata'])
        self.assertEqual(self.source(result, 'chats'), {k:v for k,v in state['chats'].items() if k != 'guide'})
        self.assertEqual(self.source(result, 'jobs'), state['jobs'])
        self.assertTrue((self.project / result.manifest_path).is_file())
        self.assertIn('all project files', context['context_policy'].lower())

    def test_large_new_report_and_active_assignment_have_mandatory_exact_sources(self):
        state = self.workspace.snapshot('lamp')
        state['jobs'] = [
            {'id': 'result', 'parent': 'batch', 'channel': 'owner', 'status': 'complete',
             'headline': 'Long findings', 'detail': 'Full report ' * 20_000},
            {'id': 'active', 'channel': 'owner', 'status': 'running', 'prompt': 'Exact assignment ' * 5000}]
        result = self.build(state, self.job(review_result_ids=['result']), max_chars=16_000)
        context = json.loads(result.text)
        self.assertLessEqual(len(result.text), 16_000)
        required = context['required_reads']
        self.assertTrue(any(r['source']=='jobs' and r['selection']==['result'] for r in required))
        self.assertTrue(any(r['source']=='jobs' and r['selection']==['active'] for r in required))
        self.assertEqual(self.source(result, 'jobs'), state['jobs'])

    def test_oversized_human_direction_is_referenced_in_full_and_never_silently_truncated(self):
        state = self.workspace.snapshot('lamp')
        text = 'Human instruction 保留 ' * 2000
        state['chats']['research'] = [{'role': 'human', 'text': text}]
        result = self.build(state, max_chars=16_000)
        context = json.loads(result.text)
        self.assertNotIn('human_direction', context)
        self.assertTrue(any(r['source']=='chats' and r['selection']==[{'channel':'owner','index':0}]
                            for r in context['required_reads']))
        self.assertEqual(self.source(result, 'chats')['research'][0]['text'], text)

    def test_oversized_current_instructions_fail_before_turn_start(self):
        client = test_web.AgentAccessTests.fake_client(self)
        provider = CodexProvider(self.repo, context_max_chars=16_000)
        with self.assertRaisesRegex(ContextLimitError, 'No model turn started'):
            provider._turn(client, self.workspace.snapshot('lamp'), self.job(prompt='Exact instruction ' * 3000),
                           lambda *args: None, threading.Event())
        self.assertNotIn('turn/start', dict(client.calls))

    def test_near_budget_human_text_cannot_crowd_out_later_required_sources(self):
        state = self.workspace.snapshot('lamp')
        state['chats']['research'] = [{'role':'human', 'text':'H' * 7000}]
        state['requirements'] = [{'id':'scope','status':'accepted','text':'Constraint ' * 3000}]
        state['jobs'] = [{'id':'result','channel':'owner','status':'complete','detail':'Evidence ' * 5000}]
        result = self.build(state, self.job(review_result_ids=['result']), max_chars=16_000)
        context = json.loads(result.text)
        self.assertLessEqual(len(result.text), 16_000)
        self.assertTrue(any(r['source']=='requirements' for r in context['required_reads']))
        self.assertTrue(any(r['source']=='jobs' and r['selection']==['result'] for r in context['required_reads']))

    def test_provider_sends_measured_bounded_context_and_emits_statistics(self):
        client = test_web.AgentAccessTests.fake_client(self)
        events = []
        CodexProvider(self.repo)._turn(client, self.oversized_state(), self.job(),
                                      lambda kind, data: events.append((kind,data)), threading.Event())
        sent = dict(client.calls)['turn/start']['input'][0]['text']
        stats = next(data['context_stats'] for kind,data in events if kind=='phase' and 'context_stats' in data)
        self.assertEqual(stats['sent_chars'], len(sent))
        self.assertLessEqual(len(sent), 200_000)
        self.assertGreater(stats['source_chars'], 1_048_576)

    def test_parallel_exports_are_isolated_complete_and_absent_from_artifact_gallery(self):
        state = self.workspace.snapshot('lamp')
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _:self.build(state), range(2)))
        self.assertNotEqual(results[0].manifest_path, results[1].manifest_path)
        for result in results:
            self.assertEqual(self.source(result,'chats'), {k:v for k,v in state['chats'].items() if k != 'guide'})
            for record in json.loads(result.text)['context_sources'].values():
                self.assertTrue((self.project / record['path']).is_file())
        artifacts = self.workspace.artifacts('lamp')
        self.assertNotIn('.context', json.dumps(artifacts))
        self.assertEqual(list((self.project / 'artifacts/webui/.context').glob('.building-*')), [])

    def test_export_rejects_a_symlink_outside_project(self):
        outside = self.base / 'outside'
        outside.mkdir()
        directory = self.project / 'artifacts/webui'
        directory.mkdir(exist_ok=True)
        (directory / '.context').symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'symbolic link'):
            self.build()
        self.assertEqual(list(outside.iterdir()), [])

    def test_budget_validation_and_remote_input_error_classification(self):
        for invalid in (True, 15999, 800001, float('nan'), '200000'):
            with self.assertRaises(ValueError):
                validate_budget(invalid)
        client = test_web.AgentAccessTests.fake_client(self)
        original = client.request
        def request(method, params, **kwargs):
            if method=='turn/start':
                raise AppServerError('turn/start failed: Input exceeds the maximum length of 1048576 characters.')
            return original(method, params, **kwargs)
        client.request = request
        with self.assertRaises(ContextLimitError) as error:
            CodexProvider(self.repo)._turn(client, self.workspace.snapshot('lamp'), self.job(),
                                           lambda *args: None, threading.Event())
        self.assertEqual(error.exception.kind, 'context_limit')


class ContextRecoveryTests(WebFixture):
    def seed(self, control='start'):
        def write(state):
            state['project_control']={'last_action': control}
            state['jobs']=[]
            for i,channel in enumerate(('requirements','designing','research')):
                parent={'id':f'batch-{i}','channel':'orchestrator','role':'orchestrator','depth':0,
                        'status':'complete','assignments':[{}], 'assignment_dispatch_complete':True,
                        'review_pending':False,'review_job_id':f'failure-{i}'}
                manager={'id':f'result-{i}','channel':channel,'role':'manager','depth':1,
                         'parent':parent['id'],'status':'complete','detail':f'Saved evidence {i}',
                         'review_job_id':f'failure-{i}'}
                failed={'id':f'failure-{i}','channel':'orchestrator','role':'orchestrator','depth':0,
                        'status':'failed','trigger':'manager_results','review_batches':[parent['id']],
                        'review_result_ids':[manager['id']],
                        'error':'turn/start failed: Input exceeds the maximum length of 1048576 characters.'}
                state['jobs'].extend((parent,manager,failed))
        self.workspace.mutate('lamp', write)

    def test_three_failed_handoffs_recover_once_without_replaying_manager_work(self):
        self.seed()
        calls=[]
        def provider(state,job,*args):
            calls.append(dict(job))
            self.assertEqual(job['channel'], 'orchestrator')
            return response(decisions=[], status='complete')
        runtime=self.runtime(provider)
        review=runtime.recover_context_reviews('lamp')
        state=self.wait_for(lambda s:s['jobs'][-1]['status']=='complete')
        self.assertEqual(len(calls),1)
        self.assertEqual(set(calls[0]['review_result_ids']), {f'result-{i}' for i in range(3)})
        self.assertEqual(set(calls[0]['recovers_job_ids']), {f'failure-{i}' for i in range(3)})
        self.assertEqual(len(state['jobs']),10)
        for job in state['jobs'][:-1]:
            if job['id'].startswith('failure'):
                self.assertEqual(job['status'],'failed')
                self.assertEqual(job['recovery_job_id'],review['id'])
            if job['id'].startswith('result'):
                self.assertEqual(job['review_job_id'],review['id'])
                self.assertEqual(job['status'],'complete')
        self.assertEqual(runtime.recover_context_reviews('lamp')['id'], review['id'])
        self.assertEqual(len(calls),1)

    def test_recovery_stays_held_when_paused_and_runs_after_resume(self):
        self.seed('pause')
        self.workspace.mutate('lamp', lambda s:s['project_control'].update(paused_at='saved'))
        calls=[]
        runtime=self.runtime(lambda s,j,*args:(calls.append(j['id']) or response(decisions=[])))
        review=runtime.recover_context_reviews('lamp')
        self.assertEqual(review['status'],'held')
        self.assertEqual(calls,[])
        runtime.resume_project('lamp')
        self.wait_for(lambda s:s['jobs'][-1]['status']=='complete')
        self.assertEqual(calls,[review['id']])

    def test_user_stop_and_other_failure_kinds_are_not_automatically_retried(self):
        self.seed('stop')
        runtime=self.runtime(lambda *args: self.fail('Must not launch work'))
        with self.assertRaisesRegex(ValueError,'stopped'):
            runtime.recover_context_reviews('lamp')
        self.seed()
        def change(s):
            for job in s['jobs']:
                if job['status']=='failed':job.update(error='Hard limit', error_kind='task_timeout')
        self.workspace.mutate('lamp',change)
        with self.assertRaisesRegex(ValueError,'No unreviewed'):
            runtime.recover_context_reviews('lamp')
        self.assertEqual(len(self.workspace.snapshot('lamp')['jobs']),9)
