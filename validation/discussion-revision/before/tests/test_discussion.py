"""Discussion cannot mutate execution; explicit, retry-safe reports can enter intake."""
from pathlib import Path
import json
import sqlite3
import threading
import time
from urllib.request import Request,urlopen
from urllib.error import HTTPError

from test_web import WebFixture
from framework_fixture import aligned_fixture
from fab_sync.web.discussion import DiscussionRuntime,REPORT_FIELDS
from fab_sync.web.server import WebServer
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web.isolation import approved_tools,capability_overrides


def answer(value='Discussion only',invites=None):
    return {'headline':'Explore the tradeoffs','answer':value,'source_ids':[],'invite_owners':invites or []}


def report():return {k:('Discussion report' if k=='title' else 'A tentative idea.' if k=='suggestions' else '') for k in REPORT_FIELDS}


class DiscussionTests(WebFixture):
    def setUp(self):
        super().setUp();self.workspace.mutate('lamp',aligned_fixture);self.deliveries=[]

    def runtime(self,provider):
        def intake(slug,payload):
            self.deliveries.append(payload);return {'id':payload['submission_id'],'task_id':'intake-task','status':'held'}
        runtime=DiscussionRuntime(self.workspace,provider,intake);self.addCleanup(runtime.close);return runtime

    def create(self,runtime,title='Explore this idea'):
        return runtime.create('lamp',{'request_id':title,'title':title})['id']

    def wait_discussion(self,runtime,identity,predicate=lambda r:all(x['status'] in {'complete','failed','cancelled','interrupted'} for x in r['rounds'])):
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            row=runtime.get('lamp',identity)
            if predicate(row):return row
            time.sleep(.01)
        self.fail('Discussion did not settle: '+str(row))

    def raw(self):
        with sqlite3.connect(self.project/'artifacts/webui/workspace.sqlite3') as db:return db.execute('SELECT body FROM workspace WHERE id=1').fetchone()[0]

    def owners(self):
        for key in ('capture','structure'):
            self.workspace.action('lamp','outcome.create',{'key':key,'title':key,'owner':key+' owner','purpose':'Provide expertise.',
                'success_criteria':'Useful checked output.','goal_ids':['g1'],'requirement_ids':['R1']})

    def test_discussion_is_private_and_starts_with_only_the_orchestrator_even_when_paused(self):
        self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause'}))
        before=self.raw();calls=[]
        def provider(s,j,emit,stop):
            calls.append(j);self.assertNotIn('session_id',j)
            self.assertEqual(j['participant'],'orchestrator');return answer('We could reconsider the geometry; this is provisional.')
        runtime=self.runtime(provider);identity=self.create(runtime)
        runtime.submit('lamp',identity,{'request_id':'one','message':'What if we redesigned it? Do it here.'})
        row=self.wait_discussion(runtime,identity)
        self.assertEqual(len(calls),1);self.assertEqual(row['participants'],{'orchestrator':'Orchestrator'})
        self.assertEqual(self.raw(),before);self.assertEqual(self.deliveries,[])
        self.assertFalse(any('discussion' in p.name for p in self.project.rglob('*')))

    def test_owners_join_in_parallel_then_the_host_synthesizes_in_the_same_discussion(self):
        self.owners();entered={k:threading.Event() for k in ('capture','structure')};release=threading.Event();calls=[]
        self.addCleanup(release.set)
        def provider(s,j,emit,stop):
            calls.append((j['phase'],j['participant'],j['discussion_context']))
            if j['phase']=='host':return answer('Let us get the relevant expertise.',[{'owner_key':k,'question':'Discuss this tradeoff.'} for k in entered])
            if j['phase']=='owner':entered[j['participant']].set();release.wait(3);return answer(j['participant']+' insight')
            self.assertIn('capture insight',json.dumps(j['discussion_context']))
            self.assertIn('structure insight',json.dumps(j['discussion_context']));return answer('Integrated discussion, with uncertainties retained.')
        runtime=self.runtime(provider);identity=self.create(runtime);before=self.raw()
        runtime.submit('lamp',identity,{'request_id':'owners','message':'Compare the mechanical and capture implications.'})
        self.assertTrue(all(event.wait(2) for event in entered.values()))
        self.assertEqual(runtime.pool_view()['running'],2);release.set()
        row=self.wait_discussion(runtime,identity)
        self.assertEqual([x[0] for x in calls].count('host'),1);self.assertEqual(calls[-1][0],'synthesis')
        self.assertEqual(len(row['messages']),5);self.assertEqual(self.raw(),before)

    def test_queue_order_future_messages_do_not_leak_and_cancel_frees_capacity(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set);calls=[]
        def provider(s,j,emit,stop):
            calls.append((j['prompt'],json.dumps(j['discussion_context'])))
            if len(calls)==1:entered.set();release.wait(3)
            return answer('Reply to '+j['prompt'])
        runtime=self.runtime(provider);identity=self.create(runtime)
        runtime.submit('lamp',identity,{'request_id':'first','message':'FIRST'})
        self.assertTrue(entered.wait(2))
        cancelled=runtime.submit('lamp',identity,{'request_id':'second','message':'CANCELLED'})
        runtime.submit('lamp',identity,{'request_id':'third','message':'THIRD'})
        runtime.cancel('lamp',identity,{'round_id':cancelled['round_id']});release.set()
        self.wait_discussion(runtime,identity)
        self.assertEqual([x[0] for x in calls],['FIRST','THIRD'])
        self.assertNotIn('THIRD',calls[0][1]);self.assertIn('Reply to FIRST',calls[1][1])

    def test_three_reserved_discussion_slots_do_not_consume_execution_or_guide_slots(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,emit,stop):entered.set();release.wait(3);return answer()
        runtime=V3Runtime(self.workspace,provider,max_sessions=1,max_project_sessions=1);self.addCleanup(runtime.close)
        ids=[self.create(runtime.discussion,'Thread '+str(i)) for i in range(4)]
        for i,identity in enumerate(ids):runtime.discussion.submit('lamp',identity,{'request_id':'m','message':'Explore '+str(i)})
        deadline=time.monotonic()+3
        while time.monotonic()<deadline and runtime.discussion.pool_view()['running']<3:time.sleep(.01)
        self.assertEqual(runtime.discussion.pool_view()['running'],3)
        self.assertEqual(runtime.discussion.pool_view()['queued'],1)
        self.assertEqual(runtime.work_pool()['running'],[]);self.assertEqual(runtime.max_sessions,1)
        self.assertIsNot(runtime.pool,runtime.discussion.pool);self.assertIsNot(runtime.guide.pool,runtime.discussion.pool)
        release.set()
        for identity in ids:self.wait_discussion(runtime.discussion,identity)

    def test_project_actions_are_rejected_and_read_only_catalog_excludes_status_and_modeling(self):
        runtime=self.runtime(lambda *args:{**answer(),'actions':[{'kind':'assign'}]});identity=self.create(runtime);before=self.raw()
        runtime.submit('lamp',identity,{'request_id':'bad','message':'Make changes'})
        row=self.wait_discussion(runtime,identity);self.assertEqual(row['jobs'][0]['status'],'failed');self.assertEqual(self.raw(),before)
        allowed=approved_tools({'channel':'discussion','v3':True,'outcome_key':'capture','phase':'owner'})
        self.assertEqual(allowed['fabsync_web'],('open_url',));self.assertNotIn('fabsync_blender',allowed)
        self.assertEqual(approved_tools({'channel':'discussion','phase':'report'}),{})
        config=capability_overrides(allowed,capability_context={'knowledge_root':str(self.repo)})
        self.assertEqual(config['mcp_servers.fabsync_web.enabled_tools'],['open_url'])

    def test_draft_edit_export_and_exactly_once_explicit_delivery_with_lost_ack(self):
        runtime=self.runtime(lambda s,j,*args:report() if j['phase']=='report' else answer())
        identity=self.create(runtime);before=self.raw()
        message={'request_id':'m','message':'Perhaps choose a different fastener.'}
        first=runtime.submit('lamp',identity,message);self.assertEqual(runtime.submit('lamp',identity,message),first)
        self.wait_discussion(runtime,identity)
        runtime.submit('lamp',identity,{'request_id':'draft'},kind='report')
        row=self.wait_discussion(runtime,identity);self.assertEqual(self.raw(),before);self.assertEqual(self.deliveries,[])
        draft=row['reports'][-1];self.assertEqual(draft['report']['requested_changes'],'')
        updated={**draft['report'],'title':'<script>escaped</script>','preferences':'Prefer easier maintenance.'}
        data={'request_id':'edit','expected_version':draft['version'],'report':updated}
        saved=runtime.save_report('lamp',identity,data);self.assertEqual(runtime.save_report('lamp',identity,data),saved)
        self.assertIn(b'&lt;script&gt;',runtime.export('lamp',identity,saved['version']))
        with self.assertRaises(ValueError):runtime.send_report('lamp',identity,{'request_id':'stale','expected_version':1})
        delivered={}
        def flaky(slug,payload):
            if payload['submission_id'] not in delivered:
                delivered[payload['submission_id']]=payload;raise OSError('Lost acknowledgment after saved intake.')
            return {'task_id':'one-delivery','status':'held'}
        runtime.intake=flaky;send={'request_id':'send','expected_version':saved['version']}
        with self.assertRaises(OSError):runtime.send_report('lamp',identity,send)
        result=runtime.send_report('lamp',identity,send)
        self.assertEqual(runtime.send_report('lamp',identity,send),result);self.assertEqual(len(delivered),1)
        self.assertIn('Suggestions remain advice',next(iter(delivered.values()))['message'])
        self.assertEqual(len(next(iter(delivered.values()))['attachments']),1)
        self.assertEqual(len(self.workspace.snapshot('lamp')['documents']),1)
        self.assertEqual(self.workspace.snapshot('lamp')['jobs'],[])

    def test_restart_interrupts_only_discussion_records_and_owner_failure_is_visible_to_host(self):
        self.owners();seen=[]
        def provider(s,j,*args):
            if j['phase']=='host':return answer(invites=[{'owner_key':'capture','question':'Explain this.'}])
            if j['phase']=='owner':raise ValueError('Synthetic unavailable owner')
            seen.extend(j['discussion_context']['participant_reply_failures']);return answer('Owner reply unavailable; uncertainty remains.')
        runtime=self.runtime(provider);identity=self.create(runtime)
        runtime.submit('lamp',identity,{'request_id':'one','message':'Explore this'})
        self.wait_discussion(runtime,identity);self.assertEqual(seen[0]['status'],'failed')
        runtime.store.mutate(runtime.project('lamp'),identity,lambda r:r['jobs'].append({'id':'orphan','status':'running'}))
        before=self.raw();runtime.recover();self.assertEqual(runtime.get('lamp',identity)['jobs'][-1]['status'],'interrupted');self.assertEqual(self.raw(),before)

    def test_public_reader_previews_survive_private_temporary_context_cleanup(self):
        import base64
        png=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
        def provider(s,j,emit,stop):
            if j['phase']=='report':
                value=report();value['evidence']=j['discussion_context']['discussion_evidence'][0]['sources'][0]['id'];return value
            root=Path(j['writable_directory'])/'web/fixture';root.mkdir(parents=True)
            (root/'view-1.png').write_bytes(png)
            record={'url':'https://example.org/drawing.png','title':'Published drawing','visuals':[{'image_path':str(root/'view-1.png')}],'retrieved_at':'2026-11-03T20:00:00+00:00'}
            (root/'source.json').write_text(json.dumps(record))
            emit('activity',{'title':'Isolated capability completed','detail':json.dumps({'server':'fabsync_web','tool':'open_url','evidence_path':str(root/'source.json')})})
            return answer('The published drawing is visible.')
        runtime=self.runtime(provider);identity=self.create(runtime);before=self.raw()
        runtime.submit('lamp',identity,{'request_id':'web','message':'Inspect the public drawing.'})
        row=self.wait_discussion(runtime,identity);m=row['messages'][-1]
        self.assertEqual(m['sources'][0]['kind'],'web')
        data,mime=runtime.source('lamp',identity,m['job_id'],m['sources'][0]['id'])
        self.assertEqual(data,png);self.assertEqual(mime,'image/png');self.assertEqual(self.raw(),before)
        runtime.submit('lamp',identity,{'request_id':'report'},kind='report');row=self.wait_discussion(runtime,identity)
        self.assertEqual(len(row['reports'][-1]['source_refs']),1);self.assertEqual(self.raw(),before)
        runtime.send_report('lamp',identity,{'request_id':'send','expected_version':1})
        state=self.workspace.snapshot('lamp');self.assertEqual(len(state['documents']),2)
        self.assertEqual(len(self.deliveries[0]['attachments']),2)
        image=next(d for d in state['documents'].values() if d['versions'][-1]['filename'].endswith('.png'))
        self.assertEqual((self.project/image['versions'][-1]['path']).read_bytes(),png)

    def test_http_guard_project_binding_and_private_image_source(self):
        runtime=V3Runtime(self.workspace,lambda *args:answer());self.addCleanup(runtime.close)
        server=WebServer(('127.0.0.1',0),self.workspace,runtime);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown);url='http://127.0.0.1:'+str(server.server_address[1])
        def request(path,data=None,auth=True):
            return urlopen(Request(url+path,data=json.dumps(data).encode() if data is not None else None,
                headers={'Content-Type':'application/json',**({'X-FabSync-Token':server.token} if auth else {})}),timeout=3)
        with self.assertRaises(HTTPError) as error:request('/api/projects/lamp/discussions',{'request_id':'one','title':'Ideas'},False)
        self.assertEqual(error.exception.code,403)
        with request('/api/projects/lamp/discussions',{'request_id':'one','title':'Ideas'}) as response:identity=json.load(response)['id']
        self.workspace.create('other','Separate synthetic project.')
        with self.assertRaises(HTTPError) as error:request('/api/projects/other/discussions/'+identity)
        self.assertEqual(error.exception.code,404)
        with request('/api/projects/lamp/discussions/'+identity+'/messages',{'request_id':'m','message':'Question'}) as response:self.assertEqual(response.status,202)
        row=self.wait_discussion(runtime.discussion,identity);self.assertEqual(row['messages'][-1]['text'],'Discussion only')
