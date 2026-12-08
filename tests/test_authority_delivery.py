"""Authority invariants and durable response delivery across execution controls."""
from copy import deepcopy
import threading,json
from urllib.request import Request,urlopen
from test_web import WebFixture
import test_v3_stage1 as stage1
import test_v3_reconciliation as reconciliation
from fab_sync.web import requests,coordination
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web.server import WebServer
from fab_sync.web.requirement_amendments import token


class AuthorityDeliveryTests(WebFixture):
    def setUp(self):
        super().setUp()
        from fab_sync.project_registry import write_json
        from fab_sync.web.workspace import Workspace
        from framework_fixture import aligned_fixture
        write_json(self.repo/'state/v3.json',{});self.workspace=Workspace(self.repo)
        def seed(s):aligned_fixture(s);s['requirements'][0]['status']='accepted'
        self.workspace.mutate('lamp',seed)
        self.output=self.project/'artifacts/outcomes/design/proposal.txt';self.output.parent.mkdir(parents=True,exist_ok=True)
        self.output.write_text('Synthetic saved evidence.')
    owner=stage1.Stage1Tests.owner

    def runtime(self):
        r=V3Runtime(self.workspace,lambda *a:self.fail('No native work should execute'))
        r._dispatch=lambda *a:None;self.addCleanup(r.close);return r

    def question(self):
        return self.workspace.mutate('lamp',lambda s:requests.create(s,{'request_kind':'observation','authority_area':None,
            'headline':'Synthetic sample','summary':'Provide the sample observation.','detail':'Only the operator knows it.','options':[]},'orchestrator')['id'])

    def test_scope_decision_preserves_stop_and_exact_retry_binding(self):
        self.workspace.mutate('lamp',lambda s:(s.update(project_control={'last_action':'stop'}),s['requirements'][0].update(status='proposed',readiness='ready')))
        row=self.workspace.snapshot('lamp')['requirements'][0];r=self.runtime()
        payload={'id':row['id'],'choice':'accepted','request_id':'scope','expected_status':row['status'],
            'expected_readiness_at':row.get('readiness_at',''),'expected_content_token':token(row)}
        job=r.review_requirement('lamp',payload)
        self.assertEqual(job['status'],'held');self.assertEqual(self.workspace.snapshot('lamp')['project_control']['last_action'],'stop')
        self.assertEqual(r.review_requirement('lamp',payload)['id'],job['id'])
        with self.assertRaises(ValueError):r.review_requirement('lamp',payload|{'expected_content_token':'different'})

    def test_scope_decision_requires_current_content_even_without_other_changes(self):
        self.workspace.mutate('lamp',lambda s:(s.update(project_control={'last_action':'pause'}),s['requirements'][0].update(status='proposed',readiness='ready')))
        old=self.workspace.snapshot('lamp')['requirements'][0];r=self.runtime()
        payload={'id':old['id'],'choice':'accepted','request_id':'scope','expected_status':'proposed','expected_readiness_at':old.get('readiness_at','')}
        with self.assertRaisesRegex(ValueError,'content token'):r.review_requirement('lamp',payload)
        self.workspace.mutate('lamp',lambda s:s['requirements'][0].update(text='Changed wording.'))
        with self.assertRaisesRegex(ValueError,'wording changed'):r.review_requirement('lamp',payload|{'expected_content_token':token(old)})
        self.assertFalse(self.workspace.snapshot('lamp')['jobs'])

    def test_requirement_review_preserves_coordination_recovery_hold(self):
        self.workspace.mutate('lamp',lambda s:s.update(communication_control={'resume_required':True}))
        row=self.workspace.snapshot('lamp')['requirements'][0]
        j=self.runtime().review_requirement('lamp',{'id':row['id'],'choice':'needs_review','request_id':'held-review','expected_status':row['status'],
            'expected_readiness_at':row.get('readiness_at',''),'expected_content_token':token(row)})
        self.assertEqual(j['status'],'held');self.assertTrue(self.workspace.snapshot('lamp')['communication_control']['resume_required'])

    def test_document_notification_preserves_stop(self):
        from fab_sync.web.documents import save
        note=save(self.workspace,'lamp',{'operation':'note','request_id':'doc','title':'Synthetic source','body':'An existing saved source.'})
        self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'stop'}))
        job=self.runtime().notify_documents('lamp',{'request_id':'notify','documents':[note['id']+'@1']})
        self.assertEqual(job['status'],'held');self.assertEqual(self.workspace.snapshot('lamp')['project_control']['last_action'],'stop')

    def test_observation_transition_clears_authority_and_revision_rejects_invalid_merge(self):
        self.owner();s=self.workspace.snapshot('lamp')
        gate=reconciliation.ReconciliationTests.gate(self,request_kind='decision',authority_area='desired_outcome')
        coordination.apply_plan(s,reconciliation.ReconciliationTests.coordination_plan(self,s,[gate]),{'id':'first','channel':'orchestrator'})
        gate.update(request_kind='observation',authority_area=None)
        coordination.apply_plan(s,reconciliation.ReconciliationTests.coordination_plan(self,s,[gate]),{'id':'second','channel':'orchestrator'})
        q=s['decisions'][-1];self.assertIsNone(q['authority_area']);before=deepcopy(q)
        with self.assertRaises(ValueError):requests.revise(s,q,{'authority_area':'material_scope'},'Invalid transition')
        self.assertEqual(q,before)

    def test_response_receipt_is_stable_while_actual_delivery_changes(self):
        q=self.question();self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'stop'}));r=self.runtime()
        answers=[{'id':q,'revision':1,'answer':'Synthetic observation.'}]
        receipt=r.answer_decisions('lamp',answers,'one',preserve_control=True)
        s=self.workspace.snapshot('lamp');self.assertEqual(receipt['status'],'held');self.assertFalse(s['jobs'])
        view=requests.view(s,s['decisions'][-1]);self.assertFalse(view['assessment_needed']);self.assertEqual(view['delivery']['hold_reason'],'stopped')
        self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'resume'}));r._deliver_outcome_followups('lamp')
        s=self.workspace.snapshot('lamp');self.assertEqual(requests.submission_delivery(s,receipt)['status'],'queued')
        self.assertEqual(requests.view(s,s['decisions'][-1])['delivery']['task_id'],s['jobs'][0]['id'])
        self.assertEqual(r.answer_decisions('lamp',answers,'one'),receipt)
        self.assertEqual(len(self.workspace.snapshot('lamp')['decisions'][-1]['responses']),1)

    def test_coalesced_responses_project_queue_failure_and_recovery(self):
        one=self.question();two=self.question();self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause'}));r=self.runtime()
        for n,q in enumerate((one,two)):r.answer_decisions('lamp',[{'id':q,'revision':1,'answer':'Synthetic input.'}],'batch-'+str(n))
        s=self.workspace.snapshot('lamp');self.assertEqual(len(s['jobs']),1)
        self.assertTrue(all(requests.view(s,q)['delivery']['status']=='held' and not requests.view(s,q)['assessment_needed'] for q in s['decisions']))
        # Read-only fallback for responses saved before delivery IDs were attached.
        for q in s['decisions']:q.pop('response_delivery_id')
        self.assertTrue(all(requests.view(s,q)['delivery']['task_id']==s['jobs'][0]['id'] for q in s['decisions']))
        job=s['jobs'][0];job['status']='failed'
        self.assertTrue(all(requests.view(s,q)['assessment_needed'] for q in s['decisions']))
        recovered=deepcopy(job);recovered.update(id='recovered',status='running');job['recovery_job_id']='recovered';s['jobs'].append(recovered)
        self.assertTrue(all(requests.view(s,q)['delivery']['task_id']=='recovered' and not requests.view(s,q)['assessment_needed'] for q in s['decisions']))
        s['jobs']=[];s['project_control']={'last_action':'resume'}
        for d in s['outcome_outbox']:d.update(status='pending',error='Assignment needs a current scope.')
        self.assertTrue(all(requests.view(s,q)['delivery']['status']=='waiting' and requests.view(s,q)['assessment_needed'] for q in s['decisions']))

    def test_http_response_separates_submission_from_delivery_and_retries_once(self):
        q=self.question();self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'stop'}));r=self.runtime()
        server=WebServer(('127.0.0.1',0),self.workspace,r);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            base='http://127.0.0.1:'+str(server.server_address[1])
            with urlopen(base+'/api/bootstrap') as result:csrf=json.load(result)['token']
            payload=json.dumps({'request_id':'http','answers':[{'id':q,'revision':1,'answer':'Synthetic input.'}]}).encode()
            def post():
                with urlopen(Request(base+'/api/projects/lamp/answers',data=payload,headers={'Content-Type':'application/json','X-FabSync-Token':csrf})) as result:return json.load(result)
            first=post();second=post()
            self.assertEqual(first['submission'],second['submission']);self.assertEqual(first['job'],first['submission'])
            self.assertEqual(first['delivery']['items'][0]['hold_reason'],'stopped')
            self.assertEqual(len(self.workspace.snapshot('lamp')['decisions'][-1]['responses']),1)
        finally:server.shutdown();server.server_close();thread.join()
