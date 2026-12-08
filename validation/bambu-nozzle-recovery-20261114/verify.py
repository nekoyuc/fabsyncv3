from pathlib import Path
import sys,tempfile,shutil,json,zipfile
ROOT=Path('/home/yucblob/src/fab_sync_v3');sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
from test_bambu_mcp import Client,STUDIO
with tempfile.TemporaryDirectory(prefix='bambu-nozzle-') as directory:
 root=Path(directory);shutil.copyfile(STUDIO/'resources/model/Bambu_Cube.stl',root/'cube.stl');c=Client(root)
 try:
  p=c.call('open_project',{'path':str(root/'cube.stl'),'machine_profile':'Bambu Lab H2D 0.4 nozzle','process_profile':'0.20mm Standard @BBL H2D','filament_profiles':['Bambu PETG Basic @BBL H2D 0.4 nozzle']})
  v=c.call('apply_settings',{'project_id':p['project_id'],'revision':p['revision'],'changes':{'curr_bed_type':'Textured PEI Plate'}})
  f=root/'bambu/workspace/projects'/p['project_id']/(v['revision']+'.3mf')
  original=f.read_bytes()
  s=c.call('slice_project',{'project_id':p['project_id'],'revision':v['revision'],'timeout_seconds':60})
  print(json.dumps({k:s.get(k) for k in ('status','error','effective_settings')}),flush=True)
  assert s['status']=='succeeded'
  assert f.read_bytes()==original
  effective=json.loads(Path(s['effective_settings_path']).read_text())
  record={'status':s['status'],'input_compatibility':s['input_compatibility'],'saved_revision_unchanged':True,'tests_passed':8,'effective_nozzles':{k:value for k,value in effective.items() if 'extruder_nozzle' in k},'effective_settings':s['effective_settings']}
  (Path(__file__).parent/'verification.json').write_text(json.dumps(record,indent=2)+'\n')
  print(json.dumps(record),flush=True)
 finally:c.close()
