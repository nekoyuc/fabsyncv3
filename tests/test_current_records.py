"""Bounded mature-owner context, exact canonical changes and scoped supersession."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests_v1'))
from test_web import WebFixture
from framework_fixture import aligned_fixture
from fab_sync.web.workspace import Workspace
from fab_sync.web import outcomes, requirement_amendments as amendments
from fab_sync.web.context import build_context, ContextLimitError
from fab_sync.web.requests import record_response, apply_updates


class CurrentRecordsTests(WebFixture):
    def setUp(self):
        super().setUp()
        (self.repo/'state/v3.json').write_text('{}')
        self.workspace=Workspace(self.repo)
        def baseline(s):
            aligned_fixture(s)
            s['requirements'][0].update(status='accepted',review_note='Original accepted boundary.')
            outcomes.create(s,{'key':'capture','title':'Complete capture result','purpose':'A useful result.',
                'success_criteria':'Produce the original result with its exact verification.',
                'owner':'Capture owner','goal_ids':['g1'],
                'requirement_ids':[s['requirements'][0]['id']]},actor='Orchestrator')
        self.workspace.mutate('lamp',baseline)
        for name in ('old','new','newer'):
            p=self.project/f'artifacts/{name}.md'
            p.parent.mkdir(exist_ok=True)
            p.write_text('# '+name+'\nOriginal evidence for '+name)

    def packet(self,state=None,**job):
        s=state or self.workspace.snapshot('lamp')
        return build_context(s,{'id':'current','v3':True,'role':'manager','channel':'owner',
            'outcome_key':'capture','prompt':'Deliver the assigned goal.',**job},
            writable_roots=[str(self.project/'artifacts')],local_skills=[],models=[])

    def description(self,name,*,target='old',whole=False,**changes):
        return {'path':f'artifacts/{name}.md','title':name,'relationships':[
            {'kind':'artifact','target':f'artifacts/{target}.md','label':target,'relation':'supersedes',
             'scope':'Whole-object framing inference','reason':'Corrected perspective calculation.',
             'whole_artifact':whole}],**changes}

    def save(self,row):
        return self.workspace.action('lamp','artifact-metadata',row)

    def amendment(self):
        r=self.workspace.snapshot('lamp')['requirements'][0]
        return {'id':r['id'],'expected_content_token':r['content_token'],
            'text':'Transfer completed files from the capture host to the project host.',
            'verification':'Verify exact originals and destination checksums.',
            'reason':'Record the agreed transfer direction.','readiness':'ready','references':[]}

    def test_mature_owner_history_is_archived_and_exact_boundary_remains_inline(self):
        s=self.workspace.snapshot('lamp');o=s['outcomes']['capture']
        o.update(history=[{'old':'OLD_SCOPE'*50000}],assessments=[{'detail':'OLD_ASSESSMENT'*50000}],
                 workflow_history=[{'old':'OLD_WORKFLOW'*20000}],
                 workflow={'revision':3,'activities':[],'independent_work':'Continue software independently.'})
        s['requirements'][0]['content_history']=[{'old':'OLD_REQUIREMENT'*20000}]
        before=deepcopy(s);result=self.packet(s);c=json.loads(result.text)
        self.assertLess(len(result.text),64000)
        self.assertEqual(c['outcome']['success_criteria'],o['success_criteria'])
        self.assertEqual(c['outcome']['workflow'],o['workflow'])
        self.assertNotIn('OLD_SCOPE',result.text)
        self.assertNotIn('OLD_ASSESSMENT',result.text)
        self.assertNotIn('OLD_REQUIREMENT',result.text)
        self.assertEqual(c['requirements'][0]['text'],s['requirements'][0]['text'])
        self.assertEqual(c['requirements'][0]['verification'],s['requirements'][0]['verification'])
        source=json.loads((self.project/c['context_sources']['outcomes']['path']).read_text())
        self.assertEqual(source['capture']['history'],o['history'])
        current=json.loads((self.project/c['context_sources']['current_records']['path']).read_text())
        self.assertNotIn('history',current['outcomes']['capture'])
        self.assertNotIn('content_history',current['requirements'][s['requirements'][0]['id']])
        self.assertEqual(s,before)

    def test_huge_current_assignment_fails_with_section_diagnostics(self):
        with self.assertRaisesRegex(ContextLimitError,'Current sections:'):
            self.packet(prompt='Exact current instruction '*15000)

    def test_ready_amendment_has_exact_review_and_acceptance_updates_canonical_once(self):
        before=self.workspace.snapshot('lamp');data=self.amendment()
        p=self.workspace.mutate('lamp',lambda s:amendments.propose(s,data,self.project,outcome_key='capture'))
        s=self.workspace.snapshot('lamp');d=next(d for d in s['decisions'] if d.get('requirement_amendment_id')==p['id'])
        self.assertEqual(s['requirements'],before['requirements'])
        with self.assertRaisesRegex(ValueError,'exact requirement-amendment'):
            record_response(s,d,'Looks good')
        payload={**data,'amendment_id':p['id'],'mode':'accept','request_id':'accept-exact'}
        first=self.workspace.action('lamp','requirement.amend',payload)
        self.assertEqual(first,self.workspace.action('lamp','requirement.amend',payload))
        after=self.workspace.snapshot('lamp');r=after['requirements'][0]
        self.assertEqual(r['id'],before['requirements'][0]['id'])
        self.assertEqual(r['text'],data['text']);self.assertEqual(r['status'],'accepted')
        self.assertEqual(len(r['content_history']),1)
        self.assertEqual(r['content_history'][0]['text'],before['requirements'][0]['text'])
        self.assertEqual(next(d for d in after['decisions'] if d['id']==p['request_id'])['request_state'],'resolved')
        self.assertEqual(after['outcomes']['capture']['scope_revision'],before['outcomes']['capture']['scope_revision'])

    def test_retain_current_requirement_does_not_amend_scope_or_queue_work(self):
        data=self.amendment();p=self.workspace.mutate('lamp',lambda s:amendments.propose(s,data,self.project))
        before=self.workspace.snapshot('lamp')
        self.workspace.action('lamp','requirement.amendment.dismiss',{'amendment_id':p['id'],
            'expected_content_token':data['expected_content_token'],'reason':'The existing direction remains intended.'})
        after=self.workspace.snapshot('lamp')
        self.assertEqual(after['requirements'],before['requirements'])
        self.assertEqual(after['jobs'],before['jobs'])
        self.assertEqual(after['outcome_outbox'],before['outcome_outbox'])

    def test_partial_replacement_pins_bytes_preserves_original_and_does_not_change_goals(self):
        before=self.workspace.snapshot('lamp');original=(self.project/'artifacts/old.md').read_bytes()
        self.save(self.description('new'))
        rows={r['path']:r for r in self.workspace.artifacts('lamp')};old=rows['artifacts/old.md']
        self.assertEqual(old['currency'],'partially_superseded')
        link=old['superseded_by'][0]
        self.assertEqual(link['target'],'artifacts/new.md');self.assertTrue(link['applicable'])
        self.assertEqual(link['target_sha256'],hashlib.sha256(original).hexdigest())
        self.assertEqual((self.project/'artifacts/old.md').read_bytes(),original)
        after=self.workspace.snapshot('lamp');self.assertEqual(after['requirements'],before['requirements'])
        self.assertEqual(after['outcomes'],before['outcomes'])

    def test_changed_predecessor_or_successor_is_not_silently_treated_as_replaced(self):
        self.save(self.description('new',whole=True))
        original=(self.project/'artifacts/old.md').read_text()
        self.assertEqual(next(r for r in self.workspace.artifacts('lamp') if r['path']=='artifacts/old.md')['currency'],'superseded')
        (self.project/'artifacts/old.md').write_text('A genuinely different predecessor')
        row=next(r for r in self.workspace.artifacts('lamp') if r['path']=='artifacts/old.md')
        self.assertEqual(row['currency'],'current');self.assertFalse(row['superseded_by'][0]['applicable'])
        (self.project/'artifacts/old.md').write_text(original)
        saved=self.workspace.snapshot('lamp')['artifact_metadata']['artifacts/new.md']
        (self.project/'artifacts/new.md').write_text('A different successor')
        with self.assertRaisesRegex(ValueError,'replacement file changed'):
            self.save({'path':'artifacts/new.md','title':'Renamed only','relationships':saved['relationships'],'expected_revision':saved['revision']})
        row=next(r for r in self.workspace.artifacts('lamp') if r['path']=='artifacts/old.md')
        self.assertEqual(row['currency'],'current');self.assertFalse(row['superseded_by'][0]['applicable'])

    def test_supersession_rejects_cycles_missing_scope_wrong_hash_and_nonartifact_targets(self):
        for bad in [{'scope':''},{'whole_artifact':'yes'},{'target_sha256':'wrong'},{'kind':'requirement'}]:
            data=self.description('new');data['relationships'][0].update(bad)
            with self.assertRaises((ValueError,FileNotFoundError)):
                self.save(data)
        self.save(self.description('new',whole=True))
        with self.assertRaisesRegex(ValueError,'cycle'):
            self.save(self.description('old',target='new'))
        with self.assertRaisesRegex(ValueError,'cycle'):
            self.save(self.description('newer',target='newer'))

    def test_current_context_prioritizes_successor_and_labels_explicit_historical_reads(self):
        self.save({'path':'artifacts/old.md','title':'Old camera research','summary':'camera '*100})
        self.save(self.description('new',whole=True))
        c=json.loads(self.packet(prompt='Review camera research.').text)
        self.assertEqual(next(iter(c['artifact_descriptions'])),'artifacts/new.md')
        c=json.loads(self.packet(prompt='Compare artifacts/old.md against its successor.').text)
        self.assertIn('artifacts/old.md',c['artifact_descriptions'])
        self.assertEqual(c['artifact_descriptions']['artifacts/old.md']['currency'],'superseded')
        self.assertEqual(c['artifact_descriptions']['artifacts/old.md']['superseded_by'][0]['target'],'artifacts/new.md')
