"""Real OS/browser boundaries; run outside nested sandboxes with explicit opt-in."""
from pathlib import Path
import base64
import json
import os
import socket
import subprocess
import tempfile
import unittest

from fab_sync.capability_sandbox import sandbox_command,probe
from fab_sync.public_web import PublicReader,Response,WebAccessError,validate_url
from fab_sync.url_reader import open_url
from fab_sync.isolated_blender import create_model

HTML=b'''<html><head><title>JavaScript fixture</title></head><body><main id="result"></main>
<form id="form" action="https://example.org/form-read" method="GET"><input name="q" value="bad"></form>
<script src="https://example.org/app.js"></script></body></html>'''
SCRIPT=b'''document.getElementById('result').textContent='RENDERED FIXTURE: bounded public reading works.';
fetch('http://127.0.0.1/secret').catch(()=>{});
fetch('http://169.254.169.254/latest/meta-data/').catch(()=>{});
fetch('https://example.org/redirect-private').catch(()=>{});
fetch('https://example.org/rows',{method:'POST',body:'range=A1'}).then(r=>r.text()).then(t=>document.getElementById('result').textContent+=' '+t);
new WebSocket('ws://127.0.0.1/private');
'''


class FixtureReader(PublicReader):
    def fetch(self,url,method='GET',*,follow_redirects=True,body=None,headers=None):
        validate_url(url)
        if url=='https://example.org/rows' and method=='POST' and body==b'range=A1':return Response(url,200,{'content-type':'text/plain'},b'Rows loaded by POST.')
        if method not in {'GET','HEAD'}:raise WebAccessError('Unsupported fixture method.')
        if url=='https://example.org/app.js':return Response(url,200,{'content-type':'application/javascript'},SCRIPT)
        if url=='https://example.org/redirect-private':
            validate_url('http://192.168.0.42/private-redirect')
        if url=='https://example.org/':return Response(url,200,{'content-type':'text/html'},HTML)
        raise WebAccessError('Unexpected fixture URL.')


@unittest.skipUnless(os.environ.get('FABSYNC_RUN_SANDBOX_TESTS')=='1','Explicit real-worker check; requires an unnested Linux sandbox host.')
class CapabilityWorkerTests(unittest.TestCase):
    def test_files_environment_and_host_loopback_are_not_visible(self):
        with tempfile.TemporaryDirectory() as temporary,socket.socket() as server:
            secret=Path(temporary)/'private';secret.write_text('must not be visible')
            server.bind(('127.0.0.1',0));server.listen();port=server.getsockname()[1]
            script=('import os,pathlib,socket; '
                f'assert not pathlib.Path({str(secret)!r}).exists(); '
                'assert not pathlib.Path("/home/yucblob").exists(); '
                'assert "FABSYNC_TEST_SECRET" not in os.environ; '
                f's=socket.socket();s.settimeout(1);assert s.connect_ex(("127.0.0.1",{port}))!=0; '
                'print("boundaries verified")')
            result=subprocess.run(sandbox_command(['/usr/bin/python3','-I','-c',script]),
                env={**os.environ,'FABSYNC_TEST_SECRET':'secret'},capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('boundaries verified',result.stdout)
            self.assertEqual(secret.read_text(),'must not be visible')

    def test_javascript_rendering_screenshot_and_read_only_network_policy(self):
        with tempfile.TemporaryDirectory() as temporary:
            result=open_url({'url':'https://example.org/','render':'always','screenshot':True},
                output_root=temporary,reader_factory=FixtureReader)
            self.assertTrue(result['rendered']);self.assertIn('RENDERED FIXTURE',result['text'])
            self.assertIn('Rows loaded by POST',result['text'])
            self.assertTrue(Path(result['evidence_path']).is_file())
            self.assertTrue(Path(result['screenshot_path']).read_bytes().startswith(b'\x89PNG'))
            self.assertTrue(result['untrusted_content'])
            self.assertFalse(any(r.get('method')=='POST' for r in result['blocked_requests']))
            self.assertTrue(any('127.0.0.1' in r.get('url','') for r in result['blocked_requests']))
            self.assertTrue(any('169.254.169.254' in r.get('url','') for r in result['blocked_requests']))
            self.assertTrue(any('redirect-private' in r.get('url','') and 'blocked' in r['reason'] for r in result['blocked_requests']))

    def test_auto_render_detects_the_script_shell_and_guide_writes_no_files(self):
        result=open_url({'url':'https://example.org/'},reader_factory=FixtureReader)
        self.assertTrue(result['rendered']);self.assertIn('RENDERED FIXTURE',result['text'])
        self.assertNotIn('evidence_path',result);self.assertNotIn('screenshot_path',result)

    def test_blender_checks_boundaries_and_exports_a_real_model(self):
        with tempfile.TemporaryDirectory() as temporary:
            result=create_model({'model_name':'safe-cube','description':'Boundary and STL check',
                'python_code':'import os,pathlib,socket\nassert not pathlib.Path("/home/yucblob").exists()\nassert all(n=="lo" for _,n in socket.if_nameindex())\ntry:\n pathlib.Path("/usr/escape").write_text("blocked")\n raise AssertionError("Runtime was writable")\nexcept OSError: pass\nbpy.ops.mesh.primitive_cube_add(size=10)'},output_root=temporary)
            self.assertEqual(result['triangle_count'],12)
            self.assertEqual(result['file_bytes'],684)
            self.assertTrue(Path(result['model_path']).is_relative_to(temporary))
