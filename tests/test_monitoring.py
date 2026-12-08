"""Shared monitor invariants: actual events, fair work and no repeated inference."""
from copy import deepcopy
import unittest

from fab_sync.monitoring import Monitor,candidates,select_work,observation_payload,response_payload,bounded_review_context,authorize_retry


class MonitoringTests(unittest.TestCase):
    def setUp(self):
        self.state={'slug':'unrelated-future-project','project_control':{'last_action':'message'},
            'framework':{'proposal':None},'jobs':[],'requirements':[], 'documents':{},
            'decisions':[{'id':'external-event','request_revision':1,'request_state':'needs_input',
                'request_timing':'event','headline':'Wait for actual Mac operator information','summary':'Wait for actual evidence.'}]}
        self.policy={'mode':'manage','manage_amendments':True,'events':{}}
        self.calls=[];self.posts=[];self.ledger={}
        def review(work,state,label,stopped):
            self.calls.append((work.kind,work.identity,work.signature))
            return {'run_id':'TEST-ONLY'}
        def post(label,route,payload):
            self.posts.append((route,deepcopy(payload)))
            amendment=self.state['requirement_amendments'][payload['amendment_id']]
            amendment['status']='applied'
            row=next(r for r in self.state['requirements'] if r['id']==payload['id'])
            row.update(amendment_id=amendment['id'],status='accepted' if payload['mode']=='preserve_acceptance' else 'needs_review')
            return {'ok':True}
        self.engine=Monitor(read_state=lambda:deepcopy(self.state),post=post,review=review)

    def poll(self,**kwargs):
        return self.engine.poll(self.ledger,self.policy,**kwargs)

    def event(self,revision=1):
        self.policy['events']['external-event']={'revision':revision,'occurred':True,
            'summary':'TEST ONLY new operator evidence','references':[{'kind':'document','target':'TEST-document@1'}]}

    def amendment(self,accepted=False):
        self.state['requirements'].append({'id':'wording','status':'accepted' if accepted else 'needs_review',
            'content_token':'old-content','readiness':'draft','text':'Old','verification':'Old check'})
        self.state['requirement_amendments']={'proposal':{'id':'proposal','requirement_id':'wording',
            'expected_content_token':'old-content','status':'pending','readiness':'ready','text':'New','verification':'New check'}}

    def test_a_hundred_no_change_cycles_never_call_a_model_or_api(self):
        for revision in range(1,101):
            row=self.state['decisions'][0]
            row.update(request_revision=revision,headline='Renamed event '+str(revision),summary='Generated status '+str(revision))
            self.state['documents']={'unrelated':{'version':revision}}
            self.assertEqual(self.poll()['status'],'waiting_for_event')
        self.assertEqual(self.calls,[]);self.assertEqual(self.posts,[])

    def test_explicit_new_evidence_runs_once_despite_new_card_revisions(self):
        self.event();self.assertEqual(self.poll()['status'],'review_submitted')
        for revision in range(2,12):
            self.state['decisions'][0]['request_revision']=revision
            self.poll()
        self.assertEqual(len(self.calls),1)
        self.event(2);self.poll();self.assertEqual(len(self.calls),2)

    def test_status_event_is_not_an_occurred_event(self):
        self.event();self.policy['events']['external-event']['occurred']=False
        self.assertEqual(self.poll()['status'],'waiting_for_event');self.assertEqual(self.calls,[])

    def test_event_needs_structured_boolean_and_exact_evidence_version(self):
        self.event();self.policy['events']['external-event']['occurred']='yes'
        with self.assertRaises(ValueError):self.poll()
        self.event();self.policy['events']['external-event']['references'][0]['target']='TEST-document'
        with self.assertRaises(ValueError):self.poll()

    def test_pause_stop_and_observation_mode_prohibit_side_effects(self):
        self.event()
        for action,expected in [('pause','paused_observing'),('stop','respecting_project_stop')]:
            self.state['project_control']['last_action']=action
            self.assertEqual(self.poll()['status'],expected)
        self.state['project_control']['last_action']='message'
        self.assertEqual(self.poll(observe_only=True)['status'],'new_review_available')
        self.policy['mode']='observe';self.poll()
        self.assertEqual(self.calls,[]);self.assertEqual(self.posts,[])

    def test_pending_amendment_advances_without_waiting_for_operator(self):
        self.amendment();self.assertEqual(self.poll()['work_kind'],'amendment')
        self.assertEqual(self.posts[0][1]['mode'],'needs_review')
        self.assertEqual(self.calls,[])
        self.assertEqual(self.state['requirements'][0]['status'],'needs_review')

    def test_existing_acceptance_needs_exact_recorded_basis(self):
        self.amendment(accepted=True);self.poll();self.assertEqual(self.posts,[])
        self.policy['accepted_amendments']={'proposal':{'expected_content_token':'wrong','acceptance_note':'Prior acceptance',
            'acceptance_references':[{'kind':'artifact','target':'saved-acceptance.md'}]}}
        self.poll();self.assertEqual(self.posts,[])
        self.policy['accepted_amendments']['proposal']['expected_content_token']='old-content'
        self.poll();self.assertEqual(self.posts[0][1]['mode'],'preserve_acceptance')
        self.assertEqual(self.state['requirements'][0]['status'],'accepted')

    def test_stale_amendment_cannot_apply(self):
        self.amendment();self.state['requirements'][0]['content_token']='newer-scope'
        self.poll();self.assertEqual(self.posts,[])

    def test_ready_requirement_is_not_starved_by_waiting_event(self):
        self.state['requirements']=[{'id':'review-scope','status':'needs_review','readiness':'ready',
            'content_token':'scope-1','text':'Scope','verification':'Check'}]
        self.poll();self.assertEqual(self.calls[0][:2],('requirement','review-scope'))
        for i in range(10):
            self.state['requirements'][0]['readiness_at']=str(i);self.poll()
        self.assertEqual(len(self.calls),1)
        self.state['requirements'][0]['content_token']='scope-2';self.poll();self.assertEqual(len(self.calls),2)

    def test_failed_generation_is_not_retried_automatically(self):
        self.event()
        def fail(*args):self.calls.append('failure');raise RuntimeError('TEST model unavailable')
        self.engine.review=fail
        for _ in range(5):self.assertEqual(self.poll()['status'],'needs_external_agent_review')
        self.assertEqual(self.calls,['failure'])

    def test_work_classes_rotate_instead_of_starving_other_reviews(self):
        self.amendment();self.event()
        self.state['requirements'].append({'id':'other-scope','status':'needs_review','readiness':'ready','content_token':'other'})
        observed=[self.poll()['work_kind'] for _ in range(3)]
        self.assertEqual(observed,['amendment','requirement','card'])

    def test_conditional_response_must_explicitly_identify_event_status(self):
        row=self.state['decisions'][0]
        response={'id':row['id'],'revision':1,'answer':'No new evidence'}
        with self.assertRaises(ValueError):response_payload(self.state,[response],'test')
        payload=response_payload(self.state,[{**response,'event_occurred':False}],'test')
        self.assertFalse(payload['answers'][0]['event_occurred'])
        self.assertEqual(payload,observation_payload(row,'No new evidence','test'))

    def test_bound_framework_version_is_a_real_review_event(self):
        row=self.state['decisions'][0]
        row['review_target']={'kind':'framework_proposal','token':'proposal-version-1'}
        self.state['framework']['proposal']={'token':'proposal-version-1'}
        self.poll();self.poll();self.assertEqual(len(self.calls),1)
        row['review_target']['token']='proposal-version-2';self.state['framework']['proposal']['token']='proposal-version-2'
        self.poll();self.assertEqual(len(self.calls),2)

    def test_context_budget_preserves_exact_scope_and_marks_reference_excerpts(self):
        facts={'current_project_review':{'requirements':[{'text':'Exact scope '*200,'verification':'Exact checks '*200}]},
               'exact_card_reference_contents':[{'path':'evidence.md','sha256':'TEST-hash','content':'Source history '*3000}]}
        packed=bounded_review_context(facts,9000)
        import json
        self.assertLessEqual(len(json.dumps(packed,ensure_ascii=False,separators=(',',':'))),9000)
        self.assertEqual(packed['current_project_review'],facts['current_project_review'])
        source=packed['exact_card_reference_contents'][0]
        self.assertEqual(source['sha256'],'TEST-hash');self.assertEqual(source['inline_status'],'excerpt')
        self.assertGreater(source['omitted_characters'],0)
        self.assertNotIn('inline_status',facts['exact_card_reference_contents'][0])

    def test_protected_review_content_cannot_be_silently_truncated(self):
        with self.assertRaises(ValueError):bounded_review_context({'current_scope':'x'*10000},1000)

    def test_explicit_retry_preserves_failure_and_uses_a_new_run_label(self):
        self.event()
        def fail(*args):raise RuntimeError('TEST pre-inference preparation failure')
        self.engine.review=fail;first=self.poll();signature=first['signature']
        authorize_retry(self.ledger,signature,'Preparation corrected; no model or API write occurred.')
        labels=[]
        def success(work,state,label,stopped):labels.append(label);return {'run_id':'TEST-recovered'}
        self.engine.review=success;self.poll();self.poll()
        self.assertEqual(len(labels),1);self.assertTrue(labels[0].endswith('-attempt-2'))
        self.assertEqual(self.ledger['retry_history'][signature][0]['status'],'needs_external_agent_review')


if __name__=='__main__':unittest.main()
