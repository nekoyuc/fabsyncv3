#!/usr/bin/env python3
"""One real outcome owner uses the Bambu MCP in a disposable project."""
from pathlib import Path
import hashlib
import json
import shutil
import sys
import tempfile
import time
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests_v1')]
from fab_sync.project_registry import write_json
from fab_sync.web.workspace import Workspace
from fab_sync.web.agents import CodexProvider
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.bambu_launcher import STUDIO
from framework_fixture import aligned_fixture


def main():
 result={'passed':False,'native':True,'disposable_project':True,'started_at':time.time()}
 with tempfile.TemporaryDirectory(prefix='fabsync-native-bambu-') as temporary:
  base=Path(temporary);app=base/'app';(app/'state').mkdir(parents=True);(app/'knowledge').mkdir()
  write_json(app/'state/v3.json',{});write_json(app/'state/project-locations.json',{'projects':{},'default_projects_root':str(base/'projects')})
  w=Workspace(app);w.create('bambu-probe','Synthetic digital-only Bambu Studio integration check. No actual printer or material use.')
  def baseline(s):
   aligned_fixture(s)
   s['framework']['content'].update(purpose='Verify the Bambu MCP contract.',scope='Disposable digital cube only.',priorities='Correct saved output and narrow evidence.',resources='No physical operations or spending.',checkpoint='Check exported archive and slice.')
   s['framework']['content']['goals'][0].update(title='Digital Bambu integration',outcome='A saved editable project and fresh slice.',validation='Inspect actual saved files.')
  w.mutate('bambu-probe',baseline);s=w.snapshot('bambu-probe')
  w.action('bambu-probe','outcome.create',{'key':'digital-cube','title':'Digital cube integration','purpose':'Verify actual owner access to the Bambu project tools.',
      'success_criteria':'A source-preserving editable 3MF with five walls and a fresh successful slice; no physical claims.',
      'owner':'Digital integration owner','tags':[],'goal_ids':['g1'],'requirement_ids':[],'work_kind':'exploration'})
  owner=w.location('bambu-probe')/'artifacts/outcomes/digital-cube';owner.mkdir(parents=True,exist_ok=True)
  shutil.copyfile(STUDIO/'resources/model/Bambu_Cube.stl',owner/'cube.stl');source_hash=hashlib.sha256((owner/'cube.stl').read_bytes()).hexdigest()
  native=CodexProvider(ROOT,timeout=180,context_max_chars=32000);native_calls=[]
  def provider(state,job,emit,stop):
   if job['channel']=='owner':native_calls.append(job['id']);return native(state,job,emit,stop)
   return {'status':'complete','headline':'Disposable check settled','summary':'No real project work is authorized by this fixture.','actions':[]}
  runtime=V3Runtime(w,provider,max_sessions=1,max_project_sessions=1)
  try:
   runtime.submit('bambu-probe','owner',
    'One bounded digital MCP verification: call fabsync_bambu.get_environment; open owner-local cube.stl using machine '
    'Bambu Lab A1 mini 0.4 nozzle, process 0.20mm Standard @BBL A1M, filament Generic PLA @BBL A1M. These are synthetic '
    'test presets, not an assertion about actual equipment. Apply wall_loops=5 using the current revision. Export '
    'configured.3mf, fresh-slice that same revision with slice_project and export sliced.3mf using its successful slice_id. '
    'Use actual Bambu MCP tools for every 3MF change and slicing. Save check.json in your owner directory with keys '
    'runtime_version, compatible, wall_loops, slice_status, configured_path, sliced_path, project_id, revision, slice_id. '
    'Use actual tool observations. Verify files and leave cube.stl unchanged. No other integration, project work, '
    'delegation, questions, Knowledge or physical operations. Finish with update_outcome goal_attainment=achieved and '
    'actual saved references; there is no need to polish a report.',outcome_key='digital-cube')
   deadline=time.monotonic()+240
   while time.monotonic()<deadline:
    state=w.snapshot('bambu-probe')
    if state['jobs'] and all(j['status'] in {'complete','failed'} and not j.get('execution_unsettled') for j in state['jobs']):break
    time.sleep(.5)
   else:raise TimeoutError('Native Bambu owner did not settle.')
   owners=[j for j in state['jobs'] if j.get('outcome_key')=='digital-cube']
   assert len(native_calls)==1 and len(owners)==1 and owners[0]['status']=='complete',[(j['status'],j.get('error')) for j in state['jobs']]
   actual=json.loads((owner/'check.json').read_text());assert actual['runtime_version']=='02.08.04.57' and actual['compatible'] and actual['wall_loops']==5 and actual['slice_status']=='succeeded',actual
   for key in ('configured_path','sliced_path'):
    path=Path(actual[key]);path=path if path.is_absolute() else owner/path
    assert path.resolve().is_relative_to(owner.resolve()) and path.is_file(),('Expected owner-local saved 3MF',key,path)
   assert hashlib.sha256((owner/'cube.stl').read_bytes()).hexdigest()==source_hash,'Source STL changed'
   assert not state['decisions'],[(d.get('headline'),d.get('status')) for d in state['decisions']]
   result.update(passed=True,actual=actual,native_model_tasks=1,client_questions=0,model=owners[0].get('model'))
  except Exception as error:
   import traceback
   result['error']=str(error);result['traceback']=traceback.format_exc()
   state=w.snapshot('bambu-probe')
   result['jobs']=[{k:j.get(k) for k in ('id','channel','status','error','tool_isolation_diagnostic')} for j in state['jobs']]
   if (owner/'check.json').is_file():result['check']=json.loads((owner/'check.json').read_text())
  finally:runtime.close()
 result['finished_at']=time.time();write_json(ROOT/'validation/bambu-mcp/native.json',result)
 print(json.dumps({k:v for k,v in result.items() if k in {'passed','error','native_model_tasks','client_questions'}},indent=2),flush=True)
 return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
