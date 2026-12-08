"""Readiness regressions: authority, affected scope, exact evidence and local recovery."""
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
from unittest.mock import patch

from test_web import WebFixture
import test_v3_stage1 as stage1
from test_v3_stage1 import action,report,reference,update,disposition
from fab_sync.web import requests,effort
from fab_sync.web.v3_protocol import schema,normalize,context
from fab_sync.web.v3_results import publish,stale_reason
from fab_sync.web.requirement_amendments import propose,token
from fab_sync.web.scope import binding,check
from fab_sync.web.v3_actions import partition
from fab_sync.web.v3_reading import image_inputs


class ReadinessTests(WebFixture):
    def test_v3_context_evidence_is_readable_immutable_and_fingerprinted(self):
        from fab_sync.web.context import build_v3_context
        from fab_sync.web.workspace import safe_file
        self.owner();s=self.workspace.snapshot('lamp')
        job={'id':'same-task','channel':'orchestrator'}
        def build():
            return build_v3_context(s,job,models=[],local_skills=[],knowledge_root=str(self.repo/'knowledge'))
        first=build();value=json.loads(first.text)
        source=safe_file(self.project,first.manifest_path)
        records=safe_file(self.project,value['record_history_source'])
        original=source.read_bytes();record_bytes=records.read_bytes()
        self.assertEqual(json.loads(original),value)
        self.assertEqual(json.loads(record_bytes)['brief'],s['brief'])
        s['brief']='A later correction has different inputs.'
        second=build()
        self.assertNotEqual(first.manifest_path,second.manifest_path)
        self.assertEqual(source.read_bytes(),original)
        self.assertEqual(records.read_bytes(),record_bytes)
        source.write_text('{}')
        with self.assertRaisesRegex(ValueError,'fingerprint'):
            safe_file(self.project,first.manifest_path)

    def setUp(self):
        super().setUp()
        from framework_fixture import aligned_fixture
        self.workspace.mutate('lamp',aligned_fixture)
        self.workspace.mutate('lamp',lambda s:s['requirements'][0].update(status='accepted'))
        self.output=self.project/'artifacts/outcomes/design/proposal.txt'
        self.output.parent.mkdir(parents=True)
        self.output.write_text('A preserved digital proposal, version 1.')
    owner=stage1.Stage1Tests.owner
    runtime=stage1.Stage1Tests.runtime
    settled=stage1.Stage1Tests.settled

    def package(self):
        return {'title':'Published evidence','summary':'Inspect the exact digital output.','outcome_keys':['design'],
            'references':[reference()],'criteria':[{'criterion':'Proposal','assessment':'provisional',
                'finding':'Saved digital evidence, without an independent physical check.','references':[reference()]}],
            'independent_check_task_ids':[],'limitations':['Digital evidence.']}

    def unrelated_goal(self,s):
        f=s['framework'];f.setdefault('history',[]).append({k:deepcopy(v) for k,v in f.items() if k!='history'})
        f['revision']+=1;f['aligned_revision']=f['revision']
        f['content']['goals'].append({'id':'g2','title':'An unrelated result','outcome':'An independent result.',
            'validation':'An independent check.','requirement_ids':[]})

    def test_factory_rejects_unclassified_internal_questions(self):
        s=self.workspace.snapshot('lamp')
        with self.assertRaisesRegex(ValueError,'client-owned'):
            requests.create(s,{'headline':'Approve the execution plan','summary':'Approve my plan.','detail':'Internal execution.', 'options':[]},'orchestrator')
        self.assertFalse(s['decisions'])

    def test_unrelated_goal_preserves_account_and_result_affected_change_invalidates(self):
        self.owner();s=self.workspace.snapshot('lamp');row=s['outcomes']['design']
        record={'scope_binding':binding(s,row),'framework_revision':1}
        result=publish(s,self.package(),{'id':'publish','channel':'orchestrator'},self.project)
        self.unrelated_goal(s)
        check(s,record,row)
        self.assertEqual(stale_reason(s,result,self.project),'')
        s['framework']['content']['goals'][0]['outcome']='A materially different desired result.'
        with self.assertRaisesRegex(ValueError,'affected'):check(s,record,row)
        self.assertIn('affected',stale_reason(s,result,self.project))

    def test_published_bytes_survive_working_file_overwrite(self):
        self.owner();s=self.workspace.snapshot('lamp');original=self.output.read_bytes()
        first=publish(s,self.package(),{'id':'publish','channel':'orchestrator'},self.project)
        saved=self.project/first['pinned_evidence'][0]['archived_path']
        self.output.write_text('A later working iteration.')
        self.assertEqual(saved.read_bytes(),original)
        self.assertIn('earlier hash',stale_reason(s,first,self.project))
        second=publish(s,self.package(),{'id':'publish2','channel':'orchestrator'},self.project)
        self.assertNotEqual(first['token'],second['token'])
        self.assertEqual((self.project/second['pinned_evidence'][0]['archived_path']).read_bytes(),self.output.read_bytes())

    def test_editorial_correction_preserves_binding_material_still_needs_client(self):
        s=self.workspace.snapshot('lamp');r=s['requirements'][0];before=token(r)
        data={'id':r['id'],'expected_content_token':before,'text':r['text']+' (clarified wording)',
            'verification':r['verification'],'reason':'Explicit editorial clarification; the obligation is unchanged.',
            'readiness':'ready','references':[],'change_kind':'editorial'}
        result=propose(s,data,self.project)
        self.assertEqual(result['status'],'editorial_applied');self.assertEqual(token(r),before)
        self.assertFalse(s['decisions']);self.assertTrue(r['content_history'])
        data.update(change_kind='material',text='A new material obligation.',verification='A different check.')
        propose(s,data,self.project)
        self.assertEqual(s['decisions'][0]['authority_area'],'material_scope')

    def test_independent_valid_action_survives_stale_effort_and_is_idempotent(self):
        s=self.workspace.snapshot('lamp');job={'id':'report','channel':'orchestrator','created_at':s['updated_at']}
        proposed=action('propose_requirement',text='A distinct desired product characteristic.',verification='Inspect the characteristic.',
            readiness='ready',review_reason='Ready for a client scope choice.',open_questions='',references=[])
        bad=action('revise_effort',task_id='missing',expected_revision=1,authorized_total_seconds=300,
            reason='Useful remaining work.',remaining_work='Finish the result.',references=[])
        raw=report(proposed,bad)
        normalized,errors=partition(s,raw,job,self.project)
        self.assertEqual(normalized['actions'],[]);self.assertEqual(len(errors),1)
        self.assertEqual(len(s['action_receipts']),1);self.assertEqual(len(s['action_conflicts']),1)
        self.assertTrue(any(r['text']==proposed['value']['text'] for r in s['requirements']))
        partition(s,raw,job,self.project)
        self.assertEqual(len(s['action_receipts']),1)
        self.assertEqual(len([r for r in s['requirements'] if r['text']==proposed['value']['text']]),1)

    def test_context_excludes_large_histories_and_unrelated_answered_questions(self):
        self.owner();s=self.workspace.snapshot('lamp');r=s['requirements'][0]
        r['content_history']=[{'text':'history'*800} for _ in range(80)]
        for i in range(80):s['decisions'].append({'id':str(i),'headline':'An old preference','summary':'old'*3000,
            'status':'answered','answered_at':str(i),'references':[{'kind':'requirement','target':'other','label':'Other'}]})
        job={'id':'context','outcome_key':'design'}
        value=context(s,job,[],[])
        self.assertNotIn('content_history',value['requirements'][0]);self.assertEqual(value['requests'],[])
        self.assertLess(len(json.dumps(value)),24000)
        self.assertIsNone(value['record_history_source'])  # Only the publisher supplies an evidence path.

    def test_raw_invalid_report_is_preserved_with_correction_in_same_task(self):
        self.owner();attempts=[]
        def provider(s,j,emit,stop):
            if not j.get('outcome_key'):return report(disposition())
            if attempts:
                self.assertIn('only actions with saved receipts have committed',j['prompt'])
                self.assertNotIn('Independent action receipts are already saved',j['prompt'])
            attempts.append(j['id']);return {'invalid':'saved raw response'} if len(attempts)==1 else report(update())
        runtime=self.runtime(provider);runtime.submit('lamp','owner','Complete the useful result.',outcome_key='design')
        s=self.wait_for(self.settled)
        self.assertEqual(attempts,[attempts[0],attempts[0]])
        paths=sorted((self.project/'artifacts/webui/reports/raw').glob(attempts[0]+'-*.json'))
        self.assertEqual(len(paths),2)
        self.assertEqual(json.loads(paths[0].read_text())['raw'],{'invalid':'saved raw response'})
        self.assertFalse(s['decisions'])

    def test_root_failure_gets_one_internal_recovery_without_client_question(self):
        calls=[]
        def provider(s,j,emit,stop):
            calls.append(j['trigger'])
            if j['trigger']=='coordination_recovery':return report(disposition())
            raise ValueError('A local technical failure.')
        runtime=self.runtime(provider);runtime.submit('lamp','orchestrator','A disposable failure probe.')
        s=self.wait_for(lambda s:len(s['jobs'])==2 and self.settled(s),seconds=8)
        self.assertEqual(calls,['chat','coordination_recovery']);self.assertFalse(s['decisions'])
        runtime.check_communications('lamp')
        self.assertEqual(len(self.workspace.snapshot('lamp')['jobs']),2)

    def test_framework_evidence_failure_is_corrected_before_report_completion(self):
        attempts=[]
        def provider(s,j,emit,stop):
            attempts.append(j['id'])
            content=deepcopy(s['framework']['content'])
            path='artifacts/webui/.context/invalid-flat-v3.json' if len(attempts)==1 else str(self.output.relative_to(self.project))
            content['sources']=[reference(path)]
            return report(action('propose_framework',expected_revision=1,expected_proposal='',
                reason='Prepare the client outcome baseline for review.',content=content),
                action('ask_client',area='material_scope',why_client='The client chooses the desired outcome.',
                    headline='Review the proposed baseline',question='Does this reflect your desired result?',
                    options=['Accept','Revise'],references=[reference(str(self.output.relative_to(self.project)))],
                    scope_target={'kind':'framework_proposal','token':'submitted'}),status='needs_input')
        runtime=self.runtime(provider)
        runtime.submit('lamp','orchestrator','Prepare the proposed outcome baseline.')
        s=self.wait_for(self.settled)
        self.assertEqual(len(attempts),2)
        self.assertEqual(attempts[0],attempts[1])
        self.assertEqual(s['jobs'][0]['status'],'complete')
        self.assertEqual(s['framework']['review_delivery']['status'],'delivered')
        self.assertEqual([r['target'] for r in s['framework']['proposal']['content']['sources']],
                         [str(self.output.relative_to(self.project))])

    def test_image_inputs_use_captured_bytes_without_file_access(self):
        snap={'sources':{'picture':{'label':'Captured visual','image':{'mime':'image/png','base64':'cGl4ZWxz'}}}}
        inputs=image_inputs(snap)
        self.assertEqual(inputs[1],{'type':'image','url':'data:image/png;base64,cGl4ZWxz'})
        self.assertIn('source_id=picture',inputs[0]['text'])

    def test_schema_does_not_advertise_forbidden_orchestrator_continuation(self):
        kinds={a['properties']['kind']['enum'][0] for a in schema('orchestrator')['properties']['actions']['items']['anyOf']}
        self.assertNotIn('continue',kinds);self.assertIn('resolve_conflict',kinds)

    def test_unchanged_snapshot_can_run_while_another_writer_is_active(self):
        self.workspace.snapshot('lamp')
        db,_=self.workspace._connect('lamp');db.execute('BEGIN IMMEDIATE')
        try:
            # A read used to block here for SQLite's full 15-second write timeout.
            self.workspace.snapshot('lamp')
        finally:db.rollback();db.close()

    def test_document_publication_opens_exact_version_after_later_revision(self):
        from fab_sync.web.documents import save
        self.owner()
        doc=save(self.workspace,'lamp',{'request_id':'doc1','operation':'note','title':'Design explanation',
            'body':'Original accepted explanation.','summary':'Exact document evidence.'})
        s=self.workspace.snapshot('lamp');identity=next(iter(s['documents']))
        refs=[{'kind':'document','target':identity+'@1','label':'Design explanation · version 1'}]
        data=self.package();data['references']=refs;data['criteria'][0]['references']=refs
        first=publish(s,data,{'id':'publish-doc','channel':'orchestrator'},self.project)
        original=self.project/first['pinned_evidence'][0]['archived_path']
        save(self.workspace,'lamp',{'request_id':'doc2','operation':'note','title':'Design explanation',
            'body':'A later explanation.','expected_revision':1},identity)
        newer=self.workspace.snapshot('lamp')
        self.assertEqual(original.read_text(),'Original accepted explanation.\n')
        self.assertEqual(stale_reason(newer,first,self.project),'')
        self.assertEqual(publish(newer,data,{'id':'retry','channel':'orchestrator'},self.project)['token'],first['token'])

    def test_atomic_dependent_failure_retains_independent_proposal_once(self):
        calls=[]
        proposed=action('propose_requirement',text='A useful optional product detail.',verification='Inspect the detail.',
            readiness='ready',review_reason='A specific optional outcome.',open_questions='',references=[])
        def provider(s,j,emit,stop):
            calls.append(j['id'])
            if len(calls)==1:
                return report(proposed,action('revise_effort',task_id='missing',expected_revision=1,
                    authorized_total_seconds=300,reason='A correction.',remaining_work='Useful result.',references=[]),
                    stage1.assign('missing',continues='missing'),disposition())
            return report(proposed,disposition())
        runtime=self.runtime(provider);runtime.submit('lamp','orchestrator','Prepare a useful proposal.')
        s=self.wait_for(self.settled)
        self.assertEqual(calls,[calls[0],calls[0]])
        self.assertEqual(len(s['action_receipts']),1)
        self.assertEqual(len([r for r in s['requirements'] if r['text']==proposed['value']['text']]),1)
        self.assertEqual(s['jobs'][0]['status'],'complete');self.assertFalse(s['decisions'])

    def test_continuation_preserves_account_across_unrelated_goal_without_shortening_turn(self):
        self.owner();calls=[]
        def provider(s,j,emit,stop):
            if not j.get('outcome_key'):return report(disposition())
            calls.append(j['id']);return report(update(attained='progress' if len(calls)==1 else 'achieved'))
        runtime=self.runtime(provider)
        first=runtime.submit('lamp','owner','Work on the same result.',outcome_key='design',effort_limit_seconds=120)
        self.wait_for(self.settled)
        self.workspace.mutate('lamp',self.unrelated_goal)
        second=runtime.submit('lamp','owner','Finish the saved result.',outcome_key='design',budget_from_task_id=first['id'],effort_limit_seconds=10)
        s=self.wait_for(self.settled)
        a,b=[j for j in s['jobs'] if j.get('outcome_key')=='design']
        self.assertEqual(a['effort_account_id'],b['effort_account_id']);self.assertEqual(b['effort_limit_seconds'],120)
        self.assertNotEqual(b.get('turn_limit_source'),'legacy_assignment')
        self.assertGreater(b['budget_used'],0);self.assertEqual(b['status'],'complete')
