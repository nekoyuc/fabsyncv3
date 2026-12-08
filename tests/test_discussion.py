"""Discussion cannot mutate execution; explicit, retry-safe reports can enter intake."""
from hashlib import sha256
from pathlib import Path
import base64
import json
import sqlite3
import threading
import time
from unittest.mock import patch
from urllib.request import Request,urlopen
from urllib.error import HTTPError

from test_web import WebFixture
from framework_fixture import aligned_fixture
from fab_sync.web.discussion import DiscussionRuntime,REPORT_FIELDS,answer_schema
from fab_sync.web.project_intake import message as validate_intake_message
from fab_sync.web.server import WebServer
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web.isolation import approved_tools,capability_overrides


def answer(value='Discussion only',invites=None):
    return {'headline':'Explore the tradeoffs','answer':value,'source_ids':[],'invite_owners':invites or []}


def report():return {k:('Discussion report' if k=='title' else 'A tentative idea.' if k=='suggestions' else '') for k in REPORT_FIELDS}


def attachment(filename, body):
    return {'filename':filename,'content_base64':base64.b64encode(body).decode('ascii')}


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

    def test_documents_stay_private_until_the_exact_selected_original_is_sent(self):
        self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause'}))
        before=self.raw()
        original=b'Dimension is 47 mm.\n'
        def provider(s,j,*args):
            context=j['discussion_context']
            sources=context['project_snapshot']['sources']
            source=next(d for d in sources.values() if d.get('target')=='inspection.txt')
            sid=source['id']
            self.assertEqual(source['file']['sha256'],sha256(original).hexdigest())
            self.assertIn('Dimension is 47 mm.',source['record']['excerpt'])
            self.assertIn('Dimension is 47 mm.',Path(context['attached_document_text'][sid]).read_text())
            if j['phase']=='report':return {**report(),'evidence':sid}
            return {**answer('The attached dimension is 47 mm.'),'source_ids':[sid]}
        runtime=self.runtime(provider);identity=self.create(runtime)
        payload={'request_id':'attach','message':'','attachments':[
            attachment('inspection.txt',original),attachment('private-note.md',b'Unselected client note.')]}
        receipt=runtime.submit('lamp',identity,payload)
        self.assertEqual(runtime.submit('lamp',identity,payload),receipt)
        altered={**payload,'attachments':[attachment('inspection.txt',b'Different bytes')]}
        with self.assertRaisesRegex(ValueError,'different discussion content'):
            runtime.submit('lamp',identity,altered)
        row=self.wait_discussion(runtime,identity);self.assertEqual(row['rounds'][0]['status'],'complete')
        self.assertEqual(len(row['messages']),2)
        record=row['messages'][0]['attachments'][0]
        metadata,download=runtime.download_attachment('lamp',identity,record['id'])
        self.assertEqual(metadata,record);self.assertEqual(download,original)
        self.assertEqual(row['messages'][1]['sources'][0]['attachment_id'],record['id'])
        other=self.create(runtime,'Separate topic')
        with self.assertRaises(FileNotFoundError):runtime.download_attachment('lamp',other,record['id'])

        runtime.submit('lamp',identity,{'request_id':'draft'},kind='report')
        row=self.wait_discussion(runtime,identity)
        self.assertEqual([ref['attachment_id'] for ref in row['reports'][0]['source_refs']],[record['id']])
        self.assertEqual(self.raw(),before);self.assertEqual(self.deliveries,[])
        send={'request_id':'send','expected_version':1}
        accepted=runtime.send_report('lamp',identity,send)
        self.assertEqual(runtime.send_report('lamp',identity,send),accepted)
        self.assertEqual(len(self.deliveries),1);self.assertEqual(len(self.deliveries[0]['attachments']),2)
        documents=self.workspace.snapshot('lamp')['documents']
        versions={v['filename']:v for d in documents.values() for v in d['versions']}
        self.assertEqual(set(versions),{'discussion-report.html','inspection.txt'})
        self.assertEqual((self.project/versions['inspection.txt']['path']).read_bytes(),original)
        self.assertEqual(self.workspace.snapshot('lamp')['project_control']['last_action'],'pause')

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

    def test_invited_owners_get_round_attachments_without_future_queued_bytes(self):
        self.owners()
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        seen=[]
        def provider(s,j,*args):
            context=j['discussion_context']
            docs={source['target']:source['record']['excerpt']
                  for source in context['project_snapshot']['sources'].values() if source.get('attachment_id')}
            originals=json.loads(Path(context['attachment_index_path']).read_text())
            self.assertEqual({entry['filename']:Path(entry['path']).read_text() for entry in originals.values()},docs)
            seen.append((j['round'],j['phase'],docs))
            if j['round']==1 and j['phase']=='host':
                entered.set();release.wait(3)
                return answer(invites=[{'owner_key':'capture','question':'Check the attached observation.'}])
            return answer()
        runtime=self.runtime(provider);identity=self.create(runtime)
        runtime.submit('lamp',identity,{'request_id':'first','message':'FIRST',
            'attachments':[attachment('first.txt',b'FIRST PRIVATE CONTENT')]})
        self.assertTrue(entered.wait(2))
        runtime.submit('lamp',identity,{'request_id':'second','message':'SECOND',
            'attachments':[attachment('next.txt',b'FUTURE PRIVATE CONTENT')]})
        release.set();row=self.wait_discussion(runtime,identity)
        self.assertEqual([r['status'] for r in row['rounds']],['complete','complete'])
        first=[(phase,docs) for number,phase,docs in seen if number==1]
        self.assertEqual([phase for phase,_ in first],['host','owner','synthesis'])
        for _,docs in first:self.assertEqual(docs,{'first.txt':'FIRST PRIVATE CONTENT'})
        self.assertEqual(seen[-1][2]['next.txt'],'FUTURE PRIVATE CONTENT')

    def test_original_pdf_available_when_preview_fails_and_later_rounds_can_retry(self):
        # Simulate a renderer failure independently of successful upload admission.
        pdf=b'%PDF-1.7\nOriginal bytes for the failed-preview test.'
        previous=b'Older original remains readable.'
        observed=[]
        def provider(state,job,*args):
            context=job['discussion_context']
            index=json.loads(Path(context['attachment_index_path']).read_text())
            original=next(value for value in index.values() if value['mime']=='application/pdf')
            self.assertEqual(Path(original['path']).read_bytes(),pdf)
            self.assertEqual(context['attached_documents'][original['source_id']],original['path'])
            self.assertEqual(Path(context['project_path']),self.project)
            self.assertNotEqual(Path(original['path']).parent,Path(job['writable_directory']))
            self.assertEqual(Path(next(value['path'] for value in index.values()
                if value['filename']=='older.txt')).read_bytes(),previous)
            observed.append(context['project_snapshot']['sources'][original['source_id']]['record'])
            return answer()
        runtime=self.runtime(provider);identity=self.create(runtime)
        missing={'text':'','visuals':[],'coverage':'Original available for download.','warning':'Preview failed.'}
        recovered={'text':'Recovered PDF text.','visuals':[],'coverage':'One page.'}
        previews=iter((missing,recovered))
        from fab_sync.web.discussion_files import inspect_upload
        def inspect(filename,body):
            return dict(next(previews)) if filename.endswith('.pdf') else inspect_upload(filename,body)
        with patch('fab_sync.web.discussion.inspect_upload',side_effect=inspect):
            runtime.submit('lamp',identity,{'request_id':'first','message':'Read both files',
                'attachments':[attachment('older.txt',previous),attachment('drawing.pdf',pdf)]})
            self.assertEqual(self.wait_discussion(runtime,identity)['rounds'][0]['status'],'complete')
            with runtime.store.connect() as db:
                # An existing installation may already have saved a failed preview.
                db.execute('UPDATE documents SET inspection=? WHERE sha256=?',
                           (json.dumps({**missing,'mime':'application/pdf'}),sha256(pdf).hexdigest()))
            runtime.submit('lamp',identity,{'request_id':'second','message':'Read drawing.pdf again'})
            self.assertEqual(self.wait_discussion(runtime,identity)['rounds'][1]['status'],'complete')
        self.assertEqual(observed[0]['warning'],'Preview failed.')
        self.assertEqual(observed[1]['excerpt'],'Recovered PDF text.')
        with runtime.store.connect() as db:
            self.assertEqual(json.loads(db.execute('SELECT inspection FROM documents WHERE sha256=?',
                (sha256(pdf).hexdigest(),)).fetchone()[0])['text'],'Recovered PDF text.')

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

    def test_discussion_answer_schema_limits_citations_to_supplied_source_ids(self):
        context = {
            'project_snapshot': {'sources': {'current:outcome:structure': {}}},
            'discussion_evidence': [{'sources': [{}, {'id': 'earlier:web:fixture'}]}],
        }
        citations = answer_schema(True, context)['properties']['source_ids']
        self.assertEqual(citations['items']['enum'], ['current:outcome:structure', 'earlier:web:fixture'])
        self.assertEqual(citations['maxItems'], 8)
        empty = {'project_snapshot': {'sources': {}}, 'discussion_evidence': []}
        self.assertEqual(answer_schema(True, empty)['properties']['source_ids']['maxItems'], 0)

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

    def test_report_larger_than_old_cutoff_saves_as_draft_and_fits_intake(self):
        long_report = {**report(), 'evidence': 'Evidence for discussion. ' * 450 + 'Final evidence entry.'}
        runtime = self.runtime(lambda s,j,*args:long_report if j['phase']=='report' else answer())
        identity = self.create(runtime)
        runtime.submit('lamp',identity,{'request_id':'talk','message':'Explore this proposal.'})
        self.wait_discussion(runtime,identity)
        runtime.submit('lamp',identity,{'request_id':'draft'},kind='report')
        row = self.wait_discussion(runtime,identity)
        self.assertGreater(len(long_report['evidence']), 10500)
        self.assertEqual(row['reports'][0]['report'], long_report)
        self.assertEqual(row['reports'][0]['status'], 'draft')
        self.assertEqual(self.deliveries, [])
        runtime.send_report('lamp',identity,{'request_id':'send','expected_version':1})
        _, body = validate_intake_message(self.deliveries[0])
        self.assertIn(long_report['evidence'], body)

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

    def test_explicit_revision_uses_saved_draft_and_instructions_without_conversational_editing(self):
        seen=[]
        def provider(s,j,*args):
            if j['phase']!='report':return answer('Proposed wording is unsaved. Choose Revise draft to apply it.')
            if j.get('report_operation')!='revise':return report()
            c=j['discussion_context'];seen.append(c)
            self.assertEqual(approved_tools(j),{})
            value=dict(c['current_report']['report']);value['summary']=c['report_request']['instructions'] or 'Refreshed from discussion.';return value
        runtime=self.runtime(provider);identity=self.create(runtime);before=self.raw()
        runtime.submit('lamp',identity,{'request_id':'talk','message':'Explore alternatives.'});self.wait_discussion(runtime,identity)
        runtime.submit('lamp',identity,{'request_id':'draft'},kind='report');row=self.wait_discussion(runtime,identity)
        original=json.dumps(row['reports'][0],sort_keys=True)
        runtime.submit('lamp',identity,{'request_id':'chat-edit','message':'Please revise the report here.'});row=self.wait_discussion(runtime,identity)
        self.assertEqual(len(row['reports']),1)
        data={'request_id':'revise','expected_version':1,'instructions':'Include the reasoning for cheap iterative prints.'}
        receipt=runtime.submit('lamp',identity,data,kind='revision');row=self.wait_discussion(runtime,identity)
        self.assertEqual(runtime.submit('lamp',identity,data,kind='revision'),receipt)
        self.assertEqual(json.dumps(row['reports'][0],sort_keys=True),original)
        latest=row['reports'][-1];self.assertEqual(latest['version'],2);self.assertEqual(latest['based_on_version'],1)
        self.assertEqual(latest['report']['summary'],data['instructions']);self.assertEqual(latest['report']['suggestions'],report()['suggestions'])
        self.assertEqual(latest['status'],'draft');self.assertEqual(len(row['messages']),4)
        self.assertEqual(seen[0]['current_report']['version'],1);self.assertEqual(seen[0]['report_request']['operation'],'revise')
        runtime.submit('lamp',identity,{'request_id':'refresh','expected_version':2},kind='revision');row=self.wait_discussion(runtime,identity)
        self.assertEqual(row['reports'][-1]['report']['summary'],'Refreshed from discussion.')
        self.assertEqual(self.raw(),before);self.assertEqual(self.deliveries,[])

    def test_revision_conflict_preserves_manual_edit_and_proposed_revision(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,*args):
            if j['phase']!='report':return answer()
            if j.get('report_operation')!='revise':return report()
            entered.set();release.wait(3)
            value=dict(j['discussion_context']['current_report']['report']);value['summary']='Agent proposal';return value
        runtime=self.runtime(provider);identity=self.create(runtime)
        runtime.submit('lamp',identity,{'request_id':'talk','message':'Explore'});self.wait_discussion(runtime,identity)
        runtime.submit('lamp',identity,{'request_id':'draft'},kind='report');self.wait_discussion(runtime,identity)
        runtime.submit('lamp',identity,{'request_id':'revise','expected_version':1,'instructions':'Add reasoning'},kind='revision')
        self.assertTrue(entered.wait(2))
        manual={**report(),'summary':'Client manual edit'}
        runtime.save_report('lamp',identity,{'request_id':'manual','expected_version':1,'report':manual})
        release.set();row=self.wait_discussion(runtime,identity)
        self.assertEqual(len(row['reports']),2);self.assertEqual(row['reports'][-1]['report'],manual)
        job=row['jobs'][-1];self.assertEqual(job['status'],'failed')
        self.assertEqual(job['proposed_report_revision']['report']['summary'],'Agent proposal')
        self.assertEqual(job['proposed_report_revision']['base_version'],1)
        self.assertEqual(self.deliveries,[])

    def test_revising_a_sent_report_creates_a_private_draft_without_reusing_delivery_metadata(self):
        def provider(s,j,*args):
            if j['phase']!='report':return answer()
            if j.get('report_operation')!='revise':return report()
            value=dict(j['discussion_context']['current_report']['report']);value['summary']='Later draft only';return value
        runtime=self.runtime(provider);identity=self.create(runtime)
        runtime.submit('lamp',identity,{'request_id':'talk','message':'Explore'});self.wait_discussion(runtime,identity)
        runtime.submit('lamp',identity,{'request_id':'draft'},kind='report');self.wait_discussion(runtime,identity)
        runtime.send_report('lamp',identity,{'request_id':'send','expected_version':1});before=self.raw()
        runtime.submit('lamp',identity,{'request_id':'revise','expected_version':1},kind='revision');row=self.wait_discussion(runtime,identity)
        self.assertEqual(row['reports'][0]['status'],'sent');self.assertIn('receipt',row['reports'][0])
        self.assertEqual(row['reports'][1]['status'],'draft')
        self.assertFalse({'receipt','sent_at','handoff_attachments'}&set(row['reports'][1]))
        self.assertEqual(len(self.deliveries),1);self.assertEqual(self.raw(),before)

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

    def test_http_guard_project_binding_and_private_attachment_download(self):
        runtime=V3Runtime(self.workspace,lambda s,j,*args:report() if j['phase']=='report' else answer());self.addCleanup(runtime.close)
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
        base='/api/projects/lamp/discussions/'+identity
        body=b'Large attachment line.\n'*7000
        with request(base+'/messages',{'request_id':'m','message':'Question',
                'attachments':[attachment('Workshop evidence.md',body)]}) as response:self.assertEqual(response.status,202)
        row=self.wait_discussion(runtime.discussion,identity);self.assertEqual(row['messages'][-1]['text'],'Discussion only')
        attached=row['messages'][0]['attachments'][0]
        download='/attachments/'+attached['id']
        with request(base+download) as response:
            self.assertEqual(response.read(),body)
            self.assertEqual(response.headers.get_content_type(),'text/markdown')
            self.assertIn('Workshop%20evidence.md',response.headers['Content-Disposition'])
        other=self.create(runtime.discussion,'Separate topic')
        with self.assertRaises(HTTPError) as error:request('/api/projects/lamp/discussions/'+other+download)
        self.assertEqual(error.exception.code,404)
        with request('/api/projects/lamp/discussions/'+identity+'/reports/draft',{'request_id':'draft'}) as response:self.assertEqual(response.status,202)
        self.wait_discussion(runtime.discussion,identity)
        with request('/api/projects/lamp/discussions/'+identity+'/reports/revise',{'request_id':'revise','expected_version':1,'instructions':''}) as response:self.assertEqual(response.status,202)
        row=self.wait_discussion(runtime.discussion,identity);self.assertEqual(row['reports'][-1]['version'],2)
