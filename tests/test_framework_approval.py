"""One explicit approval binds the exact saved framework without another alignment task."""
from copy import deepcopy
import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import test_review_sources as source_fixtures
from test_web import WebFixture
from fab_sync.web.framework import content_hash, deliver_review, save, working_baseline
from fab_sync.web.requests import create as request, record_response
from fab_sync.web.workspace import Workspace
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web.server import WebServer


class FrameworkApprovalTests(WebFixture):
    sources=source_fixtures.ReviewSourceTests.sources
    bundle=source_fixtures.ReviewSourceTests.bundle

    def setUp(self):
        super().setUp()
        (self.repo/'state/v3.json').write_text('{}')
        self.workspace=Workspace(self.repo)

    def propose(self):
        packet=self.bundle()
        self.workspace.mutate('lamp',lambda s:deliver_review(s,packet,
            {'id':'report','channel':'orchestrator','framework_revision':0},self.project))
        return self.workspace.snapshot('lamp')['framework']['proposal']

    def approve(self,p):
        return self.workspace.action('lamp','framework',{'operation':'approve-proposal',
            'expected_revision':p['based_on_revision'],'expected_proposal':p['token']})

    def test_proposal_approval_records_one_agreement_and_completes_only_its_exact_review(self):
        p=self.propose()
        self.workspace.mutate('lamp',lambda s:request(s,{'authority_area':'personal_preference','headline':'Which equipment is available?',
            'summary':'Report existing equipment.','detail':'','options':[]},'orchestrator'))
        before=self.workspace.snapshot('lamp')
        result=self.approve(p);after=self.workspace.snapshot('lamp');f=after['framework']
        self.assertEqual((f['revision'],f['aligned_revision']),(1,1))
        self.assertIsNone(f['proposal']);self.assertEqual(content_hash(f['content']),content_hash(p['content']))
        self.assertEqual(f['proposal_history'][-1]['approved_revision'],1)
        review,other=after['decisions']
        self.assertEqual(review['request_state'],'resolved');self.assertEqual(other['status'],'pending')
        self.assertEqual(review['answer'],'Approved framework revision 1.')
        self.assertEqual(review['responses'][0]['actor'],'Human')
        self.assertEqual(after['coordination_plan']['prerequisites'][0]['status'],'resolved')
        self.assertEqual(after['coordination_plan']['revision'],before['coordination_plan']['revision']+1)
        self.assertEqual(after['outcomes']['scope']['status'],'ready')
        self.assertNotEqual(after['outcomes']['scope']['status'],'complete')
        from fab_sync.web.coordination import validate
        validate({**after['coordination_plan'],'expected_revision':after['coordination_plan']['revision']},after)
        self.assertEqual(after['requirements'],before['requirements']);self.assertEqual(after['jobs'],before['jobs'])
        self.assertEqual(result['completed_reviews'],[review['id']])

    def test_exact_duplicate_approval_is_idempotent_and_a_new_pending_proposal_stays_protected(self):
        p=self.propose();self.approve(p);before=self.workspace.snapshot('lamp')
        self.approve(p);after=self.workspace.snapshot('lamp')
        for k in ('framework','decisions','activity','coordination_history'):self.assertEqual(before[k],after[k])
        content=deepcopy(p['content']);content['scope']='A changed scope for review.'
        self.workspace.mutate('lamp',lambda s:save(s,{'expected_revision':1,'expected_proposal':'',
            'reason':'Review changed scope.','content':content},self.project,proposal=True))
        with self.assertRaises(ValueError):self.approve(p)
        self.assertIsNotNone(self.workspace.snapshot('lamp')['framework']['proposal'])

    def test_saved_proposal_remains_a_draft_until_the_user_approves_that_current_version(self):
        p=self.propose()
        self.workspace.action('lamp','framework',{'operation':'adopt-proposal','expected_revision':0,'expected_proposal':p['token']})
        s=self.workspace.snapshot('lamp');self.assertIsNone(s['framework']['aligned_revision'])
        self.workspace.action('lamp','framework',{'operation':'approve','expected_revision':1,
            'expected_content_hash':s['framework']['content_hash']})
        s=self.workspace.snapshot('lamp')
        self.assertEqual(s['framework']['aligned_revision'],1)
        self.assertEqual(s['decisions'][0]['request_state'],'resolved')

    def test_editor_can_save_and_approve_together_or_save_an_unapproved_draft(self):
        content=self.bundle()['framework_proposals'][0]['content']
        before=self.workspace.snapshot('lamp')
        self.workspace.action('lamp','framework',{'operation':'save-and-approve','expected_revision':0,
            'expected_proposal':'','content':content})
        s=self.workspace.snapshot('lamp');self.assertEqual(s['framework']['aligned_revision'],1)
        self.assertEqual(s['requirements'],before['requirements'])
        content=deepcopy(content);content['scope']='An edited draft awaiting a decision.'
        self.workspace.action('lamp','framework',{'operation':'save','expected_revision':1,'content':content})
        s=self.workspace.snapshot('lamp');self.assertEqual(s['framework']['revision'],2)
        self.assertIsNone(s['framework']['aligned_revision'])
        self.assertEqual(working_baseline(s)['revision'],1)

    def test_incomplete_proposal_approval_fails_without_partial_adoption_or_agreement(self):
        content=self.bundle()['framework_proposals'][0]['content'];content['purpose']=''
        self.workspace.mutate('lamp',lambda s:save(s,{'expected_revision':0,'expected_proposal':'',
            'reason':'Still incomplete.','content':content},self.project,proposal=True))
        before=self.workspace.snapshot('lamp')
        with self.assertRaisesRegex(ValueError,'before approval'):self.approve(before['framework']['proposal'])
        after=self.workspace.snapshot('lamp')
        for k in ('framework','decisions','activity','version'):self.assertEqual(before[k],after[k])

    def test_incomplete_save_and_approve_keeps_prior_state_and_pending_proposal(self):
        p=self.propose();content=deepcopy(p['content']);content['goals']=[]
        before=self.workspace.snapshot('lamp')
        with self.assertRaises(ValueError):
            self.workspace.action('lamp','framework',{'operation':'save-and-approve','expected_revision':0,
                'expected_proposal':p['token'],'content':content})
        after=self.workspace.snapshot('lamp')
        self.assertEqual(before['framework'],after['framework']);self.assertEqual(before['activity'],after['activity'])

    def test_wrong_proposal_token_and_wrong_current_hash_cannot_approve_a_version(self):
        p=self.propose()
        with self.assertRaisesRegex(ValueError,'proposal changed'):
            self.approve({**p,'token':'unseen'})
        self.workspace.action('lamp','framework',{'operation':'adopt-proposal','expected_revision':0,'expected_proposal':p['token']})
        with self.assertRaisesRegex(ValueError,'content changed'):
            self.workspace.action('lamp','framework',{'operation':'approve','expected_revision':1,'expected_content_hash':'wrong'})
        self.assertIsNone(self.workspace.snapshot('lamp')['framework']['aligned_revision'])

    def test_existing_human_reply_is_preserved_when_its_review_is_completed_by_approval(self):
        p=self.propose()
        self.workspace.mutate('lamp',lambda s:record_response(s,s['decisions'][0],'I reviewed this version.',revision=1))
        before=self.workspace.snapshot('lamp')['decisions'][0]
        self.approve(p);after=self.workspace.snapshot('lamp')['decisions'][0]
        self.assertEqual(after['answer'],before['answer']);self.assertEqual(after['responses'],before['responses'])
        self.assertEqual(after['request_state'],'resolved')

    def test_approval_preserves_pause_and_does_not_schedule_or_accept_requirements(self):
        p=self.propose()
        self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause','at':'saved-pause'}))
        before=self.workspace.snapshot('lamp');self.approve(p);after=self.workspace.snapshot('lamp')
        self.assertEqual(after['project_control'],before['project_control'])
        self.assertFalse(after['jobs']);self.assertEqual(after['requirements'],before['requirements'])

    def test_display_metadata_does_not_turn_an_approved_framework_into_another_draft(self):
        p=self.propose();self.approve(p);before=self.workspace.snapshot('lamp')
        content=deepcopy(before['framework']['content']);content['sources'][0]['file_key']='FILE-999'
        self.workspace.action('lamp','framework',{'operation':'save','expected_revision':1,'content':content})
        after=self.workspace.snapshot('lamp')
        self.assertEqual(after['framework']['revision'],1);self.assertEqual(after['framework']['aligned_revision'],1)
        self.assertEqual(after['framework']['aligned_at'],before['framework']['aligned_at'])

    def test_unchanged_proposal_completes_its_review_without_reapproving_the_same_content_version(self):
        p=self.propose();self.approve(p);before=self.workspace.snapshot('lamp')
        def repeat(s):
            proposal=save(s,{'expected_revision':1,'expected_proposal':'','reason':'Reconfirm the saved direction.',
                'content':p['content']},self.project,proposal=True)
            request(s,{'authority_area':'personal_preference','headline':'Review this saved direction','summary':'Review the proposed direction.',
                'detail':'','options':[],'review_target':{'kind':'framework_proposal','token':proposal['token']}},'orchestrator')
        self.workspace.mutate('lamp',repeat)
        self.approve(self.workspace.snapshot('lamp')['framework']['proposal'])
        after=self.workspace.snapshot('lamp')
        self.assertEqual(after['framework']['revision'],1)
        self.assertEqual(after['framework']['aligned_at'],before['framework']['aligned_at'])
        self.assertEqual(after['decisions'][-1]['request_state'],'resolved')

    def test_http_approval_uses_saved_proposal_and_keeps_token_and_origin_guards(self):
        p=self.propose();runtime=OutcomeRuntime(self.workspace,lambda *args:None);self.addCleanup(runtime.close)
        server=WebServer(('127.0.0.1',0),self.workspace,runtime)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        url='http://127.0.0.1:'+str(server.server_address[1])+'/api/projects/lamp/actions'
        payload={'action':'framework','operation':'approve-proposal','expected_revision':0,
                 'expected_proposal':p['token'],'content':{'purpose':'Unreviewed replacement'}}
        for headers in ({'Content-Type':'application/json'},
                        {'Content-Type':'application/json','X-FabSync-Token':server.token,'Origin':'https://other.invalid'}):
            with self.assertRaises(HTTPError) as denied:urlopen(Request(url,data=json.dumps(payload).encode(),headers=headers),timeout=3)
            self.assertEqual(denied.exception.code,403)
        with urlopen(Request(url,data=json.dumps(payload).encode(),headers={
                'Content-Type':'application/json','X-FabSync-Token':server.token}),timeout=3) as r:self.assertEqual(r.status,200)
        s=self.workspace.snapshot('lamp')
        self.assertEqual(content_hash(s['framework']['content']),content_hash(p['content']))
        self.assertEqual(s['framework']['aligned_revision'],1);self.assertFalse(s['jobs'])
