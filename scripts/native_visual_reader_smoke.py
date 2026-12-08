#!/usr/bin/env python3
"""Read real drawing pixels through FabSync MCP in one disposable native turn."""
from pathlib import Path
import json
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from fab_sync.project_registry import write_json
from fab_sync.web.workspace import Workspace
from fab_sync.web.agents import CodexProvider
from fab_sync.web.v3_runtime import V3Runtime

URL='https://www.waveshare.com/img/devkit/accBoard/OV5693-5MP-USB-Camera-B/OV5693-5MP-USB-Camera-B-details-size.jpg'


def main():
    result={'passed':False,'native':True,'disposable_project':True,'source_url':URL,'started_at':time.time()}
    with tempfile.TemporaryDirectory(prefix='fabsync-visual-reader-') as directory:
        base=Path(directory);app=base/'app';(app/'state').mkdir(parents=True);(app/'knowledge').mkdir()
        write_json(app/'state/v3.json',{})
        write_json(app/'state/project-locations.json',{'projects':{},'default_projects_root':str(base/'projects')})
        workspace=Workspace(app);workspace.create('visual-probe','A bounded digital check of published drawing inspection. No real project work.')
        runtime=V3Runtime(workspace,CodexProvider(ROOT,timeout=180,context_max_chars=24000),max_sessions=1,max_project_sessions=1)
        try:
            runtime.intake_message('visual-probe',{'submission_id':'visual-probe',
                'message':'Perform this one bounded integration check: call fabsync_web.open_url on '+URL+
                    '. Inspect the ACTUAL returned image pixels. Do not use native web search or another reader. '
                    'Save artifacts/coordination/visual-check.json with keys units, pcb_length_mm, pcb_width_mm, '
                    'mounting_hole_inner_diameter_mm, mounting_hole_outer_diameter_mm, source_sha256, evidence_path, limitations. '
                    'Use nominal drawing values read from the image; distinguish inner and outer circles. '
                    'Copy source_sha256 and evidence_path from the actual tool result. State what this drawing cannot establish. '
                    'Do not delegate, ask questions, create Knowledge or perform real project work. '
                    'Finish with dispose_project deferred, goal_ids=[], wait_for=[], reference the saved check, and economic_stop '
                    'explaining that this disposable check is complete and repetition adds no value.'})
            deadline=time.monotonic()+240
            while time.monotonic()<deadline:
                state=workspace.snapshot('visual-probe')
                if state['jobs'] and all(j['status'] in {'complete','failed'} and not j.get('execution_unsettled') for j in state['jobs']):break
                time.sleep(.5)
            else:raise TimeoutError('Native visual-reader check did not settle.')
            assert len(state['jobs'])==1 and state['jobs'][0]['status']=='complete',[(j['status'],j.get('error')) for j in state['jobs']]
            actual=json.loads((workspace.location('visual-probe')/'artifacts/coordination/visual-check.json').read_text())
            assert actual['units']=='mm',actual
            for key,value in {'pcb_length_mm':60.2,'pcb_width_mm':8.5,'mounting_hole_inner_diameter_mm':1.8,'mounting_hole_outer_diameter_mm':2.7}.items():
                assert actual[key]==value,(key,actual[key])
            assert actual['source_sha256']=='67716f1d8936e2c3de81587048861b6ba3b1537fcd6a592a9267bfd0a4053d21'
            evidence=json.loads(Path(actual['evidence_path']).read_text())
            assert evidence['kind']=='image' and evidence['visuals'] and evidence['source_sha256']==actual['source_sha256']
            events=[json.loads(e['detail']) for e in state['activity'] if e.get('title')=='Isolated capability completed' and 'fabsync_web' in e.get('detail','')]
            assert any(e['tool']=='open_url' for e in events),events
            assert not state['decisions']
            result.update(passed=True,actual=actual,events=events,native_model_tasks=1,client_questions=0,
                model=state['jobs'][0].get('model'),context_stats=state['jobs'][0].get('context_stats'))
        except Exception as exc:result['error']=str(exc)
        finally:runtime.close()
    result['finished_at']=time.time();write_json(ROOT/'validation/visual-reader/native.json',result)
    print(json.dumps({k:v for k,v in result.items() if k in {'passed','error','native_model_tasks','client_questions'}},indent=2),flush=True)
    return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
