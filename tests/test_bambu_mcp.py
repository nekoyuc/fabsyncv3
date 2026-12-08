"""Owner-scoped Bambu project edits and actual pinned Studio round trips."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
import zipfile
from unittest.mock import patch

from fab_sync.bambu_tools import NAMES,SCHEMAS
from fab_sync.bambu_launcher import command,STUDIO
from fab_sync.bambu_mcp import prepare_slice_input
from fab_sync.workshop_mcp import validate_print_preflight
from fab_sync.web.isolation import approved_tools,capability_overrides,validate_catalog
from fab_sync.app_server import AppServerError
from capability_fixture import catalog


class BambuContractTests(unittest.TestCase):
    def test_empty_nozzle_compatibility_preserves_source_and_explicit_selections(self):
        for settings,changed in (({'extruder_nozzle_stats':[]},True),
                ({'extruder_nozzle_stats':[],'extruder_nozzle_stats_new':[]},True),
                ({'extruder_nozzle_stats':['Standard#1'],'extruder_nozzle_stats_new':[]},False),
                ({'extruder_nozzle_stats_new':['Standard#1']},False),({},False)):
            with self.subTest(settings=settings),tempfile.TemporaryDirectory() as temporary:
                root=Path(temporary);source=root/'saved.3mf'
                with zipfile.ZipFile(source,'w') as archive:
                    archive.writestr('Metadata/project_settings.config',json.dumps({**settings,'printer_model':'H2D'}))
                    archive.writestr('3D/3dmodel.model',b'unchanged geometry')
                original=source.read_bytes()
                target,record=prepare_slice_input(source,root)
                self.assertEqual(source.read_bytes(),original)
                self.assertEqual(record is not None,changed)
                with zipfile.ZipFile(target) as archive:
                    self.assertEqual(archive.read('3D/3dmodel.model'),b'unchanged geometry')
                    actual=json.loads(archive.read('Metadata/project_settings.config'))
                expected={'printer_model':'H2D'} if changed else {**settings,'printer_model':'H2D'}
                self.assertEqual(actual,expected)

    def test_only_v3_outcome_owners_receive_the_editing_tools(self):
        for job in ({'v3':True,'channel':'orchestrator'},{'v3':True,'channel':'guide'},{'v3':True,'channel':'discussion'},
                    {'channel':'owner','outcome_key':'design'}):
            self.assertNotIn('fabsync_bambu',approved_tools(job))
        self.assertEqual(approved_tools({'v3':True,'channel':'owner','outcome_key':'design'})['fabsync_bambu'],NAMES)
        for forbidden in ('print','start_print','open_in_studio','execute','run_code','send_gcode','compare_candidates','record_print_context'):
            self.assertNotIn(forbidden,NAMES)

    def test_launcher_and_exact_catalog_are_owner_bound(self):
        with self.assertRaises(ValueError):capability_overrides({'fabsync_bambu':NAMES})
        value=capability_overrides({'fabsync_bambu':NAMES},'/tmp/owner')
        self.assertIn('/tmp/owner',value['mcp_servers.fabsync_bambu.args'])
        self.assertTrue(any('bambu_launcher.py' in arg for arg in value['mcp_servers.fabsync_bambu.args']))
        valid=catalog('fabsync_bambu');validate_catalog(valid,{'fabsync_bambu':NAMES})
        valid['data'][0]['tools']['apply_settings']['inputSchema']['properties']['command']={'type':'string'}
        with self.assertRaises(AppServerError):validate_catalog(valid,{'fabsync_bambu':NAMES})


class Client:
    def __init__(self,root):
        self.sequence=0
        self.process=subprocess.Popen(command(root),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    def call(self,name,args=None,error=False):
        self.sequence+=1;p=self.process
        p.stdin.write(json.dumps({'jsonrpc':'2.0','id':self.sequence,'method':'tools/call','params':{'name':name,'arguments':args or {}}})+'\n');p.stdin.flush()
        line=p.stdout.readline()
        if not line:raise RuntimeError('Bambu worker ended: '+p.stderr.read()[-2000:])
        result=json.loads(line)['result']
        if error:
            if not result.get('isError'):raise AssertionError('Expected an MCP tool error')
            return result
        if result.get('isError'):raise AssertionError(result['content'])
        return result['structuredContent']
    def close(self):
        self.process.stdin.close()
        try:self.process.wait(timeout=10)
        finally:
            if self.process.poll() is None:self.process.kill();self.process.wait(timeout=5)
            self.process.stdout.close();self.process.stderr.close()


@unittest.skipUnless(os.environ.get('FABSYNC_RUN_SANDBOX_TESTS')=='1','Real pinned Bambu Studio and Linux namespace opt-in.')
class BambuWorkerTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory();self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name);self.owner=self.root/'owner';self.owner.mkdir()
        self.model=self.owner/'cube.stl';shutil.copyfile(STUDIO/'resources/model/Bambu_Cube.stl',self.model)
        self.client=Client(self.owner);self.addCleanup(lambda:self.client.close() if self.client else None)
    def import_cube(self):
        return self.client.call('open_project',{'path':str(self.model),'machine_profile':'Bambu Lab A1 mini 0.4 nozzle',
            'process_profile':'0.20mm Standard @BBL A1M','filament_profiles':['Generic PLA @BBL A1M']})

    def test_h2d_cli_import_with_empty_nozzle_stats_slices_without_changing_revision(self):
        project=self.client.call('open_project',{'path':str(self.model),
            'machine_profile':'Bambu Lab H2D 0.4 nozzle','process_profile':'0.20mm Standard @BBL H2D',
            'filament_profiles':['Bambu PETG Basic @BBL H2D 0.4 nozzle']})
        changed=self.client.call('apply_settings',{'project_id':project['project_id'],'revision':project['revision'],
            'changes':{'curr_bed_type':'Textured PEI Plate'}})
        source=Path(changed['path']);original=source.read_bytes()
        with zipfile.ZipFile(source) as archive:
            self.assertEqual(json.loads(archive.read('Metadata/project_settings.config'))['extruder_nozzle_stats'],[])
        sliced=self.client.call('slice_project',{'project_id':project['project_id'],'revision':changed['revision'],'timeout_seconds':60})
        self.assertEqual(sliced['status'],'succeeded',sliced)
        self.assertEqual(source.read_bytes(),original)
        self.assertEqual(sliced['effective_settings']['printer_model'],'Bambu Lab H2D')
        self.assertEqual(sliced['input_compatibility']['removed_keys'],['extruder_nozzle_stats'])
        effective=json.loads(Path(sliced['effective_settings_path']).read_text())
        self.assertTrue(effective['extruder_nozzle_stats'])
        with zipfile.ZipFile(source) as original_zip,zipfile.ZipFile(Path(sliced['project_path']).parent/'input.3mf') as staged:
            for name in original_zip.namelist():
                if name!='Metadata/project_settings.config':self.assertEqual(original_zip.read(name),staged.read(name))

    def test_runtime_import_edit_export_reopen_and_fresh_slice(self):
        env=self.client.call('get_environment');self.assertTrue(env['compatible']);self.assertEqual(env['version'],'02.08.04.57')
        original=hashlib.sha256(self.model.read_bytes()).hexdigest();project=self.import_cube()
        identity=project['project_id'];revision=project['revision']
        changed=self.client.call('apply_settings',{'project_id':identity,'revision':revision,'changes':{'wall_loops':4,'sparse_infill_density':20}})
        rotated=self.client.call('edit_regions',{'project_id':identity,'revision':changed['revision'],
            'edits':[{'action':'rotate','instance':0,'degrees_xyz':[0,0,45]}]})
        rotated=self.client.call('arrange_project',{'project_id':identity,'revision':rotated['revision']})
        saved=self.owner/'configured.3mf'
        self.client.call('export_project',{'project_id':identity,'revision':rotated['revision'],'destination':str(saved)})
        self.assertTrue(saved.is_file());reopened=self.client.call('open_project',{'path':str(saved)})
        settings=self.client.call('get_settings',{'project_id':reopened['project_id'],'keys':['wall_loops','sparse_infill_density']})
        self.assertEqual(settings['settings']['wall_loops']['value'],4)
        slice=self.client.call('slice_project',{'project_id':identity,'revision':rotated['revision'],'timeout_seconds':60})
        self.assertEqual(slice['status'],'succeeded',slice)
        self.assertEqual(slice['runtime'],{'version':env['version'],'binary_sha256':env['binary_sha256']})
        self.assertEqual(slice['plate_index'],0)
        self.assertEqual(slice['effective_settings_sha256'],hashlib.sha256(Path(slice['effective_settings_path']).read_bytes()).hexdigest())
        self.assertEqual(int(slice['effective_settings']['wall_loops']),4)
        exported=self.owner/'sliced.3mf'
        result=self.client.call('export_project',{'project_id':identity,'revision':rotated['revision'],'destination':str(exported),'slice_id':slice['slice_id']})
        self.assertTrue(result['sliced']);self.assertEqual(hashlib.sha256(exported.read_bytes()).hexdigest(),slice['sha256'])
        for attachment in (saved, exported):
            digest = hashlib.sha256(attachment.read_bytes()).hexdigest()
            validate_print_preflight(self.root, [{'attachment_sha256': digest, 'slice_record_path': slice['record_path'],
                'critical_settings': [{'key': 'wall_loops', 'value': '4'}]}], [(attachment, {'sha256': digest})])
        self.assertEqual(hashlib.sha256(self.model.read_bytes()).hexdigest(),original)
        self.client.call('apply_settings',{'project_id':identity,'revision':revision,'changes':{'wall_loops':2}},error=True)
        self.client.call('export_project',{'project_id':identity,'revision':revision,'destination':str(self.owner/'wrong.3mf'),'slice_id':slice['slice_id']},error=True)
        self.client.call('export_project',{'project_id':identity,'revision':rotated['revision'],'destination':str(saved)},error=True)
        attempt={'project_id':identity,'revision':rotated['revision'],'timeout_seconds':60,
                 'retry_of_slice_id':slice['slice_id']}
        self.client.call('slice_project',{**attempt,'plate_index':1},error=True)
        self.client.call('slice_project',{**attempt,'revision':revision},error=True)
        replay=self.client.call('slice_project',attempt)
        self.assertEqual(replay['status'],'succeeded',replay)
        self.assertEqual(replay['runtime'],slice['runtime'])
        self.assertEqual(replay['slice_input_sha256'],slice['slice_input_sha256'])
        self.assertEqual(replay['retry_of_slice_id'],slice['slice_id'])
        self.assertNotEqual(replay['slice_id'],slice['slice_id'])

    def test_outside_files_symlinks_code_and_unknown_settings_are_rejected(self):
        outside=self.root/'outside.3mf';outside.write_text('unrelated working file')
        self.client.call('open_project',{'path':str(outside)},error=True)
        (self.owner/'escape.3mf').symlink_to(outside)
        self.client.call('open_project',{'path':str(self.owner/'escape.3mf')},error=True)
        project=self.import_cube();identity=project['project_id'];revision=project['revision']
        self.client.call('export_project',{'project_id':identity,'revision':revision,'destination':str(self.root/'outside-export.3mf')},error=True)
        self.client.call('apply_settings',{'project_id':identity,'revision':revision,'changes':{'invented_setting':7}},error=True)
        self.client.call('edit_regions',{'project_id':identity,'revision':revision,'edits':[{'action':'execute','code':'bad'}]},error=True)
        self.assertEqual(outside.read_text(),'unrelated working file');self.assertFalse((self.root/'outside-export.3mf').exists())

    def test_projects_survive_server_restart_and_new_owner_cannot_access_them(self):
        project=self.import_cube();self.client.close();self.client=Client(self.owner)
        r=self.client.call('inspect_project',{'project_id':project['project_id']});self.assertEqual(r['revision'],project['revision'])
        other=self.root/'other';other.mkdir();client=Client(other)
        try:client.call('inspect_project',{'project_id':project['project_id']},error=True)
        finally:client.close()

    def test_stopping_the_mcp_kills_its_slice_and_reports_interrupted_afterward(self):
        project=self.import_cube();fake=self.root/'slow-studio';fake.mkdir()
        # A deterministic CLI fixture exercises real namespace/process cleanup
        # without spending a minute slicing an unnecessarily complex model.
        launcher=fake/'AppRun'
        launcher.write_text('#!/bin/sh\nfor arg do\n if [ "$arg" = "--help" ]; then echo BambuStudio-02.08.04.57; exit 0; fi\ndone\n'
            +'touch '+str(self.owner/'slice-started')+'\nsleep 60\n')
        launcher.chmod(0o755)
        binary=fake/'bin/bambu-studio'
        binary.parent.mkdir()
        binary.write_bytes(b'CLI cancellation fixture')
        with patch('fab_sync.bambu_launcher.configured_runtimes',
                   return_value=('02.08.04.57',{'02.08.04.57':{'path':fake,'role':'editing'}})):
            slow=Client(self.owner)
        try:
            slow.process.stdin.write(json.dumps({'jsonrpc':'2.0','id':1,'method':'tools/call','params':{
                'name':'slice_project','arguments':{'project_id':project['project_id'],'revision':project['revision']}}})+'\n')
            slow.process.stdin.flush();deadline=time.monotonic()+6
            while not (self.owner/'slice-started').exists() and time.monotonic()<deadline:time.sleep(.02)
            self.assertTrue((self.owner/'slice-started').exists())
            records=list((self.owner/'bambu/workspace/slices').glob('*/slice.json'));self.assertEqual(len(records),1)
            identity=records[0].parent.name
            self.assertEqual(self.client.call('get_slice',{'slice_id':identity})['status'],'running')
            def descendants(pid):
                path=Path(f'/proc/{pid}/task/{pid}/children')
                children=[int(n) for n in path.read_text().split()] if path.exists() else []
                return children+[nested for child in children for nested in descendants(child)]
            children=descendants(slow.process.pid);self.assertTrue(children)
            slow.process.terminate();slow.process.wait(timeout=5)
            def live(pid):
                try:return Path(f'/proc/{pid}/stat').read_text().split()[2]!='Z'
                except FileNotFoundError:return False
            deadline=time.monotonic()+3
            while any(live(pid) for pid in children) and time.monotonic()<deadline:time.sleep(.02)
            self.assertFalse(any(live(pid) for pid in children))
            interrupted=self.client.call('get_slice',{'slice_id':identity})
            self.assertEqual(interrupted['status'],'interrupted')
            self.assertEqual(interrupted['runtime']['version'],'02.08.04.57')
            self.assertIn('slice_input_sha256',interrupted)
        finally:slow.close()
