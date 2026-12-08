"""Native workshop dependencies and scheduled reconciliation of their returns."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

from test_web import WebFixture
from framework_fixture import aligned_fixture
from fab_sync import workshop_mcp
from fab_sync.web import communications as comm, project_intake, workshop_waits as waits
from fab_sync.web.requirement_amendments import token
from fab_sync.web.v3_runtime import V3Runtime
from test_v3_stage1 import action, disposition, report, update

IDENTITY = '0123456789abcdef'


class WorkshopWaitTests(WebFixture):
    def setUp(self):
        super().setUp()
        self.workspace.mutate('lamp', aligned_fixture)
        self.state = self.workspace.snapshot('lamp')
        self.state['jobs'] = [{'id': 'original', 'channel': 'orchestrator', 'v3': True, 'status': 'complete'}]
        self.row = {'id': IDENTITY, 'project_slug': 'lamp', 'origin': {'project_slug': 'lamp', 'task_id': 'original'}, 'status': 'queued'}

    def disposition(self):
        return {'state': 'waiting', 'reason': 'The workshop owns this existing inquiry.',
                'wake_on': 'The workshop returns findings, asks a question, or rejects this inquiry.',
                'wait_for': [{'kind': 'external_return', 'id': IDENTITY}], 'references': [], 'goal_ids': ['g1'], 'economic_stop': None}

    def saved_disposition(self):
        return {**self.disposition(), 'job_id': 'original', 'framework_revision': self.state['framework']['revision'],
                'requirement_tokens': {r['id']: token(r) for r in self.state['requirements']}}

    def test_real_origin_and_outstanding_status_without_legacy_registration(self):
        before = deepcopy(self.state)
        with patch.object(workshop_mcp, 'invoke', side_effect=AssertionError('No managed-task binding may be impersonated')):
            for status in ('queued', 'in_progress'):
                with self.subTest(status=status), patch.object(waits, 'read_request', return_value={**self.row, 'status': status}):
                    comm.validate_disposition(self.state, self.disposition(), {})
        self.assertEqual(self.state, before)
        self.assertFalse(self.state.get('external_owner_jobs'))

    def test_missing_wrong_project_wrong_request_or_origin_is_rejected(self):
        cases = [None, {**self.row, 'id': 'ffffffffffffffff'}, {**self.row, 'project_slug': 'other'},
                 {**self.row, 'origin': {'project_slug': 'other', 'task_id': 'original'}},
                 {**self.row, 'origin': {'project_slug': 'lamp', 'task_id': 'nonexistent'}},
                 {**self.row, 'origin': None}]
        for row in cases:
            with self.subTest(row=row), patch.object(waits, 'read_request', return_value=row):
                with self.assertRaisesRegex(ValueError, 'outstanding owner'):
                    comm.validate_disposition(self.state, self.disposition(), {})
        with patch.object(waits, 'read_request') as read:
            bad = self.disposition();bad['wait_for'][0]['id'] = '../not-a-request'
            with self.assertRaises(ValueError):comm.validate_disposition(self.state, bad, {})
            read.assert_not_called()

    def test_completion_rejection_and_operator_question_end_the_wait(self):
        self.state['coordination_disposition'] = self.saved_disposition()
        for status in ('completed', 'rejected', 'needs_information'):
            with self.subTest(status=status), patch.object(waits, 'read_request', return_value={**self.row, 'status': status}):
                with self.assertRaises(waits.WorkshopReturnReady):
                    comm.validate_disposition(self.state, self.disposition(), {})
                self.assertEqual(comm.status(self.state)['state'], 'review')

    def test_outage_cannot_create_a_new_wait_or_falsely_end_an_existing_one(self):
        with patch.object(waits, 'read_request', side_effect=waits.WorkshopWaitUnavailable('Temporarily unavailable')):
            with self.assertRaises(waits.WorkshopWaitUnavailable):
                comm.validate_disposition(self.state, self.disposition(), {})
            self.state['coordination_disposition'] = self.saved_disposition()
            old = deepcopy(self.state['coordination_disposition'])
            self.assertEqual(comm.status(self.state)['state'], 'waiting')
            self.assertEqual(self.state['coordination_disposition'], old)

    def test_legacy_validation_is_preserved(self):
        disposition = self.disposition();disposition['wait_for'][0]['id'] = 'legacy-owner'
        with patch.object(waits, 'read_request') as read:
            for status in ('awaiting_receipt', 'received', 'running', 'blocked', 'needs_input'):
                self.state['external_owner_jobs'] = {'legacy': {'task_id': 'legacy-owner', 'status': status}}
                comm.validate_disposition(self.state, disposition, {})
            for status in ('complete', 'failed', 'interrupted', 'cancelled', 'rejected', 'status_unknown'):
                self.state['external_owner_jobs']['legacy']['status'] = status
                with self.assertRaises(ValueError):comm.validate_disposition(self.state, disposition, {})
            read.assert_not_called()

    def test_successful_disposition_settles_only_completed_prior_coordinator_gaps(self):
        self.state['jobs'].extend([
            {'id': 'repair', 'channel': 'orchestrator', 'status': 'complete', 'trigger': 'communication_repair'},
            {'id': 'recovery', 'channel': 'orchestrator', 'status': 'complete', 'trigger': 'coordination_recovery'},
            {'id': 'unsettled', 'channel': 'orchestrator', 'status': 'complete', 'execution_unsettled': True},
            {'id': 'failed', 'channel': 'orchestrator', 'status': 'failed'},
            {'id': 'current', 'channel': 'orchestrator', 'status': 'running', 'trigger': 'project_intake'}])
        for identity in ('gap:repair', 'gap:recovery', 'gap:unsettled', 'gap:failed', 'runtime-writer:original'):
            comm.attention(self.state, identity, 'Retained operational notice')
        job = self.state['jobs'][-1]
        invalid = self.disposition();invalid['wait_for'][0]['id'] = 'missing'
        with self.assertRaises(ValueError):comm.finish(self.state, {'coordination_disposition': invalid}, job)
        self.assertTrue(all(n['status']=='open' for n in self.state['communication_alerts'].values()))
        with patch.object(waits, 'read_request', return_value=self.row):
            comm.finish(self.state, {'coordination_disposition': self.disposition()}, job)
        alerts = self.state['communication_alerts']
        for identity in ('gap:repair', 'gap:recovery'):
            self.assertEqual(alerts[identity]['status'], 'resolved')
            self.assertEqual(alerts[identity]['resolved_by'], 'current')
        for identity in ('gap:unsettled', 'gap:failed', 'runtime-writer:original'):
            self.assertEqual(alerts[identity]['status'], 'open')
        self.assertEqual(self.state['coordination_disposition']['wait_for'], self.disposition()['wait_for'])

    def test_status_lookup_uses_only_a_fixed_read_endpoint(self):
        connection = unittest.mock.MagicMock()
        response = connection.getresponse.return_value
        response.status = 200;response.read.return_value = json.dumps(self.row).encode()
        with patch.object(waits.http.client, 'HTTPConnection', return_value=connection) as factory:
            self.assertEqual(waits.read_request(IDENTITY), self.row)
            factory.assert_called_once_with(*workshop_mcp.ADDRESS, timeout=1)
            connection.request.assert_called_once_with('GET', '/api/requests/' + IDENTITY)
            response.status = 404
            self.assertIsNone(waits.read_request(IDENTITY))
            response.status = 503
            with self.assertRaises(waits.WorkshopWaitUnavailable):waits.read_request(IDENTITY)
            response.status = 200;response.read.return_value = b'{invalid'
            with self.assertRaises(waits.WorkshopWaitUnavailable):waits.read_request(IDENTITY)


class WorkshopOwnerReplyTests(WebFixture):
    def setUp(self):
        super().setUp()
        self.workspace.mutate('lamp', aligned_fixture)
        evidence = self.project / 'artifacts/outcomes/design/proposal.txt'
        evidence.parent.mkdir(parents=True)
        evidence.write_text('Current scope fixture evidence.')
        self.workspace.action('lamp', 'outcome.create', {'key': 'design', 'title': 'Fixture design',
            'owner': 'Design owner', 'goal_ids': ['g1'], 'purpose': 'Build the fixture.',
            'success_criteria': 'Fit shown on saved evidence.', 'work_kind': 'exploration'})
        self.activity = 'fit'
        self.wait = {'request_id': IDENTITY, 'activity': self.activity}
        self.source = {'id': IDENTITY, 'project_slug': 'lamp', 'status': 'queued',
                       'origin': {'project_slug': 'lamp', 'task_id': ''}}
        self.event = {'kind': 'workshop_reply', 'seq': 5, 'request_id': IDENTITY, 'project_slug': 'lamp',
                      'origin': self.source['origin'], 'title': 'Check existing fit', 'status': 'completed',
                      'message': 'Operator reports that the existing part fits.', 'files': []}
        self.input = {'event_id': 5, 'request_id': IDENTITY, 'attachments': []}

    def submit_initial_wait(self, *, coordinator_origin=False, early_reply=False):
        calls = []
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        def provider(state, job, *args):
            calls.append(job['id'])
            if job['trigger'] == 'workshop_reply':
                self.assertIn('reports that the existing part fits', job['prompt'])
                if not job.get('outcome_key'):
                    return report(disposition())
                completed = {'key': self.activity, 'title': 'Fit check', 'status': 'complete',
                             'depends_on': [], 'waiting_for': '', 'references': update()['value']['references']}
                return report(update(), action('update_workflow', expected_revision=1,
                    independent_work='The saved reply settles the fit check.', activities=[completed]))
            if not coordinator_origin:
                self.source['origin']['task_id'] = job['id']
            if early_reply:
                entered.set()
                self.assertTrue(release.wait(4))
            return report(update(attained='progress'), action('update_workflow', expected_revision=0,
                independent_work='No independent trial remains for this fixture.', activities=[
                    {'key': self.activity, 'title': 'Fit check', 'status': 'blocked', 'depends_on': [],
                     'waiting_for': 'Workshop observation.', 'references': []}]),
                action('wait_for_workshop', **self.wait), status='needs_input')
        runtime = V3Runtime(self.workspace, provider)
        self.addCleanup(runtime.close)
        if coordinator_origin:
            self.source['origin']['task_id'] = 'orchestrator-origin'
            self.workspace.mutate('lamp', lambda state: state['jobs'].append({'id': 'orchestrator-origin',
                'channel': 'orchestrator', 'role': 'orchestrator', 'v3': True, 'status': 'complete'}))
        with patch.object(waits, 'read_request', return_value=self.source):
            initial = runtime.submit('lamp', 'owner', 'Work on the fixture.', outcome_key='design',
                                     effort_limit_seconds=120)
            if early_reply:
                self.assertTrue(entered.wait(4))
                self.source.update(status='completed', delivery=[{'seq': 5, 'receipt': None}])
                with patch.object(waits, 'read_reply', return_value=self.event):
                    project_intake.workshop_reply(runtime, 'lamp', self.input)
                self.assertEqual(self.workspace.snapshot('lamp')['workshop_replies']['workshop-event-5']['status'], 'pending')
                release.set()
            self.wait_for(lambda state: bool(state.get('workshop_owner_waits')) and any(
                job['id'] == initial['id'] and job['status'] == 'complete'
                and not job.get('execution_unsettled') for job in state['jobs']))
        self.assertEqual(calls[:1] if early_reply else calls, [initial['id']])
        return runtime, initial

    def test_completed_reply_wakes_origin_owner_once_under_same_effort(self):
        runtime, initial = self.submit_initial_wait()
        with patch.object(waits, 'read_reply', return_value=self.event) as lookup:
            receipt = project_intake.workshop_reply(runtime, 'lamp', self.input)
            self.assertEqual(receipt, project_intake.workshop_reply(runtime, 'lamp', self.input))
            lookup.assert_called_once_with(5)
            with self.assertRaisesRegex(ValueError, 'different evidence'):
                project_intake.workshop_reply(runtime, 'lamp', {**self.input, 'request_id': 'ffffffffffffffff'})
        state = self.wait_for(lambda state: any(job.get('trigger') == 'workshop_reply'
                              and job['status'] == 'complete' for job in state['jobs']))
        jobs = [job for job in state['jobs'] if job.get('trigger') == 'workshop_reply']
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job['outcome_key'], 'design')
        self.assertEqual(job['continuation_of'], initial['id'])
        self.assertEqual(job['effort_account_id'], initial['effort_account_id'])
        self.assertEqual(job['effort_limit_seconds'], 120)

    def test_operator_initiated_message_routes_once_to_orchestrator(self):
        runtime = V3Runtime(self.workspace, lambda state, job, *args: report(disposition()))
        self.addCleanup(runtime.close)
        message = {**self.event, 'kind': 'workshop_message', 'status': 'queued',
                   'message': 'We have a spare fixture.'}
        with patch.object(waits, 'read_reply', return_value=message):
            receipt = project_intake.workshop_reply(runtime, 'lamp', self.input)
            self.assertEqual(receipt, project_intake.workshop_reply(runtime, 'lamp', self.input))
        saved = self.wait_for(lambda state: any(j.get('trigger') == 'workshop_reply' and j['status'] == 'complete'
                                                  for j in state['jobs']))
        jobs = [j for j in saved['jobs'] if j.get('trigger') == 'workshop_reply']
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]['channel'], 'orchestrator')
        self.assertIsNone(jobs[0]['outcome_key'])
        self.assertIn('Workshop conversation: ' + IDENTITY, jobs[0]['prompt'])
        self.assertIn('We have a spare fixture.', jobs[0]['prompt'])
        self.assertFalse(saved.get('workshop_owner_waits'))

    def test_owner_can_adopt_coordinator_request_and_obey_pause(self):
        runtime, initial = self.submit_initial_wait(coordinator_origin=True)
        runtime.pause_project('lamp')
        with patch.object(waits, 'read_reply', return_value=self.event):
            project_intake.workshop_reply(runtime, 'lamp', self.input)
        state = self.workspace.snapshot('lamp')
        self.assertEqual(state['project_control']['last_action'], 'pause')
        self.assertEqual(len(state['jobs']), 2)
        self.assertEqual(state['workshop_replies']['workshop-event-5']['status'], 'pending')
        runtime.resume_project('lamp')
        state = self.wait_for(lambda state: any(job.get('trigger') == 'workshop_reply'
                              and job['status'] == 'complete' for job in state['jobs']))
        job = next(job for job in state['jobs'] if job.get('trigger') == 'workshop_reply')
        self.assertEqual(job['outcome_key'], 'design')
        self.assertEqual(job['continuation_of'], initial['id'])

    def test_cross_project_reply_and_caller_owner_injection_are_rejected(self):
        runtime = V3Runtime(self.workspace, lambda *args: self.fail('No job should run'))
        self.addCleanup(runtime.close)
        with patch.object(waits, 'read_reply', return_value={**self.event, 'project_slug': 'other'}) as lookup:
            with self.assertRaisesRegex(ValueError, 'does not match'):
                project_intake.workshop_reply(runtime, 'lamp', self.input)
            with self.assertRaisesRegex(ValueError, 'exact Workshop reply'):
                project_intake.workshop_reply(runtime, 'lamp', {**self.input, 'owner': 'design'})
            lookup.assert_called_once()
        self.assertEqual(self.workspace.snapshot('lamp')['jobs'], [])

    def test_stale_scope_preserves_the_reply_and_uses_coordination(self):
        runtime, initial = self.submit_initial_wait()
        def change_scope(state):
            state['outcomes']['design']['scope_revision'] += 1
        self.workspace.mutate('lamp', change_scope)
        with patch.object(waits, 'read_reply', return_value=self.event):
            project_intake.workshop_reply(runtime, 'lamp', self.input)
        state = self.wait_for(lambda state: any(job.get('trigger') == 'workshop_reply' for job in state['jobs']))
        job = next(job for job in state['jobs'] if job.get('trigger') == 'workshop_reply')
        self.assertEqual(job['channel'], 'orchestrator')
        self.assertNotEqual(job.get('continuation_of'), initial['id'])
        self.assertIn('workshop-event-5', state['workshop_replies'])

    def test_owner_reply_does_not_restart_stopped_project(self):
        runtime, initial = self.submit_initial_wait()
        runtime.stop_project('lamp')
        before = self.workspace.snapshot('lamp')['project_control']
        with patch.object(waits, 'read_reply', return_value=self.event):
            project_intake.workshop_reply(runtime, 'lamp', self.input)
        state = self.workspace.snapshot('lamp')
        self.assertEqual(state['project_control'], before)
        self.assertEqual([job['id'] for job in state['jobs']], [initial['id']])
        self.assertEqual(state['workshop_replies']['workshop-event-5']['status'], 'pending')

    def test_reply_saved_before_registration_wakes_owner_after_settlement(self):
        _, initial = self.submit_initial_wait(early_reply=True)
        state = self.wait_for(lambda state: any(job.get('trigger') == 'workshop_reply'
                              and job['status'] == 'complete' for job in state['jobs']))
        job = next(job for job in state['jobs'] if job.get('trigger') == 'workshop_reply')
        self.assertEqual(job['continuation_of'], initial['id'])
        self.assertEqual(job['outcome_key'], 'design')
        self.assertFalse(any(job.get('trigger') == 'execution_reconciliation' for job in state['jobs']))

    def test_queued_owner_reply_cannot_dispatch_after_scope_changes(self):
        runtime, _ = self.submit_initial_wait()
        with runtime.lock:
            with patch.object(runtime, '_deliver_outcome_followups'), patch.object(waits, 'read_reply', return_value=self.event):
                project_intake.workshop_reply(runtime, 'lamp', self.input)
            before = self.workspace.snapshot('lamp')
            staged = next(delivery for delivery in before['outcome_outbox'] if delivery['id'] == 'workshop-event-5')
            self.assertEqual((staged['status'], staged['outcome_key']), ('pending', 'design'))
            self.workspace.mutate('lamp', lambda state: state['outcomes']['design'].update(scope_revision=2))
            runtime._deliver_outcome_followups('lamp')
            after = self.workspace.snapshot('lamp')
            rejected = next(delivery for delivery in after['outcome_outbox'] if delivery['id'] == 'workshop-event-5')
            self.assertEqual(rejected['status'], 'rejected')
            self.assertFalse(any(job.get('trigger') == 'workshop_reply' for job in after['jobs']))
            self.assertIn('workshop-event-5', after['workshop_replies'])


WORKSHOP = Path(__file__).resolve().parents[2] / 'fabsync_physical_workshop'


@unittest.skipUnless((WORKSHOP / 'server.py').is_file(), 'Standalone workshop installation is not present')
class WorkshopReturnIntegrationTests(WebFixture):
    def scenario(self, status):
        sys.path.insert(0, str(WORKSHOP));self.addCleanup(lambda: sys.path.remove(str(WORKSHOP)))
        from server import WorkshopServer
        from relay import flush
        from fab_sync.web.server import WebServer
        self.workspace.mutate('lamp', aligned_fixture)
        retained = self.project / 'artifacts/retained.txt';retained.write_text('Retained work, never recreated.')
        server = WorkshopServer(('127.0.0.1', 0), self.base / 'workshop')
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start();self.addCleanup(server.shutdown)
        address = server.server_address
        lookup = patch.object(workshop_mcp, 'ADDRESS', address);lookup.start();self.addCleanup(lookup.stop)
        identity = [];calls = []
        def provider(state, job, *args):
            calls.append(job['id'])
            if not identity:
                receipt = workshop_mcp.invoke('lamp', job['id'], self.project, 'send_message',
                    {'submission_id': 'one-inquiry', 'title': 'Readiness facts', 'message': 'Return findings or a precise obstacle.'}, address=address)
                identity.append(receipt['request_id'])
            row = waits.read_request(identity[0])
            if row['status'] in {'queued', 'in_progress'}:
                return report(action('dispose_project', state='waiting', reason='Workshop owns the existing readiness inquiry.',
                    wake_on='A workshop reply or rejection.', wait_for=[{'kind':'external_return','id':identity[0]}],
                    goal_ids=['g1'], references=[{'kind':'artifact','target':'artifacts/retained.txt','label':'Retained work'}], economic_stop=None))
            with self.assertRaises(waits.WorkshopReturnReady):waits.outstanding(state, identity[0])
            return report(action('dispose_project', state='complete', reason='The bounded fixture goal was to assess the returned Workshop contribution.',
                wake_on='', wait_for=[], goal_ids=['g1'],
                references=[{'kind':'artifact','target':'artifacts/retained.txt','label':'Retained work'}], economic_stop=None))
        runtime = V3Runtime(self.workspace, provider);self.addCleanup(runtime.close)
        fab = WebServer(('127.0.0.1', 0), self.workspace, runtime)
        self.addCleanup(fab.server_close)
        threading.Thread(target=fab.serve_forever, daemon=True).start();self.addCleanup(fab.shutdown)
        server.fabsync_url = f'http://127.0.0.1:{fab.server_address[1]}'
        runtime.intake_message('lamp', {'submission_id':'initial', 'message':'Record a real native workshop dependency.'})
        state = self.wait_for(lambda s:len(s['jobs'])==1 and s['jobs'][0]['status']=='complete')
        self.assertEqual(state['project_status']['state'], 'waiting')
        original = deepcopy(server.store.get(identity[0]))
        server.store.message(identity[0], {'submission_id':'operator-response', 'status':status, 'message':'A bounded operator observation.'}, operator=True)
        self.assertEqual(self.workspace.snapshot('lamp')['project_status']['state'], 'waiting' if status=='in_progress' else 'review')
        flush(server)
        if status == 'in_progress':
            state = self.workspace.snapshot('lamp')
            self.assertEqual(len(state['jobs']), 1)
            self.assertEqual([reply['status'] for reply in state['workshop_replies'].values()], ['informational'])
            self.assertEqual(state['coordination_disposition']['wait_for'], [{'kind':'external_return','id':identity[0]}])
            self.assertEqual(len(calls), 1)
            return
        state = self.wait_for(lambda s:len(s['jobs'])==2 and all(j['status']=='complete' for j in s['jobs']))
        self.assertEqual(state['jobs'][-1]['trigger'], 'workshop_reply')
        self.assertEqual(state['coordination_disposition']['state'], 'complete')
        self.assertEqual(state['coordination_disposition']['wait_for'], [])
        self.assertFalse(state.get('external_owner_jobs'))
        self.assertFalse(any(n['status']=='open' for n in state.get('communication_alerts',{}).values()))
        self.assertEqual(len(server.store.requests()), 1)
        current = server.store.get(identity[0]);self.assertEqual(current['origin'], original['origin'])
        self.assertEqual(current['messages'][0], original['messages'][0])
        self.assertEqual(retained.read_text(), 'Retained work, never recreated.')
        self.assertEqual(len(calls), 2)
        flush(server);self.assertEqual(len(self.workspace.snapshot('lamp')['jobs']), 2)

    def test_completed_reply_wakes_normal_assessment(self):self.scenario('completed')
    def test_rejection_wakes_normal_assessment(self):self.scenario('rejected')
    def test_operator_question_wakes_normal_assessment(self):self.scenario('needs_information')
    def test_progress_reply_is_saved_without_waking_coordination(self):
        self.scenario('in_progress')
