import json, sys, time
from pathlib import Path
sys.path.insert(0, '/home/yucblob/src/fab_sync_v3/src')
from fab_sync.web.agents import GuideClient, CoordinationClient, verify_project_access, verify_owner_boundary
from fab_sync.web.isolation import effective_integration_inventory
root=Path('/home/yucblob/src/fab_sync_v3')
project=Path('/home/yucblob/src/fab_sync_v3_projects/auto-photo-booth-9')
directory=project/'artifacts/coordination'
versions=sys.argv[1:] or ['0.167.0','0.166.0']
results=[]
for version in versions:
 binary='/home/yucblob/.codex/packages/standalone/releases/'+version+'-x86_64-unknown-linux-musl/bin/codex'
 row={'version':version,'model_turns_started':0}
 try:
  with GuideClient(project_root=root,run_root=directory,codex_binary=binary,timeout=60) as discovery:
   discovery.initialize()
   config=discovery.request('config/read',{'includeLayers':False},deadline=time.monotonic()+60).get('config',{})
   inventory=effective_integration_inventory(discovery,config,[root,directory])
  instance=CoordinationClient(project_root=root,run_root=directory,codex_binary=binary,timeout=60)
  instance.disabled_integrations=inventory
  instance.approved_integrations={}
  policy={'type':'workspaceWrite','writableRoots':[str(directory)],'networkAccess':False,'excludeTmpdirEnvVar':True,'excludeSlashTmp':True}
  with instance as client:
   client.initialize()
   row['access']=verify_project_access(client,directory,policy)
   row['boundary']=verify_owner_boundary(client,project,directory,policy)
   row['passed']=True
 except Exception as error:
  row.update(passed=False,error=str(error)[:2500])
 results.append(row)
 print(json.dumps(row),flush=True)
Path('/home/yucblob/src/fab_sync_v3/validation/workshop-response-runtime/probe-results.json').write_text(json.dumps(results,indent=2)+'\n')
