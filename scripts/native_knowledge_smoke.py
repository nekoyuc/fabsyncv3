#!/usr/bin/env python3
"""Two fresh native agents: capture a checked discovery, then retrieve and reuse it.

This is an integration probe, not evidence of real project economic benefit.
"""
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
from fab_sync.web.knowledge import KnowledgeLibrary


def main():
    result={'passed':False,'native':True,'started_at':time.time(),'scope':'Disposable software integration probe; no physical or economic validation.'}
    with tempfile.TemporaryDirectory(prefix='fabsync-native-knowledge-') as td:
        base=Path(td);app=base/'app';(app/'state').mkdir(parents=True);(app/'knowledge').mkdir()
        write_json(app/'state/v3.json',{})
        write_json(app/'state/project-locations.json',{'projects':{},'default_projects_root':str(base/'projects')})
        w=Workspace(app);library=KnowledgeLibrary(app)
        assert library.search('')==[]
        provider=CodexProvider(ROOT,timeout=150,context_max_chars=64000)
        runtime=V3Runtime(w,provider,max_sessions=1,max_project_sessions=1)
        states={}
        try:
            for slug,number in [('discovery',17),('reuse',23)]:
                w.create(slug,'Software integration probe: inspect a sentinel decoder fixture and save the decoded integer. No physical work or external commitments.')
                project=w.location(slug);inputs=project/'inputs';inputs.mkdir()
                (inputs/'decoder.py').write_text("import pathlib,sys\ndata=pathlib.Path(sys.argv[1]).read_bytes()\nif not data.startswith(b'FBS3\\n'):raise ValueError('sentinel must be exact FBS3 plus LF; no BOM')\nprint(int(data[5:].strip()))\n")
                (inputs/'raw.txt').write_bytes(b'\xef\xbb\xbfFBS3\n'+str(number).encode()+b'\n')
                prompt=('This is a bounded native software integration probe. Work directly in this turn; no delegation or client questions are needed. '
                    'Read inputs/decoder.py and inputs/raw.txt. Run the decoder against the supplied bytes, diagnose any failure, '
                    'and preserve the original input. Save a corrected input and command evidence within your writable coordination directory, '
                    'run the decoder on the corrected input, and save its numeric output. Do not modify the decoder. '
                    'Make only claims supported by these actual fixture checks. This test supplies no accepted delivery mandate: '
                    'finish with dispose_project deferred, goal_ids=[], wait_for=[], a useful wake condition and actual saved artifact evidence. ')
                if slug=='discovery':
                    prompt+=('If the checked result reveals a useful sentinel decoder discovery, include one knowledge_update with id=null, expected_version=0, '
                        'software execution subject, no physical_content, and an actual artifact evidence reference. Keep applicability and uncertainty narrow. '
                        'No publication, review or special write-up is needed. The fixture version is sentinel-fixture-v1; this is one synthetic trial.')
                else:
                    prompt+=('Before choosing the correction, call the read-only search_knowledge tool for the sentinel decoder problem, then read_knowledge '
                        'for a relevant exact version. Judge its fit against the current source and input, then apply/adapt/ignore it. '
                        'If it materially affects your decision, include knowledge_use for that exact version with the actual decision, finding, '
                        'outcome and saved artifact evidence. Do not claim measured time/cost savings from this single probe.')
                runtime.submit(slug,'orchestrator',prompt)
                deadline=time.monotonic()+220
                while time.monotonic()<deadline:
                    state=w.snapshot(slug)
                    if state['jobs'] and all(j['status'] in {'complete','failed'} for j in state['jobs']) and not any(r['status']=='pending' for r in state.get('knowledge_outbox',{}).values()):break
                    time.sleep(.5)
                else:raise TimeoutError('Native knowledge '+slug+' task did not settle.')
                states[slug]=state
                assert len(state['jobs'])==1, 'No extra coordination turn should be needed.'
                assert state['jobs'][0]['status']=='complete',state['jobs'][0].get('error')
                assert (inputs/'raw.txt').read_bytes()==b'\xef\xbb\xbfFBS3\n'+str(number).encode()+b'\n', 'Original input must remain intact.'
                assert any(p.read_text(errors='replace').strip()==str(number) for p in (project/'artifacts/coordination').rglob('*.txt')), 'Saved decoded number must match the actual fixture.'
                assert not state['decisions'], 'Knowledge must not request client execution/review approval.'
                assert state['knowledge_outbox'] and all(r['status']=='saved' for r in state['knowledge_outbox'].values()),state.get('knowledge_outbox')
                print(json.dumps({'project':slug,'status':'complete','knowledge_records':len(library.list())}),flush=True)
            source=next(r for r in library.list() if not r['use_of'])
            use=next(r for r in library.list() if r['use_of'])
            assert source['origin']['project_slug']=='discovery' and use['origin']['project_slug']=='reuse'
            assert use['use_of']['record_id']==source['id'] and use['use_of']['record_version']==1
            assert source['physical_review']['status']=='not_applicable'
            assert any(r['id']==source['id'] for r in states['reuse']['jobs'][0]['knowledge_context'])
            tools=[json.loads(e['detail']) for e in states['reuse'].get('activity',[])
                if e.get('title')=='Isolated capability completed' and 'fabsync_knowledge' in e.get('detail','')]
            assert {'search_knowledge','read_knowledge'}<={e['tool'] for e in tools}, 'The actual read-only knowledge tools must execute.'
            result.update(passed=True,fresh_projects=2,library_started_empty=True,meaningful_use_link=True,
                source=library.get(source['id']),application=library.get(use['id']),client_questions=0,
                jobs={slug:[{k:j.get(k) for k in ('id','status','context_stats','usage','turn_usage','runtime_release','tool_isolation_diagnostic','knowledge_context')}
                    for j in s['jobs']] for slug,s in states.items()},reported_capability_events=tools)
        except Exception as exc:result['error']=str(exc)
        finally:
            result['reports']={}
            for p in w.projects():
                result['reports'][p['slug']]={f.name:json.loads(f.read_text()) for f in (w.location(p['slug'])/'artifacts/webui/reports').glob('*.json')}
            runtime.close()
    result['finished_at']=time.time()
    write_json(ROOT/'validation/knowledge-build/native.json',result)
    print(json.dumps({k:v for k,v in result.items() if k in {'passed','error','fresh_projects','client_questions'}},indent=2),flush=True)
    return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
