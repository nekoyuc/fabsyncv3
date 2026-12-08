#!/usr/bin/env python3
"""Disposable Discussion UI with scripted replies; no native model calls."""
from pathlib import Path
import json
import sys
import tempfile
import time
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests_v1')]
from fab_sync.project_registry import write_json
from fab_sync.web.workspace import Workspace
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web.server import WebServer
from fab_sync.web.discussion import REPORT_FIELDS
from framework_fixture import aligned_fixture


def provider(state,job,emit,stop):
    if job['channel']!='discussion':raise ValueError('No execution belongs to this read-only UI fixture.')
    stop.wait(.25)
    emit('phase',{'usage':{'total':{'totalTokens':120}}})
    if job['phase']=='report':
        if job.get('report_operation')=='revise':
            value=dict(job['discussion_context']['current_report']['report'])
            value['summary']+='\n'+(job['discussion_context']['report_request']['instructions'] or 'Updated from discussion.')
            return value
        value={k:('Review the mounting alternatives' if k=='title' else 'We explored mounting and maintenance.' if k=='summary'
            else 'Prefer easy maintenance.' if k=='preferences' else 'Consider a removable bracket.' if k=='suggestions' else '') for k in REPORT_FIELDS}
        value['evidence']='Captured mounting preview: '+job['discussion_context']['discussion_evidence'][0]['sources'][0]['id']
        return value
    image=next((sid for sid,s in job['discussion_snapshot']['sources'].items() if s.get('image')),None)
    invites=[{'owner_key':'camera','question':'Discuss the tradeoffs.'}] if job['phase']=='host' and 'invite' in job['prompt'].lower() else []
    return {'headline':'Consider the tradeoffs','answer':'Camera owner insight.' if job['phase']=='owner' else
        'The owner contribution helps compare the alternatives.' if job['phase']=='synthesis' else
        'We can explore a removable bracket. This is a suggestion, with no project decision recorded.',
        'source_ids':[image] if image else [],'invite_owners':invites}


with tempfile.TemporaryDirectory(prefix='fabsync-discussion-ui-') as td:
    base=Path(td);app=base/'app';(app/'state').mkdir(parents=True);(app/'knowledge').mkdir()
    write_json(app/'state/v3.json',{});write_json(app/'state/project-locations.json',{'projects':{},'default_projects_root':str(base/'projects')})
    w=Workspace(app);w.create('discussion-proof','Synthetic discussion test project.');w.mutate('discussion-proof',aligned_fixture)
    w.action('discussion-proof','outcome.create',{'key':'camera','title':'Camera design','owner':'Camera owner','purpose':'Capture and mounting expertise.',
        'success_criteria':'A useful verified digital design.','goal_ids':['g1'],'requirement_ids':[]})
    project=w.location('discussion-proof');image=project/'artifacts/preview.png'
    from PIL import Image,ImageDraw
    pixels=Image.new('RGB',(400,250),'#e8e4da');ImageDraw.Draw(pixels).ellipse((150,75,250,175),fill='#377ca0');pixels.save(image)
    w.mutate('discussion-proof',lambda s:s.setdefault('artifact_metadata',{}).update({'artifacts/preview.png':{'title':'Saved mounting preview','role':'working'}}))
    w.mutate('discussion-proof',lambda s:s.update(project_control={'last_action':'pause','at':'2026-11-03T20:00:00+00:00','paused_at':'2026-11-03T20:00:00+00:00'}))
    runtime=V3Runtime(w,provider);server=WebServer(('127.0.0.1',0),w,runtime)
    print(json.dumps({'url':'http://127.0.0.1:'+str(server.server_address[1]),'root':str(app),'project':str(project)}),flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close();runtime.close()
