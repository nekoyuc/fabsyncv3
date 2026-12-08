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
  with zipfile.ZipFile(f) as z:entries=[(i,z.read(i)) for i in z.infolist()]
  key='Metadata/project_settings.config'
  for n,(i,data) in enumerate(entries):
   if i.filename==key:
    config=json.loads(data);print({k:config.get(k) for k in config if 'extruder_nozzle' in k},flush=True)
    for k in ('extruder_nozzle_stats','extruder_nozzle_stats_new'):
     if config.get(k)==[]:del config[k]
    entries[n]=(i,json.dumps(config).encode())
  with zipfile.ZipFile(f,'w') as z:
   for i,data in entries:z.writestr(i,data)
  s=c.call('slice_project',{'project_id':p['project_id'],'revision':v['revision'],'timeout_seconds':60})
  print(json.dumps({k:s.get(k) for k in ('status','error','effective_settings')}),flush=True)
  assert s['status']=='succeeded'
 finally:c.close()
