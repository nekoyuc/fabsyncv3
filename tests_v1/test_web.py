from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from fab_sync.project_registry import register_project
from fab_sync.app_server import AppServerError
from fab_sync.web.agents import AgentRuntime, CodexProvider, CoordinationClient, project_sandbox
from fab_sync.web.server import WebServer
from fab_sync.web.workspace import Workspace, event, safe_file


def response(**overrides):
    return {'headline': 'Review the finish', 'summary': 'The visual requirement needs human review.',
            'detail': 'Inspect the project render against R1.', 'status': 'needs_input',
            'decisions': [{'authority_area':'personal_preference','headline': 'Which finish?', 'summary': 'Compare finish options.', 'detail': 'Both meet the dimensions.', 'options': ['Oak', 'Ash']}],
            'requirements': [], 'suggestions': [], 'assignments': [], **overrides}


class WebFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.repo = self.base / 'fab_sync'
        self.project = self.base / 'projects/lamp'
        self.project.mkdir(parents=True)
        self.repo.mkdir()
        (self.repo/'state').mkdir()
        (self.repo/'state/v3.json').write_text('{}')
        register_project(self.repo, self.project, 'lamp')
        self.plan_path = self.project / 'artifacts/runs/20260101/plan-r1.json'
        self.plan_path.parent.mkdir(parents=True)
        self.plan = {'plan_title': 'A lamp', 'summary': 'A saved concept',
                     'requirements': [{'requirement': 'Beautiful', 'verification': 'Human review'}],
                     'bom': [{'product': 'LED', 'quantity': 2, 'unit_price': 10.25, 'currency': 'USD'}]}
        self.plan_path.write_text(json.dumps(self.plan))
        self.workspace = Workspace(self.repo)
        def seed_fixture(state):
            state['requirements']=[{'id':'R1','text':'Beautiful','verification':'Human review','status':'proposed','source':'Explicit test fixture'}]
            state['parts']=[{'id':'P1','name':'LED','specification':'Fixture LED','quantity':2,'unit_price':10.25,'currency':'USD','status':'to_source','url':''}]
        self.workspace.mutate('lamp',seed_fixture)

    def runtime(self, provider, *, framework_aligned=True, **options):
        if framework_aligned:
            from framework_fixture import aligned_fixture
            for project in self.workspace.projects():
                self.workspace.mutate(project['slug'], aligned_fixture)
        runtime = AgentRuntime(self.workspace, provider, **options)
        self.addCleanup(runtime.close)
        return runtime

    def wait_for(self, predicate, seconds=4):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            state = self.workspace.snapshot('lamp')
            if predicate(state):
                return state
            time.sleep(.01)
        self.fail('Timed out waiting for job state')


class AgentAccessTests(WebFixture):
    def fake_client(self, exit_code=0):
        class Client:
            def __init__(self):
                self.calls = []
                self.messages = iter([
                    {'method': 'item/completed', 'params': {'item': {
                        'type': 'agentMessage', 'text': json.dumps(response(decisions=[]))}}},
                    {'method': 'turn/completed', 'params': {'turn': {'status': 'completed'}}},
                ])

            def initialize(self):
                pass

            def request(self, method, params, **kwargs):
                self.calls.append((method, params))
                return {
                    'command/exec': {'exitCode': exit_code, 'stdout': 'Project read/write verified' if not exit_code else '',
                                     'stderr': 'bwrap: loopback: Operation not permitted' if exit_code else ''},
                    'config/read': {'config': {'mcp_servers': {'example': {}}}},
                    'model/list': {'data': [{'model': 'fixture-model', 'isDefault': True}]},
                    'thread/start': {'thread': {'id': 'fixture-thread'}},
                    'mcpServerStatus/list': {'data': []},
                    'turn/start': {'turn': {'id': 'fixture-turn'}},
                }[method]

            def _receive(self, deadline):
                return next(self.messages)
        return Client()

    def test_project_permissions_reach_process_thread_and_turn(self):
        collection = self.base / 'fab_sync_projects'
        collection.mkdir()
        state = self.workspace.snapshot('lamp')
        state['chats']['research'].append({'role': 'human', 'text': 'Use the existing camera.'})
        client = self.fake_client()
        result = CodexProvider(self.repo)._turn(client, state, {'channel': 'orchestrator', 'role': 'orchestrator',
                                                             'prompt': 'Review saved progress'}, lambda *args: None, threading.Event())
        self.assertEqual(result['headline'], 'Review the finish')
        calls = dict(client.calls)
        expected_roots = [str(self.project), str(collection)]
        policy = calls['turn/start']['sandboxPolicy']
        self.assertEqual(policy['type'], 'workspaceWrite')
        self.assertEqual(policy['writableRoots'], expected_roots)
        self.assertEqual(calls['command/exec']['sandboxPolicy'], policy)
        self.assertEqual(calls['command/exec']['cwd'], str(self.project))
        self.assertEqual(calls['thread/start']['sandbox'], 'workspace-write')
        self.assertEqual(calls['thread/start']['config']['sandbox_workspace_write.writable_roots'], expected_roots)
        self.assertFalse(calls['thread/start']['config']['mcp_servers.example.enabled'])
        context = json.loads(calls['turn/start']['input'][0]['text'])
        self.assertEqual(context['project_path'], str(self.project))
        self.assertEqual(next(m for m in context['human_direction'] if m['channel']=='owner')['text'],
                         'Use the existing camera.')
        command = CoordinationClient(project_root=self.repo, run_root=self.project).command()
        self.assertIn('sandbox_mode="workspace-write"', command)
        self.assertIn('sandbox_workspace_write.writable_roots='+json.dumps(expected_roots), command)

    def test_access_failure_stops_before_a_model_turn(self):
        client = self.fake_client(exit_code=1)
        with self.assertRaisesRegex(AppServerError, 'Project file access failed.*bwrap'):
            CodexProvider(self.repo)._turn(client, self.workspace.snapshot('lamp'), {}, lambda *args: None, threading.Event())
        self.assertEqual([method for method, _ in client.calls], ['command/exec'])

    def test_managers_can_delegate_natively_and_receive_model_choices(self):
        client = self.fake_client()
        request = client.request
        def model_catalog(method, params, **kwargs):
            if method == 'model/list':
                return {'data': [{'model': 'fixture-model', 'isDefault': True, 'description': 'General work'},
                                 {'model': 'fixture-specialist', 'description': 'Specialist work',
                                  'supportedReasoningEfforts': [{'reasoningEffort': 'high'}]}]}
            return request(method, params, **kwargs)
        client.request = model_catalog
        CodexProvider(self.repo)._turn(client, self.workspace.snapshot('lamp'),
                                      {'channel': 'owner', 'role': 'manager', 'prompt': 'Compare sources'},
                                      lambda *args: None, threading.Event())
        calls = dict(client.calls)
        config = calls['thread/start']['config']
        self.assertTrue(config['features.multi_agent'])
        self.assertTrue(config['agents.enabled'])
        instructions = calls['thread/start']['baseInstructions']
        self.assertIn('explicitly authorized and encouraged', instructions)
        self.assertIn('Set the selected model\nexplicitly on each spawn', instructions)
        self.assertIn('review and integrate results', instructions)
        context = json.loads(calls['turn/start']['input'][0]['text'])
        self.assertEqual(context['available_models'][1], {
            'model': 'fixture-specialist', 'displayName': None, 'description': 'Specialist work',
            'supportedReasoningEfforts': [{'reasoningEffort': 'high'}]})
        self.assertEqual(calls['turn/start']['outputSchema']['properties']['assignments']['maxItems'], 0)
        command = CoordinationClient(project_root=self.repo, run_root=self.project).command()
        self.assertIn('features.multi_agent=true', command)
        self.assertIn('agents.enabled=true', command)

    def test_orchestrator_assigns_managers_without_native_subagent_supervision(self):
        client = self.fake_client()
        CodexProvider(self.repo)._turn(client, self.workspace.snapshot('lamp'),
                                      {'channel': 'orchestrator', 'role': 'orchestrator', 'prompt': 'Coordinate'},
                                      lambda *args: None, threading.Event())
        calls = dict(client.calls)
        self.assertFalse(calls['thread/start']['config']['agents.enabled'])
        self.assertFalse(calls['thread/start']['config']['features.multi_agent'])
        self.assertEqual(calls['turn/start']['outputSchema']['properties']['assignments']['maxItems'], 7)

    def test_child_thread_completion_does_not_finish_manager_or_replace_its_report(self):
        client = self.fake_client()
        client.messages = iter([
            {'method': 'item/completed', 'params': {'threadId': 'fixture-thread', 'turnId': 'fixture-turn',
                'item': {'type': 'subAgentActivity', 'kind': 'started', 'agentPath': '/root/source_check',
                         'model': 'fixture-specialist', 'reasoningEffort': 'high'}}},
            {'method': 'item/completed', 'params': {'threadId': 'child-thread', 'turnId': 'child-turn',
                'item': {'type': 'agentMessage', 'text': 'Child result, not a FabSync report'}}},
            {'method': 'turn/completed', 'params': {'threadId': 'child-thread', 'turnId': 'child-turn',
                'turn': {'status': 'completed'}}},
            {'method': 'item/completed', 'params': {'threadId': 'fixture-thread', 'turnId': 'fixture-turn',
                'item': {'type': 'subAgentActivity', 'kind': 'completed', 'agentPath': '/root/source_check'}}},
            {'method': 'item/completed', 'params': {'threadId': 'fixture-thread', 'turnId': 'fixture-turn',
                'item': {'type': 'agentMessage', 'text': json.dumps(response(headline='Reviewed child result'))}}},
            {'method': 'turn/completed', 'params': {'threadId': 'fixture-thread', 'turnId': 'fixture-turn',
                'turn': {'status': 'completed'}}},
        ])
        events = []
        result = CodexProvider(self.repo)._turn(client, self.workspace.snapshot('lamp'),
                                             {'channel': 'owner', 'role': 'manager', 'prompt': 'Delegate'},
                                             lambda *args: events.append(args), threading.Event())
        self.assertEqual(result['headline'], 'Reviewed child result')
        activity = [data for kind, data in events if kind == 'activity' and data['title'].startswith('Subagent')]
        self.assertEqual(activity, [
            {'title': 'Subagent started', 'detail': '/root/source_check · fixture-specialist · high'},
            {'title': 'Subagent completed', 'detail': '/root/source_check'},
        ])

    def test_new_turn_receives_current_shared_skill_guidance(self):
        from fab_sync.web.skills import SkillCatalog
        skills = self.base / 'codex/skills'
        source = self.repo / 'skills/order-workflow'
        source.mkdir(parents=True)
        (source / 'SKILL.md').write_text('---\nname: order-workflow\ndescription: Coordinate customer orders.\n---\nRead supporting instructions.')
        catalog = SkillCatalog(self.repo, skills)
        skill = catalog.get('order-workflow')
        catalog.save('order-workflow', {'source_hash': skill['source_hash'], 'kind': 'workflow',
                                        'team_note': 'Use approved geometry.'})
        client = self.fake_client()
        with patch.dict('os.environ', {'CODEX_HOME': str(skills.parent)}):
            CodexProvider(self.repo)._turn(client, self.workspace.snapshot('lamp'),
                                           {'channel': 'owner', 'role': 'manager', 'prompt': 'Inspect options'},
                                           lambda *args: None, threading.Event())
        context = json.loads(dict(client.calls)['turn/start']['input'][0]['text'])
        self.assertEqual(context['local_skills'][0]['guidance']['team_note'], 'Use approved geometry.')
        self.assertEqual(context['local_skills'][0]['source_path'], str(source / 'SKILL.md'))

    def test_configured_collection_is_used_without_broadening_to_fabsync(self):
        collection = self.base / 'custom-projects'
        collection.mkdir()
        with patch.dict('os.environ', {'FABSYNC_V3_PROJECTS_ROOT': str(collection)}):
            self.assertEqual(project_sandbox(self.repo, self.project)['writableRoots'], [str(self.project), str(collection)])
        with patch.dict('os.environ', {'FABSYNC_V3_PROJECTS_ROOT': str(self.base)}):
            with self.assertRaisesRegex(ValueError, 'outside'):
                project_sandbox(self.repo, self.project)

class WorkspaceTests(WebFixture):
    def test_pause_preserves_running_results_and_holds_queued_and_new_assignments_across_restart(self):
        release = threading.Event()
        self.addCleanup(release.set)
        called = []
        def provider(state, job, emit, stop):
            called.append(job['channel'])
            release.wait(3)
            self.assertFalse(stop.is_set(), 'Graceful pause must not interrupt a running provider')
            assignments = [{ 'task':'Use the saved findings', 'model':'fixture', 'model_reason':'Test'}] if job['channel']=='orchestrator' else []
            return response(headline='Saved findings', decisions=[], assignments=assignments)
        runtime = self.runtime(provider, max_sessions=2)
        runtime.start_project('lamp')
        runtime.submit('lamp', 'owner', 'Finish the research')
        self.wait_for(lambda s:s['project_status']['running']==2)
        queued = runtime.submit('lamp', 'owner', 'Use the research')
        runtime.pause_project('lamp')
        state = self.workspace.snapshot('lamp')
        self.assertEqual(state['project_status']['state'], 'pausing')
        self.assertEqual(state['project_status']['held'], 1)
        self.assertEqual(state['channel_status']['discovery']['state'], 'held')
        with self.assertRaisesRegex(ValueError, 'pause is active'):
            runtime.submit('lamp', 'owner', 'Do not start this yet')
        with self.assertRaisesRegex(ValueError, 'paused'):
            runtime.resume_project('lamp')
        release.set()
        state = self.wait_for(lambda s:s['project_status']['state']=='paused')
        self.assertCountEqual(called, ['orchestrator','research'])
        self.assertEqual(state['project_status']['held'], 2)
        self.assertFalse(state['project_status']['is_running'])
        self.assertEqual(state['chats']['orchestrator'][-1]['headline'], 'Saved findings')
        self.assertEqual(state['chats']['research'][-1]['headline'], 'Saved findings')
        held_ids = [j['id'] for j in state['jobs'] if j['status']=='held']
        self.assertIn(queued['id'], held_ids)
        runtime.close()
        resumed_calls = []
        def resumed_provider(state, job, emit, stop):
            resumed_calls.append(job['id'])
            return response(decisions=[])
        resumed = self.runtime(resumed_provider)
        resumed.recover()
        self.assertEqual(self.workspace.snapshot('lamp')['project_status']['state'], 'paused')
        resumed.resume_project('lamp')
        self.wait_for(lambda s:all(j['status']=='complete' for j in s['jobs']))
        final=self.workspace.snapshot('lamp')
        review_ids=[j['id'] for j in final['jobs'] if j.get('trigger')=='manager_results']
        self.assertEqual(len(review_ids),1)
        self.assertCountEqual(resumed_calls, held_ids+review_ids)

    def test_stop_overrides_pause_and_cancels_held_work(self):
        def provider(state, job, emit, stop):
            stop.wait(3)
            return response(decisions=[])
        runtime = self.runtime(provider, max_sessions=2)
        runtime.start_project('lamp')
        runtime.submit('lamp', 'owner', 'Running research')
        self.wait_for(lambda s:s['project_status']['running']==2)
        runtime.submit('lamp', 'owner', 'Queued discovery')
        runtime.pause_project('lamp')
        runtime.stop_project('lamp')
        state = self.wait_for(lambda s:s['project_status']['state']=='stopped')
        self.assertTrue(all(j['status']=='cancelled' for j in state['jobs']))
        self.assertFalse(state['project_status']['can_resume'])

    def test_pause_finishes_with_saved_error_when_provider_fails(self):
        release = threading.Event()
        self.addCleanup(release.set)
        def provider(state, job, emit, stop):
            release.wait(3)
            raise RuntimeError('Fixture tool failure')
        runtime = self.runtime(provider)
        runtime.start_project('lamp')
        self.wait_for(lambda s:s['project_status']['running']==1)
        runtime.pause_project('lamp')
        release.set()
        state = self.wait_for(lambda s:s['project_status']['state']=='paused')
        self.assertEqual(state['jobs'][0]['status'], 'failed')
        self.assertIn('Fixture tool failure', state['jobs'][0]['error'])

    def test_pause_one_project_does_not_hold_another_and_resume_empty_pause_starts_round(self):
        other = self.base / 'projects/chair'
        other.mkdir()
        register_project(self.repo, other, 'chair')
        release = threading.Event()
        self.addCleanup(release.set)
        runtime = self.runtime(lambda *args: (release.wait(3), response(decisions=[]))[1])
        runtime.start_project('chair')
        runtime.pause_project('lamp')
        self.assertEqual(self.workspace.snapshot('lamp')['project_status']['state'], 'paused')
        self.assertIn(self.workspace.snapshot('chair')['project_status']['state'], {'running','queued'})
        jobs = runtime.resume_project('lamp')
        self.assertEqual(jobs[0]['channel'], 'orchestrator')
        self.assertEqual(jobs[0]['role'], 'orchestrator')
        release.set()
        self.wait_for(lambda s:s['jobs'][0]['status']=='complete')

    def test_component_status_and_access_receipt_do_not_rewrite_historical_report(self):
        def setup(s):
            s['components']['discovery'].update(status='blocked', headline='Saved evidence is still inaccessible.', summary='Old report')
            s['chats']['discovery'].append({'id':'old', 'role':'assistant', 'headline':'Saved evidence is still inaccessible.', 'at':'2026-10-01T00:00:00Z'})
            s['jobs'].append({'id':'running','channel':'owner','role':'manager','status':'running','prompt':'Search the web'})
            event(s, 'research', 'Project file access verified', 'Current project access works')
        self.workspace.mutate('lamp', setup)
        state = self.workspace.snapshot('lamp')
        self.assertEqual(state['channel_status']['discovery']['state'], 'idle')
        self.assertEqual(state['channel_status']['research']['state'], 'running')
        self.assertEqual(state['channel_status']['orchestrator']['state'], 'idle')
        self.assertEqual(state['file_access']['status'], 'verified')
        self.assertEqual(state['channel_status']['discovery']['report_at'], '2026-10-01T00:00:00Z')
        self.assertEqual(state['components']['discovery']['summary'], 'Old report')

    def test_import_is_historical_and_preserves_original_bytes(self):
        original = self.plan_path.read_bytes()
        state = self.workspace.snapshot('lamp')
        self.assertEqual(state['metrics']['estimate'], 20.5)
        self.assertIsNone(state['metrics']['actual'])
        self.assertEqual(state['requirements'][0]['status'], 'proposed')
        self.assertEqual(state['components']['designing']['status'], 'idle')
        self.assertEqual(state['decisions'], [])
        self.assertIn('Historical', state['metrics']['estimate_note'])
        self.assertEqual(original, self.plan_path.read_bytes())
        self.assertTrue((self.project / 'artifacts/webui/workspace.sqlite3').is_file())
        self.assertFalse((self.repo / 'artifacts').exists())

    def test_mixed_currency_is_not_added(self):
        self.plan['bom'].append({'product': 'Wire', 'quantity': 1, 'unit_price': 5, 'currency': 'EUR'})
        self.plan_path.write_text(json.dumps(self.plan))
        self.assertIsNone(self.workspace.snapshot('lamp')['metrics']['estimate'])

    def test_latest_numeric_revision_is_imported(self):
        (self.plan_path.parent / 'plan-r10.json').write_text(json.dumps({**self.plan, 'plan_title': 'Revision ten'}))
        (self.plan_path.parent / 'plan-r2.json').write_text(json.dumps({**self.plan, 'plan_title': 'Revision two'}))
        self.assertEqual(self.workspace.snapshot('lamp')['components']['designing']['headline'], 'Revision ten')

    def test_atomic_mutations_do_not_lose_parallel_events(self):
        self.workspace.snapshot('lamp')
        def update(i):
            self.workspace.mutate('lamp', lambda s: event(s, 'research', str(i)))
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(update, range(40)))
        self.assertEqual(len(self.workspace.snapshot('lamp')['activity']), 41)

    def test_metrics_preserve_unknown_and_reject_invalid_money(self):
        for value in ['NaN', 'Infinity', '-1', True]:
            with self.assertRaises(ValueError):
                self.workspace.action('lamp', 'metrics', {'estimate': value})
        self.workspace.action('lamp', 'metrics', {'estimate': '0', 'actual': '', 'budget': '50', 'currency': 'usd', 'target_date': '2027-02-01'})
        state = Workspace(self.repo).snapshot('lamp')
        self.assertEqual(state['metrics']['estimate'], 0)
        self.assertIsNone(state['metrics']['actual'])
        self.assertEqual(state['metrics']['budget'], 50)

    def test_decision_is_recorded_once_and_does_not_approve_tools(self):
        self.workspace.mutate('lamp', lambda s: s['decisions'].append({'id': 'd1', 'channel': 'owner', 'status': 'pending', 'headline': 'Finish'}))
        self.workspace.action('lamp', 'decision', {'id': 'd1', 'answer': 'Ash'})
        with self.assertRaises(ValueError):
            self.workspace.action('lamp', 'decision', {'id': 'd1', 'answer': 'Oak'})
        state = self.workspace.snapshot('lamp')
        self.assertEqual(state['decisions'][0]['answer'], 'Ash')
        self.assertEqual(state['parts'][0]['status'], 'to_source')
        self.assertEqual(state['jobs'], [])

    def test_artifact_traversal_and_symlink_are_rejected(self):
        secret = self.base / 'secret.txt'
        secret.write_text('outside')
        link = self.project / 'artifacts/escape.txt'
        link.symlink_to(secret)
        for path in ['../../secret.txt', str(secret), 'artifacts/escape.txt', '.fabsync-project.json']:
            with self.assertRaises(ValueError):
                safe_file(self.project, path)
        self.assertNotIn('artifacts/escape.txt', [a['path'] for a in self.workspace.artifacts('lamp')])

    def test_requirement_and_milestone_workflow(self):
        self.workspace.action('lamp', 'requirement', {'text': 'Quiet', 'verification': 'Human listening review'})
        req = self.workspace.snapshot('lamp')['requirements'][-1]
        self.workspace.action('lamp', 'requirement', {'id': req['id'], 'status': 'accepted'})
        self.workspace.action('lamp', 'milestone', {'title': 'Review', 'channel': 'owner', 'date': '2027-01-03'})
        m = self.workspace.snapshot('lamp')['milestones'][0]
        self.workspace.action('lamp', 'milestone', {'id': m['id']})
        state = self.workspace.snapshot('lamp')
        self.assertEqual(state['requirements'][-1]['status'], 'accepted')
        self.assertTrue(state['milestones'][0]['done'])

    def test_requirement_review_is_reversible_and_records_human_history(self):
        req = self.workspace.snapshot('lamp')['requirements'][0]
        previous = req['status']
        for status in ['accepted', 'needs_review', 'retired', 'proposed']:
            self.workspace.action('lamp', 'requirement', {'id': req['id'], 'status': status})
            state = self.workspace.snapshot('lamp')
            updated = state['requirements'][0]
            self.assertEqual(updated['text'], req['text'])
            self.assertEqual(updated['verification'], req['verification'])
            self.assertEqual(updated['status'], status)
            self.assertEqual(updated['reviewed_by'], 'Human designer')
            self.assertTrue(updated['reviewed_at'])
            self.assertIn(f"{previous.replace('_', ' ')} → {status.replace('_', ' ')}", state['activity'][-1]['detail'])
            previous = status
        self.assertEqual(Workspace(self.repo).snapshot('lamp')['requirements'][0]['status'], 'proposed')
        with self.assertRaisesRegex(ValueError, 'Invalid requirement status'):
            self.workspace.action('lamp', 'requirement', {'id': req['id'], 'status': 'complete'})
        self.assertEqual(self.workspace.snapshot('lamp')['requirements'][0]['status'], 'proposed')

    def test_sourcing_unknown_price_does_not_become_zero_or_purchase(self):
        self.workspace.action('lamp', 'part', {'name':'Diffuser', 'quantity':1, 'unit_price':'', 'currency':'usd'})
        row = self.workspace.snapshot('lamp')['parts'][-1]
        self.assertIsNone(row['unit_price'])
        self.assertEqual(row['status'], 'to_source')
        self.workspace.action('lamp', 'part', {'id':row['id'], 'status':'purchased'})
        self.assertIsNone(self.workspace.snapshot('lamp')['metrics']['actual'])

    def test_workspace_database_symlink_cannot_escape_project(self):
        directory = self.project / 'artifacts/webui'
        directory.symlink_to(self.repo, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'inside the project'):
            self.workspace.snapshot('lamp')

    def test_agent_decisions_persist_and_activity_is_visible(self):
        def provider(state, job, emit, stop):
            emit('assignment', {'model': 'test-model', 'reason': 'Fixture'})
            emit('activity', {'title': 'Inspected design', 'detail': 'Source: plan-r1.json'})
            return response()
        self.runtime(provider).submit('lamp', 'owner', 'Review finish')
        state = self.wait_for(lambda s: s['jobs'][0]['status'] == 'complete')
        self.assertEqual(state['components']['designing']['status'], 'needs_input')
        self.assertEqual(state['decisions'][0]['status'], 'pending')
        self.assertEqual(state['chats']['designing'][-1]['role'], 'assistant')
        self.assertTrue(any(a['title'] == 'Inspected design' for a in state['activity']))

    def test_agent_failure_is_never_faked_as_a_reply(self):
        def provider(*args):
            raise RuntimeError('Authentication failed')
        self.runtime(provider).submit('lamp', 'owner', 'Review evidence')
        state = self.wait_for(lambda s: s['jobs'][0]['status'] == 'failed')
        self.assertEqual(state['jobs'][0]['error'], 'Authentication failed')
        self.assertEqual(len(state['chats']['research']), 1)
        self.assertEqual(state['components']['research']['status'], 'blocked')

    def test_cancellation_prevents_late_result_commit(self):
        started = threading.Event()
        def provider(state, job, emit, stop):
            started.set()
            stop.wait(2)
            return response()
        runtime = self.runtime(provider)
        job = runtime.submit('lamp', 'owner', 'Review')
        self.assertTrue(started.wait(2))
        runtime.cancel('lamp', job['id'])
        runtime.close()
        state = self.workspace.snapshot('lamp')
        self.assertEqual(state['jobs'][0]['status'], 'cancelled')
        self.assertEqual(state['decisions'], [])

    def test_multiple_chats_have_separate_context(self):
        barrier = threading.Barrier(2)
        seen = []
        def provider(state, job, emit, stop):
            seen.append((job['channel'], state['chats'][job['channel']][0]['text']))
            barrier.wait(2)
            return response(decisions=[], status='complete')
        runtime = self.runtime(provider)
        runtime.submit('lamp', 'owner', 'Find evidence')
        runtime.submit('lamp', 'owner', 'Plan next steps')
        self.wait_for(lambda s: len(s['jobs']) == 2 and all(j['status'] == 'complete' for j in s['jobs']))
        self.assertCountEqual(seen, [('research', 'Find evidence'), ('planning', 'Plan next steps')])

    def test_orchestrator_queues_only_managers_who_return_integrated_results(self):
        def assignment(channel, task):
            return { 'task': task, 'model': 'test-model', 'model_reason': 'Appropriate for this test'}
        def provider(state, job, emit, stop):
            if job['channel'] == 'orchestrator' and job['trigger'] != 'manager_results':
                tasks = [assignment('research', 'Research material')]
            else:
                tasks = []
            return response(assignments=tasks, decisions=[], status='complete', summary='Reviewed the sources')
        self.runtime(provider).submit('lamp', 'orchestrator', 'Coordinate')
        state = self.wait_for(lambda s: len(s['jobs']) == 3 and all(j['status'] == 'complete' for j in s['jobs']))
        self.assertEqual([j['depth'] for j in state['jobs']], [0, 1, 0])
        self.assertEqual([j['role'] for j in state['jobs']], ['orchestrator', 'manager', 'orchestrator'])
        self.assertEqual(state['jobs'][2]['trigger'], 'manager_results')
        self.assertEqual(state['jobs'][1]['parent'], state['jobs'][0]['id'])
        self.assertEqual(state['components']['research']['summary'], 'Reviewed the sources')

    def test_restart_marks_jobs_interrupted_without_replaying(self):
        self.workspace.mutate('lamp', lambda s: s['jobs'].append({'id':'old','channel':'owner','status':'running'}))
        runtime = self.runtime(lambda *args: self.fail('Must not invoke provider'))
        runtime.recover()
        state = self.workspace.snapshot('lamp')
        self.assertEqual(state['jobs'][0]['status'], 'interrupted')
        self.assertEqual(state['components']['research']['status'], 'paused')

    def test_managers_and_legacy_workers_cannot_queue_worker_jobs_or_save_invalid_results(self):
        runtime = self.runtime(lambda *args: response(assignments=[{'task':'Repeat','model':'test','model_reason':'None'}]))
        for role, depth in [('manager', 0), ('manager', 1), ('worker', 1), ('worker', 2)]:
            with self.subTest(role=role, depth=depth):
                job = runtime.submit('lamp', 'owner', 'Read', depth=depth, role=role)
                state = self.wait_for(lambda s: s['jobs'][-1]['status'] == 'failed')
                self.assertEqual(state['decisions'], [])
                self.assertEqual(state['jobs'][-1]['id'], job['id'])
                self.assertIn('Only the orchestrator', state['jobs'][-1]['error'])
        self.assertEqual(len(state['jobs']), 4)

    def test_legacy_worker_can_finish_without_more_assignments(self):
        runtime = self.runtime(lambda *args: response(decisions=[], status='complete'))
        runtime.submit('lamp', 'owner', 'Previously queued work', depth=2, role='worker')
        state = self.wait_for(lambda s: s['jobs'][0]['status'] == 'complete')
        self.assertEqual(len(state['jobs']), 1)

    def test_project_status_uses_jobs_not_component_labels(self):
        self.workspace.action('lamp', 'channel', {'channel':'owner', 'status':'active'})
        status = self.workspace.snapshot('lamp')['project_status']
        self.assertEqual(status['state'], 'idle')
        self.assertFalse(status['is_running'])
        self.assertTrue(status['can_start'])

    def test_start_project_dispatches_orchestrator_and_rejects_duplicate_start(self):
        started, release = threading.Event(), threading.Event()
        def provider(state, job, emit, stop):
            started.set()
            release.wait(3)
            return response(decisions=[], status='complete')
        runtime = self.runtime(provider)
        self.addCleanup(release.set)
        job = runtime.start_project('lamp')
        self.assertTrue(started.wait(2))
        state = self.workspace.snapshot('lamp')
        self.assertEqual(job['channel'], 'orchestrator')
        self.assertEqual(job['trigger'], 'project_start')
        self.assertEqual(state['project_status']['state'], 'running')
        self.assertTrue(state['project_status']['can_stop'])
        with self.assertRaisesRegex(ValueError, 'already has'):
            runtime.start_project('lamp')
        release.set()
        state = self.wait_for(lambda s: s['jobs'][0]['status'] == 'complete')
        self.assertEqual(state['project_status']['state'], 'idle')
        self.assertFalse(state['project_status']['is_running'])

    def test_project_stop_cancels_running_queued_and_late_delegations(self):
        started, release = threading.Event(), threading.Event()
        calls = []
        def provider(state, job, emit, stop):
            calls.append(job['channel'])
            if len(calls) == 2:
                started.set()
            release.wait(3)  # Deliberately delay shutdown to test the stopping state.
            return response(assignments=[{'task':'Late child','model':'test','model_reason':'Fixture'}])
        runtime = self.runtime(provider, max_sessions=2)
        self.addCleanup(release.set)
        runtime.start_project('lamp')
        runtime.submit('lamp', 'owner', 'Inspect schedule')
        self.assertTrue(started.wait(2))
        runtime.submit('lamp', 'owner', 'Queued design task')
        stopped = runtime.stop_project('lamp')
        state = self.workspace.snapshot('lamp')
        self.assertEqual(len(stopped), 3)
        self.assertEqual(state['project_status']['state'], 'stopping')
        self.assertEqual(state['project_status']['stopping'], 2)
        self.assertEqual(state['jobs'][2]['status'], 'cancelled')
        with self.assertRaises(ValueError):
            runtime.start_project('lamp')
        with self.assertRaisesRegex(ValueError, 'still stopping'):
            runtime.submit('lamp', 'owner', 'New work')
        release.set()
        state = self.wait_for(lambda s: all(j['status'] == 'cancelled' for j in s['jobs']))
        runtime.close()
        self.assertEqual(state['project_status']['state'], 'stopped')
        self.assertEqual(len(state['jobs']), 3)
        self.assertEqual(state['decisions'], [])
        self.assertCountEqual(calls, ['orchestrator', 'planning'])
        self.assertEqual(Workspace(self.repo).snapshot('lamp')['project_status']['state'], 'stopped')

    def test_stopping_one_project_does_not_stop_another(self):
        other = self.base / 'projects/chair'
        other.mkdir()
        register_project(self.repo, other, 'chair')
        def provider(state, job, emit, stop):
            stop.wait(3)
            return response(decisions=[])
        runtime = self.runtime(provider)
        runtime.start_project('lamp')
        runtime.start_project('chair')
        self.wait_for(lambda s: s['project_status']['state'] == 'running')
        runtime.stop_project('lamp')
        self.wait_for(lambda s: s['project_status']['state'] == 'stopped')
        self.assertIn(self.workspace.snapshot('chair')['project_status']['state'], {'queued','running'})
        runtime.stop_project('chair')

    def test_project_status_tracks_human_input_failure_and_restart(self):
        runtime = self.runtime(lambda *args: response())
        runtime.start_project('lamp')
        state = self.wait_for(lambda s: s['jobs'][0]['status'] == 'complete')
        self.assertEqual(state['project_status']['state'], 'waiting')
        self.assertFalse(state['project_status']['is_running'])
        runtime.provider = lambda *args: (_ for _ in ()).throw(RuntimeError('Fixture failure'))
        runtime.start_project('lamp')
        state = self.wait_for(lambda s: s['jobs'][-1]['status'] == 'failed')
        self.assertEqual(state['project_status']['state'], 'failed')
        self.workspace.mutate('lamp', lambda s: s['jobs'].append({'id':'restart','channel':'owner','status':'stopping'}))
        runtime.recover()
        self.assertEqual(self.workspace.snapshot('lamp')['project_status']['state'], 'interrupted')

    def test_restart_after_stop_preserves_progress_and_decisions(self):
        runtime = self.runtime(lambda *args: response())
        runtime.start_project('lamp')
        self.wait_for(lambda s: s['jobs'][0]['status'] == 'complete')
        runtime.stop_project('lamp')
        self.assertEqual(self.workspace.snapshot('lamp')['project_status']['state'], 'stopped')
        runtime.provider = lambda *args: response(decisions=[], status='complete')
        runtime.start_project('lamp')
        state = self.wait_for(lambda s: len(s['jobs']) == 2 and s['jobs'][-1]['status'] == 'complete')
        self.assertEqual(len(state['decisions']), 1)
        self.assertEqual(state['metrics']['estimate'], 20.5)
        self.assertEqual(state['project_status']['state'], 'waiting')


class HTTPTests(WebFixture):
    def setUp(self):
        super().setUp()
        runtime = self.runtime(lambda *args: response(decisions=[]))
        self.server = WebServer(('127.0.0.1', 0), self.workspace, runtime)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}'

    def request(self, path, body=None, headers=None):
        request_headers = {'Content-Type':'application/json'}
        if headers:
            request_headers.update(headers)
        return urlopen(Request(self.url + path, data=json.dumps(body).encode() if body is not None else None, headers=request_headers), timeout=3)

    def test_server_renders_and_requires_csrf_token(self):
        with self.request('/') as result:
            self.assertIn(b'FabSync', result.read())
            self.assertIn("script-src 'self'", result.headers['Content-Security-Policy'])
        with self.assertRaises(HTTPError) as error:
            self.request('/api/projects/lamp/actions', {'action':'metrics'})
        self.assertEqual(error.exception.code, 403)
        with self.request('/api/bootstrap') as result:
            token = json.load(result)['token']
        with self.request('/api/projects/lamp/actions', {'action':'metrics','budget':123}, {'X-FabSync-Token':token}) as result:
            self.assertEqual(result.status, 200)
        self.assertEqual(self.workspace.snapshot('lamp')['metrics']['budget'], 123)

    def test_model_bundle_and_embedded_resource_policy(self):
        with self.request('/vendor/model-viewer.min.js') as result:
            self.assertIn('javascript', result.headers['Content-Type'])
            self.assertGreater(len(result.read()), 100_000)
        with self.request('/') as result:
            csp = result.headers['Content-Security-Policy']
            self.assertIn("script-src 'self';", csp)
            self.assertIn("img-src 'self' data: blob:;", csp)
            self.assertIn("connect-src 'self' data: blob:;", csp)
        with self.assertRaises(HTTPError) as error:
            self.request('/vendor/unlisted.js')
        self.assertEqual(error.exception.code, 404)

    def test_answer_batch_route_requires_token_and_saves_one_followup(self):
        self.workspace.mutate('lamp', lambda s:s['decisions'].extend([
            {'id':'one','channel':'owner','headline':'First?','status':'pending'},
            {'id':'two','channel':'owner','headline':'Second?','status':'pending'}]))
        body={'request_id':'http-batch','answers':[{'id':'one','answer':'Yes'},{'id':'two','answer':'Oak'}]}
        with self.assertRaises(HTTPError) as denied:
            self.request('/api/projects/lamp/answers',body)
        self.assertEqual(denied.exception.code,403)
        with self.request('/api/bootstrap') as result:
            headers={'X-FabSync-Token':json.load(result)['token']}
        with self.request('/api/projects/lamp/answers',body,headers) as result:
            job=json.load(result)['job']
        with self.request('/api/projects/lamp/answers',body,headers) as result:
            self.assertEqual(json.load(result)['job']['id'],job['id'])
        self.assertEqual(len(self.workspace.snapshot('lamp')['jobs']),1)
        with self.assertRaises(HTTPError) as denied:
            self.request('/api/projects/lamp/continue-task',{'id':job['id']})
        self.assertEqual(denied.exception.code,403)

    def test_skill_guidance_routes_are_shared_and_require_token(self):
        from fab_sync.web.skills import SkillCatalog
        source = self.repo / 'skills/demo'
        source.mkdir(parents=True)
        (source / 'SKILL.md').write_text('---\nname: demo\ndescription: Prepare a model.\n---\nInstructions')
        self.workspace.skills = SkillCatalog(self.repo, self.base / 'personal-skills')
        with self.request('/api/skills/demo') as result:
            skill = json.load(result)
        data = {'source_hash': skill['source_hash'], 'kind': 'specialist', 'team_note': 'Approved geometry only.'}
        with self.assertRaises(HTTPError) as error:
            self.request('/api/skills/demo/guidance', data)
        self.assertEqual(error.exception.code, 403)
        with self.request('/api/skills/demo/guidance', data, {'X-FabSync-Token': self.server.token}) as result:
            self.assertEqual(result.status, 200)
        with self.request('/api/resources') as result:
            self.assertEqual(json.load(result)['skills'][0]['guidance']['team_note'], data['team_note'])
        with self.request('/appearance.css') as result:
            self.assertEqual(result.status, 200)

    def test_cross_origin_and_dns_rebinding_are_blocked(self):
        for headers in [{'Origin':'https://evil.example'}, {'Host':'evil.example'}, {'Sec-Fetch-Site':'cross-site'}]:
            with self.assertRaises(HTTPError) as error:
                self.request('/api/bootstrap', headers=headers)
            self.assertEqual(error.exception.code, 403)

    def test_artifacts_are_sandboxed_and_db_is_not_exposed(self):
        (self.project / 'artifacts/malicious.html').write_text('<script>alert(1)</script>')
        with self.request('/api/projects/lamp/file?path=artifacts/malicious.html') as result:
            self.assertIn("sandbox; default-src 'none'", result.headers['Content-Security-Policy'])
        self.workspace.snapshot('lamp')
        with self.assertRaises(HTTPError) as error:
            self.request('/api/projects/lamp/file?path=artifacts/webui/workspace.sqlite3')
        self.assertEqual(error.exception.code, 400)

    def test_new_project_is_external_and_invalid_requests_are_rejected(self):
        headers = {'X-FabSync-Token':self.server.token}
        with self.request('/api/projects', {'slug':'new-chair','brief':'An outdoor chair'}, headers) as result:
            self.assertEqual(result.status, 201)
        self.assertFalse(self.workspace.location('new-chair').is_relative_to(self.repo))
        for body in [{'action':'metrics','estimate':'NaN'}, {'action':'channel','channel':'missing','status':'active'}]:
            with self.assertRaises(HTTPError) as error:
                self.request('/api/projects/lamp/actions', body, headers)
            self.assertEqual(error.exception.code, 400)

    def test_project_start_stop_routes_require_token_and_report_real_status(self):
        def provider(state, job, emit, stop):
            stop.wait(3)
            return response(decisions=[])
        self.server.runtime.provider = provider
        for action in ['start-project', 'stop-project', 'pause-project', 'resume-project']:
            with self.assertRaises(HTTPError) as error:
                self.request(f'/api/projects/lamp/{action}', {})
            self.assertEqual(error.exception.code, 403)
        headers = {'X-FabSync-Token':self.server.token}
        with self.request('/api/projects/lamp/start-project', {}, headers) as result:
            self.assertEqual(result.status, 202)
        self.wait_for(lambda s: s['project_status']['state'] == 'running')
        with self.request('/api/projects/lamp') as result:
            self.assertTrue(json.load(result)['project_status']['is_running'])
        with self.request('/api/projects/lamp/stop-project', {}, headers) as result:
            self.assertEqual(len(json.load(result)['stopped_job_ids']), 1)
        self.wait_for(lambda s: s['project_status']['state'] == 'stopped')

    def test_pause_and_resume_routes_preserve_completed_results(self):
        release = threading.Event()
        self.addCleanup(release.set)
        self.server.runtime.provider = lambda *args: (release.wait(3), response(decisions=[]))[1]
        headers = {'X-FabSync-Token':self.server.token}
        with self.request('/api/projects/lamp/start-project', {}, headers):
            pass
        self.wait_for(lambda s:s['project_status']['running']==1)
        with self.request('/api/projects/lamp/pause-project', {}, headers) as result:
            self.assertEqual(result.status, 200)
        release.set()
        self.wait_for(lambda s:s['project_status']['state']=='paused')
        with self.request('/api/projects/lamp/resume-project', {}, headers) as result:
            self.assertEqual(result.status, 202)
        state = self.wait_for(lambda s:len(s['jobs'])==2 and all(j['status']=='complete' for j in s['jobs']))
        self.assertEqual(len([m for m in state['chats']['orchestrator'] if m['role']=='assistant']), 2)


if __name__ == '__main__':
    unittest.main()
