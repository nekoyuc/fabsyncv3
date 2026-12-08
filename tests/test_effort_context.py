from copy import deepcopy
from datetime import datetime, timezone, timedelta
import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from test_web import WebFixture
from framework_fixture import aligned_fixture
from test_outcomes import report
from fab_sync.web import effort_context as context, effort, outcomes
from fab_sync.web.workspace import Workspace
from fab_sync.web.ownership import boundary
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web.server import WebServer


class EffortContextTests(WebFixture):
    def setUp(self):
        super().setUp()
        (self.repo/'state/v3.json').write_text('{}');self.workspace=Workspace(self.repo)
        self.proof=self.project/'artifacts/proof.txt';self.proof.write_text('Reviewed digital result')
        self.refs=[{'kind':'artifact','target':'artifacts/proof.txt','label':'Reviewed evidence'}]
        def changed(s):
            aligned_fixture(s);s['requirements'][0]['status']='accepted'
            row=outcomes.create(s,{'key':'result','title':'A digital result','purpose':'Deliver useful evidence.',
                'owner':'Original owner','success_criteria':'Inspect the result.',
                'goal_ids':['g1'],'requirement_ids':[s['requirements'][0]['id']],
                'constraints':'Historical2700 seconds; no physical operations.'})
            row.update(session_id='original-session',status='deferred',goal_attainment='progress')
            moment=datetime.now(timezone.utc)
            job={'id':'original-task','outcome_key':'result','channel':'owner','status':'complete',
                'session_id':'original-session','outcome_scope_revision':1,'framework_revision':1,
                'assigned_boundary':boundary(row),'requirement_tokens':context.bindings(s,row),
                'effort_limit_seconds':60,'budget_used':10,'started_at':(moment-timedelta(seconds=30)).isoformat(),
                'finished_at':moment.isoformat()}
            effort.initialize(s,job,{'purpose':'initial_allowance','reason':'Digital work only.',
                'estimate':{'remaining_min_seconds':20,'remaining_max_seconds':60,'confidence':'medium','basis':'Known work.'},
                'revision_ceiling_seconds':120,'review_after_seconds':0},10800)
            s['jobs'].append(job)
            s['framework'].update(revision=2, aligned_revision=2)
            req = s['requirements'][0]
            req['content_history'] = [deepcopy(req)]
            req.update(text=req['text'] + ' Accepted revised digital scope.', content_revision=2)
        self.workspace.mutate('lamp', changed)

    def raw(self):
        return self.workspace.mutate('lamp', lambda s: deepcopy(s))

    def payload(self):
        view = context.preview(self.workspace.snapshot('lamp'), 'original-task')
        return {'submission_id': 'reconcile-1', 'account_id': 'original-task',
            'expected_revision': 1, 'expected_session_id': 'original-session',
            'expected_latest_task_id': 'original-task', 'expected_preview_token': view['preview_token'],
            'reason': 'Adopt only the accepted context; preserve the original funding and exclusions.',
            'compatibility_review': 'The accepted amendment stays within the original digital work stage.',
            'references': self.refs,
            'approval': {'actor': 'Test human', 'approved_at': datetime.now(timezone.utc).isoformat(),
                'source': 'Specific administrator maintenance instruction', 'instruction': 'Reconcile context only; no funding or dispatch.'}}

    def prepare(self, payload=None):
        payload = payload or self.payload()
        return self.workspace.mutate('lamp', lambda s: context.prepare(s, payload, self.project))

    def apply(self, proposal, **extra):
        data = {'proposal_digest': proposal['proposal_digest'], 'confirm_context_only': True, **extra}
        return self.workspace.mutate('lamp', lambda s: context.apply(s, proposal['id'], data, self.project))

    def test_context_only_preserves_account_history_scope_work_and_effort(self):
        payload = self.payload()
        proposal = self.prepare(payload)
        self.assertEqual(self.prepare(payload), proposal)
        before = self.raw()
        receipt = self.apply(proposal)
        after = self.raw(); old = before['effort_accounts']['original-task']; new = after['effort_accounts']['original-task']
        expected = deepcopy(old)
        expected['history'].append({k: deepcopy(v) for k, v in old.items() if k != 'history'})
        expected.update(revision=2, framework_revision=2,
            scope_binding=proposal['preview']['delta']['scope_binding']['to'],
            requirement_tokens=context.bindings(after, after['outcomes']['result']), context_reconciliation_id=proposal['id'])
        self.assertEqual(new, expected)
        self.assertEqual(receipt['consumed_seconds'], 40)
        self.assertEqual(receipt['remaining_seconds'], 20)
        self.assertFalse(receipt['funding_changed']); self.assertFalse(receipt['dispatch_created'])
        for key in ('jobs','outcomes','framework','requirements','decisions','outcome_outbox','connector_submissions'):
            self.assertEqual(before.get(key), after.get(key), key)
        carried = {}; self.assertTrue(effort.carry(after, carried, after['jobs'][0]))
        self.assertEqual(carried['effort_account_revision'], 2)
        self.assertEqual(context.read(after, proposal['id'])['receipt'], receipt)

    def test_accepted_project_boundary_updates_actual_continuation_binding(self):
        self.workspace.mutate('lamp', lambda s:s['framework']['content'].update(scope='Accepted digital preparation only.'))
        before=self.raw()
        with self.assertRaisesRegex(ValueError,'affected project'):effort.check_scope(before,before['effort_accounts']['original-task'])
        receipt=self.apply(self.prepare());after=self.raw()
        effort.check_scope(after,after['effort_accounts']['original-task'])
        self.assertEqual(before['jobs'],after['jobs'])
        self.assertEqual(receipt['delta']['scope_binding']['to']['project']['scope'],'Accepted digital preparation only.')

    def test_apply_is_idempotent_even_after_later_work(self):
        proposal = self.prepare(); receipt = self.apply(proposal)
        self.workspace.mutate('lamp', lambda s: s['jobs'].append(
            {'id':'later', 'outcome_key':'result', 'status':'running'}))
        self.assertEqual(self.apply(proposal), receipt)
        self.assertEqual(self.raw()['effort_accounts']['original-task']['revision'], 2)

    def test_submission_identity_rejects_changed_payload(self):
        payload = self.payload(); self.prepare(payload)
        with self.assertRaisesRegex(ValueError, 'different reconciliation'):
            self.prepare({**payload, 'reason':'A different rationale'})

    def test_stale_expected_fields_rejected_before_prepare(self):
        payload = self.payload()
        for field, value in [('expected_revision',2), ('expected_revision',True),
            ('expected_session_id','replacement'), ('expected_latest_task_id','older'), ('expected_preview_token','stale')]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.prepare({**payload, field:value})

    def test_funding_accounting_and_stage_fields_are_not_accepted(self):
        payload = self.payload()
        for field in ('authorized_total_seconds','revision_ceiling_seconds','consumed_seconds','remaining_seconds',
                      'owner','session_id','restricted_stage','clear_estimate_only','work_stage_authority','framework_revision','requirement_tokens'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.prepare({**payload, field:999})
        proposal = self.prepare(payload)
        with self.assertRaises(ValueError):self.apply(proposal, authorized_total_seconds=999)

    def test_explicit_confirmation_and_exact_digest_required(self):
        proposal = self.prepare()
        for data in ({'proposal_digest':proposal['proposal_digest']},
            {'proposal_digest':proposal['proposal_digest'],'confirm_context_only':False},
            {'proposal_digest':'wrong','confirm_context_only':True}):
            with self.subTest(data=data),self.assertRaises(ValueError):
                self.workspace.mutate('lamp', lambda s: context.apply(s,proposal['id'],data,self.project))

    def test_changes_after_preview_or_prepare_block_application(self):
        proposal = self.prepare(); baseline = self.raw()
        mutations = [
            lambda s:s['effort_accounts']['original-task'].update(revision=9),
            lambda s:s['outcomes']['result'].update(owner='Replacement'),
            lambda s:s['outcomes']['result'].update(session_id='replacement-session'),
            lambda s:s['outcomes']['result'].update(success_criteria='Different goal'),
            lambda s:s['outcomes']['result'].update(scope_revision=2),
            lambda s:s['jobs'].append({'id':'active','outcome_key':'result','status':'running'}),
            lambda s:s['jobs'].append({'id':'held','outcome_key':'result','status':'held'}),
            lambda s:s['jobs'][0].update(execution_unsettled=True),
            lambda s:s.setdefault('outcome_outbox',[]).append({'id':'pending','outcome_key':'result','status':'pending'}),
            lambda s:s.setdefault('external_owner_jobs',{}).update(active={'outcome_key':'result','status':'queued'}),
            lambda s:s['requirements'][0].update(status='needs_review'),
            lambda s:s['requirements'][0].update(text='Different accepted wording'),
            lambda s:s['requirements'][0].update(content_revision=9),
            lambda s:s['requirements'][0].update(content_history=[]),
            lambda s:s['framework'].update(aligned_revision=1),
            lambda s:s['framework'].update(content={'different':'scope'}),
            lambda s:s['framework'].update(proposal={'pending':True}),
            lambda s:s['framework'].update(needs_coordination_review=True),
            lambda s:s['effort_accounts']['original-task'].update(authorized_total_seconds=999),
            lambda s:s['effort_accounts']['original-task']['policy'].update(revision_ceiling_seconds=999),
            lambda s:s['effort_accounts']['original-task'].update(work_stage_authority={'stage':'New authority'}),
            lambda s:s['jobs'][0].update(budget_used=11)]
        for index, change in enumerate(mutations):
            with self.subTest(mutation=index):
                altered = deepcopy(baseline); change(altered)
                before = deepcopy(altered)
                with self.assertRaises(ValueError):context.apply(altered,proposal['id'],
                    {'proposal_digest':proposal['proposal_digest'],'confirm_context_only':True},self.project)
                self.assertEqual(altered,before)

    def test_evidence_changes_block_apply(self):
        proposal = self.prepare(); self.proof.write_text('Changed evidence')
        with self.assertRaisesRegex(ValueError,'evidence changed'):self.apply(proposal)

    def test_file_display_annotations_do_not_change_preview_or_receipt(self):
        def reference(s):
            s['framework']['content']['references']=deepcopy(self.refs)
            s['jobs'][0]['references']=deepcopy(self.refs)
            s['effort_accounts']['original-task']['references']=deepcopy(self.refs)
        self.workspace.mutate('lamp',reference)
        raw=self.raw();view=self.workspace.snapshot('lamp')
        self.assertIn('file_key',view['framework']['content']['references'][0])
        self.assertEqual(context.preview(raw,'original-task'),context.preview(view,'original-task'))
        proposal=self.prepare();receipt=self.apply(proposal)
        self.assertEqual(context.read(self.workspace.snapshot('lamp'),proposal['id'])['receipt'],receipt)

    def test_human_approval_attribution_is_required(self):
        payload=self.payload()
        for approval in ({}, {**payload['approval'],'approved_at':'2030-01-01T00:00:00+00:00'},
                         {**payload['approval'],'approved_at':'2026-01-01T00:00:00'}):
            with self.subTest(approval=approval),self.assertRaises(ValueError):self.prepare({**payload,'approval':approval})

    def test_unchanged_context_cannot_be_reconciled_again_as_new_operation(self):
        self.apply(self.prepare())
        with self.assertRaisesRegex(ValueError,'already binds'):self.prepare({**self.payload(),'submission_id':'again','expected_revision':2})

    def test_estimate_stage_and_historical_limit_text_remain_exact(self):
        def restrict(s):
            a=s['effort_accounts']['original-task']
            a.update(restricted_stage='estimate_only',restricted_cumulative_limit_seconds=50,max_turn_seconds=10)
        self.workspace.mutate('lamp',restrict)
        before=self.raw()['effort_accounts']['original-task']; self.apply(self.prepare())
        after=self.raw()['effort_accounts']['original-task']
        for k in ('restricted_stage','restricted_cumulative_limit_seconds','max_turn_seconds','assigned_boundary','policy'):
            self.assertEqual(before[k],after[k])

