"""MP4 project artifacts support native playback and seek requests."""
from urllib.error import HTTPError
from urllib.request import Request,urlopen
import threading
from test_web import WebFixture,response
from fab_sync.web.server import WebServer


class VideoArtifactTests(WebFixture):
    def setUp(self):
        super().setUp()
        self.server=WebServer(('127.0.0.1',0),self.workspace,self.runtime(lambda *args:response(decisions=[])))
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.server.server_close);self.addCleanup(self.server.shutdown)
        self.url=f'http://127.0.0.1:{self.server.server_address[1]}'
        self.video=b'\x00\x00\x00\x18ftypisom'+b'\0'*60
        (self.project/'artifacts/walkthrough.mp4').write_bytes(self.video)
        self.endpoint='/api/projects/lamp/file?path=artifacts/walkthrough.mp4'

    def request(self,path,headers=None):
        return urlopen(Request(self.url+path,headers=headers or {}),timeout=3)

    def test_video_is_listed_and_served_as_media(self):
        import json
        with self.request('/api/projects/lamp/artifacts') as response:
            self.assertTrue(any(f['path']=='artifacts/walkthrough.mp4' for f in json.load(response)))
        with self.request(self.endpoint) as response:
            self.assertEqual(response.headers['Content-Type'],'video/mp4')
            self.assertEqual(response.headers['Accept-Ranges'],'bytes')
            self.assertIn("media-src 'self'",response.headers['Content-Security-Policy'])
            self.assertEqual(response.read(),self.video)

    def test_video_range_seek_suffix_and_invalid_requests(self):
        for value,expected in [('bytes=4-7',self.video[4:8]),('bytes=12-',self.video[12:]),('bytes=-4',self.video[-4:])]:
            with self.subTest(value=value),self.request(self.endpoint,headers={'Range':value}) as response:
                self.assertEqual(response.status,206)
                self.assertEqual(response.read(),expected)
                self.assertIn('Content-Range',response.headers)
        for value in ['bytes=500-','bytes=9-2','bytes=-0','bytes=','bytes=1-2,4-5']:
            with self.subTest(value=value),self.assertRaises(HTTPError) as error:
                self.request(self.endpoint,headers={'Range':value})
            self.assertEqual(error.exception.code,416)

    def test_saved_webm_and_gif_are_available_with_the_right_media_types(self):
        webm=b'\x1aE\xdf\xa3'+b'\0'*40
        (self.project/'artifacts/demo.webm').write_bytes(webm)
        with self.request('/api/projects/lamp/file?path=artifacts/demo.webm',headers={'Range':'bytes=0-3'}) as response:
            self.assertEqual(response.headers['Content-Type'],'video/webm')
            self.assertEqual(response.status,206);self.assertEqual(response.read(),webm[:4])
            self.assertIn("media-src 'self'",response.headers['Content-Security-Policy'])
        (self.project/'artifacts/demo.gif').write_bytes(b'GIF89a')
        with self.request('/api/projects/lamp/file?path=artifacts/demo.gif') as response:
            self.assertEqual(response.headers['Content-Type'],'image/gif')

    def test_mislabelled_html_is_rejected_and_original_download_retained(self):
        (self.project/'artifacts/walkthrough.mp4').write_bytes(b'<html><script>not video</script></html>')
        with self.assertRaises(HTTPError) as error:self.request(self.endpoint)
        self.assertEqual(error.exception.code,400)
        (self.project/'artifacts/walkthrough.mp4').write_bytes(self.video)
        with self.request(self.endpoint+'&download=1') as response:
            self.assertIn('attachment;',response.headers['Content-Disposition'])
