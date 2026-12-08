from pathlib import Path
import sys,tempfile,shutil,hashlib,json
from datetime import datetime,timezone
ROOT=Path('/home/yucblob/src/fab_sync_v3');sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
from test_bambu_mcp import Client,STUDIO
HERE=Path(__file__).parent
SOURCE=Path('/home/yucblob/src/fab_sync_v3_projects/auto-photo-booth-9/artifacts/outcomes/physical-booth/bc4-root-clearance-preparation-20261115/preparation/models')
report={'verified_at':datetime.now(timezone.utc).isoformat(),'disposable_workspace':True,'parts':[]}
with tempfile.TemporaryDirectory(prefix='bambu-connection-probe-') as directory:
 root=Path(directory);client=Client(root)
 try:
  client.call('list_profiles',{'kind':'machine','query':'H2D 0.4'})
  for name in ('BC4-arm-exact-mm.stl','BC4-truss-exact-mm.stl','cube.stl'):
   source=STUDIO/'resources/model/Bambu_Cube.stl' if name=='cube.stl' else SOURCE/name
   digest=hashlib.sha256(source.read_bytes()).hexdigest();shutil.copyfile(source,root/name)
   project=client.call('open_project',{'path':str(root/name),'machine_profile':'Bambu Lab H2D 0.4 nozzle','process_profile':'0.20mm Standard @BBL H2D','filament_profiles':['Bambu PETG Basic @BBL H2D 0.4 nozzle']})
   assert hashlib.sha256(source.read_bytes()).hexdigest()==digest
   report['parts'].append({'filename':name,'source_sha256':digest,'imported':True,'revision':project['revision'],'meshes':project['project']['meshes']})
  changed=client.call('apply_settings',{'project_id':project['project_id'],'revision':project['revision'],'changes':{'curr_bed_type':'Textured PEI Plate'}})
  project['revision']=changed['revision']
  sliced=client.call('slice_project',{'project_id':project['project_id'],'revision':project['revision'],'timeout_seconds':60})
  report['cube_slice_status']=sliced['status']
  report['cube_slice_error']=sliced.get('error')
  client.close();client=Client(root)
  reopened=client.call('inspect_project',{'project_id':project['project_id']})
  assert reopened['revision']==project['revision']
  report['new_worker_reopens_saved_project']=True
 finally:client.close()
(HERE/'verification.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'imports':[r['filename'] for r in report['parts']],'cube_slice_status':report['cube_slice_status'],'new_worker_reopens_saved_project':True}))
