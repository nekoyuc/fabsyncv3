"""Project Guide enforces a separate, read-only Q&A boundary."""
import json
import threading

import test_web
from test_web import WebFixture, response
from fab_sync.web.agents import CodexProvider, GuideClient
from fab_sync.web.context import build_context
from fab_sync.web.guide import ANSWER_SCHEMA, CONTEXT_MAX_CHARS, build_guide_context


class ProjectGuideTests(WebFixture):
    def test_question_while_paused_and_unaligned_changes_only_qa_records(self):
        runtime = self.runtime(lambda *args: {'headline': 'Progress', 'answer': 'The finish is unverified.'}, framework_aligned=False)
        self.workspace.mutate('lamp', lambda s: s.update(project_control={'last_action': 'pause', 'paused_at': 'saved'}))
        before = self.workspace.snapshot('lamp')
        job = runtime.submit('lamp', 'guide', 'Where do we stand?')
        after = self.wait_for(lambda s: s['guide_jobs'] and s['guide_jobs'][0]['status'] == 'complete')
        for key in ('project_control', 'project_status', 'framework', 'jobs', 'components', 'requirements', 'decisions',
                    'metrics', 'activity', 'chats'):
            if key == 'chats':
                self.assertEqual({k:v for k,v in after[key].items() if k != 'guide'},
                                 {k:v for k,v in before[key].items() if k != 'guide'})
            else:
                self.assertEqual(after.get(key), before.get(key), key)
        self.assertEqual(after['guide_jobs'][0]['id'], job['id'])
        self.assertEqual(len(after['chats']['guide']), 2)
        self.assertEqual(after['channel_status']['guide']['report_at'], after['chats']['guide'][-1]['at'])

    def test_guide_has_own_slot_and_project_stop_does_not_cancel_answer(self):
        working, release, answering, finish = (threading.Event() for _ in range(4))
        self.addCleanup(release.set); self.addCleanup(finish.set)
        def provider(s, j, emit, stop):
            if j['channel'] == 'guide':
                answering.set(); finish.wait(3)
                return {'headline': 'Progress', 'answer': 'A manager is working.'}
            working.set(); release.wait(3)
            return response(decisions=[])
        runtime = self.runtime(provider, max_sessions=1)
        work = runtime.submit('lamp', 'owner', 'Inspect existing evidence')
        self.assertTrue(working.wait(2))
        question = runtime.submit('lamp', 'guide', 'What is running?')
        self.assertTrue(answering.wait(2), 'Q&A must not wait for the work executor')
        queued = runtime.submit('lamp', 'guide', 'Another question')
        self.assertEqual(queued['status'], 'queued')
        self.assertEqual(runtime.stop_project('lamp'), [work['id']])
        self.assertFalse(runtime.guide.stops[question['id']].is_set())
        finish.set(); release.set()
        s = self.wait_for(lambda s: all(j['status']=='complete' for j in s['guide_jobs']) and s['jobs'][0]['status'] == 'cancelled')
        self.assertEqual(s['project_status']['state'], 'stopped')

    def test_work_producing_result_is_rejected_instead_of_applied(self):
        runtime = self.runtime(lambda *args: {'headline': 'Bad result', 'answer': 'Changed it.',
            'assignments': [{ 'task': 'Do work'}]})
        before = self.workspace.snapshot('lamp')
        runtime.submit('lamp', 'guide', 'Please change the plan')
        after = self.wait_for(lambda s: s['guide_jobs'] and s['guide_jobs'][0]['status'] == 'failed')
        self.assertIn('project updates are not allowed', after['guide_jobs'][0]['error'])
        self.assertEqual(after['jobs'], before['jobs'])
        self.assertEqual(len(after['chats']['guide']), 1)
        self.assertEqual(after['framework'], before['framework'])

    def test_cancellation_is_local_and_suppresses_late_answer(self):
        entered = threading.Event()
        def provider(s, j, emit, stop):
            entered.set(); stop.wait(3)
            return {'headline': 'Late', 'answer': 'Do not save'}
        runtime = self.runtime(provider)
        job = runtime.submit('lamp', 'guide', 'Explain progress')
        self.assertTrue(entered.wait(2))
        runtime.cancel('lamp', job['id'])
        s = self.wait_for(lambda s: s['guide_jobs'][0]['status'] == 'cancelled')
        self.assertEqual(s['jobs'], [])
        self.assertEqual(len(s['chats']['guide']), 1)
        self.assertNotEqual(s.get('project_control', {}).get('last_action'), 'stop')

    def test_guide_conversations_are_never_in_work_context_or_exported_sources(self):
        private = 'PRIVATE_QA_DO_NOT_PASS_TO_WORK'
        self.workspace.mutate('lamp', lambda s: (s['chats'].update(guide=[{'role': 'human', 'text': private}]),
                                                s.update(guide_jobs=[{'id': private, 'status': 'complete'}])))
        state = self.workspace.snapshot('lamp')
        built = build_context(state, {'id': 'work', 'channel': 'orchestrator', 'role': 'orchestrator', 'prompt': 'Coordinate'},
                              writable_roots=[str(self.project)], local_skills=[], models=[])
        self.assertNotIn(private, built.text)
        for path in (self.project / built.manifest_path).parent.glob('*.json'):
            self.assertNotIn(private, path.read_text(), str(path))

    def test_guide_context_stays_small_and_does_not_export_full_snapshots(self):
        state = self.workspace.snapshot('lamp')
        state['chats']['orchestrator'] = [{'role': 'human', 'text': 'Unrelated work direction' * 10000}]
        state['artifact_metadata'] = {f'artifacts/result-{i}.md': {'title': 'Progress', 'summary': 'Evidence' * 1000} for i in range(100)}
        state['documents'] = {'doc1': {'id': 'doc1', 'title': 'Project instructions', 'versions': [{'version': 1, 'path': 'artifacts/guide.md'}]}}
        body = build_guide_context(state, {'id': 'question', 'prompt': 'Explain progress'})
        self.assertLessEqual(len(body), CONTEXT_MAX_CHARS)
        self.assertNotIn('Unrelated work direction', body)
        self.assertFalse((self.project / 'artifacts/webui/.context').exists())
        self.assertEqual(json.loads(body)['documents'][0]['path'], 'artifacts/guide.md')

    def test_read_only_process_thread_turn_and_answer_schema(self):
        client = test_web.AgentAccessTests.fake_client(self)
        client.messages = iter([
            {'method': 'item/completed', 'params': {'item': {'type': 'agentMessage',
                'text': json.dumps({'headline': 'Progress', 'answer': 'Awaiting review.'})}}},
            {'method': 'turn/completed', 'params': {'turn': {'status': 'completed'}}},
        ])
        events = []
        result = CodexProvider(self.repo)._turn(client, self.workspace.snapshot('lamp'),
            {'id': 'question', 'channel': 'guide', 'prompt': 'What happened?'},
            lambda kind, data: events.append((kind, data)), threading.Event())
        self.assertEqual(result['answer'], 'Awaiting review.')
        calls = dict(client.calls)
        self.assertNotIn('command/exec', calls, 'No write-access probe for information-only sessions')
        self.assertNotIn('model/list', calls)
        self.assertEqual(calls['thread/start']['sandbox'], 'read-only')
        self.assertFalse(calls['thread/start']['config']['agents.enabled'])
        self.assertFalse(calls['thread/start']['config']['mcp_servers.example.enabled'])
        self.assertEqual(calls['turn/start']['sandboxPolicy'], {'type': 'readOnly'})
        self.assertEqual(calls['turn/start']['outputSchema'], ANSWER_SCHEMA)
        self.assertEqual(next(v for k,v in events if k == 'phase' and 'time_limit_seconds' in v)['time_limit_seconds'], 180)
        process = GuideClient(project_root=self.repo, run_root=self.project).command()
        self.assertIn('sandbox_mode="read-only"', process)
        self.assertNotIn('sandbox_mode="workspace-write"', process)

    def test_guide_restart_recovers_without_scheduling_work(self):
        self.workspace.mutate('lamp', lambda s: s.update(guide_jobs=[{'id': 'old', 'status': 'running', 'created_at': 'saved'}]))
        runtime = self.runtime(lambda *args: self.fail('Recovery must not start an agent'))
        runtime.recover()
        s = self.workspace.snapshot('lamp')
        self.assertEqual(s['guide_jobs'][0]['status'], 'interrupted')
        self.assertEqual(s['jobs'], [])
