import io
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from fab_sync.public_web import (PublicReader,Response,WebAccessError,validate_url,resolve_public,
                                public_address,PinnedHTTPConnection,PinnedHTTPSConnection,
                                MAX_BODY,MAX_REQUESTS,decode_content)
from fab_sync.url_extract import extract
from fab_sync.url_reader import open_url,save_evidence
from fab_sync import capability_artifacts


@unittest.skipUnless(os.environ.get('FABSYNC_RUN_SANDBOX_TESTS')=='1','Actual isolated reader opt-in.')
class PublicReaderWorkerTests(unittest.TestCase):
    def test_rate_limit_cooldown_reaches_the_agent_through_the_isolated_worker(self):
        fake=PublicWebTests().fake_connection(429,
            {'Content-Type':'text/plain','Retry-After':'60'},b'local_rate_limited')
        with patch('fab_sync.public_web.resolve_public',return_value=['8.8.8.8']),patch('fab_sync.public_web.PinnedHTTPSConnection',fake):
            result=open_url({'url':'https://example.org/catalogue','render':'never',
                'screenshot':False,'retain':False})
        self.assertEqual(result['status'],'http_error')
        self.assertEqual(result['http_status'],429)
        self.assertEqual(result['text'],'local_rate_limited')
        self.assertEqual(result['fetches'][0]['retry_after'],'60')
        self.assertEqual(len(fake.requests),1)
        self.assertNotIn('evidence_path',result)


class PublicWebTests(unittest.TestCase):
    def test_private_credential_local_and_non_web_targets_are_rejected(self):
        for url in ['file:///etc/passwd','ftp://example.org/a','http://localhost/a','http://localhost./',
            'http://foo.local/','http://127.0.0.1/','http://0.0.0.0/','http://10.1.2.3/',
            'http://172.16.0.1/','http://192.168.1.1/','http://169.254.169.254/',
            'http://[::1]/','http://[::ffff:127.0.0.1]/','http://[fe80::1%25eth0]/',
            'http://[2002:7f00:1::]/','http://[64:ff9b::7f00:1]/',
            'http://[fc00::1]/','http://224.0.0.1/','https://user:pass@example.org/',
            'https://example.org:8443/','https://example.org/\nsecret','http://127.0.0.1\\@example.org/']:
            with self.subTest(url=url),self.assertRaises(WebAccessError):validate_url(url)
        self.assertEqual(validate_url('https://example.org/a?q=1#part')[0],'https://example.org/a?q=1')

    def test_dns_mixed_answers_and_rebinding_are_blocked(self):
        def record(ip):return (socket.AF_INET,socket.SOCK_STREAM,6,'',(ip,443))
        for addresses in (['127.0.0.1'],['169.254.169.254'],['8.8.8.8','192.168.1.4']):
            with self.subTest(addresses=addresses),patch('socket.getaddrinfo',return_value=[record(ip) for ip in addresses]):
                with self.assertRaises(WebAccessError):resolve_public('example.org',443)
        with patch('socket.getaddrinfo',return_value=[record('8.8.8.8')]):self.assertEqual(resolve_public('example.org',443),['8.8.8.8'])

    def test_connection_uses_the_checked_numeric_address_not_hostname(self):
        connection=PinnedHTTPConnection('example.org',80,['8.8.8.8'],2)
        with patch('socket.create_connection') as connect:
            connection.connect()
        self.assertEqual(connect.call_args.args[0],('8.8.8.8',80))

    def test_standard_port_is_omitted_from_serialized_host_header(self):
        # A redundant :443 can trigger a redirect to the same URL on hosts
        # that canonicalize the authority. Exercise the real HTTP serializer.
        for connection_type,port in ((PinnedHTTPConnection,80),(PinnedHTTPSConnection,443)):
            with self.subTest(port=port):
                connection=connection_type('example.org',port,['8.8.8.8'],2)
                with patch.object(connection,'send') as send:
                    connection.request('GET','/drawing.pdf')
                request=b''.join(call.args[0] for call in send.call_args_list)
                self.assertIn(b'\r\nHost: example.org\r\n',request)
                self.assertNotIn(f'Host: example.org:{port}'.encode(),request)

    def test_slow_dns_does_not_hold_the_tool_indefinitely(self):
        import threading
        release=threading.Event()
        try:
            with patch('socket.getaddrinfo',side_effect=lambda *a,**k:release.wait(2)):
                with self.assertRaisesRegex(WebAccessError,'timed out'):resolve_public('example.org',443,timeout=.01)
        finally:release.set()

    def fake_connection(self,status=200,headers=None,body=b'page'):
        class Fake:
            requests=[]
            def __init__(self,*args):self.body=io.BytesIO(body)
            def request(self,*args,**kwargs):self.requests.append((args,kwargs))
            def getresponse(self):return self
            def getheader(self,key,default=None):return (headers or {}).get(key,default)
            def getheaders(self):return list((headers or {}).items())
            def read1(self,size):return self.body.read(size)
            def close(self):pass
        Fake.status=status
        return Fake

    def test_redirect_to_private_host_is_rejected_before_connecting(self):
        fake=self.fake_connection(302,{'Location':'http://127.0.0.1:8766/api/bootstrap'})
        with patch('fab_sync.public_web.resolve_public',return_value=['8.8.8.8']),patch('fab_sync.public_web.PinnedHTTPSConnection',fake):
            with self.assertRaises(WebAccessError):PublicReader().fetch('https://example.org/redirect')
        self.assertEqual(len(fake.requests),1)

    def test_no_ambient_credentials_but_anonymous_site_cookies_are_preserved(self):
        fake=self.fake_connection(headers={'Content-Type':'text/html','Set-Cookie':'secret=1','Authorization':'secret'})
        with patch('fab_sync.public_web.resolve_public',return_value=['8.8.8.8']),patch('fab_sync.public_web.PinnedHTTPSConnection',fake):
            response=PublicReader().fetch('https://example.org/')
        self.assertEqual(response.headers,{'content-type':'text/html','set-cookie':'secret=1'})
        headers=fake.requests[0][1]['headers']
        self.assertNotIn('Cookie',headers);self.assertNotIn('Authorization',headers)

    def test_unsupported_methods_size_and_request_limits_fail(self):
        for method in ('PUT','DELETE','PATCH','CONNECT','TRACE'):
            with self.subTest(method=method),self.assertRaises(WebAccessError):PublicReader().fetch('https://example.org/',method)
        fake=self.fake_connection(headers={'Content-Length':str(MAX_BODY+1)})
        with patch('fab_sync.public_web.resolve_public',return_value=['8.8.8.8']),patch('fab_sync.public_web.PinnedHTTPSConnection',fake):
            with self.assertRaises(WebAccessError):PublicReader().fetch('https://example.org/')
        with patch('fab_sync.public_web.resolve_public',return_value=['8.8.8.8']),patch('fab_sync.public_web.PinnedHTTPSConnection',self.fake_connection()):
            reader=PublicReader();reader.requests=MAX_REQUESTS
            with self.assertRaisesRegex(WebAccessError,'request, size or time limit'):reader.fetch('https://example.org/')

    def test_rate_limit_returns_server_cooldown_without_retrying_or_leaking_headers(self):
        for retry_after in ('60','Wed, 21 Oct 2026 07:28:00 GMT'):
            with self.subTest(retry_after=retry_after):
                fake=self.fake_connection(429,{'Content-Type':'text/plain','Retry-After':retry_after,
                    'Authorization':'not-public'},b'local_rate_limited')
                with patch('fab_sync.public_web.resolve_public',return_value=['8.8.8.8']),patch('fab_sync.public_web.PinnedHTTPSConnection',fake):
                    reader=PublicReader();response=reader.fetch('https://example.org/catalogue')
                self.assertEqual(response.status,429)
                self.assertEqual(response.body,b'local_rate_limited')
                self.assertEqual(response.headers,{'content-type':'text/plain','retry-after':retry_after})
                self.assertEqual(response.wire()['headers']['retry-after'],retry_after)
                self.assertEqual(reader.visits[0]['retry_after'],retry_after)
                self.assertEqual(len(fake.requests),1)
                self.assertEqual(reader.requests,1)

    def test_post_data_and_anonymous_browser_headers_survive_bounded_transport(self):
        fake=self.fake_connection(headers={'Content-Type':'application/json'},body=b'{"rows":[1]}')
        with patch('fab_sync.public_web.resolve_public',return_value=['8.8.8.8']),patch('fab_sync.public_web.PinnedHTTPSConnection',fake):
            response=PublicReader().fetch('https://example.org/rows','POST',body=b'{"range":"A1"}',
                headers={'content-type':'application/json','origin':'https://example.org','cookie':'anonymous=1',
                         'authorization':'ambient-secret','proxy-authorization':'proxy-secret','host':'127.0.0.1'})
        self.assertEqual(response.body,b'{"rows":[1]}')
        sent=fake.requests[0][1];self.assertEqual(sent['body'],b'{"range":"A1"}')
        self.assertEqual(sent['headers']['cookie'],'anonymous=1');self.assertNotIn('authorization',sent['headers'])
        self.assertNotIn('host',sent['headers']);self.assertNotIn('proxy-authorization',sent['headers'])
        for kwargs in ({'body':b'x'*(2*1024*1024+1)},{'headers':{'content-type':'multipart/form-data; boundary=x'}},
                       {'headers':{'origin':'https://example.org\r\nx-header: injected'}}):
            with self.subTest(kwargs=list(kwargs)),self.assertRaises(WebAccessError):PublicReader().fetch('https://example.org/','POST',**kwargs)

    def test_post_redirect_method_body_and_cross_origin_cookie_handling(self):
        # A 307 keeps the request body; a 303 changes to GET. Redirects must not
        # carry a site's anonymous cookies into a different origin.
        for status,method,expected in ((307,'POST',b'q=read'),(303,'GET',None)):
            first=self.fake_connection(status,{'Location':'https://other.example.org/result'},b'redirect-body')
            second=self.fake_connection(body=b'done')
            with patch('fab_sync.public_web.resolve_public',return_value=['8.8.8.8']),patch('fab_sync.public_web.PinnedHTTPSConnection',side_effect=[first(),second()]):
                PublicReader().fetch('https://example.org/search','POST',body=b'q=read',headers={'cookie':'local=1'})
            self.assertEqual(second.requests[0][0][0],method);self.assertEqual(second.requests[0][1]['body'],expected)
            self.assertNotIn('cookie',second.requests[0][1]['headers'])

    def test_extraction_returns_text_links_and_title_without_executing_content(self):
        r=extract('<title>A &amp; B</title><script>STEAL()</script><h1>Dimensions</h1><p>152 mm</p><a href="/details">Read more</a><a href="javascript:steal()">Bad</a>','https://example.org/item')
        self.assertEqual(r['title'],'A & B');self.assertNotIn('STEAL',r['text'])
        self.assertIn('152 mm',r['text']);self.assertEqual(r['links'],[{'url':'https://example.org/details','text':'Read more'}])

    def test_arbitrary_agent_code_headers_or_actions_are_not_accepted(self):
        for extra in ('javascript','headers','cookies','action','body','file_path'):
            with self.subTest(extra=extra),self.assertRaises(ValueError):open_url({'url':'https://example.org/',extra:'untrusted'})

    def test_compressed_content_is_bounded_and_incomplete_bodies_fail(self):
        import gzip
        self.assertEqual(decode_content(gzip.compress(b'readable page'),'gzip'),b'readable page')
        with self.assertRaises(WebAccessError):decode_content(gzip.compress(b'x'*(MAX_BODY+1)),'gzip')
        with self.assertRaises(WebAccessError):decode_content(gzip.compress(b'page')[:-4],'gzip')
        fake=self.fake_connection(headers={'Content-Length':'100'},body=b'partial')
        with patch('fab_sync.public_web.resolve_public',return_value=['8.8.8.8']),patch('fab_sync.public_web.PinnedHTTPSConnection',fake):
            with self.assertRaisesRegex(WebAccessError,'incomplete'):PublicReader().fetch('https://example.org/')

    def test_artifacts_cannot_follow_an_owner_directory_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);owner=root/'owner';outside=root/'outside';owner.mkdir();outside.mkdir()
            (owner/'web').symlink_to(outside,target_is_directory=True)
            with self.assertRaises(OSError):save_evidence(owner,{'text':'Page','url':'https://example.org/'})
            self.assertEqual(list(outside.iterdir()),[])
            with capability_artifacts.directory(owner,'blender') as (folder,descriptor):
                capability_artifacts.write(descriptor,'model.stl',b'fixture')
            self.assertEqual((folder/'model.stl').read_bytes(),b'fixture')
