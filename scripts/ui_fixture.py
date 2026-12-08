#!/usr/bin/env python3
"""Disposable HTTP fixture for browser checks; never invokes a native model."""
from pathlib import Path
import json
import base64
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from fab_sync.project_registry import write_json
from fab_sync.web.workspace import Workspace
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web.framework import initial
from fab_sync.web.v3_results import publish
from fab_sync.web.server import WebServer


def provider(state,job,emit,stop):
    if job['channel']=='guide':
        if job['trigger']=='reading_document':
            snap=job['reading_snapshot']
            image=next(k for k,v in snap['sources'].items() if v.get('image'))
            return {'title':'How the saved result fits together','summary':'Captured '+snap['as_of']+'. A disposable browser verification document.',
                'blocks':[{'kind':'text','heading':'Evidence and limits','body':'The image is a synthetic test image. Physical performance remains unverified.','source_ids':['framework']},
                    {'kind':'figure','source_id':image,'caption':'Existing captured preview, preserved as a reading snapshot.','source_ids':[image]},
                    {'kind':'table','heading':'What the evidence establishes','columns':['Evidence','Limit'],
                        'rows':[['Saved image','Digital appearance only'],['Client overview','Detailed evaluation pending']],'source_ids':['framework']}]}
        return {'headline':'Read-only fixture answer','answer':'The saved evidence is available; this conversation changes no work.'}
    return {'status':'complete','headline':'Evaluation saved','summary':'The explicit evaluation was saved in this disposable fixture.',
        'actions':[{'kind':'dispose_project','value':{'state':'deferred','reason':'The browser fixture has no real execution to perform.',
            'wake_on':'An explicit next test request.','wait_for':[],'goal_ids':['ui-goal'],
            'references':[{'kind':'artifact','target':'artifacts/outcomes/preview/source.txt','label':'Fixture source record'}]}}]}


with tempfile.TemporaryDirectory(prefix='fabsync-v3-browser-') as td:
    base=Path(td);root=base/'app';(root/'state').mkdir(parents=True);(root/'knowledge').mkdir()
    write_json(root/'state/v3.json',{})
    write_json(root/'state/project-locations.json',{'projects':{},'default_projects_root':str(base/'projects')})
    workspace=Workspace(root)
    initial_projects=workspace.projects()
    workspace.create('ui-proof','Verify result evaluation and private readable documents in a disposable project.')
    project=workspace.location('ui-proof');out=project/'artifacts/outcomes/preview';out.mkdir(parents=True)
    # A one-pixel PNG is sufficient to verify image capture and delivery.
    (out/'preview.png').write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII='))
    (out/'source.txt').write_text('Synthetic browser fixture. No design or physical performance claims.')
    def seed(state):
        state['name']='Disposable UI verification'
        state['requirements']=[{'id':'R1','text':'Show inspectable saved evidence.','verification':'Open the image.','status':'accepted','source':'Browser fixture'}]
        f=initial(state['brief']);f.update(revision=1,aligned_revision=1,needs_coordination_review=False)
        f['content'].update(purpose='Verify the UI.',scope='A synthetic digital fixture.',priorities='Readable results and autonomous owners.',
            resources='Disposable test only.',checkpoint='Inspect saved evidence.',goals=[{'id':'ui-goal','title':'UI check',
            'outcome':'An inspectable saved result.','validation':'Browser checks.','requirement_ids':['R1']}])
        state['framework']=f
        if '--bauhaus-framework' in sys.argv:
            f['content'].update(
                scope='A freestanding photography booth with adjustable lighting and a local capture workflow.\n\n### Boundaries\nKeep the first stage small enough to inspect. Record unknowns before committing to additional physical work.',
                priorities='### First: useful evidence\nPrioritize a stable sample and clear observations.\n\n### Then: integration\nReuse passing checks and improve only the interfaces that need correction.',
                resources='### Workshop capacity\nUse the registered printer, tools and available stock.\n\n### Effort policy\nWork within the agreed project limits and retain actual consumption separately from estimates.',
                checkpoint='Review the returned sample before selecting the next physical stage.')
            f['tracking']={'at':'2026-11-11T12:00:00+00:00','framework_revision':1,
                'focus':'Review sample evidence and preserve the accepted scope.',
                'checkpoint':'A workshop finding or a consequential changed requirement.',
                'progress':'Digital preparation is retained; physical performance remains unverified.',
                'rationale':'Use the next observation to choose the smallest useful change.',
                'resource_note':'Existing limits remain in force.'}
            from copy import deepcopy
            f['history']=[{'revision':0,'aligned_revision':0,'content':deepcopy(f['content'])}]
    workspace.mutate('ui-proof',seed)
    workspace.action('ui-proof','outcome.create',{'key':'preview','title':'Inspectable preview','purpose':'Save useful evidence.',
        'success_criteria':'A saved image with explicit evidence limits.','owner':'Preview owner','tags':[],
        'goal_ids':['ui-goal'],'requirement_ids':['R1']})
    from fab_sync.web.documents import save as save_document
    note_body='Exact published document version one.'
    if '--context-navigation' in sys.argv:
        note_body+='\n\n'+'\n\n'.join('Retained evidence paragraph '+str(i)+'.' for i in range(60))
        note_body+='\n\n[Open linked source](artifacts/outcomes/preview/source.txt)'
    note=save_document(workspace,'ui-proof',{'request_id':'ui-doc','operation':'note','title':'Evidence explanation','body':note_body})
    (out/'sample.stl').write_text('solid sample\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 10 0 0\nvertex 0 10 0\nendloop\nendfacet\nendsolid sample\n')
    additional_references=[]
    def result(state):
        state['outcomes']['preview']['references']=[{'kind':'artifact','target':'artifacts/outcomes/preview/preview.png','label':'Test preview'}]
        publish(state,{'title':'Saved preview for evaluation','summary':'A synthetic image exercises the evaluation interface.',
            'outcome_keys':['preview'],'references':[{'kind':'artifact','target':'artifacts/outcomes/preview/preview.png','label':'Test preview'},
                {'kind':'document','target':note['id']+'@1','label':'Evidence explanation · version 1'},
                {'kind':'artifact','target':'artifacts/outcomes/preview/sample.stl','label':'Saved model sample'},*additional_references],
            'criteria':[{'criterion':'Image delivery','assessment':'provisional','finding':'Synthetic test evidence only.',
                'references':[{'kind':'artifact','target':'artifacts/outcomes/preview/preview.png','label':'Test preview'}]}],
            'independent_check_task_ids':[],'limitations':['No physical tests or independent design checks.']},
            {'id':'ui-publication','channel':'orchestrator'},project)
    if '--reconciliation' in sys.argv:
        from fab_sync.web.knowledge import KnowledgeLibrary
        from fab_sync.web.coordination import apply_plan
        library=KnowledgeLibrary(root)
        value={'kind':'observation','title':'Versioned software observation','content':'The cited knowledge version one.',
            'subjects':['software execution'],'conditions':[],'evidence':[]}
        saved=library.apply('knowledge_update',value,{'actor':'Human','project_slug':'ui-proof'},'ui-knowledge-one')
        library.apply('knowledge_update',{**value,'id':saved['id'],'expected_version':1,'content':'A later uncited revision.'},
            {'actor':'Human','project_slug':'ui-proof'},'ui-knowledge-two')
        knowledge_ref={'kind':'knowledge','target':saved['id']+'@1','label':'Native knowledge citation · version 1'}
        additional_references.append(knowledge_ref)
        original_result=result
        def result(state):
            original_result(state)
            row=state['outcomes']['preview']
            apply_plan(state,{'expected_revision':0,'summary':'Independent digital work with a later sample gate.',
                'prerequisites':[{'key':'sample','title':'Sample measurement','owner':'Client','owner_type':'human','status':'open',
                    'action':'Supply a genuinely missing measured input.','completion':'A recorded actual measurement.',
                    'when':'Before later integration; independent work can proceed.','timing':'next_access','references':[],
                    'authority_area':None,'request_kind':'observation','applies_to':[{'outcome_key':'preview','activity':'integrate'}]}],
                'workstreams':[{'key':row['key'],'title':row['title'],'reason':'Continue independent preparation.',
                    'next_step':'Integrate only when the measured input exists.','status':'ready','prerequisite_keys':[],
                    'expected_scope_revision':row['scope_revision'],**{k:row[k] for k in ('owner','success_criteria','goal_ids','requirement_ids','tags','work_kind','constraints','interfaces')}}]},
                {'id':'ui-plan','channel':'orchestrator'})
            state['project_control']={'last_action':'pause','at':'2026-11-02T09:00:00+00:00','paused_at':'2026-11-02T09:00:00+00:00'}
    workspace.mutate('ui-proof',result)
    if '--response-controls' in sys.argv:
        from fab_sync.web.requests import create
        def questions(state):
            for title in ('Printer observation','Sample observation'):
                create(state,{'request_kind':'observation','authority_area':None,'headline':title,'summary':'Provide the synthetic observation.',
                    'detail':'Only a browser fixture; no physical claim.','options':[]},'orchestrator')
            state['project_control']={'last_action':'stop'}
        workspace.mutate('ui-proof',questions)
    runtime=V3Runtime(workspace,provider)
    server=WebServer(('127.0.0.1',0),workspace,runtime)
    print(json.dumps({'url':'http://127.0.0.1:'+str(server.server_address[1]),
        'initial_projects':initial_projects,
        'artifact_path':str(workspace.location('ui-proof')/'artifacts/outcomes/preview/preview.png')}),flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close();runtime.close()
