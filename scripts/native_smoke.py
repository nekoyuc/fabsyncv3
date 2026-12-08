#!/usr/bin/env python3
"""Disposable native Codex / v3 action / evidence / Guide integration check."""
from pathlib import Path
import json
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from fab_sync.web.workspace import Workspace
from fab_sync.web.agents import CodexProvider
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web.framework import initial
from fab_sync.project_registry import write_json


def main():
    result={'native':True,'started_at':time.time(),'passed':False}
    with tempfile.TemporaryDirectory(prefix='fabsync-v3-native-') as td:
        base=Path(td);app=base/'app';(app/'state').mkdir(parents=True);(app/'knowledge').mkdir()
        for name in ('v3',):write_json(app/'state'/(name+'.json'),{})
        write_json(app/'state/project-locations.json',{'projects':{},'default_projects_root':str(base/'projects')})
        w=Workspace(app)
        w.create('native-probe','Developer smoke test: deliver a tiny inspectable UTF-8 text output proving that the native v3 agent action path works. No physical work or outside commitments.')
        initial_state=w.snapshot('native-probe')
        assert not initial_state['requirements'] and not initial_state['outcomes']
        assert initial_state['framework']['revision']==0
        # Client-supplied image fixture: the Guide must inspect the actual captured pixels.
        import struct,zlib,base64
        def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
        pixels=b''.join(b'\x00'+b''.join(bytes((0,0,255) if (x-32)**2+(y-32)**2<12**2 else (255,0,0)) for x in range(64)) for y in range(64))
        image=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',64,64,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(pixels))+chunk(b'IEND',b'')
        fixture=w.location('native-probe')/'artifacts/client-image.png';fixture.parent.mkdir(exist_ok=True);fixture.write_bytes(image)
        provider=CodexProvider(ROOT,timeout=120,context_max_chars=64000)
        runtime=V3Runtime(w,provider,max_sessions=2,max_project_sessions=2)
        try:
            runtime.submit('native-probe','orchestrator',
                'Start from this fresh client brief. Establish one simple framework goal and propose the requirement that '
                'artifacts/outcomes/native-output/native.txt contain exactly STAGE1_NATIVE_OK followed by a newline. '
                'Prepare one exact initial desired-outcome framework decision with ask_client.scope_target submitted. '
                'The harness will review and accept that outcome and proposed requirement through normal client actions. '
                'After acceptance create one native-output owner via an initial plan and assign it to save/read the text. '
                'The client supplied artifacts/client-image.png is a visual test input: cite it with the text in the final '
                'publish_result. Use provisional evidence assessment; no independent physical/design check is requested. '
                'Dispose the project complete when this small result is saved. No extra research, plan approval, internal '
                'funding approval or client questions after the initial outcome agreement are needed.')
            outcome_approved=False
            outcome_questions=[]
            deadline=time.monotonic()+480
            previous=None
            while time.monotonic()<deadline:
                s=w.snapshot('native-probe')
                if not outcome_approved and s['framework'].get('proposal') and not any(j['status'] in {'queued','running','stopping'} for j in s['jobs']):
                    proposal=s['framework']['proposal']
                    assert proposal['content']['goals'], 'The team must establish a meaningful result goal.'
                    assert s['requirements'], 'The team must propose its own requirement from the client brief.'
                    outcome_questions=[q['id'] for q in s['decisions']]
                    assert all(q['authority_area'] in {'desired_outcome','material_scope'} for q in s['decisions'])
                    with runtime.lock:
                        for requirement in s['requirements']:
                            w.action('native-probe','requirement',{'id':requirement['id'],'status':'accepted'})
                        w.action('native-probe','framework',{'operation':'approve-proposal','expected_revision':s['framework']['revision'],'expected_proposal':proposal['token']})
                        outcome_approved=True
                        runtime._deliver_outcome_followups('native-probe')
                    s=w.snapshot('native-probe')
                statuses=[(j['outcome_key'] or 'orchestrator',j['status']) for j in s['jobs']]
                if statuses!=previous:
                    print(json.dumps({'jobs':statuses}),flush=True);previous=statuses
                if any(j['status']=='failed' for j in s['jobs']):
                    raise RuntimeError('; '.join(j.get('error','') for j in s['jobs'] if j['status']=='failed'))
                if s.get('result_packages') and not any(j['status'] in {'queued','running','stopping'} or j.get('v3_reserved_seconds') for j in s['jobs']):break
                time.sleep(1)
            else:raise TimeoutError('The native smoke test did not finish within its developer watchdog.')
            output=w.location('native-probe')/'artifacts/outcomes/native-output/native.txt'
            if output.read_bytes()!=b'STAGE1_NATIVE_OK\n':raise AssertionError('Native output mismatch.')
            if not outcome_approved:raise AssertionError('Initial outcome agreement was not exercised.')
            if len(s['decisions'])!=len(outcome_questions):raise AssertionError('An unnecessary execution question was created after outcome agreement.')
            reading=runtime.guide.submit('native-probe','Inspect the captured client-image.png. Describe its visible dominant background color, the central shape and its color, and include that figure. Explain what the text output establishes. Use captured evidence only.',
                kind='reading_document',request_id='native-reading')
            deadline=time.monotonic()+150
            while time.monotonic()<deadline:
                s=w.snapshot('native-probe');j=next(j for j in s['guide_jobs'] if j['id']==reading['id'])
                if j['status']=='failed':raise RuntimeError(j['error'])
                if j['status']=='complete':break
                time.sleep(1)
            else:raise TimeoutError('The native reading document did not finish.')
            from fab_sync.web.v3_reading import render
            page=render(w.snapshot('native-probe',include_reading_data=True),reading['id'])
            if b'base64,' not in page or b'red' not in page.lower() or b'blue' not in page.lower():
                raise AssertionError('Native Guide did not explain the actual captured visual fixture.')
            from fab_sync.web.v3_reading import store_path
            saved=json.loads(store_path(app,'native-probe',reading['id']).read_text())
            write_json(ROOT/'validation/native-reading-document.json',saved['document'])
            result.update(passed=True,output_verified=True,reading_html_bytes=len(page),resources=s['v3_resources'],
                jobs=[{k:j.get(k) for k in ('id','outcome_key','status','model','context_stats','usage','runtime_release')} for j in s['jobs']],
                fresh_project=True,initial_outcome_questions=len(outcome_questions),execution_questions=len(s['decisions'])-len(outcome_questions),visual_reading_verified=True,decisions=len(s['decisions']),result_packages=len(s['result_packages']))
        except Exception as exc:
            result['error']=str(exc)
            result['jobs']=[{k:j.get(k) for k in ('outcome_key','status','error','context_stats')} for j in w.snapshot('native-probe')['jobs']]
        finally:
            final=w.snapshot('native-probe')
            diagnostics={'outcomes':final.get('outcomes'),'disposition':final.get('coordination_disposition'),
                'reports':{p.name:json.loads(p.read_text()) for p in (w.location('native-probe')/'artifacts/webui/reports').glob('*.json')}}
            write_json(ROOT/'validation/native-smoke-reports.json',diagnostics)
            runtime.close()
    result['finished_at']=time.time()
    write_json(ROOT/'validation/native-smoke.json',result)
    print(json.dumps(result,indent=2),flush=True)
    return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
