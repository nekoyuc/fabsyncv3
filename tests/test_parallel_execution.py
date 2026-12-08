from copy import deepcopy
import json
import threading
import unittest
from pathlib import Path

from test_web import WebFixture
from test_outcomes import report
from framework_fixture import aligned_fixture
from fab_sync.web.workspace import Workspace
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web import outcomes,completion
from fab_sync.web.coordination import apply_plan,expand_patch
from fab_sync.web.requirement_amendments import token,propose
from fab_sync.web.requests import create as request
from fab_sync.web.execution_policy import ensure,START,END
from fab_sync.web.agent_activity import observations,record as record_agents,finish as finish_agents
from fab_sync.web.context import build_context


class ParallelExecutionTests(WebFixture):
    def setUp(self):
        super().setUp();(self.repo/'state/v3.json').write_text('{}');self.workspace=Workspace(self.repo)
        def baseline(s):
            aligned_fixture(s);s['requirements'][0].update(status='accepted',review_note='Original acceptance note.')
            for k in ('alpha','beta'):
                outcomes.create(s,{'key':k,'title':'Useful '+k,'purpose':'Produce a useful result.',
                    'owner':k+' owner','success_criteria':'A saved result and its checks.',
                    'goal_ids':['g1'],'requirement_ids':[s['requirements'][0]['id']],'tags':[]})
        self.workspace.mutate('lamp',baseline)

    def runtime(self,provider=None):
        r=OutcomeRuntime(self.workspace,provider or (lambda *args:report()));self.addCleanup(r.close);return r

    def done(self,s):return bool(s['jobs']) and all(j['status'] not in {'running','queued','stopping'} for j in s['jobs'])

    def work(self,s,key='alpha',status='complete',**extra):
        o=s['outcomes'][key]
        return {**{k:deepcopy(o[k]) for k in ('key','title','owner','success_criteria','goal_ids','requirement_ids','tags','work_kind')},
            'status':status,'reason':'The saved result has an explicit disposition.','next_step':'Use the saved result.',
            'prerequisite_keys':[],'expected_scope_revision':o['scope_revision'],**extra}

    def establish_plan(self):
        def save(s):apply_plan(s,{'expected_revision':0,'summary':'Two independent outcomes.','prerequisites':[],
            'workstreams':[self.work(s,k,'active') for k in ('alpha','beta')]},{'id':'initial-plan','channel':'orchestrator','started_at':'2026-01-01T00:00:00+00:00'})
        self.workspace.mutate('lamp',save)

    def amendment(self,**extra):
        r=self.workspace.snapshot('lamp')['requirements'][0]
        return {'id':r['id'],'expected_content_token':token(r),'text':'A useful revised lamp outcome.',
            'verification':'Inspect the saved result under the agreed conditions.','reason':'Record the explicit agreed outcome.',
            'readiness':'ready','open_questions':'','references':[],**extra}

    def test_standing_policy_is_protected_and_preserves_custom_guidance(self):
        parent=self.project/'artifacts/outcomes';parent.mkdir(parents=True,exist_ok=True)
        path=parent/'AGENTS.md';path.write_text('Keep the existing project guidance.\n')
        first=ensure(self.project);body=path.read_text();second=ensure(self.project)
        self.assertEqual(first,second);self.assertEqual(path.read_text(),body)
        self.assertTrue(body.startswith('Keep the existing project guidance.'))
        self.assertEqual(body.count(START),1);self.assertEqual(body.count(END),1)
        self.assertNotIn(str(path),str(self.project/'artifacts/outcomes/alpha'))

    def test_standing_policy_rejects_symlink_and_damaged_managed_block(self):
        path=self.project/'artifacts/outcomes';path.mkdir(parents=True)
        target=self.base/'outside';target.write_text('Retain me');(path/'AGENTS.md').symlink_to(target)
        with self.assertRaises(ValueError):ensure(self.project)
        self.assertEqual(target.read_text(),'Retain me')
        (path/'AGENTS.md').unlink();(path/'AGENTS.md').write_text(START)
        with self.assertRaises(ValueError):ensure(self.project)

    def test_partial_plan_preserves_other_owner_result_and_scope(self):
        self.establish_plan()
        def change(s):
            s['outcomes']['alpha'].update(status='complete',next_step='Retain the owner result.')
            original=deepcopy(s['outcomes']['alpha'])
            patch={'expected_revision':1,'summary':'Defer only beta.','prerequisites':[],
                'workstreams':[self.work(s,'beta','deferred')]}
            apply_plan(s,expand_patch(s,patch),{'id':'patch','channel':'orchestrator','started_at':'2099-01-01T00:00:00+00:00'})
            return original
        original=self.workspace.mutate('lamp',change);s=self.workspace.snapshot('lamp')
        self.assertEqual(s['outcomes']['alpha'],original)
        self.assertEqual(s['outcomes']['beta']['status'],'deferred')
        self.assertEqual(len(s['coordination_plan']['workstreams']),2)

    def test_stale_partial_plan_rolls_back_without_losing_untouched_entries(self):
        self.establish_plan();before=self.workspace.snapshot('lamp')
        with self.assertRaisesRegex(ValueError,'plan changed'):
            self.workspace.mutate('lamp',lambda s:apply_plan(s,expand_patch(s,{'expected_revision':0,
                'summary':'Stale.','prerequisites':[],'workstreams':[self.work(s)]}),{'id':'bad','channel':'orchestrator'}))
        after=self.workspace.snapshot('lamp')
        for k in ('coordination_plan','outcomes','version'):self.assertEqual(before[k],after[k])

    def test_checkpoint_accepts_affected_partial_disposition_once(self):
        self.establish_plan()
        def provider(s,j,*args):
            if j.get('outcome_key'):return report()
            return report(coordination_patches=[{'expected_revision':s['coordination_plan']['revision'],
                'summary':'Retain alpha result.','prerequisites':[],'workstreams':[self.work(s)]}])
        r=self.runtime(provider);r.submit('lamp','owner','Produce alpha.',outcome_key='alpha',
            on_completion={'action':'orchestrator_review','reason':'Assess the result at the agreed stage boundary.'})
        s=self.wait_for(lambda s:len(s['jobs'])==2 and self.done(s))
        self.assertEqual(s['jobs'][0]['completion_handoff']['status'],'reviewed')
        self.assertEqual(s['outcomes']['alpha']['status'],'complete')
        self.assertEqual(s['coordination_plan']['revision'],2)

    def test_checkpoint_cannot_be_closed_by_unrelated_partial_update(self):
        self.establish_plan()
        def provider(s,j,*args):
            if j.get('outcome_key'):return report()
            return report(coordination_patches=[{'expected_revision':s['coordination_plan']['revision'],
                'summary':'Only beta changed.','prerequisites':[],'workstreams':[self.work(s,'beta','deferred')]}])
        r=self.runtime(provider);r.submit('lamp','owner','Produce alpha.',outcome_key='alpha',
            on_completion={'action':'orchestrator_review','reason':'Assess alpha at the agreed checkpoint.'})
        s=self.wait_for(lambda s:len(s['jobs'])==3 and self.done(s))
        self.assertEqual(s['jobs'][0]['completion_handoff']['status'],'needs_attention')

    def test_saved_response_deliveries_merge_and_keep_both_receipts(self):
        def questions(s):
            for name in ('First','Second'):request(s,{'authority_area':'personal_preference','headline':name,'summary':'Provide the source.','detail':'','options':[]},'orchestrator')
        self.workspace.mutate('lamp',questions);calls=[]
        def provider(s,j,*args):calls.append(j);return report()
        r=self.runtime(provider);r.pause_project('lamp');a,b=self.workspace.snapshot('lamp')['decisions']
        first=r.answer_decisions('lamp',[{'id':a['id'],'revision':1,'answer':'Source A'}],'first-answer')
        second=r.answer_decisions('lamp',[{'id':b['id'],'revision':1,'answer':'Source B'}],'second-answer')
        s=self.workspace.snapshot('lamp');self.assertEqual(len(s['jobs']),1);self.assertEqual(len(s['jobs'][0]['input_events']),2)
        self.assertNotEqual(first['delivery_ids'],second['delivery_ids'])
        self.assertEqual(len({d['job_id'] for d in s['outcome_outbox']}),1)
        r._deliver_outcome_followups('lamp');r.resume_project('lamp');self.wait_for(self.done)
        self.assertEqual(len(calls),1);self.assertIn(a['id'],calls[0]['prompt']);self.assertIn(b['id'],calls[0]['prompt'])

    def test_requirement_review_receipts_survive_coalescing(self):
        def second(s):s['requirements'].append({**deepcopy(s['requirements'][0]),'id':'R2'})
        self.workspace.mutate('lamp',second);r=self.runtime();r.pause_project('lamp');rows=self.workspace.snapshot('lamp')['requirements']
        payloads=[{'id':v['id'],'expected_status':'accepted','expected_readiness_at':'','choice':'needs_review',
            'note':'Clarify '+v['id'],'request_id':'review-'+v['id'],
            'expected_content_token':__import__('fab_sync.web.requirement_amendments',fromlist=['token']).token(v)} for v in rows]
        a=r.review_requirement('lamp',payloads[0]);b=r.review_requirement('lamp',payloads[1])
        self.assertEqual(a['id'],b['id']);self.assertEqual(r.review_requirement('lamp',payloads[1])['id'],a['id'])
        with self.assertRaises(ValueError):r.review_requirement('lamp',{**payloads[1],'note':'Different submission'})
        s=self.workspace.snapshot('lamp');self.assertEqual({v['review_job_id'] for v in s['requirements']},{a['id']})

    def test_busy_coordinator_has_one_combined_queued_assessment(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set);calls=[]
        def provider(s,j,*args):
            calls.append(deepcopy(j))
            if len(calls)==1:entered.set();release.wait(3)
            return report()
        r=self.runtime(provider);r.submit('lamp','orchestrator','Assess initial state.');self.assertTrue(entered.wait(2))
        r.submit('lamp','orchestrator','Assess exact input A.',trigger='decision_batch')
        r.submit('lamp','orchestrator','Assess exact input B.',trigger='requirement_review')
        s=self.workspace.snapshot('lamp');self.assertEqual(len(s['jobs']),2)
        pool=r.work_pool();self.assertEqual(len(pool['queued']),1)
        self.assertIn('owner already',pool['queued'][0]['queue_reason'])
        release.set();self.wait_for(self.done);self.assertEqual(len(calls),2)
        self.assertIn('Assess exact input A.',calls[1]['prompt']);self.assertIn('Assess exact input B.',calls[1]['prompt'])

    def test_status_only_event_update_is_saved_without_a_model_assessment(self):
        self.workspace.mutate('lamp',lambda s:request(s,{'authority_area':'personal_preference','headline':'Wait for access','summary':'Provide access evidence when available.',
            'detail':'','options':[],'timing':'event','when':'When the operator has access.'},'orchestrator'))
        r=self.runtime();d=self.workspace.snapshot('lamp')['decisions'][0]
        receipt=r.answer_decisions('lamp',[{'id':d['id'],'revision':1,'answer':'Access is still unavailable.','event_occurred':False}],'status-only')
        s=self.workspace.snapshot('lamp');self.assertEqual(receipt['status'],'recorded');self.assertEqual(s['jobs'],[])
        self.assertEqual(s['decisions'][0]['request_state'],'needs_input');self.assertNotIn('answered_at',s['decisions'][0])
        self.assertFalse(s['decisions'][0]['last_status_update']['event_occurred'])
        r.answer_decisions('lamp',[{'id':d['id'],'revision':1,'answer':'Access evidence is now saved.','event_occurred':True}],'actual-event')
        self.wait_for(self.done)

    def test_focused_context_keeps_exact_scope_and_full_history_sources(self):
        s=self.workspace.snapshot('lamp');s['requirements'][0]['source_report']={'detail':'Historical detail '*30000}
        s['outcomes']['alpha']['history']=[{'old':'Older data '*30000}]
        s['chats']['orchestrator']=[{'id':'human','role':'human','text':'Keep the original physical-work stop.','at':'2026-01-01T00:00:00Z'}]
        j={'id':'focused','v3':True,'channel':'orchestrator','role':'orchestrator','prompt':'Assess the current checkpoint.'}
        result=build_context(s,j,writable_roots=[str(self.project/'artifacts/coordination')],local_skills=[],models=[])
        data=json.loads(result.text)
        self.assertLess(len(result.text),64000)
        self.assertEqual(data['requirements'][0]['text'],s['requirements'][0]['text'])
        self.assertEqual(data['requirements'][0]['verification'],s['requirements'][0]['verification'])
        self.assertIn('Keep the original physical-work stop.',result.text)
        source=json.loads((self.project/data['context_sources']['outcomes']['path']).read_text())
        self.assertEqual(source['alpha']['history'],s['outcomes']['alpha']['history'])

    def test_model_amendment_proposal_does_not_change_canonical_scope(self):
        before=self.workspace.snapshot('lamp')['requirements'][0]
        data=self.amendment()
        p=self.workspace.mutate('lamp',lambda s:propose(s,data,self.project,outcome_key='alpha'))
        after=self.workspace.snapshot('lamp');self.assertEqual(after['requirements'][0],before)
        self.assertEqual(after['requirement_amendments'][p['id']]['status'],'pending')

    def test_same_id_amendment_keeps_history_and_is_idempotent(self):
        before=self.workspace.snapshot('lamp');data={**self.amendment(),'request_id':'amend-once','mode':'needs_review'}
        first=self.workspace.action('lamp','requirement.amend',data);second=self.workspace.action('lamp','requirement.amend',data)
        self.assertEqual(first,second);s=self.workspace.snapshot('lamp');r=s['requirements'][0]
        self.assertEqual(r['id'],before['requirements'][0]['id']);self.assertEqual(r['status'],'needs_review')
        self.assertEqual(r['content_history'][0]['text'],before['requirements'][0]['text'])
        self.assertEqual(r['content_history'][0]['review_note'],'Original acceptance note.')
        self.assertEqual(len(s['outcome_outbox']),1)
        self.assertEqual(s['framework'],before['framework'])

    def test_recording_accepted_wording_requires_acceptance_evidence(self):
        data={**self.amendment(),'request_id':'accepted-record','mode':'preserve_acceptance'}
        before=self.workspace.snapshot('lamp')
        with self.assertRaisesRegex(ValueError,'acceptance note and evidence'):self.workspace.action('lamp','requirement.amend',data)
        self.assertEqual(self.workspace.snapshot('lamp')['requirements'],before['requirements'])
        path=self.project/'artifacts/accepted.txt';path.write_text('Saved acceptance of the revised wording.')
        result=self.workspace.action('lamp','requirement.amend',{**data,'acceptance_note':'The exact revised bundle was already accepted.',
            'acceptance_references':[{'kind':'artifact','target':'artifacts/accepted.txt','label':'Saved acceptance'}]})
        self.assertEqual(result['requirement']['status'],'accepted')
        self.assertEqual(result['requirement']['review_note'],'Original acceptance note.')

    def test_stale_amendment_and_modified_reviewed_text_are_rejected(self):
        data=self.amendment();p=self.workspace.mutate('lamp',lambda s:propose(s,data,self.project))
        with self.assertRaisesRegex(ValueError,'wording changed'):
            self.workspace.action('lamp','requirement.amend',{**data,'text':'Different wording','amendment_id':p['id'],
                'request_id':'changed-proposal','mode':'accept'})
        self.workspace.action('lamp','requirement.amend',{**data,'amendment_id':p['id'],'request_id':'applied','mode':'accept'})
        with self.assertRaisesRegex(ValueError,'requirement changed'):
            self.workspace.action('lamp','requirement.amend',{**data,'request_id':'stale','mode':'needs_review'})

    def test_inflight_result_cannot_complete_amended_requirement_scope(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,*args):
            if j.get('outcome_key'):entered.set();release.wait(3)
            return report()
        r=self.runtime(provider);r.submit('lamp','owner','Produce alpha.',outcome_key='alpha');self.assertTrue(entered.wait(2))
        self.workspace.action('lamp','requirement.amend',{**self.amendment(),'request_id':'changed-in-flight','mode':'accept'})
        release.set();s=self.wait_for(self.done)
        owner=s['jobs'][0];self.assertEqual(owner['status'],'failed');self.assertIn('requirement',owner['error'])
        self.assertNotEqual(s['outcomes']['alpha']['status'],'complete')
        self.assertTrue((self.project/'artifacts/webui/reports'/(owner['id']+'.json')).exists())

    def test_native_activity_tracks_real_child_state_without_transcript(self):
        job={}
        call={'type':'collabAgentToolCall','tool':'spawnAgent','status':'completed','receiverThreadIds':['child'],
            'senderThreadId':'parent','model':'fixture-model','reasoningEffort':'low','prompt':'Check framing independently.\n\nPrivate detailed context.',
            'agentsStates':{}}
        record_agents(job,observations(call))
        self.assertEqual(job['subagents'][0]['status'],'running')
        self.assertEqual(job['subagents'][0]['purpose'],'Check framing independently.')
        record_agents(job,observations({'type':'subAgentActivity','kind':'completed','agentThreadId':'child','agentPath':'/root/framing'}))
        self.assertEqual(job['subagents'][0]['status'],'complete');self.assertIn('finished_at',job['subagents'][0])
        self.assertNotIn('Private detailed context.',json.dumps(job))
        finish_agents(job);self.assertEqual(job['subagents'][0]['status'],'complete')

    def test_inflight_plan_cannot_dispose_work_against_amended_requirements(self):
        self.establish_plan();entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,*args):
            if j.get('trigger')!='chat':return report()
            patch={'expected_revision':s['coordination_plan']['revision'],'summary':'Complete alpha.',
                'prerequisites':[],'workstreams':[self.work(s)]}
            entered.set();release.wait(3);return report(coordination_patches=[patch])
        r=self.runtime(provider);job=r.submit('lamp','orchestrator','Assess alpha against current scope.')
        self.assertTrue(entered.wait(2))
        self.workspace.action('lamp','requirement.amend',{**self.amendment(),'request_id':'coordinator-scope','mode':'accept'})
        release.set();s=self.wait_for(self.done);saved=next(j for j in s['jobs'] if j['id']==job['id'])
        self.assertEqual(saved['status'],'failed');self.assertIn('requirement',saved['error'])
        self.assertEqual(s['coordination_plan']['revision'],1);self.assertNotEqual(s['outcomes']['alpha']['status'],'complete')

    def test_shared_pool_exposes_other_projects_without_counting_children_as_slots(self):
        r=self.runtime();r.active_owners.add(('other','capture'))
        r.running_jobs['parent']={'slug':'other','job':{'id':'parent','channel':'owner','outcome_key':'capture',
            'owner_label':'Capture owner','status':'running','prompt':'Finish the capture stage.','subagents':[{'id':'child','status':'running'}]}}
        p=r.work_pool();self.assertEqual(p['limit'],6);self.assertEqual(p['project_limit'],3);self.assertEqual(len(p['running']),1)
        self.assertEqual(p['running'][0]['project_slug'],'other');self.assertEqual(len(p['running'][0]['subagents']),1)

    def test_amendment_http_guard_readback_and_served_modules(self):
        from urllib.request import Request,urlopen
        from urllib.error import HTTPError
        from fab_sync.web.server import WebServer
        r=self.runtime();r.pause_project('lamp')
        server=WebServer(('127.0.0.1',0),self.workspace,r)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        base='http://127.0.0.1:'+str(server.server_address[1])
        def post(data,headers=None):
            return urlopen(Request(base+'/api/projects/lamp/actions',data=json.dumps(data).encode(),
                headers={'Content-Type':'application/json',**(headers or {})}),timeout=3)
        body={**self.amendment(),'action':'requirement.amend','request_id':'http-amend','mode':'needs_review'}
        with self.assertRaises(HTTPError) as error:post(body)
        self.assertEqual(error.exception.code,403)
        headers={'X-FabSync-Token':server.token}
        with post(body,headers) as response:first=json.load(response)['result']
        with post(body,headers) as response:self.assertEqual(json.load(response)['result'],first)
        with urlopen(base+'/api/projects/lamp') as response:state=json.load(response)
        self.assertEqual(state['requirements'][0]['id'],body['id'])
        self.assertEqual(state['requirements'][0]['text'],body['text'])
        self.assertEqual(len(state['requirements'][0]['content_history']),1)
        self.assertEqual(state['work_pool']['limit'],6);self.assertEqual(state['work_pool']['project_limit'],3)
        with self.assertRaises(HTTPError) as error:post({**body,'request_id':'http-stale'},headers)
        self.assertEqual(error.exception.code,400)
        for filename in ('execution.js','requirement_amendments.js'):
            with urlopen(base+'/'+filename) as response:
                self.assertEqual(response.status,200);self.assertIn('javascript',response.headers['Content-Type'])

    def test_unavailable_amendment_evidence_rolls_back(self):
        before=self.workspace.snapshot('lamp')
        data={**self.amendment(references=[{'kind':'external','target':'0'*16,'label':'Unavailable source'}]),
            'request_id':'unavailable','mode':'needs_review'}
        with self.assertRaisesRegex(ValueError,'unavailable external'):self.workspace.action('lamp','requirement.amend',data)
        after=self.workspace.snapshot('lamp')
        for k in ('requirements','requirement_amendments','outcome_outbox'):
            self.assertEqual(before.get(k),after.get(k))


if __name__=='__main__':unittest.main()
