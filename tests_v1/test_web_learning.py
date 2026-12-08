"""Learning/lesson lifecycle, pinned replay and concurrent human edits."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fab_sync.project_registry import write_json
from fab_sync.web.learning import LearningLibrary, DIMENSIONS


class LearningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.k = self.root / 'knowledge'
        self.k.mkdir()
        self.lesson = {'lesson_id':'TEST-L1', 'version':1, 'title':'Review full diagnostics',
                       'claim':'A summary can omit relevant details.', 'future_action':'Inspect the full log.',
                       'applies_when':['Generating machine instructions'], 'does_not_establish':['Physical compatibility'],
                       'known_exceptions':[], 'quality_statement':'One documentary example; benefit untested.',
                       'quality_assessments':[{'dimension':'provenance','assessment':'traceable','reason':'Saved log',
                                              'reviewer':'original agent','evidence':['S1']}],
                       'source_references':[], 'status':'document_reviewed', 'evaluation_references':[]}
        source = self.k / 'evidence/log.txt'
        source.parent.mkdir()
        source.write_text('Compatibility remains unresolved.\n')
        self.sha = hashlib.sha256(source.read_bytes()).hexdigest()
        self.ref = {'project_id':'project-1','source_id':'S1','sha256':self.sha}
        self.lesson['source_references'] = [self.ref]
        write_json(self.k / 'lessons/TEST-L1.json', self.lesson)
        write_json(self.k / 'index.json', {'evidence_register':'sources/test.json','lessons':[
            {'lesson_id':'TEST-L1','version':1,'title':self.lesson['title'],'status':self.lesson['status'],
             'record_file':'lessons/TEST-L1.json','applies_when':self.lesson['applies_when']}]})
        write_json(self.k / 'sources/test.json', {'project_id':'project-1','sources':[
            {'source_id':'S1','description':'Full log','sha256':self.sha,'snapshot_path':'evidence/log.txt',
             'versions':[{'sha256':self.sha,'snapshot_path':'evidence/log.txt'}]}]})
        self.lib = LearningLibrary(self.root)

    def act(self, record, action, **extra):
        return self.lib.act(record['lesson_id'], {'action':action,'expected_revision':record['revision'],**extra})

    def begin(self):
        return self.act(self.lib.get('TEST-L1'), 'start')

    def ready(self, record):
        draft=deepcopy(record['draft'])
        draft.update(account='The full log retained compatibility warnings.',
                     reasoning='The summary is insufficient for this release decision.',
                     conclusion='Adopt for software release review; physical compatibility remains untested.',
                     reviewer='Builder', disposition='accepted')
        return draft

    def test_initial_import_does_not_fabricate_review(self):
        before=(self.k/'lessons/TEST-L1.json').read_bytes()
        record=self.lib.get('TEST-L1')
        self.assertEqual(record['state'],'not_started')
        self.assertIsNone(record['latest'])
        self.assertFalse((self.k/'learning/reviews/TEST-L1.json').exists())
        record=self.begin()
        self.assertEqual(record['state'],'in_progress')
        self.assertEqual((self.k/'lessons/TEST-L1.json').read_bytes(),before)
        self.assertEqual(set(DIMENSIONS)-{a['dimension'] for a in record['draft']['quality_assessments']},set())
        self.assertEqual(record['draft']['quality_assessments'][0],self.lesson['quality_assessments'][0])

    def test_completion_revisit_and_latest_replay_survive_restart(self):
        first=self.begin()
        first=self.act(first,'complete',draft=self.ready(first))
        frozen=deepcopy(first['latest'])
        lesson=json.loads((self.k/'lessons/TEST-L1.json').read_text())
        self.assertEqual(lesson['version'],2)
        self.assertEqual(lesson['status'],'accepted')
        self.assertEqual(lesson['quality_assessments'][0],self.lesson['quality_assessments'][0])
        self.assertEqual(lesson['quality_assessments'][1]['assessment'],'unknown')
        self.assertEqual(lesson['human_review']['reviewer'],'Builder')
        self.assertEqual(self.lib._index()['lessons'][0]['version'],2)
        second=self.act(first,'revisit',reason='New evidence narrows the applicable toolchain')
        self.assertEqual(second['latest'],frozen)
        changed=self.ready(second)
        changed['lesson']['claim']='This toolchain needs detailed log review.'
        second=self.act(second,'save',draft=changed)
        self.assertEqual(self.lib.get('TEST-L1')['latest'],frozen)
        final=self.act(second,'complete',draft=changed)
        restarted=LearningLibrary(self.root).get('TEST-L1')
        self.assertEqual(restarted,final)
        self.assertEqual(len(final['completions']),2)
        self.assertEqual(final['completions'][0],frozen)
        self.assertEqual(final['latest']['lesson']['version'],3)

    def test_concurrent_review_and_duplicate_completion_do_not_overwrite(self):
        record=self.begin()
        draft=self.ready(record)
        def finish():
            try:
                self.act(record,'complete',draft=draft)
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(lambda _:finish(),range(2))),[False,True])
        self.assertEqual(len(self.lib.get('TEST-L1')['completions']),1)

    def test_incomplete_and_malformed_reviews_are_rejected(self):
        record=self.begin()
        with self.assertRaises(ValueError):self.act(record,'complete',draft=record['draft'])
        draft=self.ready(record)
        draft['quality_assessments']=[]
        with self.assertRaises(ValueError):self.act(record,'complete',draft=draft)
        draft=self.ready(record)
        draft['source_references']=[{**self.ref,'sha256':'f'*64}]
        with self.assertRaisesRegex(ValueError,'registered'):self.act(record,'complete',draft=draft)
        self.assertEqual(self.lib.get('TEST-L1')['revision'],record['revision'])

    def test_quality_changes_are_attributed_without_rewriting_earlier_profiles(self):
        record=self.begin()
        first=self.act(record,'complete',draft=self.ready(record))
        original=deepcopy(first['latest']['lesson']['quality_assessments'])
        revisit=self.act(first,'revisit',reason='Human corrects the quality assessment')
        draft=self.ready(revisit)
        draft['quality_assessments'][0].update(assessment='limited',reason='Only a summary of the original test remains.')
        final=self.act(revisit,'complete',draft=draft)
        updated=final['lesson']['quality_assessments'][0]
        self.assertEqual(updated['reviewer'],'Builder')
        self.assertTrue(updated['assessed_at'])
        self.assertEqual(updated['evidence'],['S1'])
        self.assertEqual(final['completions'][0]['lesson']['quality_assessments'],original)
        self.assertEqual(final['lesson']['quality_profile_review']['reviewer'],'Builder')

    def test_canonical_drift_can_be_reconciled_without_losing_draft(self):
        record=self.begin()
        changed={**self.lesson,'claim':'A corrected external claim.'}
        write_json(self.k/'lessons/TEST-L1.json',changed)
        with self.assertRaisesRegex(ValueError,'canonical lesson changed'):
            self.act(record,'complete',draft=self.ready(record))
        restarted=self.act(record,'restart',reason='Use the corrected canonical lesson')
        self.assertEqual(restarted['draft']['lesson']['claim'],changed['claim'])
        self.assertEqual(len(restarted['superseded_drafts']),1)
        self.act(restarted,'complete',draft=self.ready(restarted))

    def test_replay_evidence_is_pinned_even_after_source_register_changes(self):
        record=self.begin()
        self.act(record,'complete',draft=self.ready(record))
        source=self.lib.evidence('TEST-L1',0,replay=True)
        register=json.loads((self.k/'sources/test.json').read_text())
        register['sources'][0].update(sha256='f'*64,snapshot_path='evidence/missing.txt')
        write_json(self.k/'sources/test.json',register)
        self.assertEqual(self.lib.evidence('TEST-L1',0,replay=True),source)
        source.write_text('Changed bytes')
        with self.assertRaisesRegex(ValueError,'changed'):self.lib.evidence('TEST-L1',0,replay=True)
        with self.assertRaises(FileNotFoundError):self.lib.evidence('TEST-L1',-1,replay=True)

    def test_interrupted_completion_is_recovered(self):
        record=self.begin()
        with patch.object(self.lib,'_apply',side_effect=OSError('interrupted')):
            with self.assertRaises(OSError):self.act(record,'complete',draft=self.ready(record))
        self.assertTrue(self.lib.journal.exists())
        recovered=LearningLibrary(self.root).get('TEST-L1')
        self.assertEqual(recovered['state'],'completed')
        self.assertFalse(self.lib.journal.exists())
        self.assertEqual(recovered['latest']['lesson'],json.loads((self.k/'lessons/TEST-L1.json').read_text()))

    def test_new_learning_creates_one_pair_and_never_starts_agents(self):
        record=self.lib.create({'title':'A new procedure insight'})
        self.assertEqual(record['state'],'in_progress')
        self.assertEqual(len(self.lib.list()),2)
        self.assertEqual(self.lib.get(record['lesson_id'])['learning_id'],record['learning_id'])
        self.assertEqual(record['lesson']['status'],'candidate')
        self.assertIsNone(record['latest'])
        with self.assertRaises(ValueError):self.lib.get('../../index')


if __name__=='__main__':unittest.main()
