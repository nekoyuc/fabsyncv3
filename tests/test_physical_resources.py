"""Shared operational lookup, exact catalog admission, and private reading isolation."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from fab_sync.project_registry import write_json
from fab_sync.web.physical_resources import PhysicalResources,selection
from fab_sync.web.isolation import approved_tools,validate_catalog,capability_overrides
from fab_sync.app_server import AppServerError
from capability_fixture import catalog
from test_web import WebFixture
from fab_sync.web.workspace import Workspace
from fab_sync.web.v3_runtime import V3Runtime
import test_v3_stage1 as stage1


def fixture():
    return {'schema_version':3,'internal_resources':{'equipment':{'printer':{'name':'Synthetic H2D printer','category':'3d_printer',
        'quantity_owned':1,'availability':'unverified','configuration_status':'not_currently_verified','recorded_on':'2026-11-02'}},
        'consumables':{'items':{},'reservations':{},'sources':{'filament':{'name':'Canonical filament stock','canonical':True,
            'url':'https://stock.invalid/canonical','download_policy':'do_not_download','instructions':'Online only. Do not mirror stock rows.'}}}},
        'external_resources':{'lumber':{'name':'External lumber suppliers','url':'https://supplier.invalid/list'}}}


class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.lib=PhysicalResources(self.root)

    def save(self,value=None):write_json(self.lib.path,value or fixture())

    def test_missing_invalid_and_empty_do_not_establish_absence_or_write(self):
        result=self.lib.search('printer');self.assertFalse(result['register']['available'])
        self.assertIn('unknown',result['register']['error']);self.assertFalse(self.lib.path.parent.exists())
        self.save();self.lib.path.write_text('{bad')
        self.assertFalse(self.lib.search()['register']['available'])
        self.save();result=self.lib.search('filament');self.assertEqual(result['records'][0]['id'],'stock_source/filament')
        self.assertIn('unknown local quantities',result['policy'])

    def test_read_search_refresh_and_exact_identifier_boundary(self):
        self.save();before=self.lib.path.read_bytes();r=self.lib.read('equipment/printer')
        self.assertEqual(r['resource']['record']['availability'],'unverified');self.assertEqual(self.lib.path.read_bytes(),before)
        value=fixture();value['internal_resources']['equipment']['printer']['summary']='A revised recorded fact.';self.save(value)
        self.assertNotEqual(self.lib.read('equipment/printer')['register']['revision'],r['register']['revision'])
        self.assertEqual(self.lib.search('',1)['total_records'],3)
        for identity in ('../secret','equipment/../../secret','stock_source/https://stock.invalid'):
            with self.assertRaises(ValueError):self.lib.read(identity)
        with self.assertRaises(FileNotFoundError):self.lib.read('equipment/missing')

    def test_selection_is_bounded_and_preserves_source_policy(self):
        value=fixture()
        for n in range(50):value['external_resources'][str(n)]={'name':'Printer supply '+str(n),'summary':'x'*10000}
        self.save(value);r=selection(self.root,{'brief':'Printer filament'},{'prompt':'Consider available printer filament'})
        self.assertLessEqual(len(r['records']),5);self.assertLess(len(json.dumps(r)),15500)
        self.assertIn('stock_source/filament',[r['id'] for r in r['records']])
        self.assertIn('online-only stock rows',r['policy'])

    def test_exact_resource_catalog_required_and_v3_only(self):
        job={'v3':True,'channel':'orchestrator'};allowed=approved_tools(job)
        validate_catalog(catalog(*allowed,project_wait=True),allowed)
        with self.assertRaises(AppServerError):validate_catalog(catalog('fabsync_web','fabsync_knowledge'),allowed)
        self.assertNotIn('fabsync_resources',approved_tools({'channel':'orchestrator'}))
        config=capability_overrides(allowed,capability_context={'knowledge_root':str(self.root),'slug':'lamp','actor_task_id':'fixture','project_path':str(self.root)})
        args=config['mcp_servers.fabsync_resources.args'];self.assertIn(str(self.root),args)
        self.assertTrue(any(a.endswith('resource_mcp.py') for a in args))

    def test_read_only_mcp_fetches_no_linked_source_and_cannot_write(self):
        self.save();before=self.lib.path.read_bytes()
        messages=[{'jsonrpc':'2.0','id':1,'method':'tools/list','params':{}},
            {'jsonrpc':'2.0','id':2,'method':'tools/call','params':{'name':'search_resources','arguments':{'query':'filament','limit':5}}},
            {'jsonrpc':'2.0','id':3,'method':'tools/call','params':{'name':'read_resource','arguments':{'id':'stock_source/filament'}}},
            {'jsonrpc':'2.0','id':4,'method':'tools/call','params':{'name':'reserve_stock','arguments':{}}}]
        script=Path(__file__).resolve().parents[1]/'src/fab_sync/resource_mcp.py'
        run=subprocess.run([sys.executable,'-I',str(script),'--root',str(self.root)],input='\n'.join(map(json.dumps,messages))+'\n',
            text=True,capture_output=True,timeout=10)
        self.assertEqual(run.returncode,0,run.stderr);replies={r['id']:r for r in map(json.loads,run.stdout.splitlines())}
        self.assertEqual({r['name'] for r in replies[1]['result']['tools']},{'search_resources','read_resource'})
        self.assertIn('do_not_download',json.dumps(replies[3]));self.assertIn('error',replies[4])
        self.assertEqual(self.lib.path.read_bytes(),before)


class ResourceRuntimeTests(WebFixture):
    def setUp(self):
        super().setUp();write_json(self.repo/'state/v3.json',{});self.workspace=Workspace(self.repo)
        write_json(self.repo/'state/inventory.json',fixture())

    def test_runtime_context_and_readable_snapshot_use_same_shared_register(self):
        seen=[]
        def provider(s,j,*unused):
            seen.append(deepcopy(j['physical_resource_context']))
            return stage1.report(stage1.action('dispose_project',state='deferred',reason='No real work in this fixture.',
                wake_on='An explicit next request.',wait_for=[],goal_ids=[],references=[{'kind':'artifact',
                    'target':self.plan_path.relative_to(self.project).as_posix(),'label':'Bounded synthetic fixture'}],
                economic_stop=stage1.economic_stop()))
        runtime=V3Runtime(self.workspace,provider);self.addCleanup(runtime.close)
        runtime.submit('lamp','orchestrator','Inspect existing printer and filament resources.')
        s=self.wait_for(lambda s:s['jobs'] and all(j['status']=='complete' for j in s['jobs']))
        self.assertIn('equipment/printer',[r['id'] for r in seen[0]['records']]);self.assertFalse(s['decisions'])
        from fab_sync.web.project_maps import capture
        before=deepcopy(s);snap=capture(s,self.project,'Explain existing printer and filament resources.')
        self.assertEqual(s,before);self.assertIn('physical-resources',snap['sources'])
        frozen=snap['sources']['physical-resources']['record'];self.assertTrue(frozen['register']['available'])
        write_json(self.repo/'state/inventory.json',fixture()|{'updated_at':'later'})
        self.assertNotEqual(frozen['register']['revision'],self.workspace.resources()['inventory_status']['revision'])
