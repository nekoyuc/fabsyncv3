"""Requirement readiness, progress classification and noninterrupting review delivery."""
import copy
import threading

from fab_sync.web.reviews import is_progress_note
from test_web import WebFixture, response


class RequirementReviewTests(WebFixture):
    def ready(self):
        def update(s):
            s['requirements'][0].update(readiness='ready', review_reason='The concept and test method are available.',
                                        open_questions='', readiness_at='2026-10-14T00:00:00Z', references=[])
        self.workspace.mutate('lamp', update)
        return self.workspace.snapshot('lamp')['requirements'][0]

    def submission(self, r, **extra):
        return {'id': r['id'], 'choice': 'accepted', 'note': 'Keep the agreed test method.',
                'expected_status': r['status'], 'expected_readiness_at': r.get('readiness_at', ''),
                'request_id': 'review-once', **extra}

    def test_review_is_atomic_idempotent_and_waits_for_busy_orchestrator(self):
        release = threading.Event()
        self.addCleanup(release.set)
        def provider(state, job, emit, stop):
            release.wait(4)
            return response(decisions=[])
        runtime = self.runtime(provider)
        r = self.ready()
        active = runtime.submit('lamp', 'orchestrator', 'Finish existing work')
        self.wait_for(lambda s: s['jobs'][0]['status'] == 'running')
        data = self.submission(r)
        follow = runtime.review_requirement('lamp', data)
        repeat = runtime.review_requirement('lamp', data)
        self.assertEqual(follow['id'], repeat['id'])
        s = self.workspace.snapshot('lamp')
        self.assertEqual(s['requirements'][0]['status'], 'accepted')
        self.assertEqual(s['requirements'][0]['verification'], r['verification'])
        self.assertEqual(len(s['jobs']), 2)
        self.assertEqual(next(j for j in s['jobs'] if j['id'] == active['id'])['status'], 'running')
        self.assertEqual(next(j for j in s['jobs'] if j['id'] == follow['id'])['status'], 'queued')
        self.assertFalse(runtime.stops[active['id']].is_set())
        with self.assertRaisesRegex(ValueError, 'different review'):
            runtime.review_requirement('lamp', {**data, 'choice': 'retired'})
        release.set()
        self.wait_for(lambda s: all(j['status'] == 'complete' for j in s['jobs']))

    def test_drafts_cannot_be_accepted_and_requesting_review_preserves_scope(self):
        runtime = self.runtime(lambda *args: response(decisions=[]))
        runtime.pause_project('lamp')
        r = self.workspace.snapshot('lamp')['requirements'][0]
        with self.assertRaisesRegex(ValueError, 'not prepared'):
            runtime.review_requirement('lamp', self.submission(r))
        job = runtime.review_requirement('lamp', self.submission(r, choice='prepare'))
        self.assertEqual(job['status'], 'held')
        s = self.workspace.snapshot('lamp')
        self.assertEqual(s['requirements'][0]['status'], 'proposed')
        self.assertEqual(len(s['jobs']), 1)
        with self.assertRaisesRegex(ValueError, 'already pending'):
            runtime.review_requirement('lamp', self.submission(r, choice='prepare', request_id='repeat-prepare'))

    def test_stale_and_queue_full_reviews_leave_scope_unchanged(self):
        runtime = self.runtime(lambda *args: response(decisions=[]))
        runtime.pause_project('lamp')
        r = self.ready()
        with self.assertRaisesRegex(ValueError, 'changed while'):
            runtime.review_requirement('lamp', self.submission(r, expected_readiness_at='old'))
        self.workspace.mutate('lamp', lambda s: s['jobs'].extend(
            {'id':f'held-{i}', 'channel':'owner', 'status':'held', 'created_at':'2026-10-14T00:00:00Z'}
            for i in range(16)))
        with self.assertRaisesRegex(ValueError, '16 pending'):
            runtime.review_requirement('lamp', self.submission(r))
        self.assertEqual(self.workspace.snapshot('lamp')['requirements'][0]['status'], 'proposed')

    def test_progress_notes_do_not_become_requirements_and_ready_metadata_preserves_status(self):
        original = copy.deepcopy(self.workspace.snapshot('lamp')['requirements'][0])
        notes = ['Requirement d3f61fd73f044c7f remains proposed; N1 and P1 are separate directions.',
                 'All four existing requirement IDs and statuses remain unchanged; this work proposes no new requirement.',
                 'Existing requirements remain proposed and unverified; saved verification methods are unchanged.']
        result = response(decisions=[], progress_notes=['Compared two concepts.'],
                          requirements=[{'text': note, 'verification': 'No change'} for note in notes] +
                          [{'text': 'The product must remain stable when tilted.', 'verification': 'Tilt test',
                            'record_type': 'product_requirement', 'readiness': 'draft',
                            'review_reason': 'Need to agree the tilt angle.', 'open_questions': 'Which angle?', 'references': []}],
                          requirement_reviews=[{'id': original['id'], 'readiness': 'ready',
                                                'review_reason': 'Concepts and the review method are available.',
                                                'open_questions': '', 'references': []}])
        runtime = self.runtime(lambda *args: result)
        runtime.submit('lamp', 'owner', 'Prepare review')
        s = self.wait_for(lambda s: s['jobs'][0]['status'] == 'complete')
        self.assertEqual(len(s['requirements']), 2)
        self.assertEqual(len([a for a in s['activity'] if a['title'] == 'Progress note']), 4)
        for key in ['id', 'text', 'status', 'verification']:
            self.assertEqual(s['requirements'][0][key], original[key])
        self.assertEqual(s['requirements'][0]['readiness'], 'ready')
        self.assertFalse(is_progress_note('The requirement history must remain available for audit.'))
        self.assertFalse(is_progress_note('Requirements for safety remain enforceable after a power failure.'))

    def test_malformed_readiness_cannot_create_a_ready_requirement(self):
        runtime = self.runtime(lambda *args: response())
        bad = response(requirements=[{'text':'A product outcome', 'verification':'A test', 'readiness':'ready',
                                      'review_reason':'', 'open_questions':'', 'references':[]}])
        with self.assertRaisesRegex(ValueError, 'Explain'):
            runtime._validate(bad, {'channel':'owner'})

    def test_old_manager_result_cannot_overwrite_new_human_revision_request(self):
        r = self.ready()
        release = threading.Event()
        self.addCleanup(release.set)
        def provider(state, job, emit, stop):
            if job['channel'] == 'owner':
                release.wait(4)
                return response(decisions=[], requirement_reviews=[{
                    'id': r['id'], 'readiness': 'ready', 'review_reason': 'An older recommendation.',
                    'open_questions': '', 'references': []}])
            return response(decisions=[])
        runtime = self.runtime(provider)
        runtime.submit('lamp', 'owner', 'Assess the old scope')
        self.wait_for(lambda s: s['jobs'][0]['status'] == 'running')
        runtime.review_requirement('lamp', self.submission(r, choice='needs_review', note='Need a different finish.'))
        release.set()
        s = self.wait_for(lambda s: all(j['status'] == 'complete' for j in s['jobs']))
        self.assertEqual(s['requirements'][0]['status'], 'needs_review')
        self.assertEqual(s['requirements'][0]['readiness'], 'draft')
        self.assertEqual(s['requirements'][0]['open_questions'], 'Need a different finish.')
        self.assertTrue(any(a['title'] == 'Readiness update deferred' for a in s['activity']))
