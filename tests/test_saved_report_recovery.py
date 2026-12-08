"""Recover completed model output without rerunning research or relaxing record guards."""
from copy import deepcopy
import json
import unittest

from test_web import WebFixture
from test_outcomes import report
from framework_fixture import aligned_fixture
from fab_sync.web.workspace import Workspace, now
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web.reviews import normalize_web_references, validate_references


class SavedReportRecoveryTests(WebFixture):
    def setUp(self):
        super().setUp()
        (self.repo/'state/v3.json').write_text('{}')
        self.workspace=Workspace(self.repo)
        self.workspace.mutate('lamp',aligned_fixture)
        self.calls=[]
        def forbidden_provider(*args):
            self.calls.append(True)
            raise AssertionError('Recovery must not start another model turn')
        self.runtime=OutcomeRuntime(self.workspace,forbidden_provider)
        self.addCleanup(self.runtime.close)

    def saved_report(self, revision=1):
        identity='abcdef0123456789'
        data=report(information_reviews=[{'headline':'Saved review','summary':'Completed source assessment.',
            'detail':'','references':[{'kind':'external','target':'https://example.com/item','label':'Product source'}]}])
        path=self.project/'artifacts/webui/reports'/f'{identity}.json'
        path.parent.mkdir(parents=True,exist_ok=True)
        body=json.dumps(data).encode();path.write_bytes(body)
        self.workspace.mutate('lamp',lambda s:s['jobs'].append({'id':identity,'channel':'orchestrator',
            'role':'orchestrator','status':'failed','created_at':now(),'framework_revision':revision,
            'prompt':'Assess the saved human response.','model':'fixture','error':'Invalid reference'}))
        return identity,path,body

    def test_recovery_retains_raw_report_and_history_and_never_calls_model(self):
        identity,path,body=self.saved_report()
        job=self.runtime.continue_task('lamp',identity)
        s=self.wait_for(lambda s:next(j for j in s['jobs'] if j['id']==job['id'])['status'] in {'complete','failed'})
        recovered=next(j for j in s['jobs'] if j['id']==job['id'])
        self.assertEqual(recovered['status'],'complete',recovered.get('error'))
        self.assertEqual(recovered['replayed_report_job_id'],identity)
        self.assertFalse(recovered['model_turn_started'])
        self.assertEqual(s['jobs'][0]['status'],'failed')
        self.assertEqual(path.read_bytes(),body)
        self.assertEqual(s['information_reviews'][0]['references'][0]['kind'],'web')
        self.assertEqual(s['information_reviews'][0]['references'][0]['target'],'https://example.com/item')
        self.assertEqual(self.runtime.continue_task('lamp',identity)['id'],job['id'])
        self.assertEqual(self.calls,[])

    def test_changed_framework_rejects_replay_without_a_model_turn(self):
        identity,path,body=self.saved_report(revision=0)
        job=self.runtime.continue_task('lamp',identity)
        s=self.wait_for(lambda s:next(j for j in s['jobs'] if j['id']==job['id'])['status']=='failed')
        self.assertIn('framework binding',s['jobs'][-1]['error'])
        self.assertFalse(s.get('information_reviews'))
        self.assertEqual(self.calls,[])

    def test_parented_assessment_recovery_delivers_its_question_exactly_once(self):
        identity,path,_=self.saved_report()
        data=json.loads(path.read_bytes())
        data.update(status='needs_input',decisions=[{'authority_area':'personal_preference','headline':'Continue checking the provisional report?',
            'summary':'Choose whether another bounded check is worthwhile.','detail':'The useful evidence is already saved.',
            'options':['Leave provisional','Authorize one check']}])
        body=json.dumps(data).encode();path.write_bytes(body)
        def failed_delivery(s):
            s['jobs'].insert(0,{'id':'owner-result','channel':'owner','role':'manager',
                'status':'complete','created_at':now(),'framework_revision':1})
            source=next(j for j in s['jobs'] if j['id']==identity)
            source.update(parent='owner-result',trigger='outcome_issue',error="'orchestrator'")
        self.workspace.mutate('lamp',failed_delivery)
        job=self.runtime.continue_task('lamp',identity)
        s=self.wait_for(lambda s:next(j for j in s['jobs'] if j['id']==job['id'])['status'] in {'complete','failed'})
        recovered=next(j for j in s['jobs'] if j['id']==job['id'])
        self.assertEqual(recovered['status'],'complete',recovered.get('error'))
        self.assertFalse(recovered['model_turn_started'])
        self.assertEqual(self.runtime.continue_task('lamp',identity)['id'],job['id'])
        s=self.workspace.snapshot('lamp')
        self.assertEqual(len(s['jobs']),3)
        self.assertEqual(len(s['decisions']),1)
        self.assertEqual(s['decisions'][0]['headline'],data['decisions'][0]['headline'])
        self.assertEqual(s['decisions'][0]['status'],'pending')
        self.assertEqual(len([m for m in s['chats']['orchestrator'] if m['role']=='assistant']),1)
        source=next(j for j in s['jobs'] if j['id']==identity)
        self.assertEqual(source['status'],'failed')
        self.assertEqual(source['error'],"'orchestrator'")
        self.assertEqual(source['parent'],'owner-result')
        self.assertEqual(path.read_bytes(),body)
        self.assertEqual(self.calls,[])

    def test_changed_report_is_not_silently_replayed(self):
        identity,path,body=self.saved_report()
        self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause','paused_at':now()}))
        job=self.runtime.continue_task('lamp',identity)
        self.assertEqual(job['status'],'held')
        path.write_text(json.dumps(report(summary='Replacement content')))
        with self.assertRaisesRegex(ValueError,'saved report changed'):
            self.runtime._produce_result(self.workspace.snapshot('lamp'),job,lambda *args:None,None)
        self.assertEqual(self.calls,[])

    def test_url_type_correction_does_not_invent_record_ids_or_relax_url_safety(self):
        source={'references':[{'kind':'external','target':'https://example.com/a','label':'Website'},
            {'kind':'external','target':'0123456789abcdef','label':'Saved exchange'}]}
        original=deepcopy(source)
        self.assertEqual(normalize_web_references(source),['/references/0'])
        self.assertEqual(source['references'][0]['target'],original['references'][0]['target'])
        self.assertEqual(source['references'][1],original['references'][1])
        validate_references(source['references'])
        for target in ['javascript:alert(1)','file:///tmp/local','https://user:secret@example.com/a','https://example.com/\nunsafe','/relative','https://','https://example.com:invalid/']:
            with self.subTest(target=target),self.assertRaises(ValueError):
                validate_references([{'kind':'web','target':target,'label':'Invalid URL'}])
        with self.assertRaisesRegex(ValueError,'exact record ID'):
            validate_references([{'kind':'external','target':'missing-record','label':'Unknown exchange'}])


if __name__=='__main__':unittest.main()
