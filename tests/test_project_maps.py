"""Guide maps share Q&A capacity, freeze facts, and cannot become execution work."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import threading
from unittest.mock import patch
from urllib.request import Request,urlopen
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests_v1'))
from test_web import WebFixture,response
from framework_fixture import aligned_fixture
from fab_sync.web.workspace import Workspace
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web.outcomes import create
from fab_sync.web import project_maps as maps
from fab_sync.web.context import build_context
from fab_sync.web.isolation import approved_tools
from fab_sync.web.server import WebServer
from fab_sync.web.agents import CodexProvider
import test_web as legacy


def map_result(snapshot):
    keys=list(snapshot['sources']);one=keys[0];two=keys[1] if len(keys)>1 else one
    return {'title':'How the project fits together','summary':'A visual explanation of the captured project.',
        'nodes':[{'id':'intent','title':'Useful result','kind':'goal','summary':'The intended result.',
            'detail':'Captured scope is distinct from demonstrated performance.','basis':'recorded',
            'source_ids':[one],'parent_id':'','column':0},
            {'id':'design','title':'Current design','kind':'design','summary':'What exists to inspect.',
            'detail':'Read the captured records and evidence.','basis':'interpretation',
            'source_ids':[two],'parent_id':'','column':1}],
        'edges':[{'from':'intent','to':'design','label':'explained by','basis':'interpretation','source_ids':list(dict.fromkeys([one,two]))}],
        'walkthrough':[{'title':'Start with the intent','body':'Inspect the intended result before interpreting the current design.',
                        'node_ids':['intent']},{'title':'Inspect the design','body':'The sources explain the current state.','node_ids':['design']}],
        'limitations':['This explanation does not establish physical verification.']}


class ProjectMapTests(WebFixture):
    def setUp(self):
        super().setUp();(self.repo/'state/v3.json').write_text('{}');self.workspace=Workspace(self.repo)
        def baseline(s):
            aligned_fixture(s);s['requirements'][0]['status']='accepted'
            create(s,{'key':'capture','title':'Useful capture','purpose':'Produce a useful result.',
                'success_criteria':'Save a real output and its verification.','owner':'Capture owner',
                'goal_ids':['g1'],'requirement_ids':[s['requirements'][0]['id']]})
        self.workspace.mutate('lamp',baseline)
        self.path=self.project/'artifacts/map-evidence.svg';self.path.parent.mkdir(exist_ok=True)
        self.path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"><circle cx="50" cy="50" r="20"/></svg>')
        def evidence(s):
            s.update(artifact_metadata={'artifacts/map-evidence.svg':{'title':'Measured design','summary':'Digital evidence only.','role':'evidence'}})
            s['outcomes']['capture']['references']=[{'kind':'artifact','target':'artifacts/map-evidence.svg','label':'Digital evidence'}]
        self.workspace.mutate('lamp',evidence)

    def runtime(self,provider,**options):
        r=OutcomeRuntime(self.workspace,provider,**options);self.addCleanup(r.close);return r

    def submit(self,r,request='map-one',question='Explain how the project fits together.'):
        return r.guide.submit('lamp',question,kind='project_map',request_id=request)

    def finished(self,identity):
        return self.wait_for(lambda s:any(j['id']==identity and j['status'] in {'complete','failed','cancelled'} for j in s.get('guide_jobs',[])))

    def test_map_while_paused_uses_only_qa_records_and_keeps_snapshot_stable(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(state,job,*args):
            self.assertEqual(job['channel'],'guide');entered.set();release.wait(3)
            return map_result(job['map_snapshot'])
        r=self.runtime(provider);r.pause_project('lamp');before=self.workspace.snapshot('lamp')
        job=self.submit(r);self.assertTrue(entered.wait(2))
        self.assertNotIn('map_snapshot',job)
        capture=self.workspace.snapshot('lamp')['guide_jobs'][0]['map_snapshot']
        self.workspace.mutate('lamp',lambda s:s['outcomes']['capture'].update(exists='A newer live result.'))
        release.set();after=self.finished(job['id']);j=after['guide_jobs'][0]
        self.assertEqual(j['status'],'complete');self.assertEqual(j['map_snapshot'],capture)
        for field in ('jobs','project_control','framework','requirements','decisions','coordination_plan','outcome_outbox','activity'):
            self.assertEqual(before.get(field),after.get(field),field)
        view=maps.detail(after,job['id']);self.assertTrue(view['project_changed'])
        self.assertNotIn('A newer live result.',maps.encode(view['snapshot']))

    def test_same_request_is_idempotent_and_changed_question_is_rejected(self):
        r=self.runtime(lambda state,job,*args:map_result(job['map_snapshot']))
        first=self.submit(r);self.finished(first['id'])
        self.assertEqual(self.submit(r)['id'],first['id'])
        with self.assertRaisesRegex(ValueError,'different question'):self.submit(r,question='Another question')
        self.assertEqual(len(self.workspace.snapshot('lamp')['guide_jobs']),1)

    def test_map_runs_while_execution_slot_is_full_and_shares_only_guide_slot(self):
        working=threading.Event();mapping=threading.Event();release=threading.Event();finish=threading.Event()
        self.addCleanup(release.set);self.addCleanup(finish.set)
        def provider(state,job,*args):
            if job['channel']=='guide':
                mapping.set();finish.wait(3)
                return map_result(job['map_snapshot']) if job.get('trigger')=='project_map' else {'headline':'Answer','answer':'The map is ready.'}
            working.set();release.wait(3);return response(decisions=[])
        r=self.runtime(provider,max_sessions=1,max_project_sessions=1)
        work=r.submit('lamp','owner','Deliver the existing useful result.',outcome_key='capture')
        self.assertTrue(working.wait(2));job=self.submit(r);self.assertTrue(mapping.wait(2))
        self.assertEqual(r.work_pool()['running'][0]['id'],work['id'])
        question=r.submit('lamp','guide','Ordinary Q&A must share this slot.')
        self.assertEqual(question['status'],'queued')
        r.stop_project('lamp');self.assertFalse(r.guide.stops[job['id']].is_set())
        finish.set();release.set();self.finished(job['id']);after=self.finished(question['id'])
        self.assertEqual(next(j for j in after['guide_jobs'] if j['id']==question['id'])['status'],'complete')

    def test_work_producing_map_and_unknown_sources_are_never_applied(self):
        for invalid in ('work','source','recorded-edge','cycle'):
            def provider(state,job,*args):
                result=map_result(job['map_snapshot'])
                if invalid=='work':result['assignments']=[]
                if invalid=='source':result['nodes'][0]['source_ids']=['fabricated']
                if invalid=='recorded-edge':result['edges'][0]['basis']='recorded'
                if invalid=='cycle':result['nodes'][0]['parent_id']='design';result['nodes'][1]['parent_id']='intent'
                return result
            r=self.runtime(provider);before=self.workspace.snapshot('lamp')
            job=self.submit(r,request='invalid-'+invalid);s=self.finished(job['id']);j=next(j for j in s['guide_jobs'] if j['id']==job['id'])
            self.assertEqual(j['status'],'failed');self.assertNotIn('project_map',j)
            for field in ('jobs','requirements','decisions','outcomes'):self.assertEqual(s[field],before[field])

    def test_cancelled_map_cannot_save_late_result(self):
        entered=threading.Event()
        def provider(state,job,emit,stop):entered.set();stop.wait(3);return map_result(job['map_snapshot'])
        r=self.runtime(provider);job=self.submit(r);self.assertTrue(entered.wait(2));r.cancel('lamp',job['id'])
        s=self.finished(job['id']);self.assertEqual(s['guide_jobs'][0]['status'],'cancelled')
        self.assertNotIn('project_map',s['guide_jobs'][0]);self.assertEqual(s['jobs'],[])
        self.assertNotIn('map_snapshot',s['guide_jobs'][0])
        view=maps.detail(s,job['id']);self.assertEqual(view['status'],'cancelled');self.assertIsNone(view['snapshot'])

    def test_successful_update_replaces_the_previous_map_and_payload(self):
        r=self.runtime(lambda state,job,*args:map_result(job['map_snapshot']))
        first=self.submit(r);self.finished(first['id'])
        self.workspace.mutate('lamp',lambda s:s['outcomes']['capture'].update(exists='A later result.'))
        second=self.submit(r,request='map-two');s=self.finished(second['id'])
        self.assertEqual([m['id'] for m in maps.listing(s)],[second['id']])
        old=s['guide_jobs'][0];self.assertEqual(old['map_replaced_by'],second['id'])
        self.assertNotIn('map_snapshot',old);self.assertNotIn('project_map',old)
        self.assertEqual(len([j for j in s['guide_jobs'] if j.get('project_map')]),1)
        with self.assertRaisesRegex(FileNotFoundError,'replaced'):maps.detail(s,first['id'])
        self.assertEqual(self.submit(r)['id'],first['id'],'A lost acknowledgment must not regenerate a replaced map.')

    def test_stopping_an_update_keeps_the_existing_map_and_allows_a_new_update(self):
        entered=threading.Event()
        def provider(state,job,emit,stop):
            if job['map_request_id']=='map-two':entered.set();stop.wait(3)
            return map_result(job['map_snapshot'])
        r=self.runtime(provider);first=self.submit(r);s=self.finished(first['id'])
        original=deepcopy(s['guide_jobs'][0]['project_map'])
        second=self.submit(r,request='map-two');self.assertTrue(entered.wait(2))
        self.assertEqual(maps.listing(self.workspace.snapshot('lamp'))[0]['id'],first['id'])
        r.cancel('lamp',second['id']);s=self.finished(second['id'])
        self.assertEqual(s['guide_jobs'][0]['project_map'],original)
        self.assertNotIn('map_snapshot',s['guide_jobs'][1])
        third=self.submit(r,request='map-three');s=self.finished(third['id'])
        self.assertEqual([j['id'] for j in s['guide_jobs'] if j.get('project_map')],[third['id']])

    def test_failed_update_keeps_existing_map(self):
        def provider(state,job,*args):
            if job['map_request_id']=='map-two':raise ValueError('No valid map response')
            return map_result(job['map_snapshot'])
        r=self.runtime(provider);first=self.submit(r);self.finished(first['id'])
        second=self.submit(r,request='map-two');s=self.finished(second['id'])
        self.assertEqual(s['guide_jobs'][1]['status'],'failed')
        self.assertNotIn('map_snapshot',s['guide_jobs'][1])
        self.assertEqual(maps.listing(s)[0]['id'],first['id'])

    def test_retention_migrates_existing_maps_and_stopped_attempts_idempotently(self):
        snapshot=maps.capture(self.workspace.snapshot('lamp'),self.project,'Explain the project.')
        def seed(s):
            for i,status in enumerate(('complete','complete','cancelled')):
                s.setdefault('guide_jobs',[]).append({'id':str(i),'trigger':'project_map','status':status,
                    'prompt':'Explain the project.','map_snapshot':deepcopy(snapshot),
                    **({'project_map':map_result(snapshot)} if status=='complete' else {})})
        self.workspace.mutate('lamp',seed);s=self.workspace.snapshot('lamp')
        maps.retain_current(s);once=deepcopy(s);maps.retain_current(s)
        self.assertEqual(s,once);self.assertEqual(len([j for j in s['guide_jobs'] if j.get('map_snapshot')]),1)
        self.assertEqual(maps.listing(s)[0]['id'],'1')

    def test_map_snapshots_do_not_leak_into_work_context_or_change_with_file_titles(self):
        r=self.runtime(lambda state,job,*args:map_result(job['map_snapshot']))
        job=self.submit(r,question='PRIVATE_MAP_QUESTION');s=self.finished(job['id'])
        saved=deepcopy(s['guide_jobs'][0]['map_snapshot'])
        self.assertFalse(maps.detail(s,job['id'])['project_changed'],'Guide bookkeeping alone is not project progress.')
        self.workspace.mutate('lamp',lambda state:state['artifact_metadata']['artifacts/map-evidence.svg'].update(title='A newer title'))
        after=self.workspace.snapshot('lamp');self.assertEqual(after['guide_jobs'][0]['map_snapshot'],saved)
        built=build_context(after,{'id':'work','v3':True,'channel':'orchestrator','role':'orchestrator','prompt':'Coordinate current work.'},
            writable_roots=[str(self.project)],local_skills=[],models=[])
        self.assertNotIn('PRIVATE_MAP_QUESTION',built.text)
        for p in (self.project/built.manifest_path).parent.glob('*.json'):self.assertNotIn('PRIVATE_MAP_QUESTION',p.read_text())

    def test_pinned_preview_rejects_changed_file_and_cross_map_source(self):
        r=self.runtime(lambda state,job,*args:map_result(job['map_snapshot']))
        job=self.submit(r);s=self.finished(job['id']);snapshot=s['guide_jobs'][0]['map_snapshot']
        sid=next(k for k,v in snapshot['sources'].items() if v.get('file',{}).get('path')=='artifacts/map-evidence.svg')
        p,body=maps.preview(s,job['id'],sid,self.project);self.assertEqual(body,self.path.read_bytes())
        self.path.write_text('<svg xmlns="http://www.w3.org/2000/svg">changed</svg>')
        with self.assertRaisesRegex(ValueError,'changed'):maps.preview(s,job['id'],sid,self.project)
        self.assertIn(sid,maps.detail(self.workspace.snapshot('lamp'),job['id'])['file_changes'])
        with self.assertRaises(ValueError):maps.preview(s,job['id'],'invented',self.project)

    def test_snapshot_and_schema_are_bounded_and_map_has_no_external_tools(self):
        s=self.workspace.snapshot('lamp')
        for i in range(100):s['requirements'].append({'id':f'long-{i}','text':'Constraint '*2000,'verification':'Check '*2000,'status':'accepted'})
        snap=maps.capture(s,self.project,'Explain the constraints.')
        self.assertLessEqual(len(maps.encode(snap)),maps.SNAPSHOT_LIMIT)
        self.assertGreater(snap['omitted_records'],0)
        self.assertEqual(approved_tools({'channel':'guide','trigger':'project_map'}),{})
        def closed(schema):
            if isinstance(schema,dict):
                if schema.get('type')=='object':self.assertFalse(schema['additionalProperties']);self.assertEqual(set(schema['required']),set(schema['properties']))
                for value in schema.values():closed(value)
            elif isinstance(schema,list):
                for value in schema:closed(value)
        closed(maps.MAP_SCHEMA)
        s['framework']['proposal']={'content':{'scope':'A pending draft'},'reason':'A new proposal'}
        decorated=deepcopy(s);decorated['framework']['proposal']['token']='computed-display-token'
        self.assertEqual(maps.fingerprint(s),maps.fingerprint(decorated))

    def test_recorded_connection_requires_the_exact_captured_relationship(self):
        snapshot=maps.capture(self.workspace.snapshot('lamp'),self.project,'Explain the goal and outcome.')
        result=map_result(snapshot);result['nodes'][0]['source_ids']=['goal:g1'];result['nodes'][1]['source_ids']=['outcome:capture']
        result['edges'][0].update(label='advanced by',basis='recorded',source_ids=['goal:g1','outcome:capture'])
        self.assertEqual(maps.validate(result,snapshot)['edges'][0]['basis'],'recorded')

    def test_captured_file_excerpt_stays_fixed_and_large_evidence_selection_is_bounded(self):
        s=self.workspace.snapshot('lamp');refs=[]
        for i in range(35):
            path=f'artifacts/report-{i:02d}.md';(self.project/path).write_text('CAPTURED_REPORT '+str(i)+'\n'+'Actual saved explanation. '*80)
            s['artifact_metadata'][path]={'title':'A saved report '+str(i),'summary':'Evidence and limits. '*100,'role':'evidence'}
            if i<28:refs.append({'kind':'artifact','target':path,'label':'Saved report '+str(i)})
        s['outcomes']['capture']['references']=refs
        snapshot=maps.bind_files(maps.capture(s,self.project,'Explain the saved reports and current result.'),self.project)
        self.assertLessEqual(len(maps.encode(snapshot)),maps.SNAPSHOT_LIMIT)
        excerpts=[source for source in snapshot['sources'].values() if source['record'].get('file_excerpt')]
        self.assertTrue(excerpts)
        source=excerpts[0];captured=source['record']['file_excerpt']
        (self.project/source['file']['path']).write_text('A later file version.')
        self.assertEqual(source['record']['file_excerpt'],captured)

    def test_native_map_turn_is_readonly_and_sends_only_the_frozen_snapshot(self):
        client=legacy.AgentAccessTests.fake_client(self)
        state=self.workspace.snapshot('lamp');snapshot=maps.capture(state,self.project,'Explain captured progress.')
        job={'id':'native-map','channel':'guide','trigger':'project_map','prompt':snapshot['question'],'map_snapshot':snapshot}
        client.messages=iter([{'method':'item/completed','params':{'item':{'type':'agentMessage','text':json.dumps(map_result(snapshot))}}},
                              {'method':'turn/completed','params':{'turn':{'status':'completed'}}}])
        state['outcomes']['capture']['exists']='NEWER_LIVE_FACT'
        with patch('fab_sync.web.isolation.effective_integration_inventory',return_value={'mcp_servers':[],'plugins':[],'apps':[],'plugin_mcp_servers':[]}):
            result=CodexProvider(self.repo)._turn(client,state,job,lambda *a:None,threading.Event())
        calls=dict(client.calls);self.assertEqual(result['title'],'How the project fits together')
        self.assertEqual(calls['thread/start']['sandbox'],'read-only')
        self.assertFalse(calls['thread/start']['config']['agents.enabled'])
        self.assertEqual(calls['turn/start']['outputSchema'],maps.MAP_SCHEMA)
        self.assertNotIn('NEWER_LIVE_FACT',calls['turn/start']['input'][0]['text'])
        self.assertNotIn('command/exec',calls)

    def test_map_carries_scoped_corrections_and_checks_their_file_versions(self):
        corrected=self.project/'artifacts/corrected.md';corrected.write_text('A corrected digital inference.')
        self.workspace.action('lamp','artifact-metadata',{'path':'artifacts/corrected.md','title':'Corrected inference',
            'relationships':[{'kind':'artifact','target':'artifacts/map-evidence.svg','label':'Original evidence',
                'relation':'supersedes','scope':'Only the dimensional inference','reason':'A later calculation corrects it.',
                'whole_artifact':False}]})
        def capture():return maps.bind_files(maps.capture(self.workspace.snapshot('lamp'),self.project,'Explain the current result and evidence.'),self.project)
        snapshot=capture();old=next(s for s in snapshot['sources'].values() if s.get('file',{}).get('path')=='artifacts/map-evidence.svg')
        self.assertTrue(old['record']['incoming_corrections'][0]['applies_to_captured_files'])
        self.assertTrue(any(r['label']=='corrects' for r in snapshot['recorded_relations']))
        corrected.write_text('A changed replacement requires reassessment.')
        snapshot=capture();old=next(s for s in snapshot['sources'].values() if s.get('file',{}).get('path')=='artifacts/map-evidence.svg')
        self.assertFalse(old['record']['incoming_corrections'][0]['applies_to_captured_files'])
        self.assertFalse(any(r['label']=='corrects' for r in snapshot['recorded_relations']))

    def test_api_roundtrip_auth_preview_and_static_assets(self):
        r=self.runtime(lambda state,job,*args:map_result(job['map_snapshot']))
        server=WebServer(('127.0.0.1',0),self.workspace,r)
        threading.Thread(target=server.serve_forever,daemon=True).start();self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        base='http://127.0.0.1:'+str(server.server_address[1]);body=json.dumps({'question':'Explain the design.','request_id':'http-map'}).encode()
        with self.assertRaises(HTTPError) as denied:urlopen(Request(base+'/api/projects/lamp/project-maps',data=body,headers={'Content-Type':'application/json'}))
        self.assertEqual(denied.exception.code,403)
        with urlopen(Request(base+'/api/projects/lamp/project-maps',data=body,headers={'Content-Type':'application/json','X-FabSync-Token':server.token})) as result:job=json.load(result)['job']
        self.finished(job['id'])
        with urlopen(base+'/api/projects/lamp/project-maps/'+job['id']) as result:view=json.load(result)
        self.assertEqual(view['map']['title'],'How the project fits together')
        with urlopen(base+'/api/projects/lamp/project-maps') as result:self.assertEqual(json.load(result)['maps'][0]['id'],job['id'])
        with self.assertRaises(HTTPError):urlopen(base+'/api/projects/lamp/project-maps/not-this-project')
        for path in ('project_maps.js','project_maps.css'):
            with urlopen(base+'/'+path) as result:self.assertEqual(result.status,200)
