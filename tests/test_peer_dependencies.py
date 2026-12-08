"""Evidence exchange uses the exact dependency and the recipient's existing grant."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
import sys
from threading import Event

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests_v1'))
from framework_fixture import aligned_fixture
from test_web import WebFixture

from fab_sync.web import delegation, ownership, peer_dependencies, scope
from fab_sync.web.requirement_amendments import bindings
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web.workspace import Workspace
from test_v3_stage1 import action, report, update


class PeerDependencyTests(WebFixture):
    def setUp(self):
        super().setUp()
        (self.repo / 'state/v3.json').write_text('{}')
        self.workspace = Workspace(self.repo)
        self.workspace.mutate('lamp', aligned_fixture)
        for key in ('lighting', 'mechanics', 'delivery'):
            self.workspace.action('lamp', 'outcome.create', {
                'key': key, 'title': key, 'purpose': 'Supply an inspectable interface.',
                'success_criteria': 'Inspect the exact shared output.', 'owner': key + ' owner',
                'goal_ids': ['g1'], 'work_kind': 'exploration',
            })
        self.target = 'artifacts/outcomes/lighting/command.txt'
        self.source = self.project / self.target
        self.source.parent.mkdir(parents=True, exist_ok=True)
        self.source.write_text('Version one of the command interface.')
        self.ref = {'kind': 'artifact', 'target': self.target, 'label': 'Exact command interface'}
        self.state = self.workspace.state_snapshot('lamp')
        self.setup_dependency()
        for key in ('lighting', 'mechanics', 'delivery'):
            self.state['jobs'].append(self.job(key))

    def setup_dependency(self, activity='integrate', key='light-interface', revision=0):
        review = {
            'expected_revision': revision, 'rationale': 'Use two outcome owners.',
            'quality': 'Inspect exact outputs.', 'cost': 'Reuse existing evidence.',
            'elapsed_time': 'Complete independent work concurrently.', 'capabilities': [],
            'dependencies': [{
                'key': key, 'provider': 'lighting', 'consumer': 'mechanics', 'activity': activity,
                'stage': 'interface', 'required_output': 'Pinned lighting commands.',
                'acceptance': 'The commands support the agreed controls.', 'references': [],
            }],
            'decisions': [{'outcome_key': k, 'action': 'defer', 'reason': 'Prepare independent work first.',
                           'wake_on': 'Current input arrives.'}
                          for k in ('lighting', 'mechanics', 'delivery')],
        }
        delegation.apply(self.state, {'delegation_review': review, 'assignments': []},
                         {'id': 'coordinator', 'channel': 'orchestrator'}, self.project)

    def job(self, key):
        row = self.state['outcomes'][key]
        start = datetime.now(timezone.utc) - timedelta(seconds=10)
        return {
            'id': key + '-first', 'outcome_key': key, 'channel': 'owner', 'status': 'complete',
            'outcome_scope_revision': row['scope_revision'], 'model': 'fixture',
            'started_at': start.isoformat(), 'finished_at': (start + timedelta(seconds=3)).isoformat(),
            'assigned_boundary': ownership.boundary(row), 'scope_binding': scope.binding(self.state, row),
            'requirement_tokens': bindings(self.state, row), 'effort_limit_seconds': 120,
            'turn_limit_seconds': 60, 'budget_used': 6, 'owner_milestone': True,
            'writable_directory': str(self.project / 'artifacts' / 'outcomes' / key),
        }

    def notice(self, **updates):
        notice = {'key': 'light-interface', 'expected_plan_revision': 1, 'summary': 'Exact evidence is ready.'}
        return {**notice, **updates}

    def share(self, **updates):
        peer_dependencies.apply(self.state, [self.notice(references=[self.ref], **updates)], [],
                                self.state['jobs'][0], self.project)

    def test_exact_share_wakes_existing_consumer_grant_without_accepting(self):
        self.share()
        self.share(summary='Rewording the original handoff does not add a wake.')
        peer_dependencies.reconcile(self.state, self.project)
        peer_dependencies.reconcile(self.state, self.project)
        deliveries = self.state['outcome_outbox']
        self.assertEqual(len(deliveries), 1)
        self.assertEqual(deliveries[0]['outcome_key'], 'mechanics')
        self.assertEqual(deliveries[0]['continuation_of'], 'mechanics-first')
        self.assertEqual(peer_dependencies.delivery_status(self.state, deliveries[0], self.project), 'ready')
        self.assertTrue(delegation.missing(self.state, 'mechanics', 'integrate'))
        inbox = peer_dependencies.context(self.state, self.state['jobs'][1])
        self.assertEqual(len(inbox), 1)
        self.assertEqual(inbox[0]['reference_versions'], [sha256(self.source.read_bytes()).hexdigest()])
        self.assertEqual(inbox[0]['source_task_id'], 'lighting-first')
        self.assertFalse(peer_dependencies.context(self.state, self.state['jobs'][2]))
        delegation.accept_dependencies(self.state, [{**self.notice(), 'reason': 'Checked the exact evidence.',
            'references': [self.ref]}], self.state['jobs'][1], self.project)
        peer_dependencies.reconcile(self.state, self.project)
        self.assertFalse(delegation.missing(self.state, 'mechanics', 'integrate'))
        self.assertEqual(deliveries[0]['status'], 'cancelled')

    def test_busy_and_paused_owner_retains_notices_and_coalesces_on_resume(self):
        self.setup_dependency(key='second-interface', revision=1)
        self.state['jobs'][1]['status'] = 'running'
        self.share(expected_plan_revision=2)
        self.share(key='second-interface', expected_plan_revision=2)
        peer_dependencies.reconcile(self.state, self.project)
        self.assertFalse(self.state.get('outcome_outbox'))
        self.state['jobs'][1]['status'] = 'complete'
        self.state['project_control'] = {'last_action': 'pause'}
        peer_dependencies.reconcile(self.state, self.project)
        self.assertFalse(self.state.get('outcome_outbox'))
        self.state['project_control']['last_action'] = 'resume'
        peer_dependencies.reconcile(self.state, self.project)
        delivery, = self.state['outcome_outbox']
        self.assertEqual(len(delivery['peer_dependency_notice_ids']), 2)
        self.assertEqual(peer_dependencies.delivery_status(self.state, delivery, self.project), 'ready')
        queued = {'trigger': peer_dependencies.TRIGGER, 'delivery_id': delivery['id'],
                  'outcome_key': 'mechanics', 'continuation_of': 'mechanics-first'}
        peer_dependencies.check_running_delivery(self.state, queued, self.project)
        self.source.write_text('The evidence changes after staging.')
        self.assertEqual(peer_dependencies.delivery_status(self.state, delivery, self.project), 'stale')
        with self.assertRaisesRegex(ValueError, 'no longer current'):
            peer_dependencies.check_running_delivery(self.state, queued, self.project)
        peer_dependencies.reconcile(self.state, self.project)
        self.assertEqual(delivery['status'], 'cancelled')

    def test_only_bound_owner_can_request_or_share_current_evidence(self):
        with self.assertRaisesRegex(ValueError, 'assigned provider'):
            peer_dependencies.apply(self.state, [self.notice(references=[self.ref])], [],
                                    self.state['jobs'][1], self.project)
        with self.assertRaisesRegex(ValueError, 'current plan'):
            self.share(expected_plan_revision=0)
        other = self.project / 'unowned.txt'
        other.write_text('Never presented as provider output.')
        with self.assertRaisesRegex(ValueError, 'own outcome directory'):
            peer_dependencies.apply(self.state, [self.notice(references=[{**self.ref, 'target': 'unowned.txt'}])],
                                    [], self.state['jobs'][0], self.project)
        with self.assertRaisesRegex(ValueError, 'consumer may request'):
            peer_dependencies.apply(self.state, [], [self.notice()], self.state['jobs'][2], self.project)
        for summary in ('Please check the expected input.', 'A repeated question.'):
            peer_dependencies.apply(self.state, [], [self.notice(summary=summary)],
                                    self.state['jobs'][1], self.project)
        peer_dependencies.reconcile(self.state, self.project)
        notice, = peer_dependencies.context(self.state, self.state['jobs'][0])
        self.assertEqual(notice['kind'], 'request')
        self.assertEqual(len(self.state['outcome_outbox']), 1)
        self.assertTrue(peer_dependencies.has_pending_input(self.state, self.state['outcomes']['mechanics']))

    def test_does_not_fabricate_effort_or_bypass_whole_outcome_gate(self):
        self.setup_dependency(key='whole-interface', revision=1, activity='')
        self.share(key='whole-interface', expected_plan_revision=2)
        self.share(expected_plan_revision=2)
        peer_dependencies.reconcile(self.state, self.project)
        self.assertEqual(len(peer_dependencies.context(self.state, self.state['jobs'][1])), 2)
        self.assertFalse(self.state.get('outcome_outbox'))
        self.assertTrue(delegation.missing(self.state, 'mechanics'))
        self.state['delegation_plan']['dependencies'].pop('whole-interface')
        self.state['jobs'][1]['budget_used'] = 120
        peer_dependencies.reconcile(self.state, self.project)
        self.assertFalse(self.state.get('outcome_outbox'))
        notice, = peer_dependencies.context(self.state, {'channel': 'orchestrator'})
        self.assertEqual(notice['recipient_continuation_status'], 'unavailable')

    def test_reopened_dependency_can_accept_new_pinned_bytes(self):
        accept = dict(self.notice(), reason='Checked this version.', references=[self.ref])
        consumer = self.state['jobs'][1]
        delegation.accept_dependencies(self.state, [accept], consumer, self.project)
        self.source.write_text('A revised command interface.')
        delegation.refresh_inputs(self.state, self.project)
        reopened = deepcopy(self.state['delegation_plan']['dependencies']['light-interface'])
        self.assertEqual(len(reopened['acceptance_history']), 1)
        self.share()
        delegation.accept_dependencies(self.state, [accept], consumer, self.project)
        current = self.state['delegation_plan']['dependencies']['light-interface']
        self.assertEqual(current['status'], 'satisfied')
        self.assertNotEqual(current['acceptance_result'], reopened['acceptance_result'])

    def test_runtime_delivers_to_an_existing_owner_and_carries_allowance(self):
        self.workspace.mutate('lamp', lambda state: state.update(
            delegation_plan=deepcopy(self.state['delegation_plan'])))
        consumer_ref = {'kind': 'artifact', 'target': 'artifacts/outcomes/mechanics/integration.txt',
                        'label': 'Saved integration'}
        consumer_file = self.project / consumer_ref['target']
        consumer_file.parent.mkdir(parents=True, exist_ok=True)
        consumer_file.write_text('Preparation is complete; integration will use the exact lighting commands.')
        release = Event()
        provider_started = Event()
        self.addCleanup(release.set)

        def workflow(status, revision):
            return action('update_workflow', expected_revision=revision,
                independent_work='Prepared the independently runnable mounting layout.',
                activities=[{'key': 'integrate', 'title': 'Bind the exact lighting commands', 'status': status,
                    'waiting_for': 'The current light-interface input.' if status == 'blocked' else '',
                    'references': [consumer_ref], 'depends_on': []}])

        def provider(state, job, emit, stop):
            if job.get('outcome_key') == 'lighting':
                provider_started.set()
                if not release.wait(4):
                    raise AssertionError('Consumer preparation did not settle.')
                return report(update(refs=[self.ref]), action('share_dependency', **self.notice(references=[self.ref])))
            if job.get('outcome_key') == 'mechanics' and job['trigger'] == peer_dependencies.TRIGGER:
                notice, = peer_dependencies.context(state, job)
                self.assertEqual(notice['references'], [self.ref])
                self.assertTrue(delegation.missing(state, 'mechanics', 'integrate'))
                consumer_file.write_text('Integrated the exact shared command interface.')
                return report(action('accept_dependency', key='light-interface', expected_plan_revision=1,
                                    reason='Verified the command interface for the agreed controls.', references=[self.ref]),
                              workflow('complete', 1), update(refs=[consumer_ref]))
            if job.get('outcome_key') == 'mechanics':
                return report(workflow('blocked', 0), update(attained='progress', refs=[consumer_ref]),
                    action('request_dependency', **self.notice()), status='needs_input')
            return report()

        runtime = V3Runtime(self.workspace, provider, max_sessions=3, max_project_sessions=3)
        self.addCleanup(runtime.close)
        runtime.submit('lamp', 'owner', 'Prepare and share the lighting commands.',
                       outcome_key='lighting', effort_limit_seconds=120)
        self.assertTrue(provider_started.wait(3))
        prior = runtime.submit('lamp', 'owner', 'Prepare and integrate the agreed interface.',
                               outcome_key='mechanics', effort_limit_seconds=90, turn_limit_seconds=70)
        self.wait_for(lambda state: any(j['id'] == prior['id'] and j['status'] == 'complete' for j in state['jobs']))
        release.set()
        final = self.wait_for(lambda state: state['delegation_plan']['dependencies']['light-interface']['status'] == 'satisfied')
        wake, = [j for j in final['jobs'] if j['trigger'] == peer_dependencies.TRIGGER]
        self.assertEqual(wake['outcome_key'], 'mechanics')
        self.assertEqual(wake['continuation_of'], prior['id'])
        self.assertEqual(wake['effort_limit_seconds'], 90)
        self.assertEqual(wake['turn_limit_seconds'], 70)
        self.assertGreater(wake['budget_used'], 0)
        self.assertEqual(final['delegation_plan']['dependencies']['light-interface']['accepted_by'], wake['id'])
