"""Bounded context, file evidence and one assessment per related failure batch."""
from copy import deepcopy
import base64
import hashlib
import json
import threading
from urllib.request import Request,urlopen
from urllib.error import HTTPError

from test_web import WebFixture
from framework_fixture import aligned_fixture
import test_v3_stage1 as stage1
from fab_sync.web.context import build_v3_context,source_file,ContextLimitError
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web import communications
from fab_sync.web.server import WebServer


class ContextDeliveryTests(WebFixture):
    def setUp(self):
        super().setUp()
        self.workspace.mutate('lamp',lambda s:aligned_fixture(s))

    def runtime(self):
        runtime=V3Runtime(self.workspace,lambda *a:self.fail('Paused fixture must not run a model.'))
        self.addCleanup(runtime.close);runtime.pause_project('lamp')
        return runtime

    def build(self,state=None,job=None,**kw):
        return build_v3_context(state or self.workspace.snapshot('lamp'),
            job or {'id':'test-context','channel':'orchestrator','prompt':'Inspect saved work.'},
            models=[],local_skills=[],knowledge_root=str(self.repo/'knowledge'),**kw)

    def test_eight_large_queued_inputs_are_metadata_and_exact_sources(self):
        state=self.workspace.snapshot('lamp')
        jobs=[{'id':str(i),'channel':'orchestrator','status':'queued','prompt':'X'*60000} for i in range(8)]
        jobs[0]['status']='running';state['jobs']=jobs
        result=self.build(state,jobs[0]);body=json.loads(result.text)
        self.assertLess(result.stats['sent_chars'],200000)
        self.assertEqual(len(body['pending_work']),7)
        self.assertNotIn('prompt',body['pending_work'][0]);self.assertNotIn('X'*60000,json.dumps(body['pending_work']))
        saved=json.loads(source_file(self.project,body['context_sources']['jobs']).read_text())
        self.assertTrue(all(saved[j['id']]['prompt']==j['prompt'] for j in jobs))

    def test_large_optional_sections_move_to_exact_sources_without_shortening_scope(self):
        state=self.workspace.snapshot('lamp');state['parts']=[{'id':'part','notes':'saved evidence '*20000}]
        result=self.build(state);body=json.loads(result.text)
        self.assertIn('parts',result.stats['externalized_sections'])
        details=json.loads(source_file(self.project,body['context_sources']['details']).read_text())
        self.assertEqual(details['parts'],state['parts'])
        self.assertEqual(body['authority'],state['authority'])
        self.assertEqual(body['framework']['content'],state['framework']['content'])
        self.assertEqual(body['requirements'][0]['text'],state['requirements'][0]['text'])

    def test_huge_assignment_is_an_exact_required_read_not_an_excerpt(self):
        job={'id':'large','channel':'orchestrator','prompt':'Keep this condition. '*10000}
        result=self.build(job=job);body=json.loads(result.text)
        target=body['required_reads'][0]
        saved=json.loads(source_file(self.project,target['path']).read_text())
        self.assertEqual(saved[target['task_id']]['prompt'],job['prompt'])
        self.assertNotIn('prompt',body['assignment'])
        self.assertLess(result.stats['sent_chars'],200000)

    def test_irreducible_scope_failure_has_sizes_and_no_partial_bundle(self):
        state=self.workspace.snapshot('lamp');self.build(state)
        parent=self.project/'artifacts/webui/.context';before=set(parent.iterdir())
        state['framework']['content']['scope']='Exact accepted boundary. '*10000
        with self.assertRaises(ContextLimitError) as caught:self.build(state,max_chars=16000)
        diagnostics=caught.exception.diagnostics
        self.assertGreater(diagnostics['sections']['framework'],16000)
        self.assertGreater(diagnostics['sent_chars'],diagnostics['max_chars'])
        self.assertEqual(set(parent.iterdir()),before)

    def test_preflight_rejects_unfit_scope_before_queue_and_preserves_state(self):
        runtime=self.runtime()
        self.workspace.mutate('lamp',lambda s:s['framework']['content'].update(scope='Exact scope '*30000))
        before=self.workspace.mutate('lamp',deepcopy)
        with self.assertRaises(ContextLimitError) as caught:
            runtime.intake_message('lamp',{'submission_id':'too-large','message':'Assess this unchanged scope.'})
        self.assertGreater(caught.exception.diagnostics['sent_chars'],200000)
        self.assertEqual(self.workspace.mutate('lamp',deepcopy),before)

    def test_binary_upload_then_pinned_intake_is_small_idempotent_and_paused(self):
        runtime=self.runtime();server=WebServer(('127.0.0.1',0),self.workspace,runtime)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        root='http://127.0.0.1:'+str(server.server_address[1])+'/api/projects/lamp'
        binary=b'\x89PNG\r\n\x1a\n'+b'large synthetic image evidence'*3000
        headers={'X-FabSync-Token':server.token,'Content-Type':'application/octet-stream',
            'X-FabSync-Upload':json.dumps({'operation':'upload','request_id':'file-once','filename':'evidence.png',
                'title':'Synthetic image evidence','summary':'Read-only evidence, no operating authority.'})}
        with urlopen(Request(root+'/documents/upload',data=binary,headers=headers)) as response:upload=json.load(response)
        data={'submission_id':'file-intake','message':'Inspect the pinned image evidence.',
              'attachments':[upload['reference']['target']]}
        def post(value):
            with urlopen(Request(root+'/intake/messages',data=json.dumps(value).encode(),
                headers={'Content-Type':'application/json','X-FabSync-Token':server.token})) as response:return json.load(response)
        receipt=post(data);self.assertEqual(post(data),receipt)
        state=self.workspace.snapshot('lamp');job=next(j for j in state['jobs'] if j['id']==receipt['task_id'])
        self.assertEqual(job['status'],'held');self.assertNotIn('turn_started_at',job)
        attachment=job['input_attachments'][0]
        self.assertEqual(attachment['sha256'],hashlib.sha256(binary).hexdigest())
        self.assertEqual((self.project/attachment['path']).read_bytes(),binary)
        body=json.loads(self.build(state,job).text)
        self.assertEqual(body['assignment']['input_attachments'][0]['reference'],data['attachments'][0])
        self.assertNotIn(base64.b64encode(binary).decode(),json.dumps(body))
        with self.assertRaises(HTTPError):post({**data,'attachments':[]})
        with self.assertRaises(HTTPError):post({'submission_id':'blob','message':'base64 '+base64.b64encode(binary).decode()[:60000]})
        self.assertFalse(any(j.get('intake_submission_id')=='blob' for j in self.workspace.snapshot('lamp')['jobs']))
        self.workspace.mutate('lamp',lambda s:s['framework']['content'].update(scope='Exact scope '*30000))
        with self.assertRaises(HTTPError) as caught:post({'submission_id':'unfit','message':'Assess scope.'})
        failure=json.load(caught.exception)
        self.assertEqual(caught.exception.code,400)
        self.assertGreater(failure['context_diagnostics']['sections']['framework'],200000)
        self.assertFalse(any(j.get('intake_submission_id')=='unfit' for j in self.workspace.snapshot('lamp')['jobs']))

    def test_missing_unpinned_or_foreign_attachment_does_not_queue(self):
        runtime=self.runtime();before=self.workspace.mutate('lamp',deepcopy)
        for refs in [['f'*16],['f'*16+'@1'],['../file@1'],['f'*16+'@1']*2]:
            with self.subTest(refs=refs),self.assertRaises((ValueError,FileNotFoundError)):
                runtime.intake_message('lamp',{'submission_id':'missing','message':'Inspect evidence.','attachments':refs})
            self.assertEqual(self.workspace.mutate('lamp',deepcopy),before)

    def seed_failures(self,state,ids):
        for identity in ids:
            state['jobs'].append({'id':identity,'channel':'orchestrator','outcome_key':None,'status':'failed',
                'trigger':'project_intake','framework_revision':1,'outcome_scope_revision':None,
                'error_kind':'context_limit','error':'Context preparation exceeded its limit.'})
            communications.attention(state,'failure:'+identity,'Context preparation failed.')

    def test_related_failures_get_one_recovery_and_only_covered_notices_resolve(self):
        runtime=self.runtime();state=self.workspace.snapshot('lamp');self.seed_failures(state,['a','b','c'])
        runtime._queue_manager_review(state)
        deliveries=[d for d in state['outcome_outbox'] if d.get('context_failure_ids')]
        self.assertEqual(len(deliveries),1);delivery=deliveries[0]
        self.assertEqual(delivery['context_failure_ids'],['a','b','c'])
        runtime._queue_manager_review(state);self.assertEqual(len(state['outcome_outbox']),1)
        self.seed_failures(state,['later'])
        result=stage1.normalize(stage1.report(stage1.disposition()),{'channel':'orchestrator'})
        job={'id':'recover','channel':'orchestrator','trigger':'coordination_recovery','context_failure_ids':['a','b','c']}
        communications.finish(state,result,job)
        self.assertTrue(all(state['communication_alerts']['failure:'+i]['status']=='resolved' for i in ['a','b','c']))
        self.assertEqual(state['communication_alerts']['failure:later']['status'],'open')

    def test_queued_recovery_can_grow_but_running_context_is_not_changed(self):
        runtime=self.runtime()
        self.workspace.mutate('lamp',lambda s:self.seed_failures(s,['a']))
        self.workspace.mutate('lamp',runtime._queue_manager_review);runtime._deliver_outcome_followups('lamp')
        self.workspace.mutate('lamp',lambda s:self.seed_failures(s,['b']))
        self.workspace.mutate('lamp',runtime._queue_manager_review)
        state=self.workspace.snapshot('lamp');recovery=next(j for j in state['jobs'] if j.get('context_failure_ids'))
        self.assertEqual(recovery['context_failure_ids'],['a','b'])
        def running(s):
            j=next(j for j in s['jobs'] if j['id']==recovery['id']);j.update(status='running',started_at='2026-11-01T00:00:00+00:00')
            self.seed_failures(s,['c']);runtime._queue_manager_review(s)
        self.workspace.mutate('lamp',running)
        state=self.workspace.snapshot('lamp')
        self.assertEqual(next(j for j in state['jobs'] if j['id']==recovery['id'])['context_failure_ids'],['a','b'])
        self.assertEqual(len([d for d in state['outcome_outbox'] if d.get('context_failure_ids')]),2)
        # Avoid treating the synthetic started marker as live execution at cleanup.
        self.workspace.mutate('lamp',lambda s:next(j for j in s['jobs'] if j['id']==recovery['id']).update(status='complete'))
