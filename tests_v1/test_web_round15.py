import base64
import copy
from concurrent.futures import ThreadPoolExecutor
import json
import threading
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from test_web import WebFixture, response
from fab_sync.web.documents import save, detail, attach_existing, context_records, resolve
from fab_sync.web.server import WebServer


class ProjectDocumentTests(WebFixture):
    def upload(self, **changes):
        return {'request_id':'upload-1','operation':'upload','title':'Camera invoice','summary':'Human purchase record',
                'filename':'invoice.pdf','content_base64':base64.b64encode(b'%PDF-1.4 original invoice').decode(),
                'subjects':['Camera evaluation'],'objects':[],'questions':[],'part_ids':[],**changes}

    def test_upload_retry_same_filename_unique_records_and_workflow_preserved(self):
        before=self.workspace.snapshot('lamp')
        first=save(self.workspace,'lamp',self.upload())
        self.assertEqual(first,save(self.workspace,'lamp',self.upload()))
        second=save(self.workspace,'lamp',self.upload(request_id='upload-2'))
        self.assertNotEqual(first['id'],second['id'])
        current=self.workspace.snapshot('lamp')
        self.assertEqual(len(current['documents']),2)
        for k in ['jobs','requirements','decisions','parts','metrics']:
            self.assertEqual(current[k],before[k],k)
        d=detail(self.workspace,'lamp',first['id'])
        self.assertTrue(d['intact']);self.assertEqual(d['version']['filename'],'invoice.pdf')
        self.assertEqual((self.project/d['version']['path']).read_bytes(),b'%PDF-1.4 original invoice')
        with self.assertRaisesRegex(ValueError,'different changes'):
            save(self.workspace,'lamp',self.upload(title='Changed payload'))

    def test_note_versions_stale_edit_history_and_catalog(self):
        data={'request_id':'note-1','operation':'note','title':'Camera observations','body':'# First observations\nFocus unknown.'}
        first=save(self.workspace,'lamp',data)
        second=save(self.workspace,'lamp',{**data,'request_id':'note-2','body':'# Updated observations\nFocus checked.',
                                          'expected_revision':first['revision']},first['id'])
        self.assertEqual(second['version'],2)
        self.assertIn('Focus unknown',(self.project/detail(self.workspace,'lamp',first['id'],1)['version']['path']).read_text())
        with self.assertRaisesRegex(ValueError,'changed'):
            save(self.workspace,'lamp',{**data,'request_id':'stale','expected_revision':first['revision']},first['id'])
        with self.assertRaises(FileNotFoundError):detail(self.workspace,'lamp',first['id'],99)
        rows=[a for a in self.workspace.artifacts('lamp') if a.get('document_id')==first['id']]
        self.assertEqual(len(rows),2)
        old=next(a for a in rows if a['document_version']==1)
        new=next(a for a in rows if a['document_version']==2)
        self.assertEqual(old['parent_report'],new['path']);self.assertEqual(old['role'],'history')
        self.assertEqual(len(detail(self.workspace,'lamp',first['id'])['document']['history']),2)

    def test_replace_preserves_bytes_and_simultaneous_edit_cannot_overwrite(self):
        first=save(self.workspace,'lamp',self.upload())
        def replace(i):
            try:return save(self.workspace,'lamp',self.upload(request_id=f'replace-{i}',expected_revision=1,
                            content_base64=base64.b64encode(f'new version {i}'.encode()).decode()),first['id'])
            except ValueError:return None
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(replace,[1,2]))
        self.assertEqual(sum(r is not None for r in results),1)
        self.assertEqual(len(detail(self.workspace,'lamp',first['id'])['document']['versions']),2)
        self.assertEqual((self.project/detail(self.workspace,'lamp',first['id'],1)['version']['path']).read_bytes(),b'%PDF-1.4 original invoice')

    def test_storage_validation_symlink_and_transaction_failure(self):
        for name in ['../invoice.pdf','/tmp/invoice.pdf','.secret.pdf','folder\\invoice.pdf','bad\nname.pdf','program.exe']:
            with self.assertRaises(ValueError):save(self.workspace,'lamp',self.upload(filename=name))
        with self.assertRaises(ValueError):save(self.workspace,'lamp',self.upload(content_base64='!!!'))
        with patch('fab_sync.web.documents.MAX_UPLOAD',3):
            with self.assertRaises(ValueError):save(self.workspace,'lamp',self.upload())
        with self.assertRaises(ValueError):save(self.workspace,'lamp',self.upload(part_ids=['missing-part']))
        outside=self.repo/'outside';outside.mkdir()
        (self.project/'artifacts/uploads').symlink_to(outside,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'symbolic links'):save(self.workspace,'lamp',self.upload())
        self.assertEqual(list(outside.iterdir()),[])
        (self.project/'artifacts/uploads').unlink()
        original=self.workspace.mutate
        def fail(slug,operation):
            def failing(s):operation(s);raise RuntimeError('Simulated rollback')
            return original(slug,failing)
        with patch.object(self.workspace,'mutate',side_effect=fail):
            with self.assertRaises(RuntimeError):save(self.workspace,'lamp',self.upload())
        self.assertFalse(self.workspace.snapshot('lamp').get('documents'))
        self.assertEqual(list((self.project/'artifacts/uploads').rglob('*.pdf')),[])

    def test_attach_existing_and_metadata_edits_preserve_one_source(self):
        part=self.workspace.snapshot('lamp')['parts'][0]
        first=save(self.workspace,'lamp',self.upload())
        d=detail(self.workspace,'lamp',first['id'])
        attach_existing(self.workspace,'lamp',{'part_id':part['id'],'path':d['version']['path']})
        attach_existing(self.workspace,'lamp',{'part_id':part['id'],'path':d['version']['path']})
        d=detail(self.workspace,'lamp',first['id'])
        self.assertEqual(d['document']['part_ids'],[part['id']])
        self.assertEqual(len(d['document']['versions']),1)
        updated=save(self.workspace,'lamp',{'operation':'metadata','request_id':'metadata','title':'Readable purchase invoice',
                   'summary':'Confirmed document identity','expected_revision':d['document']['revision'],
                   'part_ids':[]},first['id'])
        self.assertEqual(updated['version'],1)
        path=str(self.plan_path.relative_to(self.project))
        attach_existing(self.workspace,'lamp',{'part_id':part['id'],'path':path})
        attach_existing(self.workspace,'lamp',{'part_id':part['id'],'path':path})
        s=self.workspace.snapshot('lamp')
        self.assertEqual(len(s['parts'][0]['attachments']),1)
        self.assertEqual(s['parts'][0]['status'],'to_source')
        self.assertEqual(len(list((self.project/'artifacts/uploads').rglob('*.pdf'))),1)
        self.assertEqual(resolve(s,first['id'])[0]['title'],'Readable purchase invoice')
        self.assertEqual(context_records(s)[0]['reference']['target'],first['id']+'@1')

    def test_notifications_queue_behind_active_work_and_pause_without_duplicates(self):
        release=threading.Event();started=threading.Event()
        def provider(state,job,emit,stop):
            if job.get('trigger')=='chat':started.set();release.wait(3)
            return response(decisions=[])
        runtime=self.runtime(provider)
        running=runtime.submit('lamp','orchestrator','Continue current work')
        self.assertTrue(started.wait(2))
        first=save(self.workspace,'lamp',self.upload())
        request={'request_id':'notify','documents':[first['id']+'@1']}
        job=runtime.notify_documents('lamp',request)
        self.assertEqual(job['status'],'queued')
        self.assertEqual(runtime.notify_documents('lamp',request)['id'],job['id'])
        self.assertEqual(runtime.notify_documents('lamp',{**request,'request_id':'another-click'})['id'],job['id'])
        self.assertEqual(next(j for j in self.workspace.snapshot('lamp')['jobs'] if j['id']==running['id'])['status'],'running')
        release.set();self.wait_for(lambda s:all(j['status']=='complete' for j in s['jobs']))
        # Retrying an acknowledged request is stable; a later deliberate review can run again.
        self.assertEqual(runtime.notify_documents('lamp',request)['id'],job['id'])
        runtime.pause_project('lamp')
        repeat=runtime.notify_documents('lamp',{**request,'request_id':'review-again'})
        self.assertNotEqual(repeat['id'],job['id'])
        self.assertEqual(repeat['status'],'held')
        second=save(self.workspace,'lamp',self.upload(request_id='another-file'))
        held=runtime.notify_documents('lamp',{'request_id':'held','documents':[second['id']+'@1']})
        self.assertEqual(held['status'],'held')
        self.assertIn('Preserve originals',held['prompt'])
        self.assertEqual(detail(self.workspace,'lamp',second['id'])['document']['history'][-1]['job_id'],held['id'])

    def test_manager_citations_record_source_version_and_report_task(self):
        d=save(self.workspace,'lamp',self.upload())
        path=str(self.plan_path.relative_to(self.project))
        runtime=self.runtime(lambda *args:response(decisions=[],artifact_descriptions=[{
            'path':path,'title':'Camera evaluation plan','relationships':[{
                'kind':'document','target':d['id']+'@1','label':'Camera invoice','relation':'derived_from'}]}]))
        job=runtime.submit('lamp','owner','Read the invoice and prepare the plan')
        s=self.wait_for(lambda s:s['jobs'][-1]['status']=='complete')
        self.assertEqual(s['artifact_metadata'][path]['report_job_id'],job['id'])
        self.assertEqual(s['artifact_history'][path][-1]['job_id'],job['id'])
        self.assertEqual(s['artifact_metadata'][path]['relationships'][0]['target'],d['id']+'@1')

    def test_document_api_csrf_download_names_version_scoping_and_integrity(self):
        runtime=self.runtime(lambda *args:response(decisions=[]))
        server=WebServer(('127.0.0.1',0),self.workspace,runtime)
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        base=f'http://127.0.0.1:{server.server_address[1]}'
        payload=self.upload(filename='Invoice "camera" café.pdf')
        request=Request(base+'/api/projects/lamp/documents',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
        with self.assertRaises(HTTPError) as caught:urlopen(request)
        self.assertEqual(caught.exception.code,403)
        request.add_header('X-FabSync-Token',server.token)
        with urlopen(request) as r:doc=json.load(r)
        with urlopen(base+f'/api/projects/lamp/file?document={doc["id"]}&version=1&download=1') as r:
            self.assertIn('filename*=UTF-8',r.headers['Content-Disposition'])
            self.assertIn('%22camera%22',r.headers['Content-Disposition'])
            self.assertEqual(r.read(),b'%PDF-1.4 original invoice')
        with self.assertRaises(HTTPError):urlopen(base+f'/api/projects/lamp/file?document={doc["id"]}&version=2')
        other=self.base/'projects/other';other.mkdir()
        from fab_sync.project_registry import register_project
        register_project(self.repo,other,'other')
        with self.assertRaises(HTTPError):urlopen(base+f'/api/projects/other/documents/{doc["id"]}')
        path=self.project/detail(self.workspace,'lamp',doc['id'])['version']['path']
        path.write_bytes(b'Externally altered')
        self.assertFalse(detail(self.workspace,'lamp',doc['id'])['intact'])
