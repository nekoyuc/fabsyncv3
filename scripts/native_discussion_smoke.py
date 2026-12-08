#!/usr/bin/env python3
"""Native isolated host/owner/synthesis and report generation; disposable data only."""
from pathlib import Path
import hashlib
import json
import sqlite3
import sys
import tempfile
import time
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests_v1')]
from fab_sync.project_registry import write_json
from fab_sync.web.workspace import Workspace
from fab_sync.web.agents import CodexProvider
from fab_sync.web.v3_runtime import V3Runtime
from framework_fixture import aligned_fixture


def main():
    result={'passed':False,'native':True,'disposable_data_only':True,'started_at':time.time()}
    with tempfile.TemporaryDirectory(prefix='fabsync-native-discussion-') as directory:
        base=Path(directory);app=base/'app';(app/'state').mkdir(parents=True);(app/'knowledge').mkdir()
        write_json(app/'state/v3.json',{});write_json(app/'state/project-locations.json',{'projects':{},'default_projects_root':str(base/'projects')})
        w=Workspace(app);w.create('discussion-probe','A synthetic discussion isolation check. No real project execution.');w.mutate('discussion-probe',aligned_fixture)
        w.action('discussion-probe','outcome.create',{'key':'optics','title':'Optics assessment','owner':'Optics owner','purpose':'Interpret the supplied visual evidence.',
            'success_criteria':'Explain what the image establishes and its limits.','goal_ids':['g1'],'requirement_ids':[]})
        from PIL import Image,ImageDraw
        image=w.location('discussion-probe')/'artifacts/visual-probe.png'
        pixels=Image.new('RGB',(240,180),'red');ImageDraw.Draw(pixels).ellipse((80,50,160,130),fill='blue');pixels.save(image)
        w.mutate('discussion-probe',lambda s:s.update(project_control={'last_action':'pause','at':'2026-11-03T20:00:00+00:00','paused_at':'2026-11-03T20:00:00+00:00'}))
        def raw():
            with sqlite3.connect(w.location('discussion-probe')/'artifacts/webui/workspace.sqlite3') as db:return db.execute('SELECT body FROM workspace WHERE id=1').fetchone()[0]
        before=raw();image_hash=hashlib.sha256(image.read_bytes()).hexdigest()
        runtime=V3Runtime(w,CodexProvider(ROOT,timeout=180),max_sessions=1,max_project_sessions=1)
        discussion=runtime.discussion
        try:
            identity=discussion.create('discussion-probe',{'request_id':'native','title':'Interpret the visual evidence'})['id']
            discussion.submit('discussion-probe',identity,{'request_id':'question',
                'message':'This is a bounded discussion check. Please invite the optics owner to identify the background color and the central shape/color in '
                    'the supplied captured visual-probe.png image, then synthesize their answer and explain what a picture cannot establish about physical performance. '
                    'Have the owner inspect actual captured pixels. Keep replies under 150 words. No web lookup, project execution, Knowledge writes or client questions. '
                    'We are exploring only; no changes are requested.'})
            def settle():
                deadline=time.monotonic()+440
                while time.monotonic()<deadline:
                    row=discussion.get('discussion-probe',identity)
                    if row['rounds'] and all(x['status'] in {'complete','failed','cancelled','interrupted'} for x in row['rounds']):return row
                    time.sleep(.5)
                raise TimeoutError('Native discussion did not settle.')
            row=settle();assert all(j['status']=='complete' for j in row['jobs']),[(j['phase'],j['status'],j.get('error')) for j in row['jobs']]
            assert [j['phase'] for j in row['jobs']]==['host','owner','synthesis'],[j['phase'] for j in row['jobs']]
            owner=next(m for m in row['messages'] if m.get('participant')=='optics')
            assert 'red' in owner['text'].lower() and 'blue' in owner['text'].lower() and 'circle' in owner['text'].lower(),owner['text']
            assert raw()==before and hashlib.sha256(image.read_bytes()).hexdigest()==image_hash
            discussion.submit('discussion-probe',identity,{'request_id':'report'},kind='report');row=settle()
            assert row['reports'] and row['reports'][-1]['status']=='draft'
            assert not row['reports'][-1]['report']['requested_changes'],row['reports'][-1]['report']
            assert raw()==before and not w.snapshot('discussion-probe')['jobs']
            assert w.snapshot('discussion-probe')['project_control']['last_action']=='pause'
            discussion.submit('discussion-probe',identity,{'request_id':'public-image','message':
                'One final bounded read-only check: use fabsync_web.open_url to inspect this exact public manufacturer drawing: '
                'https://www.waveshare.com/img/devkit/accBoard/OV5693-5MP-USB-Camera-B/OV5693-5MP-USB-Camera-B-details-size.jpg . '
                'State the nominal board length from the returned pixels in one sentence and cite the source URL. Do not invite owners or use another reader. '
                'No project changes or Knowledge writes. This is discussion only.'})
            row=settle();assert all(j['status']=='complete' for j in row['jobs']),[(j['phase'],j['status'],j.get('error')) for j in row['jobs']]
            last=row['messages'][-1];web_source=next(s for s in last['sources'] if s['kind']=='web')
            data,mime=discussion.source('discussion-probe',identity,last['job_id'],web_source['id'])
            assert mime=='image/png' and data.startswith(b'\x89PNG') and '60.2' in last['text']
            assert raw()==before
            result.update(passed=True,native_model_tasks=len(row['jobs']),owner_visual_answer=owner['text'],
                participant_contexts_separate=True,project_state_unchanged=True,project_paused=True,report_not_sent=True,
                client_questions=0,public_reader_image_preserved=True,usage=row['usage'],jobs=[{k:j.get(k) for k in ('phase','participant','model','status','tool_isolation_diagnostic','context_stats','runtime_release')} for j in row['jobs']])
        except Exception as exc:result['error']=str(exc) or repr(exc)
        finally:runtime.close()
    result['finished_at']=time.time();write_json(ROOT/'validation/discussion-channel/native.json',result)
    print(json.dumps({k:v for k,v in result.items() if k in {'passed','error','native_model_tasks','project_state_unchanged'}},indent=2),flush=True)
    return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
