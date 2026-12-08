"""Saved context citations and planning against a framework awaiting human review."""
from copy import deepcopy
import json
from pathlib import Path
import threading
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from test_web import WebFixture, response
from framework_fixture import aligned_fixture
from fab_sync.web.context import build_context
from fab_sync.web.framework import content_hash, deliver_review, initial, save
from fab_sync.web.outcomes import can_run, create
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web.server import WebServer
from fab_sync.web.workspace import Workspace, safe_file


class ReviewSourceTests(WebFixture):
    def setUp(self):
        super().setUp()
        (self.repo / 'state/v3.json').write_text('{}')
        self.workspace = Workspace(self.repo)

    def sources(self):
        built = build_context(self.workspace.snapshot('lamp'),
            {'id': 'source-task', 'channel': 'orchestrator', 'role': 'orchestrator',
             'prompt': 'Prepare the project framework and its human review.'},
            writable_roots=[str(self.project / 'artifacts/coordination')], local_skills=[], models=[])
        context = json.loads(built.text)
        return context['context_sources'], self.project / built.manifest_path

    def bundle(self):
        sources, _ = self.sources()
        content = initial()['content']
        content.update(purpose='Deliver a useful capture workflow.', scope='A bounded end-to-end workflow.',
            priorities='Use inspectable evidence.', resources='Budget and hardware are unknown.',
            checkpoint='Agree requirements before dependent delivery.',
            goals=[{'id': 'new-goal', 'title': 'Useful capture', 'outcome': 'An inspectable capture.',
                    'validation': 'Review representative output.', 'requirement_ids': []}],
            sources=[{'kind': 'artifact', 'target': sources[k]['path'], 'label': 'Saved ' + k}
                     for k in ('project', 'framework')])
        requirement = self.workspace.snapshot('lamp')['requirements'][0]['id']
        work = {'key': 'capture', 'title': 'Deliver a useful capture', 'reason': 'Deliver the intended result.',
                'next_step': 'Agree scope before implementation.',  'status': 'deferred',
                'prerequisite_keys': [], 'owner': 'Capture owner', 'success_criteria': 'An inspectable capture.',
                'goal_ids': ['new-goal'], 'requirement_ids': [requirement], 'work_kind': 'delivery', 'tags': []}
        explore = {**deepcopy(work), 'key': 'scope', 'title': 'Clarify the intended capture',
                   'status': 'blocked', 'work_kind': 'exploration', 'requirement_ids': [],
                   'prerequisite_keys': ['framework-review']}
        plan = {'expected_revision': 0, 'summary': 'Review the framework before dependent delivery.',
                'prerequisites': [{'authority_area':'material_scope','key': 'framework-review', 'title': 'Review the intended result',
                    'owner': 'Human project lead', 'owner_type': 'human', 'status': 'open',
                    'action': 'Review the saved framework proposal.', 'completion': 'The human disposition is saved.',
                    'when': 'Before dependent delivery.', 'references': [],
                    'review_target': {'kind': 'framework_proposal', 'token': 'submitted'}}],
                'workstreams': [explore, work]}
        return response(decisions=[], framework_proposals=[{'expected_revision': 0, 'expected_proposal': '',
            'reason': 'Establish the intended result before engineering.', 'content': content}],
            coordination_plans=[plan])

    def test_manifest_listed_snapshots_and_manifest_are_readable_including_older_exports(self):
        sources, manifest = self.sources()
        for name in ('project', 'framework'):
            path = safe_file(self.project, sources[name]['path'])
            self.assertIsInstance(json.loads(path.read_text()), dict)
            self.assertEqual(len(sources[name]['sha256']), 64)
        self.assertEqual(safe_file(self.project, str(manifest.relative_to(self.project))), manifest)
        recorded = json.loads(manifest.read_text())
        recorded['sources']['framework'].pop('sha256')
        manifest.write_text(json.dumps(recorded))
        self.assertTrue(safe_file(self.project, sources['framework']['path']).is_file())

    def test_hidden_and_unlisted_files_remain_blocked_with_the_specific_reference(self):
        sources, manifest = self.sources()
        extra = manifest.parent / 'extra.json'
        extra.write_text('{"private":true}')
        (self.project / '.env').write_text('PRIVATE=value')
        for relative in ('.env', str(extra.relative_to(self.project)),
                         'artifacts/webui/.context/not-a-task/project.json',
                         str(manifest.parent.relative_to(self.project)) + '/../workspace.sqlite3'):
            with self.subTest(relative=relative), self.assertRaises(ValueError) as error:
                safe_file(self.project, relative)
            self.assertIn(relative, str(error.exception))
        self.assertNotIn('.context', json.dumps(self.workspace.artifacts('lamp')))

    def test_unpublished_snapshot_and_wrong_task_manifest_are_rejected(self):
        sources, manifest = self.sources()
        recorded = json.loads(manifest.read_text())
        manifest.unlink()
        with self.assertRaisesRegex(ValueError, 'manifest is missing'):
            safe_file(self.project, sources['project']['path'])
        recorded['task_id'] = 'another-task'
        manifest.write_text(json.dumps(recorded))
        with self.assertRaisesRegex(ValueError, 'task identity'):
            safe_file(self.project, sources['project']['path'])

    def test_snapshot_fingerprint_detects_changed_contents(self):
        sources, _ = self.sources()
        (self.project / sources['project']['path']).write_text('{}')
        with self.assertRaisesRegex(ValueError, 'fingerprint'):
            safe_file(self.project, sources['project']['path'])
        self.assertTrue(safe_file(self.project, sources['framework']['path']).is_file())

    def test_symlinks_cannot_expose_other_files_through_context_references(self):
        sources, manifest = self.sources()
        target = self.project / sources['project']['path']
        original = target.read_bytes()
        target.unlink()
        target.symlink_to(self.plan_path)
        with self.assertRaisesRegex(ValueError, 'symbolic links'):
            safe_file(self.project, sources['project']['path'])
        target.unlink(); target.write_bytes(original)
        outside = self.base / 'outside.json'
        outside.write_text('{}')
        manifest.unlink(); manifest.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, 'symbolic links'):
            safe_file(self.project, sources['project']['path'])

    def test_initial_proposal_plan_and_human_handoff_commit_together_without_approval(self):
        bundle = self.bundle()
        delivery = self.workspace.mutate('lamp', lambda s: deliver_review(s, bundle,
            {'id': 'report', 'channel': 'orchestrator', 'framework_revision': 0}, self.project))
        self.assertEqual(delivery['status'], 'delivered')
        state = self.workspace.snapshot('lamp')
        self.assertEqual(state['framework']['revision'], 0)
        self.assertIsNone(state['framework']['aligned_revision'])
        proposal = state['framework']['proposal']
        self.assertEqual(state['decisions'][0]['review_target']['token'], proposal['token'])
        self.assertEqual(set(state['outcomes']), {'scope', 'capture'})
        self.assertFalse(state['jobs'])
        with self.assertRaisesRegex(ValueError, 'Agree the project framework'):
            can_run(state, state['outcomes']['capture'])
        for operation, revision in (('adopt-proposal', 0), ('align', 1)):
            self.workspace.action('lamp', 'framework', {'operation': operation, 'expected_revision': revision,
                'expected_proposal': proposal['token']})
        state = self.workspace.snapshot('lamp')
        with self.assertRaisesRegex(ValueError, 'accepted working requirements'):
            can_run(state, state['outcomes']['capture'])
        self.workspace.mutate('lamp', lambda s: s['requirements'][0].update(status='accepted'))
        state = self.workspace.snapshot('lamp')
        can_run(state, state['outcomes']['capture'])

    def test_unknown_goals_reject_the_entire_handoff_atomically(self):
        bundle = self.bundle()
        bundle['coordination_plans'][0]['workstreams'][0]['goal_ids'] = ['made-up-goal']
        delivery = self.workspace.mutate('lamp', lambda s: deliver_review(s, bundle,
            {'id': 'report', 'channel': 'orchestrator', 'framework_revision': 0}, self.project))
        self.assertEqual(delivery['status'], 'blocked')
        state = self.workspace.snapshot('lamp')
        self.assertIsNone(state['framework']['proposal'])
        self.assertFalse(state['outcomes']); self.assertFalse(state['decisions'])
        self.assertEqual(delivery['payload']['coordination_plans'], bundle['coordination_plans'])

    def test_retry_publishes_saved_bundle_without_a_model_call_or_new_job(self):
        bundle = self.bundle()
        self.workspace.mutate('lamp', lambda s: s['framework'].update(review_delivery={
            'id': 'saved-delivery', 'job_id': 'saved-report', 'status': 'blocked',
            'error': 'File is outside the available workspace', 'payload': {**bundle, 'framework_revision': 0}}))
        self.workspace.action('lamp', 'framework', {'operation': 'retry-review', 'expected_revision': 0,
                                                  'delivery_id': 'saved-delivery'})
        state = self.workspace.snapshot('lamp')
        self.assertEqual(state['framework']['review_delivery']['status'], 'delivered')
        self.assertEqual(content_hash(state['framework']['proposal']['content']),
                         content_hash(bundle['framework_proposals'][0]['content']))
        self.assertEqual(state['framework']['revision'], 0)
        self.assertFalse(state['jobs'])

    def test_new_proposed_goal_does_not_inherit_authority_from_an_older_baseline(self):
        self.workspace.mutate('lamp', aligned_fixture)
        self.workspace.mutate('lamp', lambda s: s['requirements'][0].update(status='accepted'))
        state = self.workspace.snapshot('lamp')
        content = deepcopy(state['framework']['content'])
        content['goals'][0]['id'] = 'new-goal'
        self.workspace.mutate('lamp', lambda s: save(s, {'expected_revision': 1, 'expected_proposal': '',
            'reason': 'Consider a new goal.', 'content': content}, self.project, proposal=True))
        data = {'key': 'new-work', 'title': 'A new useful result', 'purpose': 'Test the new goal.',
                'success_criteria': 'An inspectable output.', 'goal_ids': ['new-goal'],
                'requirement_ids': [state['requirements'][0]['id']]}
        outcome = self.workspace.mutate('lamp', lambda s: create(s, data))
        with self.assertRaisesRegex(ValueError, 'not yet been agreed'):
            can_run(self.workspace.snapshot('lamp'), outcome)

    def test_dismissed_proposal_does_not_leave_an_executable_orphaned_goal(self):
        bundle = self.bundle()
        self.workspace.mutate('lamp', lambda s: save(s, bundle['framework_proposals'][0], self.project, proposal=True))
        outcome = self.workspace.action('lamp', 'outcome.create', {'key': 'question', 'title': 'Clarify an open question',
            'purpose': 'Bounded exploration.', 'success_criteria': 'A useful answer.',
            'work_kind': 'exploration', 'goal_ids': ['new-goal'], 'requirement_ids': []})
        state = self.workspace.snapshot('lamp'); can_run(state, outcome)
        self.workspace.action('lamp', 'framework', {'operation': 'dismiss-proposal', 'expected_revision': 0,
            'expected_proposal': state['framework']['proposal']['token']})
        with self.assertRaisesRegex(ValueError, 'no longer'):
            can_run(self.workspace.snapshot('lamp'), outcome)

    def test_http_snapshot_preview_is_inert_and_unlisted_files_are_denied(self):
        sources, manifest = self.sources()
        runtime = OutcomeRuntime(self.workspace, lambda *args: response())
        self.addCleanup(runtime.close)
        server = WebServer(('127.0.0.1', 0), self.workspace, runtime)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        base = 'http://127.0.0.1:' + str(server.server_address[1])
        def file_url(path): return base + '/api/projects/lamp/file?' + urlencode({'path': path})
        with urlopen(file_url(sources['project']['path']), timeout=3) as opened:
            self.assertEqual(opened.status, 200)
            self.assertEqual(opened.headers.get_content_type(), 'text/plain')
            self.assertIn('sandbox', opened.headers['Content-Security-Policy'])
            self.assertEqual(json.load(opened)['slug'], 'lamp')
        extra = manifest.parent / 'extra.json'; extra.write_text('{}')
        with self.assertRaises(HTTPError) as denied:
            urlopen(file_url(str(extra.relative_to(self.project))), timeout=3)
        self.assertEqual(denied.exception.code, 400)
        with self.assertRaises(HTTPError) as cross_origin:
            urlopen(Request(file_url(sources['project']['path']), headers={'Origin': 'https://other.invalid'}), timeout=3)
        self.assertEqual(cross_origin.exception.code, 403)
        self.assertFalse(self.workspace.snapshot('lamp')['jobs'])


if __name__ == '__main__':
    unittest.main()
