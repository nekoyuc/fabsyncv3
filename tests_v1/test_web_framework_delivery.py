"""A proposal, review instructions and adoption must identify the same version."""
from copy import deepcopy
import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from fab_sync.web.framework import (context_record, deliver_review,
                                    proposal_token, review_target, save, target_status)
from fab_sync.web.requests import create, record_response
from fab_sync.web.agents import result_schema
from test_web import WebFixture, response
import test_web_framework as framework_tests
from fab_sync.web.server import WebServer
from coordination_fixture import plan


class FrameworkDeliveryTests(WebFixture):
    content = framework_tests.FrameworkTests.content
    put = framework_tests.FrameworkTests.put
    align = framework_tests.FrameworkTests.align

    def setUp(self):
        super().setUp()
        self.put(); self.align()

    def proposal(self, *, expected='', scope='Changed proposed scope.'):
        content = self.content(); content['scope'] = scope
        return {'expected_revision':1, 'expected_proposal':expected,
                'reason':'New evidence changes the proposed scope.', 'content':content}

    def propose(self, **kwargs):
        proposal=self.proposal(**kwargs)
        self.workspace.mutate('lamp', lambda s:save(s, proposal, self.project,
                                                  actor='Orchestrator', proposal=True))
        return self.workspace.snapshot('lamp')['framework']['proposal']

    def deliver(self, result, job_id='report'):
        return self.workspace.mutate('lamp', lambda s:deliver_review(s, result,
            {'id':job_id, 'channel':'orchestrator', 'framework_revision':1}, self.project))

    def decision(self, token='submitted'):
        return {'authority_area':'personal_preference','headline':'Review the proposed scope', 'summary':'Confirm the intended scope or describe changes.',
                'detail':'Read the saved proposal.', 'options':['Confirm','Changes needed'],
                'review_target':{'kind':'framework_proposal','token':token}}

    def test_pending_replacement_preserves_alignment_history_and_rejects_old_controls(self):
        old = self.propose(); before = self.workspace.snapshot('lamp')
        with self.assertRaisesRegex(ValueError, 'pending framework proposal changed'):
            self.propose(scope='Another proposal.')
        newer = self.propose(expected=old['token'], scope='Another proposal.')
        after = self.workspace.snapshot('lamp')
        self.assertEqual(newer['id'],old['id']); self.assertEqual(newer['revision'],2)
        self.assertNotEqual(newer['token'],old['token'])
        self.assertEqual(after['framework']['content'],before['framework']['content'])
        self.assertEqual(after['framework']['aligned_revision'],1)
        history = after['framework']['proposal_history']
        self.assertEqual(history[0]['status'],'superseded')
        self.assertEqual(history[0]['content'],old['content'])
        for operation in ('adopt-proposal','dismiss-proposal'):
            for token in (None,old['token']):
                with self.assertRaisesRegex(ValueError,'proposal changed'):
                    self.workspace.action('lamp','framework',{'operation':operation,'expected_revision':1,
                                                             'expected_proposal':token})
        self.assertEqual(self.workspace.snapshot('lamp'),after)
        self.workspace.action('lamp','framework',{'operation':'adopt-proposal','expected_revision':1,
                                                 'expected_proposal':newer['token']})
        adopted = self.workspace.snapshot('lamp')
        self.assertEqual(adopted['framework']['revision'],2)
        self.assertIsNone(adopted['framework']['aligned_revision'])
        self.assertEqual(adopted['framework']['proposal_history'][-1]['status'],'adopted')
        self.assertEqual(adopted['requirements'],before['requirements'])

    def test_replay_is_idempotent_and_legacy_tokens_ignore_derived_file_metadata(self):
        current=self.propose(); before=self.workspace.snapshot('lamp')
        repeated=self.propose(expected=current['token'])
        self.assertEqual(current,repeated)
        self.assertEqual(before['activity'],self.workspace.snapshot('lamp')['activity'])
        legacy={k:v for k,v in current.items() if k not in ('id','revision','token')}
        legacy['content']['sources']=[{'kind':'artifact','target':'artifacts/test.md','label':'Evidence'}]
        token=proposal_token(legacy)
        enriched=deepcopy(legacy)
        enriched['content']['sources'][0].update(file_key='DOC-001',canonical_title='Evidence')
        self.assertEqual(token,proposal_token(enriched))
        enriched['content']['scope']='An actual edit'
        self.assertNotEqual(token,proposal_token(enriched))

    def test_human_editor_cannot_clear_an_unseen_pending_replacement(self):
        old=self.propose(); newer=self.propose(expected=old['token'],scope='New evidence.')
        with self.assertRaisesRegex(ValueError,'pending proposal changed'):
            self.workspace.action('lamp','framework',{'operation':'save','expected_revision':1,
                'expected_proposal':old['token'],'content':self.content()})
        self.assertEqual(self.workspace.snapshot('lamp')['framework']['proposal']['token'],newer['token'])

    def test_new_review_is_bound_to_saved_proposal_and_stale_responses_are_rejected(self):
        delivery=self.deliver(response(framework_proposals=[self.proposal()],decisions=[self.decision()]))
        self.assertEqual(delivery['status'],'delivered')
        state=self.workspace.snapshot('lamp'); d=state['decisions'][0]; p=state['framework']['proposal']
        self.assertEqual(d['review_target'],review_target(p))
        self.assertEqual(d['review_target_status'],'current')
        self.propose(expected=p['token'],scope='Later evidence.')
        state=self.workspace.snapshot('lamp'); d=state['decisions'][0]
        self.assertEqual(d['review_target_status'],'outdated')
        with self.assertRaisesRegex(ValueError,'not current'):
            self.workspace.mutate('lamp',lambda s:record_response(s,s['decisions'][0],'Confirm',revision=1))
        self.assertEqual(self.workspace.snapshot('lamp')['decisions'][0]['status'],'pending')

    def test_adopted_request_remains_answerable_for_exact_adopted_content(self):
        p=self.propose()
        self.deliver(response(decisions=[self.decision(p['token'])]))
        self.workspace.action('lamp','framework',{'operation':'adopt-proposal','expected_revision':1,
                                                 'expected_proposal':p['token']})
        state=self.workspace.snapshot('lamp')
        self.assertEqual(state['decisions'][0]['review_target_status'],'adopted')
        self.workspace.mutate('lamp',lambda s:record_response(s,s['decisions'][0],'Adopted',revision=1))
        self.assertEqual(self.workspace.snapshot('lamp')['decisions'][0]['status'],'answered')

    def test_registration_failure_withholds_new_request_and_keeps_proposed_content(self):
        p=self.propose(); before=self.workspace.snapshot('lamp')
        intended=self.proposal(expected='outdated',scope='Intended replacement.')
        result=response(framework_proposals=[intended],decisions=[self.decision()])
        delivery=self.deliver(result)
        after=self.workspace.snapshot('lamp')
        self.assertEqual(delivery['status'],'blocked')
        self.assertEqual(after['framework']['proposal'],p)
        self.assertEqual(after['decisions'],before['decisions'])
        self.assertEqual(delivery['payload']['framework_proposals'][0]['content'],intended['content'])
        context=context_record(after)
        self.assertEqual(context['review_delivery']['status'],'blocked')
        self.assertNotIn('payload',context['review_delivery'])

    def test_request_failure_rolls_back_replacement_including_proposal_history(self):
        old=self.propose(); before=self.workspace.snapshot('lamp')
        result=response(framework_proposals=[self.proposal(expected=old['token'],scope='New proposal.')],
                        decisions=[self.decision('not-a-saved-token')])
        self.assertEqual(self.deliver(result)['status'],'blocked')
        after=self.workspace.snapshot('lamp')
        for key in ('proposal','content','revision','proposal_history'):
            self.assertEqual(after['framework'].get(key),before['framework'].get(key))
        self.assertEqual(after['decisions'],before['decisions'])

    def test_failed_replacement_cannot_publish_refreshed_instructions_for_old_proposal(self):
        first=plan();first['prerequisites'][0]['review_target']={'kind':'framework_proposal','token':'submitted'}
        self.deliver(response(framework_proposals=[self.proposal()],decisions=[],coordination_plans=[first]))
        before=self.workspace.snapshot('lamp'); d=before['decisions'][0]
        update={'authority_area':'personal_preference','id':d['id'],'expected_revision':d['request_revision'],'expected_response_at':'',
                'action':'refresh','reason':'Review the replacement.', 'headline':'Review the changed scope',
                'summary':'Read and adopt the replacement.', 'detail':'The intended replacement is different.',
                'timing':'now','when':'Before affected work.','options':['Confirm'], 'references':[],
                'review_target':{'kind':'framework_proposal','token':'submitted'}}
        second=plan(1)
        failed=self.deliver(response(framework_proposals=[self.proposal(expected='stale',scope='Replacement.')],
            decisions=[],coordination_plans=[second],request_updates=[update]))
        self.assertEqual(failed['status'],'blocked')
        after=self.workspace.snapshot('lamp')
        for key in ('decisions','coordination_plan','coordination_history'):
            self.assertEqual(before[key],after[key])
        second['prerequisites'][0]['review_target']={'kind':'framework_proposal','token':'submitted'}
        succeeded=self.deliver(response(framework_proposals=[self.proposal(
            expected=before['framework']['proposal']['token'],scope='Replacement.')],
            decisions=[],coordination_plans=[second],request_updates=[update]))
        self.assertEqual(succeeded['status'],'delivered')
        after=self.workspace.snapshot('lamp')
        self.assertEqual(len(after['decisions']),1)
        self.assertEqual(after['decisions'][0]['headline'],update['headline'])
        self.assertEqual(after['decisions'][0]['review_target'],review_target(after['framework']['proposal']))
        self.assertEqual(after['decisions'][0]['request_revision'],d['request_revision']+1)

    def test_plan_refresh_and_submitted_binding_commit_together_without_duplicate_request(self):
        first=plan(); first['prerequisites'][0]['review_target']={'kind':'framework_proposal','token':'submitted'}
        self.deliver(response(framework_proposals=[self.proposal()],decisions=[],coordination_plans=[first]))
        state=self.workspace.snapshot('lamp'); d=state['decisions'][0]; old=state['framework']['proposal']
        second=plan(1); second['prerequisites'][0]['review_target']={'kind':'framework_proposal','token':'submitted'}
        second['prerequisites'][0]['action']='Review the changed scope.'
        self.deliver(response(framework_proposals=[self.proposal(expected=old['token'],scope='More evidence.')],
                              decisions=[],coordination_plans=[second]))
        state=self.workspace.snapshot('lamp'); newer=state['framework']['proposal']
        self.assertEqual(len(state['decisions']),1)
        self.assertEqual(state['decisions'][0]['id'],d['id'])
        self.assertEqual(state['decisions'][0]['request_revision'],2)
        self.assertEqual(state['decisions'][0]['review_target'],review_target(newer))
        self.assertEqual(state['coordination_plan']['prerequisites'][0]['review_target'],review_target(newer))

    def test_saved_delivery_can_retry_without_model_work_or_changing_pause(self):
        self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause'}))
        proposal=self.proposal()
        proposal['content']['sources']=[{'kind':'artifact','target':'artifacts/new-source.md','label':'New evidence'}]
        blocked=self.deliver(response(framework_proposals=[proposal],decisions=[self.decision()]))
        self.assertEqual(blocked['status'],'blocked')
        (self.project/'artifacts/new-source.md').write_text('The saved evidence.')
        self.workspace.action('lamp','framework',{'operation':'retry-review','expected_revision':1,'delivery_id':blocked['id']})
        state=self.workspace.snapshot('lamp')
        self.assertEqual(state['framework']['review_delivery']['status'],'delivered')
        self.assertEqual(state['framework']['delivery_history'][-1]['id'],blocked['id'])
        self.assertEqual(len(state['decisions']),1)
        self.assertEqual(state['project_control']['last_action'],'pause')
        self.assertEqual(state['jobs'],[])
        with self.assertRaisesRegex(ValueError,'delivery changed'):
            self.workspace.action('lamp','framework',{'operation':'retry-review','expected_revision':1,'delivery_id':blocked['id']})

    def test_runtime_preserves_completed_report_when_registration_conflicts(self):
        old=self.propose(); calls=[]
        def provider(state,job,*args):
            calls.append(job['channel'])
            return response(framework_proposals=[self.proposal(expected='stale',scope='New intended scope.')],decisions=[self.decision()],
                assignments=[{'task':'Dependent research','model':'fixture','model_reason':'Fixture'}])
        runtime=self.runtime(provider,framework_aligned=False)
        job=runtime.submit('lamp','orchestrator','Update the plan')
        state=self.wait_for(lambda s:s['jobs'][0]['status'] in {'complete','failed'})
        self.assertEqual(state['jobs'][0]['status'],'complete',state['jobs'][0].get('error'))
        self.assertEqual(state['jobs'][0]['framework_review_delivery']['status'],'blocked')
        self.assertEqual(state['jobs'][0]['headline'],'Review the finish')
        self.assertTrue(state['jobs'][0]['assignment_errors'])
        self.assertEqual(state['framework']['proposal'],old)
        self.assertEqual(state['decisions'],[])
        self.assertEqual(calls,['orchestrator'])

    def test_concurrent_replacement_blocks_stale_report_without_overwriting_newer_proposal(self):
        old=self.propose(); entered=threading.Event(); release=threading.Event()
        self.addCleanup(release.set)
        def provider(*args):
            entered.set(); release.wait(3)
            return response(framework_proposals=[self.proposal(expected=old['token'],scope='Stale work.')],
                            decisions=[self.decision()])
        runtime=self.runtime(provider,framework_aligned=False)
        runtime.submit('lamp','orchestrator','Update the plan'); self.assertTrue(entered.wait(2))
        newer=self.propose(expected=old['token'],scope='Newer saved work.'); release.set()
        state=self.wait_for(lambda s:s['jobs'][0]['status'] in {'complete','failed'})
        self.assertEqual(state['jobs'][0]['status'],'complete',state['jobs'][0].get('error'))
        self.assertEqual(state['framework']['proposal']['token'],newer['token'])
        self.assertEqual(state['decisions'],[])
        self.assertEqual(state['framework']['review_delivery']['status'],'blocked')

    def test_model_contract_supplies_explicit_tokens_and_nullable_unrelated_targets(self):
        properties=result_schema('orchestrator')['properties']
        self.assertIn('expected_proposal',properties['framework_proposals']['items']['required'])
        for key in ('decisions','request_updates'):
            schema=properties[key]['items']['properties']['review_target']
            self.assertIn({'type':'null'},schema['anyOf'])


class FrameworkDeliveryHTTPTests(WebFixture):
    content = framework_tests.FrameworkTests.content
    put = framework_tests.FrameworkTests.put
    align = framework_tests.FrameworkTests.align

    def setUp(self):
        super().setUp()
        self.put();self.align()
        runtime=self.runtime(lambda *args:response(decisions=[]),framework_aligned=False)
        self.server=WebServer(('127.0.0.1',0),self.workspace,runtime)
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.addCleanup(self.server.server_close);self.addCleanup(self.server.shutdown)
        self.url=f'http://127.0.0.1:{self.server.server_address[1]}'

    def post(self,data,token=True):
        headers={'Content-Type':'application/json'}
        if token:headers['X-FabSync-Token']=self.server.token
        with urlopen(Request(self.url+'/api/projects/lamp/actions',data=json.dumps(data).encode(),headers=headers)) as response:
            return json.load(response)

    def test_http_adoption_requires_exact_reviewed_proposal_and_csrf_token(self):
        content=self.content();content['scope']='A changed scope.'
        data={'expected_revision':1,'content':content,'reason':'New evidence.'}
        self.workspace.mutate('lamp',lambda s:save(s,data,self.project,proposal=True))
        with urlopen(self.url+'/api/projects/lamp') as response:
            state=json.load(response)
        p=state['framework']['proposal']
        for token in (None,'wrong'):
            with self.assertRaises(HTTPError) as error:
                self.post({'action':'framework','operation':'adopt-proposal','expected_revision':1,'expected_proposal':token})
            self.assertEqual(error.exception.code,400)
        with self.assertRaises(HTTPError) as error:
            self.post({'action':'framework','operation':'adopt-proposal','expected_revision':1,'expected_proposal':p['token']},token=False)
        self.assertEqual(error.exception.code,403)
        self.post({'action':'framework','operation':'adopt-proposal','expected_revision':1,'expected_proposal':p['token']})
        state=self.workspace.snapshot('lamp')
        self.assertEqual(state['framework']['content'],content)
        self.assertIsNone(state['framework']['aligned_revision'])
        self.assertEqual(state['jobs'],[])

