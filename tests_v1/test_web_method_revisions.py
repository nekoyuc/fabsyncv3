import copy
import json
import time

from test_web import WebFixture, response
from test_web_round11 import observation
from fab_sync.project_registry import register_project
from fab_sync.web.design import observe_method
from fab_sync.web.method_revisions import propose, candidates, validate
from fab_sync.web.context import build_context


class MethodRevisionTests(WebFixture):
    def setUp(self):
        super().setUp()
        self.method=self.workspace.mutate('lamp',lambda s:observe_method(s,observation(),'designing','original'))
        draft=self.workspace.method_publication('lamp',self.method['id'])
        self.published=self.workspace.method_publication('lamp',self.method['id'],{**draft,'request_id':'initial-publication'})
        self.path=self.repo/'knowledge'/self.published['path']

    def current(self):
        return self.workspace.snapshot('lamp')['methods'][0]

    def proposal(self,**changes):
        return {'project_slug':'lamp','method_id':self.method['id'],
            'publication_id':self.published['request_id'],'published_hash':self.published['body_hash'],
            'trigger':'missing_condition','reason':'The saved report establishes an unsupported input format.',
            'change_summary':'Check format compatibility before reading the matrix.',
            'proposed_body':self.published['body'].replace('Read the matrix.','Check input format, then read the matrix.'),
            'references':[{'kind':'artifact','target':str(self.plan_path.relative_to(self.project)),'label':'Format evidence'}],
            **changes}

    def propose(self,proposal=None,key='proposal-1',source='lamp'):
        return self.workspace.mutate('lamp',lambda s:propose(s,proposal or self.proposal(),source_slug=source,
            actor='Research manager',job_id='task-'+key,proposal_id=source+':'+key))

    def action(self,operation,row=None,**data):
        return self.workspace.action('lamp','method',{'operation':operation,'id':self.method['id'],
            **({'candidate_id':row['id'],'candidate_revision':row['revision']} if row else {}),**data})

    def test_no_observation_count_or_failure_only_trigger(self):
        def record(s):
            for i in range(11):
                observe_method(s,observation(outcome='failure' if i==10 else 'success'),'designing',f'confirmation-{i}')
        self.workspace.mutate('lamp',record)
        self.assertEqual(candidates(self.current()),[])
        self.assertEqual(len(self.current()['uses']),12)
        self.assertEqual(self.path.read_text(),self.published['body'])
        self.assertEqual(self.workspace.snapshot('lamp')['jobs'],[])

    def test_one_revision_per_version_and_idempotent_evidence_aggregation(self):
        first=self.propose()
        self.assertEqual(first,self.propose())
        with self.assertRaisesRegex(ValueError,'different content'):
            self.propose(self.proposal(reason='A different request reused the same identifier.'))
        second=self.propose(self.proposal(trigger='exception',reason='Another observed condition needs scope clarification.'),'proposal-2')
        self.assertEqual(first['id'],second['id'])
        self.assertEqual(len(second['proposals']),2)
        self.assertEqual(second['revision'],2)
        self.assertEqual(len(candidates(self.current(),pending=True)),1)
        self.assertEqual(second['proposals'][0]['references'][0]['slug'],'lamp')
        self.assertEqual(self.path.read_text(),self.published['body'])

    def test_human_request_saved_wording_and_publication_lifecycle(self):
        row=self.action('revision_request',publication_id=self.published['request_id'],reason='Review applicability.',request_id='human-request')
        again=self.action('revision_request',publication_id=self.published['request_id'],reason='Review applicability.',request_id='human-request')
        self.assertEqual(row,again)
        body=self.published['body']+'\nHuman-authored scope clarification.\n'
        row=self.action('revision_save',row,body=body)
        row=self.propose(key='new-evidence')
        self.assertEqual(row['draft_body'],body.strip())
        self.assertEqual(len(row['proposals']),2)
        draft=self.workspace.method_publication('lamp',self.method['id'],candidate_id=row['id'])
        self.assertIn('Human-authored scope clarification.',draft['body'])
        self.assertIn('Review applicability.',draft['evidence_body'])
        self.assertIn('Format evidence',draft['evidence_body'])
        self.assertIn('Check input format, then read the matrix.',draft['evidence_body'])
        self.assertEqual(self.path.read_text(),self.published['body'])
        request={**draft,'candidate_id':row['id'],'candidate_revision':row['revision'],'request_id':'approved-revision'}
        approved=self.workspace.method_publication('lamp',self.method['id'],request)
        self.assertEqual(approved,self.workspace.method_publication('lamp',self.method['id'],request))
        self.assertEqual(self.current()['revision_candidates'][0]['status'],'published')
        self.assertEqual(approved['revision_candidate_id'],row['id'])
        self.assertEqual(len(self.current()['publication_history']),2)
        self.assertEqual((self.repo/'knowledge'/self.published['evidence_path']).read_text().count('## Recorded uses'),1)
        self.assertEqual(self.current()['publication_history'][0],self.published)
        refreshed=self.workspace.method_publication('lamp',self.method['id'])
        self.assertIn('Human-authored scope clarification.',refreshed['body'])
        self.assertEqual(self.workspace.snapshot('lamp')['jobs'],[])

    def test_stale_human_save_dismissal_and_new_explicit_proposal(self):
        row=self.propose()
        updated=self.propose(key='additional')
        with self.assertRaisesRegex(ValueError,'newer proposals'):
            self.action('revision_save',row,body='Stale edit')
        dismissed=self.action('revision_dismiss',updated,reason='The reported input is outside scope already.')
        self.assertEqual(dismissed['status'],'dismissed')
        reopened=self.propose(key='fresh-evidence')
        self.assertEqual(reopened['id'],row['id'])
        self.assertEqual(reopened['status'],'pending')
        self.assertIn('revision_dismiss',[h['operation'] for h in reopened['history']])
        self.assertEqual(self.path.read_text(),self.published['body'])

    def test_older_version_cannot_replace_newer_publication(self):
        row=self.propose()
        old=self.workspace.method_publication('lamp',self.method['id'],candidate_id=row['id'])
        fresh=self.workspace.method_publication('lamp',self.method['id'])
        self.workspace.method_publication('lamp',self.method['id'],{**fresh,'request_id':'new-publication'})
        with self.assertRaisesRegex(ValueError,'version|status'):
            self.workspace.method_publication('lamp',self.method['id'],{**old,'candidate_id':row['id'],
                'candidate_revision':row['revision'],'request_id':'stale-approval'})
        delayed=self.propose(key='delayed-old-report')
        self.assertEqual(delayed['status'],'outdated')
        self.assertEqual(candidates(self.current(),pending=True),[])
        current=self.current()['publication']
        reconsidered=self.action('revision_request',publication_id=current['request_id'],reason='Check earlier evidence against current guidance.',
            request_id='reconsider',reconsider_candidate_id=delayed['id'],reconsider_candidate_revision=delayed['revision'])
        self.assertEqual(reconsidered['base_publication_id'],current['request_id'])
        self.assertEqual(reconsidered['base_body'],current['body'])
        earlier=next(r for r in candidates(self.current()) if r['id']==delayed['id'])
        self.assertEqual(earlier['status'],'superseded')
        self.assertEqual(earlier['reconsidered_as'],reconsidered['id'])

    def test_invalid_or_unidentified_revision_is_rejected(self):
        before=self.current()
        for changes in [{'references':[]},{'trigger':'ten_observations'},{'proposed_body':'x'*20001},
                        {'published_hash':'invalid'},{'reason':''}]:
            with self.assertRaises(ValueError):self.propose(self.proposal(**changes))
        with self.assertRaisesRegex(ValueError,'unavailable'):
            self.propose(self.proposal(publication_id='unknown'))
        self.assertEqual(self.current(),before)
        self.assertEqual(self.path.read_text(),self.published['body'])

    def test_pending_review_cannot_be_hidden_by_consolidation(self):
        self.propose()
        other=self.workspace.mutate('lamp',lambda s:observe_method(s,
            observation(key='another-method',title='Another method'),'research','other-use'))
        before=self.current()
        with self.assertRaisesRegex(ValueError,'pending revisions'):
            self.workspace.action('lamp','method',{'operation':'merge','id':before['id'],
                'expected_revision':before['revision'],'target_id':other['id'],'target_revision':other['revision']})
        self.assertEqual(self.current(),before)

    def test_cross_project_delivery_uses_exact_identity_and_starts_no_extra_tasks(self):
        other=self.base/'projects/other';other.mkdir()
        register_project(self.repo,other,'other')
        seen=[]
        def provider(state,job,*args):
            seen.extend(state['published_methods'])
            return response(decisions=[],status='complete',method_revisions=[self.proposal()])
        runtime=self.runtime(provider)
        runtime.submit('other','owner','Review the observed condition.')
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            source=self.workspace.snapshot('other')
            if candidates(self.current(),pending=True) and source.get('method_revision_outbox',[{}])[0].get('status')=='delivered':break
            time.sleep(.01)
        else:self.fail('Revision was not delivered: '+str(source.get('method_revision_outbox',source.get('jobs'))))
        self.assertEqual(len(source['jobs']),1)
        self.assertEqual(source['jobs'][0]['status'],'complete')
        self.assertEqual(self.workspace.snapshot('lamp')['jobs'],[])
        self.assertEqual(len(seen),1)
        self.assertEqual(seen[0]['publication_id'],self.published['request_id'])
        candidate=candidates(self.current(),pending=True)[0]
        self.assertEqual(candidate['proposals'][0]['references'][0]['slug'],'other')
        original=copy.deepcopy(candidate)
        self.workspace.mutate('other',lambda s:s['method_revision_outbox'][0].update(status='pending'))
        self.workspace.deliver_method_revisions('other')
        self.assertEqual(candidates(self.current(),pending=True)[0],original)
        self.assertEqual(self.path.read_text(),self.published['body'])

    def test_restart_delivers_saved_outbox_without_model_call(self):
        runtime=self.runtime(lambda *args:self.fail('No model turn should run'))
        self.workspace.mutate('lamp',lambda s:s.setdefault('method_revision_outbox',[]).append({
            'id':'saved-delivery','job_id':'old-task','actor':'Orchestrator','proposal':self.proposal(),'status':'pending'}))
        runtime.recover()
        self.assertEqual(len(candidates(self.current(),pending=True)),1)
        self.assertEqual(self.workspace.snapshot('lamp')['method_revision_outbox'][0]['status'],'delivered')
        self.assertEqual(self.workspace.snapshot('lamp')['jobs'],[])

    def test_work_context_supplies_published_identity(self):
        s=self.workspace.snapshot('lamp');s['published_methods']=self.workspace.published_methods()
        body=build_context(s,{'id':'ctx-revision','channel':'owner','role':'manager','prompt':'Review method'},
            writable_roots=[str(self.project)],local_skills=[],models=[])
        context=json.loads(body.text)
        self.assertEqual(context['published_methods'][0]['published_hash'],self.published['body_hash'])

    def test_unavailable_revision_delivery_is_saved_without_failing_work(self):
        runtime=self.runtime(lambda *args:response(decisions=[],status='complete',
            method_revisions=[self.proposal(publication_id='unknown-version')]))
        runtime.submit('lamp','owner','Assess the reported issue.')
        s=self.wait_for(lambda s:s.get('method_revision_outbox',[{}])[0].get('error'))
        self.assertEqual(s['jobs'][0]['status'],'complete')
        self.assertEqual(s['method_revision_outbox'][0]['status'],'pending')
        self.assertIn('unavailable',s['method_revision_outbox'][0]['error'])
        self.assertEqual(candidates(self.current()),[])
        events=len(s['activity'])
        self.workspace.deliver_method_revisions('lamp')
        self.assertEqual(len(self.workspace.snapshot('lamp')['activity']),events)
        self.assertEqual(self.path.read_text(),self.published['body'])
