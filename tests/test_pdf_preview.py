"""PDF viewers have a distinct embedding policy; uploaded HTML stays sandboxed."""
import base64
import threading
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from test_web import WebFixture
from fab_sync.web.documents import save
from fab_sync.web.workspace import Workspace
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web.server import WebServer


class PdfPreviewTests(WebFixture):
    def setUp(self):
        super().setUp()
        (self.repo/'state/v3.json').write_text('{}');self.workspace=Workspace(self.repo)
        runtime=OutcomeRuntime(self.workspace,lambda *args:None);self.addCleanup(runtime.close)
        server=WebServer(('127.0.0.1',0),self.workspace,runtime)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        self.base='http://127.0.0.1:'+str(server.server_address[1])
        self.pdf=b'%PDF-1.4\nfixture bytes for HTTP policy checks\n%%EOF\n'
        (self.project/'artifacts/invoice.PDF').write_bytes(self.pdf)

    def file(self,**query):
        return self.base+'/api/projects/lamp/file?'+urlencode(query)

    def test_pdf_inline_policy_and_original_bytes_work_for_both_artifacts_and_managed_versions(self):
        doc=save(self.workspace,'lamp',{'request_id':'invoice','operation':'upload','title':'Camera invoice',
            'filename':'Invoice "camera" café.pdf','content_base64':base64.b64encode(self.pdf).decode()})
        for url in (self.file(path='artifacts/invoice.PDF'),self.file(document=doc['id'],version=1)):
            with self.subTest(url=url),urlopen(url,timeout=3) as r:
                self.assertEqual(r.status,200);self.assertEqual(r.headers.get_content_type(),'application/pdf')
                self.assertEqual(r.headers['X-Content-Type-Options'],'nosniff')
                self.assertIn("frame-ancestors 'self'",r.headers['Content-Security-Policy'])
                self.assertNotIn('sandbox',r.headers['Content-Security-Policy'])
                self.assertTrue(r.headers['Content-Disposition'].startswith('inline;'))
                self.assertEqual(r.read(),self.pdf)
        with urlopen(self.file(document=doc['id'],version=1),timeout=3) as r:
            self.assertIn('%22camera%22',r.headers['Content-Disposition'])
            self.assertIn('caf%C3%A9',r.headers['Content-Disposition'])
        with self.assertRaises(HTTPError):urlopen(self.file(document=doc['id'],version=2),timeout=3)
        self.assertFalse(self.workspace.snapshot('lamp')['jobs'])

    def test_explicit_pdf_download_still_returns_original_as_attachment(self):
        with urlopen(self.file(path='artifacts/invoice.PDF',download=1),timeout=3) as r:
            self.assertTrue(r.headers['Content-Disposition'].startswith('attachment;'))
            self.assertIn('sandbox',r.headers['Content-Security-Policy'])
            self.assertEqual(r.read(),self.pdf)

    def test_html_and_other_artifacts_keep_sandbox_and_pdf_policy_does_not_relax_the_app(self):
        for name,body in [('unsafe.html','<script>bad()</script>'),('note.txt','Saved note')]:
            (self.project/'artifacts'/name).write_text(body)
            with urlopen(self.file(path='artifacts/'+name),timeout=3) as r:
                self.assertIn("sandbox; default-src 'none'",r.headers['Content-Security-Policy'])
        with urlopen(self.base+'/',timeout=3) as r:
            self.assertIn("object-src 'none'",r.headers['Content-Security-Policy'])
            self.assertIn("frame-src 'self'",r.headers['Content-Security-Policy'])

    def test_a_pdf_filename_alone_cannot_bypass_artifact_isolation(self):
        body=b'<html><script>bad()</script></html>'
        (self.project/'artifacts/fake.pdf').write_bytes(body)
        with self.assertRaises(HTTPError) as denied:urlopen(self.file(path='artifacts/fake.pdf'),timeout=3)
        self.assertEqual(denied.exception.code,400)
        with urlopen(self.file(path='artifacts/fake.pdf',download=1),timeout=3) as r:
            self.assertEqual(r.headers.get_content_type(),'application/octet-stream')
            self.assertIn('sandbox',r.headers['Content-Security-Policy'])
            self.assertTrue(r.headers['Content-Disposition'].startswith('attachment;'))
            self.assertEqual(r.read(),body)

    def test_pdf_preview_retains_origin_path_and_symlink_guards(self):
        outside=self.project.parent/'outside.pdf'
        outside.write_bytes(self.pdf)
        (self.project/'artifacts/escape.pdf').symlink_to(outside)
        for path in ('../outside.pdf','artifacts/escape.pdf'):
            with self.assertRaises(HTTPError) as denied:urlopen(self.file(path=path),timeout=3)
            self.assertEqual(denied.exception.code,400)
        with self.assertRaises(HTTPError) as denied:
            urlopen(Request(self.file(path='artifacts/invoice.PDF'),headers={'Origin':'https://other.invalid'}),timeout=3)
        self.assertEqual(denied.exception.code,403)
