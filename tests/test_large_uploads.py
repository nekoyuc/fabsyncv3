"""Binary file transfers preserve version semantics without file-sized RAM allocations."""
import hashlib
import http.client
import io
import json
import socket
import tempfile
import threading
import tracemalloc
from unittest.mock import patch
from urllib.parse import quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from test_web import WebFixture, response
from fab_sync.web.documents import MAX_UPLOAD, UPLOAD_CHUNK, detail, receive_upload, save
from fab_sync.web.server import WebServer


class LargeUploadTests(WebFixture):
    def setUp(self):
        super().setUp()
        self.server=WebServer(('127.0.0.1',0),self.workspace,self.runtime(lambda *args:response(decisions=[])))
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base_url=f'http://127.0.0.1:{self.server.server_address[1]}'

    def headers(self, data=None):
        return {'Content-Type':'application/octet-stream','X-FabSync-Token':self.server.token,
                'X-FabSync-Upload':quote(json.dumps(data or self.data()),safe='')}

    def data(self, **changes):
        return {'operation':'upload','request_id':'video-1','filename':'5-second-video.mov',
                'title':'Actual capture','evidence_source':'external',**changes}

    def upload(self, content, data=None, document_id=None):
        path='/api/projects/lamp/documents'+('/'+document_id if document_id else '')+'/upload'
        with urlopen(Request(self.base_url+path,data=content,headers=self.headers(data)),timeout=20) as result:
            return json.load(result)

    def test_large_mov_upload_detail_and_download_are_streamed(self):
        # Exceeds both the old 25 MB intake cap and 80 MB download cap.
        chunk=b'video reference\0'*(UPLOAD_CHUNK//16)
        digest=hashlib.sha256()
        with tempfile.TemporaryFile() as original:
            for _ in range(96):original.write(chunk);digest.update(chunk)
            size=original.tell();original.seek(0)
            connection=http.client.HTTPConnection('127.0.0.1',self.server.server_address[1],timeout=20)
            headers={**self.headers(),'Content-Length':str(size)}
            tracemalloc.start()
            try:
                connection.request('POST','/api/projects/lamp/documents/upload',body=original,headers=headers)
                result=connection.getresponse()
                self.assertEqual(result.status,201)
                record=json.load(result)
                connection.close()
                with urlopen(self.base_url+'/api/projects/lamp/documents/'+record['id']) as response:
                    info=json.load(response)
                self.assertTrue(info['intact'])
                self.assertEqual(info['version']['size'],size)
                self.assertEqual(info['version']['sha256'],digest.hexdigest())
                endpoint=self.base_url+f'/api/projects/lamp/file?document={record["id"]}&version=1'
                received=hashlib.sha256()
                with urlopen(endpoint) as response:
                    self.assertEqual(int(response.headers['Content-Length']),size)
                    self.assertIn('attachment;',response.headers['Content-Disposition'])
                    for block in iter(lambda:response.read(UPLOAD_CHUNK),b''):received.update(block)
                self.assertEqual(received.hexdigest(),digest.hexdigest())
                with urlopen(Request(endpoint,headers={'Range':f'bytes={size-16}-'})) as response:
                    self.assertEqual(response.status,206)
                    self.assertEqual(response.read(),chunk[-16:])
                self.assertLess(tracemalloc.get_traced_memory()[1],16*1024*1024)
            finally:
                tracemalloc.stop();connection.close()
        self.assertFalse(self.workspace.snapshot('lamp')['jobs'])

    def test_retry_hash_guard_and_replacement_keep_original(self):
        first=self.upload(b'original')
        self.assertEqual(self.upload(b'original'),first)
        with self.assertRaises(HTTPError) as rejected:self.upload(b'changed!')
        self.assertEqual(rejected.exception.code,400)
        second=self.upload(b'replacement',self.data(request_id='replace',expected_revision=1),first['id'])
        self.assertEqual(second['version'],2)
        with self.assertRaises(HTTPError):
            self.upload(b'stale',self.data(request_id='stale',expected_revision=1),first['id'])
        old=detail(self.workspace,'lamp',first['id'],1)
        self.assertEqual((self.project/old['version']['path']).read_bytes(),b'original')
        self.assertEqual(len(self.workspace.snapshot('lamp')['documents']),1)

    def test_iges_uploads_are_versioned_models_and_download_as_originals(self):
        for extension in ('igs', 'iges'):
            with self.subTest(extension=extension):
                filename = f'bracket.{extension}'
                data = self.data(request_id=extension, filename=filename, title='Bracket')
                original = self.upload(b'Original CAD bytes\r\n', data)
                revised = self.upload(b'Revised CAD bytes\r\n',
                    {**data, 'request_id': extension+'-revision', 'expected_revision': 1}, original['id'])
                self.assertEqual(revised['version'], 2)
                first = detail(self.workspace, 'lamp', original['id'], 1)
                latest = detail(self.workspace, 'lamp', original['id'])
                key = first['document']['file_key']
                self.assertRegex(key, r'^MODEL-\d+$')
                self.assertEqual(latest['document']['file_key'], key)
                self.assertEqual(latest['artifact']['type'], extension)
                endpoint = self.base_url+f'/api/projects/lamp/file?document={original["id"]}'
                for version, body in ((1, b'Original CAD bytes\r\n'), (2, b'Revised CAD bytes\r\n')):
                    with urlopen(endpoint+f'&version={version}', timeout=3) as result:
                        self.assertIn('attachment;', result.headers['Content-Disposition'])
                        self.assertIn(filename, result.headers['Content-Disposition'])
                        self.assertEqual(result.read(), body)

    def test_size_limits_unsupported_types_and_auth_before_reading(self):
        with urlopen(self.base_url+'/api/bootstrap') as response:
            limits=json.load(response)['uploads']
        self.assertEqual(limits['max_file_bytes'],MAX_UPLOAD)
        self.assertTrue(limits['streaming'])
        for content,data,code in [(b'',self.data(),400),(b'a',self.data(filename='../bad.mov'),400),
                                  (b'a',self.data(filename='program.exe'),400)]:
            with self.subTest(data=data),self.assertRaises(HTTPError) as rejected:self.upload(content,data)
            self.assertEqual(rejected.exception.code,code)
        with patch('fab_sync.web.documents.MAX_UPLOAD',3):
            with self.assertRaises(HTTPError) as rejected:self.upload(b'abcd')
            self.assertEqual(rejected.exception.code,413)
            self.upload(b'abc')
        for header,value in [('X-FabSync-Token','wrong'),('Origin','https://elsewhere.invalid')]:
            headers={**self.headers(),header:value,'Content-Length':str(MAX_UPLOAD+1)}
            with self.assertRaises(HTTPError) as rejected:
                urlopen(Request(self.base_url+'/api/projects/lamp/documents/upload',data=b'',headers=headers))
            self.assertEqual(rejected.exception.code,403)

    def test_interrupted_body_and_failed_transaction_publish_nothing(self):
        connection=http.client.HTTPConnection('127.0.0.1',self.server.server_address[1],timeout=3)
        connection.putrequest('POST','/api/projects/lamp/documents/upload')
        for key,value in {**self.headers(),'Content-Length':'50'}.items():connection.putheader(key,value)
        connection.endheaders();connection.send(b'partial')
        connection.sock.shutdown(socket.SHUT_WR)
        result=connection.getresponse()
        self.assertEqual(result.status,400);result.read();connection.close()
        original=self.workspace.mutate
        def fail(slug,operation):
            def failing(state):operation(state);raise RuntimeError('simulated transaction failure')
            return original(slug,failing)
        with patch.object(self.workspace,'mutate',side_effect=fail):
            with receive_upload(io.BytesIO(b'complete'),8) as uploaded:
                with self.assertRaises(RuntimeError):save(self.workspace,'lamp',self.data(),uploaded=uploaded)
        self.assertFalse(self.workspace.snapshot('lamp').get('documents'))
        self.assertEqual(list((self.project/'artifacts/uploads').rglob('*.mov')),[])
        self.assertEqual(list((self.project/'artifacts/uploads').rglob('.pending-*')),[])

    def test_sparse_large_mp4_seek_does_not_read_whole_file(self):
        path=self.project/'artifacts/large.mp4'
        size=MAX_UPLOAD+100
        with path.open('wb') as stream:
            stream.write(b'\0\0\0\x18ftypisom'+b'\0'*20)
            stream.truncate(size)
        endpoint=self.base_url+'/api/projects/lamp/file?path=artifacts/large.mp4'
        with urlopen(Request(endpoint,headers={'Range':f'bytes={size-4}-'})) as response:
            self.assertEqual(response.status,206)
            self.assertEqual(response.read(),b'\0'*4)
        text=self.project/'artifacts/large.txt'
        with text.open('wb') as stream:stream.truncate(80_000_001)
        with self.assertRaises(HTTPError):urlopen(endpoint.replace('large.mp4','large.txt'))
        with urlopen(Request(endpoint.replace('large.mp4','large.txt')+'&download=1',headers={'Range':'bytes=0-3'})) as response:
            self.assertEqual(response.read(),b'\0'*4)

    def test_upload_storage_symlinks_are_rejected(self):
        outside=self.base/'outside';outside.mkdir()
        (self.project/'artifacts/uploads').symlink_to(outside,target_is_directory=True)
        with self.assertRaises(HTTPError) as rejected:self.upload(b'original')
        self.assertEqual(rejected.exception.code,400)
        self.assertFalse(list(outside.iterdir()))

    def test_busy_uploads_are_rejected_without_publishing(self):
        self.server.upload_slots.acquire();self.server.upload_slots.acquire()
        try:
            with self.assertRaises(HTTPError) as rejected:self.upload(b'original')
            self.assertEqual(rejected.exception.code,429)
        finally:
            self.server.upload_slots.release();self.server.upload_slots.release()
        self.assertFalse(self.workspace.snapshot('lamp').get('documents'))
