"""Public reading through actual isolated Chrome, across successive MCP calls."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from urllib.parse import urlsplit, parse_qs
from unittest.mock import patch

from fab_sync.public_web import PublicReader,Response,WebAccessError,validate_url
from fab_sync.url_reader import open_url,options,ReaderSessions
from fab_sync.capability_mcp import WEB_SCHEMA,web_tool

PAGE=b'''<!doctype html><title>Public catalog</title><h1>Catalog</h1>
<div id="rows">Rows pending</div><div id="worker">Worker pending</div>
<button onclick="document.querySelector('#details').hidden=false">Show dimensions</button>
<div id="details" hidden>Mount spacing 42 mm</div>
<form action="/search" method="POST"><label>Search<input name="q" type="search"></label><button>Search catalog</button></form>
<select aria-label="Material" onchange="document.querySelector('#choice').textContent=this.value"><option value="pla">PLA</option><option value="petg">PETG</option></select><div id="choice"></div>
<a href="/next">Next page</a><a href="/popup" target="_blank">Open specification</a>
<a href="/redirect">Redirected specification</a>
<iframe title="Embedded table" src="/embedded"></iframe>
<input type="password" aria-label="Password"><input type="file" aria-label="Upload">
<button onclick="document.querySelector('#replacement').outerHTML='<button id=replacement>Different action</button>'">Replace control</button><button id="replacement">Original action</button>
<script>
fetch('/rows',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({range:'A1:B2'})}).then(r=>r.text()).then(t=>document.querySelector('#rows').textContent=t);
const w=new Worker('/worker.js');w.onmessage=e=>document.querySelector('#worker').textContent=e.data;
</script>'''


class InteractiveFixture(PublicReader):
    def fetch(self,url,method='GET',*,follow_redirects=True,body=None,headers=None):
        url,_,_=validate_url(url);path=urlsplit(url).path
        self.visits.append({'url':url,'method':method})
        if path=='/':return Response(url,200,{'content-type':'text/html','set-cookie':'anonymous=1; Path=/; Secure; SameSite=Lax'},PAGE)
        if path=='/worker.js':return Response(url,200,{'content-type':'application/javascript'},b"fetch('/worker-rows',{method:'POST',body:'read'}).then(r=>r.text()).then(t=>postMessage(t))")
        if path=='/worker-rows' and method=='POST' and body==b'read':return Response(url,200,{'content-type':'text/plain'},b'Worker POST data loaded')
        if path=='/rows' and method=='POST' and json.loads(body)=={'range':'A1:B2'}:
            return Response(url,200,{'content-type':'text/plain'},b'Public stock rows loaded')
        if path=='/search' and method=='POST':
            query=parse_qs(body.decode())['q'][0]
            if 'anonymous=1' not in (headers or {}).get('cookie',''):raise WebAccessError('Anonymous browser cookie was lost.')
            return Response(url,200,{'content-type':'text/html'},('<title>Search</title><h1>Results for '+query+'</h1><a href="/next">Next page</a>').encode())
        if path=='/next':return Response(url,200,{'content-type':'text/html'},b'<title>Next</title><h1>Specification details</h1>')
        if path=='/redirect':
            if not follow_redirects:raise AssertionError('The broker must validate the complete redirect chain.')
            return Response('https://example.org/next',200,{'content-type':'text/html'},b'<title>Redirect destination</title><h1>Redirected final bytes</h1>')
        if path=='/popup':return Response(url,200,{'content-type':'text/html'},b'<title>Specification</title><h1>Popup specification</h1>')
        if path=='/embedded':return Response(url,200,{'content-type':'text/html'},b'<p>Embedded inventory table</p><button onclick="document.body.append(\' Frame detail 73 mm\')">Expand embedded</button>')
        raise WebAccessError('Unknown interactive fixture URL or method.')


class InteractiveOptionTests(unittest.TestCase):
    def test_action_contract_rejects_code_bulk_data_and_invalid_values(self):
        for action in ({'kind':'evaluate','text':'steal()'},{'kind':'click','selector':'#buy'},
                       {'kind':'fill','element_id':'a','text':'x','file':'/etc/passwd'},
                       {'kind':'press','element_id':'a','key':'Control+V'},
                       {'kind':'wait','milliseconds':6000}):
            with self.subTest(action=action),self.assertRaises(ValueError):options({'session_id':'session','action':action})
        for arguments in ({'url':'https://example.org/','action':{'kind':'back'}},{'session_id':'s','render':'never'},
                          {'url':'https://example.org/','keep_open':'yes'},{'session_id':'s','close_session':True,'url':'https://example.org/'}):
            with self.subTest(arguments=arguments),self.assertRaises(ValueError):options(arguments)
        self.assertEqual(options({'session_id':'s','action':{'kind':'fill','element_id':'e','text':''}})['action']['text'],'')

    def test_schema_describes_sessions_and_does_not_claim_http_side_effects_impossible(self):
        self.assertIn('session_id',WEB_SCHEMA['properties']);self.assertIn('action',WEB_SCHEMA['properties'])
        self.assertFalse(web_tool().annotations['readOnlyHint'])


@unittest.skipUnless(os.environ.get('FABSYNC_RUN_SANDBOX_TESTS')=='1','Actual isolated Chrome opt-in.')
class InteractiveWorkerTests(unittest.TestCase):
    def setUp(self):self.sessions=ReaderSessions()
    def tearDown(self):self.sessions.close()
    def read(self,**arguments):
        return open_url({'screenshot':False,**arguments},reader_factory=InteractiveFixture,sessions=self.sessions)
    def start(self):return self.read(url='https://example.org/',keep_open=True)
    def element(self,result,name):return next(e['element_id'] for e in result['elements'] if e['name']==name)
    def action(self,result,kind,name=None,**arguments):
        action={'kind':kind,**arguments}
        if name is not None:action['element_id']=self.element(result,name)
        return self.read(session_id=result['session_id'],action=action)

    def test_worker_post_loading_and_embedded_frame_are_observed(self):
        result=self.start()
        self.assertIn('Public stock rows loaded',result['text']);self.assertIn('Worker POST data loaded',result['text'])
        self.assertIn('Embedded inventory table',result['text']);self.assertEqual(len(result['frames']),2)
        self.assertTrue(any(v['method']=='POST' for v in result['fetches']))
        changed=self.action(result,'click','Expand embedded');self.assertIn('Frame detail 73 mm',changed['text'])
        changed=self.action(changed,'click','Show dimensions');self.assertIn('Mount spacing 42 mm',changed['text'])

    def test_post_search_preserves_form_state_and_anonymous_cookie_across_calls(self):
        result=self.start();filled=self.action(result,'fill','Search',text='PETG')
        self.assertEqual(next(e['value'] for e in filled['elements'] if e['name']=='Search'),'PETG')
        result=self.action(filled,'press','Search',key='Enter')
        self.assertEqual(result['status'],'ok');self.assertIn('Results for PETG',result['text'])
        self.assertTrue(result['url'].endswith('/search'))
        result=self.action(result,'click','Next page');self.assertIn('Specification details',result['text'])
        result=self.action(result,'back');self.assertIn('Results for PETG',result['text'])

    def test_tabs_select_and_explicit_close(self):
        result=self.start();result=self.action(result,'select','Material',value='petg');self.assertIn('petg',result['text'])
        result=self.action(result,'click','Open specification');self.assertIn('Popup specification',result['text'])
        self.assertEqual(len(result['tabs']),2)
        original=next(t['tab_id'] for t in result['tabs'] if not t['active'])
        result=self.action(result,'switch_tab',tab_id=original);self.assertIn('Catalog',result['text'])
        closed=open_url({'session_id':result['session_id'],'close_session':True},reader_factory=InteractiveFixture,sessions=self.sessions)
        self.assertEqual(closed['status'],'closed')
        with self.assertRaisesRegex(WebAccessError,'unknown or expired'):self.read(session_id=result['session_id'])

    def test_clicked_redirect_uses_broker_validated_destination_and_exact_final_bytes(self):
        result=self.start();result=self.action(result,'click','Redirected specification')
        self.assertEqual(result['url'],'https://example.org/next');self.assertIn('Redirected final bytes',result['text'])
        self.assertNotIn('Specification details',result['text'])  # A second GET would fetch different bytes.
        result=self.action(result,'back');self.assertEqual(result['url'],'https://example.org/')
        self.assertIn('Catalog',result['text'])

    def test_old_node_reference_fails_and_current_page_is_returned_for_recovery(self):
        result=self.start();old=self.element(result,'Original action')
        result=self.action(result,'click','Replace control')
        result=self.action(result,'click',element_id=old)
        self.assertEqual(result['status'],'action_error');self.assertIn('Stale',result['action_error'])
        self.assertTrue(any(e['name']=='Different action' for e in result['elements']))
        result=self.action(result,'fill','Password',text='not-a-password')
        self.assertEqual(result['status'],'action_error');self.assertIn('outside public reading',result['action_error'])

    def test_reading_state_is_not_shared_and_nonretention_writes_no_files(self):
        with tempfile.TemporaryDirectory() as folder:
            result=open_url({'url':'https://example.org/','keep_open':True,'screenshot':True,'retain':False},
                output_root=folder,reader_factory=InteractiveFixture,sessions=self.sessions)
            self.assertEqual(list(Path(folder).iterdir()),[]);self.assertNotIn('evidence_path',result)
            continued=open_url({'session_id':result['session_id'],'screenshot':True},output_root=folder,
                reader_factory=InteractiveFixture,sessions=self.sessions)
            self.assertEqual(list(Path(folder).iterdir()),[]);self.assertNotIn('evidence_path',continued)
            other=ReaderSessions()
            try:
                with self.assertRaisesRegex(WebAccessError,'unknown or expired'):
                    open_url({'session_id':result['session_id']},output_root=folder,reader_factory=InteractiveFixture,sessions=other)
                with self.assertRaisesRegex(WebAccessError,'unknown or expired'):self.read(session_id=result['session_id'])
            finally:other.close()

    def test_idle_expiry_reclaims_worker_and_browser(self):
        self.sessions.idle_seconds=.05
        result=self.start();worker=self.sessions.sessions[result['session_id']]['worker']
        limit=time.monotonic()+4
        while time.monotonic()<limit and (not worker.closed or worker.process.poll() is None):time.sleep(.02)
        self.assertTrue(worker.closed);self.assertIsNotNone(worker.process.poll())
        with self.assertRaisesRegex(WebAccessError,'unknown or expired'):self.read(session_id=result['session_id'])

    def test_session_bound_reclaims_closed_slots_and_separates_page_state(self):
        first=self.start();first=self.action(first,'fill','Search',text='private-to-this-tab')
        second=self.start()
        self.assertEqual(next(e['value'] for e in second['elements'] if e['name']=='Search'),'')
        with self.assertRaisesRegex(WebAccessError,'Two reading sessions'):self.start()
        open_url({'session_id':first['session_id'],'close_session':True},reader_factory=InteractiveFixture,sessions=self.sessions)
        third=self.start();self.assertNotEqual(second['session_id'],third['session_id'])
