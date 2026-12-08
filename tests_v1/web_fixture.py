"""Isolated HTTP fixture for optional browser tests. Never uses real agent turns."""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import time

from fab_sync.project_registry import register_project
from fab_sync.web.agents import AgentRuntime
from fab_sync.web.server import WebServer
from fab_sync.web.workspace import Workspace


with tempfile.TemporaryDirectory(prefix='fabsync-browser-') as directory:
    base = Path(directory)
    root, project = base / 'fab_sync', base / 'projects/studio-lamp'
    root.mkdir()
    project.mkdir(parents=True)
    register_project(root, project, 'studio-lamp')
    (root / 'knowledge/README.md').write_text('# Workshop knowledge\nUse evidence to support design decisions.\n')
    (root / 'state/inventory.json').write_text(json.dumps({'items':{}, 'external_sources':{
        'filament': {'name':'Filament stock', 'url':'https://example.com/inventory',
                     'instructions':'Check the canonical live source. Never mirror its rows.'}}}))
    run = project / 'artifacts/runs/20260101'
    run.mkdir(parents=True)
    (run / 'request.txt').write_text('Design a warm, quiet reading lamp for a small studio. Explore the form together, keep the materials considered, and make it easy to assemble.')
    (run / 'plan-r1.json').write_text(json.dumps({
        'plan_title':'Studio reading lamp', 'summary':'A compact form with a warm diffused light.',
        'requirements':[{'requirement':'The lamp should feel at home in the room.', 'verification':'Human review of design renders.'}],
        'bom':[{'product':'LED module', 'product_url':'https://example.com/led', 'quantity':1, 'unit_price':24.5, 'currency':'USD', 'specification':'Warm white, low voltage.'}]}))
    (run / 'model.stl').write_text('solid fixture\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 10 0 0\nvertex 0 10 0\nendloop\nendfacet\nendsolid fixture')
    if os.environ.get('FABSYNC_ROUND24_FIXTURE'):
        import struct
        import zlib
        from zipfile import ZipFile, ZIP_DEFLATED
        import base64
        # Two OBJ groups, a quad and negative indices exercise real geometry parsing.
        (run / 'model.obj').write_text('mtllib separate.mtl\nv 0 0 0\nv 10 0 0\nv 10 10 0\nv 0 10 0\nv 0 0 10\ng base\nf 1 2 3 4\ng side\nf -5 -4 -1\n')
        (run / 'binary.stl').write_bytes(bytes(80)+struct.pack('<I12fH',1,0,0,1,0,0,0,10,0,0,0,10,0,0))
        (run / 'broken.obj').write_text('This is not a mesh.')
        (run / 'broken.glb').write_bytes(b'not a GLB')
        (run / 'broken.3mf').write_bytes(b'not a zip')
        def png_chunk(kind, data):
            return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
        image=(b'\x89PNG\r\n\x1a\n'+png_chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,6,0,0,0))
               +png_chunk(b'IDAT',zlib.compress(b'\0\xff\xff\xff\xff'))+png_chunk(b'IEND',b''))
        positions=struct.pack('<9f',0,0,0,1,0,0,0,1,0)
        uvs=struct.pack('<6f',0,0,1,0,0,1)
        binary=positions+uvs+image
        gltf={'asset':{'version':'2.0'},'buffers':[{'byteLength':len(binary)}],
              'bufferViews':[{'buffer':0,'byteOffset':0,'byteLength':len(positions)},
                             {'buffer':0,'byteOffset':len(positions),'byteLength':len(uvs)},
                             {'buffer':0,'byteOffset':len(positions)+len(uvs),'byteLength':len(image)}],
              'accessors':[{'bufferView':0,'componentType':5126,'count':3,'type':'VEC3','min':[0,0,0],'max':[1,1,0]},
                           {'bufferView':1,'componentType':5126,'count':3,'type':'VEC2'}],
              'images':[{'bufferView':2,'mimeType':'image/png'}],'textures':[{'source':0}],
              'materials':[{'doubleSided':True,'pbrMetallicRoughness':{'baseColorFactor':[0.6,0.2,0.1,1],'baseColorTexture':{'index':0},'metallicFactor':0,'roughnessFactor':0.7}}],
              'meshes':[{'primitives':[{'attributes':{'POSITION':0,'TEXCOORD_0':1},'material':0}]}],
              'nodes':[{'mesh':0}],'scenes':[{'nodes':[0]}],'scene':0}
        def glb(data):
            document=json.dumps(data).encode();document+=b' '*(-len(document)%4)
            payload=binary+b'\0'*(-len(binary)%4)
            return struct.pack('<III',0x46546c67,2,28+len(document)+len(payload))+struct.pack('<II',len(document),0x4e4f534a)+document+struct.pack('<II',len(payload),0x004e4942)+payload
        (run / 'model.glb').write_bytes(glb(gltf))
        gltf['extensionsUsed']=['KHR_draco_mesh_compression']
        (run / 'compressed.glb').write_bytes(glb(gltf))
        gltf.pop('extensionsUsed');gltf['images']=[{'uri':'https://example.com/should-not-load.png'}]
        (run / 'external.glb').write_bytes(glb(gltf))
        model='''<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources>
<object id="1" type="model"><mesh><vertices><vertex x="0" y="0" z="0"/><vertex x="10" y="0" z="0"/><vertex x="0" y="10" z="0"/></vertices><triangles><triangle v1="0" v2="1" v3="2"/></triangles></mesh></object>
<object id="2" type="model"><components><channel objectid="1"/><channel objectid="1" transform="1 0 0 0 1 0 0 0 1 20 0 5"/></components></object>
</resources><build><item objectid="2"/></build></model>'''
        with ZipFile(run / 'model.3mf','w',ZIP_DEFLATED) as package:
            package.writestr('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="r0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
            package.writestr('3D/3dmodel.model',model)
    (run / 'readme.txt').write_text('<script>window.bad = true</script>Fixture evidence, rendered as text.')
    (run / 'guide.md').write_text("""# Assembly guide

A **clear hierarchy** with *emphasis* and `inline_code`.

## Parts

| Part | Quantity | Notes |
| --- | --- | --- |
| Oak base | 1 | Human-reviewed material |
| LED | 2 | Warm white |

- Keep the original files.
- Review the evidence.
  - Check the dimensions.

> Confirm the finish with the designer.

```python
quantity = 2
print("review before assembly")
```

[Read supporting details](details.md#review) · [Original text](artifacts/runs/20260101/readme.txt)

[External reference](https://example.com/reference)

<script>window.bad = true</script>
[Unsafe script](javascript:alert(1))
![Remote tracking image](https://example.com/tracker.png)
""")
    (run / 'details.md').write_text('# Supporting details\n\n## Review\n\nRead the **saved evidence**.\n')
    skills_root = base / 'skills'
    for name, description in [('model-prep', 'Prepare an approved model for slicing.'), ('order-workflow', 'Coordinate an order using specialist skills.')]:
        folder = (root / 'skills' if name == 'order-workflow' else skills_root) / name
        folder.mkdir(parents=True)
        (folder / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: {description}\n---\n# {name}\nFixture instructions. Human review precedes physical execution.\n')
    workspace = Workspace(root, skills_root=skills_root)
    from framework_fixture import aligned_fixture
    workspace.mutate('studio-lamp', aligned_fixture)
    if os.environ.get('FABSYNC_ACTIVITY_FIXTURE'):
        from activity_fixture import activity_fixture
        workspace.mutate('studio-lamp', activity_fixture)
    if os.environ.get('FABSYNC_FRAMEWORK_READABILITY_FIXTURE'):
        from framework_fixture import readability_fixture
        workspace.mutate('studio-lamp', readability_fixture)
    if os.environ.get('FABSYNC_ROUND9_FIXTURE'):
        workspace.mutate('studio-lamp', lambda s:s['activity'].extend([
            {'id':'r9-old','at':'2026-01-01T12:00:00Z','channel':'owner','kind':'update',
             'title':'Material options','detail':'Aluminum is lightweight.'},
            {'id':'r9-middle','at':'2026-01-02T12:00:00Z','channel':'owner','kind':'evidence',
             'title':'Aluminum prototype','detail':'A saved design study.'},
            {'id':'r9-new','at':'2026-01-03T12:00:00Z','channel':'owner','kind':'error',
             'title':'Material test failed','detail':'Aluminum needs another review.'},
        ]))
    workspace.mutate('studio-lamp', lambda s:s['decisions'].append({'authority_area':'personal_preference',
        'id':'fixture-decision','channel':'owner','status':'pending','at':'2026-10-13T12:00:00Z',
        'headline':'Which material direction feels right?', 'summary':'Choose a light or dark finish to guide the next design study.',
        'detail':'This is a browser test fixture. No purchase or fabrication is authorized.', 'options':['Natural oak','Dark walnut']}))
    if os.environ.get('FABSYNC_FILE_KEYS_FIXTURE'):
        guide='artifacts/runs/20260101/guide.md'
        def file_keys_fixture(s):
            s['artifact_metadata']={guide:{'title':'Saved-result viewing guide','summary':'Display existing results without repeating checks.'}}
            s['decisions'][0].update(references=[{'kind':'artifact','target':guide,'label':'An unrelated label for the same instructions'}],instruction_targets=[guide])
        workspace.mutate('studio-lamp',file_keys_fixture)
        key=workspace.snapshot('studio-lamp')['decisions'][0]['references'][0]['file_key']
        def cite_key(s):
            s['decisions'][0].update(summary=f'Follow {key} and report the saved result. DOC-999999 is an unregistered example.',options=[])
            s['chats']['orchestrator'].append({'id':'file-key-report','role':'assistant','at':'2026-10-18T12:00:00Z',
                'text':f'The viewing procedure is {key} — Saved-result viewing guide.'})
        workspace.mutate('studio-lamp',cite_key)
    if os.environ.get('FABSYNC_ROUND25_FIXTURE'):
        study=project/'artifacts/designing/finish-study'
        (study/'development-first').mkdir(parents=True)
        (study/'README.md').write_text('# Finish study\n\nCurrent review report.')
        (study/'development-first/README.md').write_text('# First finish attempt\n\nRetained for comparison; the initial check failed.')
        (study/'development-first/check.json').write_text('{"result":"failed","reason":"uneven finish"}')
        def round25_fixture(s):
            d=s['decisions'][0]
            d['references']=[{'kind':'artifact','target':'artifacts/runs/20260101/guide.md','label':'Assembly guide'}]
            s['decisions'].append({'authority_area':'personal_preference','id':'later-question','channel':'owner','status':'pending','at':'2026-10-14T12:00:00Z',
                                   'headline':'Which finish sample should we compare?', 'summary':'This follows the material question.',
                                   'detail':'Compare the choices without changing the original answer.', 'options':['Matte','Satin'],
                                   'references':[{'kind':'decision','target':d['id'],'label':'Original material question'}]})
            s['requirements'][0]['references']=[{'kind':'decision','target':d['id'],'label':'Material direction'}]
        workspace.mutate('studio-lamp',round25_fixture)
    if os.environ.get('FABSYNC_ROUND10_FIXTURE'):
        (run / 'preview.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" width="600" height="400"><rect width="600" height="400" fill="#e5e9df"/><path d="M240 300h120l-20-140h-80z" fill="#54745c"/><ellipse cx="300" cy="140" rx="110" ry="45" fill="#d0aa6b"/><text x="20" y="370" font-size="18">Lamp concept · unverified</text></svg>')
        def context_fixture(s):
            r=s['requirements'][0]
            r.update(id='req-appearance',readiness='ready',review_reason='The initial concept and visual review method are available.',
                     open_questions='The final finish is still a human choice.', readiness_by='requirements',readiness_at='2026-10-14T00:00:00Z',
                     references=[{'kind':'artifact','target':'artifacts/runs/20260101/guide.md','label':'N1 — neutral documentation'},
                                 {'kind':'artifact','target':'artifacts/runs/20260101/preview.svg','label':'Lamp concept image'},
                                 {'kind':'artifact','target':'artifacts/runs/20260101/model.stl','label':'Concept geometry'},
                                 {'kind':'knowledge','target':'README.md','label':'Workshop knowledge'}])
            s['requirements'].append({'id':'req-draft','text':'The lamp should be repairable.', 'verification':'Service trial',
                                      'source':'research','status':'proposed','readiness':'draft',
                                      'review_reason':'Need evidence about channel access.', 'open_questions':'Which components can be replaced?'})
            s['decisions'][0]['detail']='Compare the requirement req-appearance and `req-draft`. [Appearance requirement](#requirement/req-appearance). [Missing record](#requirement/missing).'
            s['decisions'][0]['references']=[{'kind':'requirement','target':'req-appearance','label':'Appearance scope'},
                                           {'kind':'artifact','target':'artifacts/runs/20260101/guide.md','label':'N1 — neutral documentation'}]
        workspace.mutate('studio-lamp', context_fixture)
    if os.environ.get('FABSYNC_ROUND11_FIXTURE'):
        from fab_sync.web.design import observe_method, save_artifact
        study=project/'artifacts/beam-study'
        study.mkdir()
        for i in range(505):
            (study/f'view-{i:03}.txt').write_text(f'Candidate measurement {i}')
        (study/'README.md').write_text('# Beam distribution evidence\n\n'+('## Review detail\n\nSaved evidence for the fixture.\n\n'*120))
        (study/'check.py').write_text('print("transform check")')
        def learning_fixture(s):
            save_artifact(s, {'path':'artifacts/runs/20260101/guide.md','title':'Reading lamp assembly study',
                             'summary':'Connection details for the first design study.', 'collections':['Lighting','Assembly'],
                             'design_set':'Reading lamp', 'labels':[{'dimension':'phase','value':'Concept'}],
                             'relationships':[{'kind':'artifact','target':'artifacts/beam-study/README.md','label':'Beam distribution evidence','relation':'depends_on'}]})
            row={'key':'transform-check','title':'Check model transforms','category':'script',
                 'purpose':'Catch inverted axes before rendering.', 'when_to_use':'Before a render review',
                 'tools':'Python 3.12','inputs':'Model matrix','steps':'1. Read matrix.\n2. Check determinant.',
                 'outputs':'Report', 'limitations':'Does not verify tolerances.', 'findings':'Caught an inverted axis.',
                 'outcome':'success','candidate_reason':'Useful before render reviews.',
                 'references':[{'kind':'artifact','target':'artifacts/beam-study/check.py','label':'Transform check script'}]}
            observe_method(s,row,'designing','fixture-success')
            observe_method(s,{**row,'outcome':'failure','findings':'Unsupported format.'},'designing','fixture-failure')
            if os.environ.get('FABSYNC_LONG_METHOD_FIXTURE'):
                for i in range(84):
                    observe_method(s,{**row,'findings':f'Saved result {i}: '+('Reviewed evidence. '*55)},'designing',f'fixture-long-{i}')
            s['suggestions'].append({'id':'method-suggestion','title':'A reusable lighting setup','reason':'Repeatable scene setup.',
                                    'reference':'artifacts/runs/20260101/guide.md','channel':'owner','status':'pending'})
        workspace.mutate('studio-lamp',learning_fixture)
        if os.environ.get('FABSYNC_METHOD_REVISIONS_FIXTURE'):
            from fab_sync.web.method_revisions import propose
            method=workspace.snapshot('studio-lamp')['methods'][0]
            draft=workspace.method_publication('studio-lamp',method['id'])
            published=workspace.method_publication('studio-lamp',method['id'],{**draft,'request_id':'fixture-publication'})
            proposal={'project_slug':'studio-lamp','method_id':method['id'],'publication_id':published['request_id'],
                'published_hash':published['body_hash'],'trigger':'missing_condition',
                'reason':'A reported unsupported format needs an explicit applicability condition.',
                'change_summary':'Check format compatibility before reading a transform matrix.',
                'proposed_body':published['body'].replace('Read matrix.','Check format, then read matrix.'),
                'references':[{'kind':'artifact','target':'artifacts/beam-study/check.py','label':'Format review evidence'}]}
            workspace.mutate('studio-lamp',lambda s:propose(s,proposal,source_slug='studio-lamp',actor='Research manager',
                job_id='fixture-method-review',proposal_id='fixture-method-review:0'))
            if os.environ.get('FABSYNC_OUTDATED_METHOD_REVISION_FIXTURE'):
                fresh=workspace.method_publication('studio-lamp',method['id'])
                workspace.method_publication('studio-lamp',method['id'],{**fresh,'request_id':'fixture-newer-publication'})
    if os.environ.get('FABSYNC_ROUND8_FIXTURE'):
        workspace.mutate('studio-lamp', lambda s:s['decisions'].append({'authority_area':'personal_preference',
            'id':'second-decision','channel':'orchestrator','status':'pending','at':'2026-10-13T12:01:00Z',
            'headline':'Which size should guide the study?', 'summary':'Choose the size before work starts.',
            'detail':'Both answers should arrive together.', 'options':['Small','Large']}))
        workspace.mutate('studio-lamp', lambda s:s['decisions'].append({'authority_area':'personal_preference',
            'id':'third-decision','channel':'owner','status':'pending','at':'2026-10-13T12:02:00Z',
            'headline':'Which color temperature?', 'summary':'This can be answered later.',
            'detail':'An optional remaining question.', 'options':['Warm','Neutral']}))
    if os.environ.get('FABSYNC_ROUND14_FIXTURE'):
        from fab_sync.web.collections import import_catalog
        def artifact(path,body='# Review report\n\nSaved design evidence.'):
            f=project/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(body)
            return path
        rules=[{'prefix':'artifacts/runs','subjects':['Planning']}]
        rows=[]
        for subject in ['Layout','Objects','Cameras','Lighting','File handling','Planning']:
            folder='artifacts/'+subject.lower().replace(' ','-')
            report=artifact(folder+'/README.md')
            rules.append({'prefix':folder,'subjects':[subject],'questions':['Review '+subject.lower()+'?']})
            rows.append({'path':report,'title':subject+' report','summary':'Readable context for '+subject.lower()+'.'})
        report='artifacts/file-handling/README.md'
        run=artifact('artifacts/file-handling/sandbox/run-a/test-results.json','{"tests_run":65,"synthetic":true}')
        rows.append({'path':run,'title':'65 synthetic filing checks','summary':'Generated development checks; no real media.','role':'supporting','parent_report':report})
        rules.append({'prefix':'artifacts/file-handling/sandbox','role':'generated','parent_report':run})
        for i in range(521):artifact(f'artifacts/file-handling/sandbox/run-a-case/events/event-{i:03}.json',json.dumps({'synthetic':True,'record':i}))
        # Newer preserved snapshots must not push the current test report off its first page.
        for i in range(30):
            history=artifact(f'artifacts/file-handling/history/snapshot-{i:02}.txt','Preserved implementation detail')
            rows.append({'path':history,'title':f'Earlier snapshot {i:02}','role':'history','parent_report':report})
        for i in range(29):artifact(f'artifacts/layout/study-{i:02}.md',f'# Layout study {i:02}\n')
        svg='<svg xmlns="http://www.w3.org/2000/svg" width="600" height="400"><rect width="600" height="400" fill="#b89669"/><path d="M100 280h400V110H100z" fill="none" stroke="#24382b" stroke-width="8"/><text x="130" y="215" font-size="30">Common booth layout</text></svg>'
        import base64
        for ext,body in [('svg',svg),('pdf','%PDF-1.4 fixture')]:artifact('artifacts/layout/common-layout.'+ext,body)
        (project/'artifacts/layout/common-layout.png').write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jAjcAAAAASUVORK5CYII='))
        for ext in ['png','pdf','svg']:rows.append({'path':'artifacts/layout/common-layout.'+ext,'title':'Common booth layout','summary':'Three format exports of the same drawing.','objects':['Organizer','Cool Kid']})
        for variant in ['A','B']:
            model=artifact('artifacts/objects/Cool-Kid-'+variant+'.3mf','model variant fixture')
            rows.append({'path':model,'title':'Cool Kid — variant '+variant,'summary':'A distinct model alternative.','objects':['Cool Kid']})
        import_catalog(workspace,'studio-lamp',{'project':'studio-lamp','organization':{'rules':rules,'descriptions':{'subjects':{'File handling':'Filing reports and their synthetic test evidence.'}}},'artifacts':rows},True)
    if os.environ.get('FABSYNC_ROUND16_FIXTURE'):
        from fab_sync.web.design import save_artifact
        from fab_sync.web.documents import save
        folder = project / 'artifacts/designing/concept'
        folder.mkdir(parents=True)
        report = 'artifacts/designing/concept/report.md'
        (project / report).write_text('# Booth concept report\n\nCompare access, lighting and mounting in the linked visuals.\n')
        svg = '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="400" viewBox="0 0 640 400"><rect width="640" height="400" fill="#edf3ed"/><rect x="150" y="70" width="340" height="260" fill="#ffffff" stroke="#214f3c" stroke-width="4"/><circle cx="320" cy="210" r="65" fill="#d7e4d5" stroke="#214f3c" stroke-width="3"/><path d="M90 120h45m370 0h45M320 20v35" stroke="#a36925" stroke-width="14"/><text x="24" y="380" fill="#214f3c" font-size="20">Illustrative booth layout — browser fixture</text></svg>'
        (folder / 'booth-layout.svg').write_text(svg)
        (folder / 'booth-layout.pdf').write_text('%PDF-1.4 fixture export')
        (folder / 'synthetic.svg').write_text(svg)
        (folder / 'unrelated.svg').write_text(svg)
        (folder / 'mount.stl').write_text((run / 'model.stl').read_text())
        rows = [{'path':report,'title':'Booth concept report','summary':'A concept report with linked drawings and a model.','design_set':'Booth concept'},
                *[{'path':'artifacts/designing/concept/booth-layout.'+ext,'title':'Booth layout','parent_report':report,'role':'evidence','design_set':'Booth concept'} for ext in ['svg','pdf']],
                {'path':'artifacts/designing/concept/mount.stl','title':'Adjustable mount concept','parent_report':report,'role':'evidence'},
                {'path':'artifacts/designing/concept/synthetic.svg','title':'Generated fixture image','parent_report':report,'role':'generated'}]
        workspace.mutate('studio-lamp',lambda s:[save_artifact(s,row,'Fixture') for row in rows])
        os.utime(project / report,(1767225600,1767225600))
        workspace.artifacts('studio-lamp')  # Existing files have unknown historical added dates.
        (folder / 'new-notes.md').write_text('# Newly registered concept notes\n')
        save(workspace,'studio-lamp',{'operation':'note','request_id':'round16-note','title':'Human lighting notes','body':'# Lighting notes\n\nInspect the linked drawing.'})
    if os.environ.get('FABSYNC_ROUND20_FIXTURE'):
        (run/'guide.md').write_text((run/'guide.md').read_text()+'\n\n'+'\n\n'.join(f'## Assembly detail {i}\n\nReview the mount and its source evidence before assembly.' for i in range(60)))
        def assignment_fixture(s):
            def job(id,channel,trigger,at,**fields):
                return {'id':id,'channel':channel,'role':'orchestrator' if channel=='orchestrator' else 'manager',
                        'trigger':trigger,'created_at':at,'status':'held','parent':None,'prompt':'Review saved fixture work.',
                        'model':'browser-fixture','model_reason':'Deterministic browser fixture.',**fields}
            root_job=job('r20-start','orchestrator','project_start','2026-10-15T01:00:00Z',status='complete',
                         started_at='2026-10-15T01:00:01Z',finished_at='2026-10-15T01:00:30Z')
            design=job('r20-design','designing','chat','2026-10-15T01:01:00Z',parent=root_job['id'],status='complete',
                       started_at='2026-10-15T01:01:02Z',finished_at='2026-10-15T01:02:00Z',
                       prompt='Develop an adjustable light mount.\nKeep the original design sources.\n'+('Detailed fixture instructions. '*20),
                       headline='Adjustable light mount drawn',summary='The mount concept is ready for review.',detail='Read the saved assembly guide.')
            research=job('r20-research','research','chat','2026-10-15T01:01:10Z',parent=root_job['id'],status='complete')
            review=job('r20-review','orchestrator','manager_results','2026-10-15T01:03:00Z',
                       review_result_ids=[design['id'],research['id']],prompt='Review both returned manager results.')
            answers=job('r20-answers','orchestrator','decision_batch','2026-10-15T01:04:00Z',prompt='Review the saved finish answers together.')
            continued=job('r20-continued','designing','task_continue','2026-10-15T01:05:00Z',parent=root_job['id'],prompt='Continue the unfinished mount task.')
            s['jobs']=[root_job,design,research,review,answers,continued]
            # Earlier messages lack task IDs; current messages include them explicitly.
            s['chats']['designing']=[
                {'id':'r20-incoming','role':'assignment','text':design['prompt'],'at':design['created_at']},
                {'id':'r20-report','role':'assistant','text':design['summary'],'headline':design['headline'],'detail':design['detail'],'at':design['finished_at']},
                {'id':'r20-unknown','role':'assignment','text':'An earlier assignment with no remaining task record.','at':'2026-10-14T00:00:00Z'},
                {'id':'r20-continue-message','role':'human','text':continued['prompt'],'at':continued['created_at'],'job_id':continued['id']},
            ]
            s['chats']['orchestrator']=[
                {'id':'r20-start-message','role':'human','text':'Start project using our saved progress.','at':root_job['created_at'],'job_id':root_job['id']},
                {'id':'r20-review-message','role':'assignment','text':review['prompt'],'at':review['created_at']},
                {'id':'r20-answers-message','role':'human','text':answers['prompt'],'at':answers['created_at'],'job_id':answers['id']},
            ]
            s['project_control']={'last_action':'pause','at':'2026-10-15T01:06:00Z','paused_at':'2026-10-15T01:06:00Z'}
        workspace.mutate('studio-lamp',assignment_fixture)
    second = base / 'projects/second-lamp'
    second.mkdir()
    register_project(root, second, 'second-lamp')
    workspace.mutate('second-lamp', aligned_fixture)
    # Deliberately reuse an ID to verify disclosure preferences are project-scoped.
    decision = workspace.snapshot('studio-lamp')['decisions'][0]
    workspace.mutate('second-lamp', lambda s:s['decisions'].append(dict(decision)))
    if os.environ.get('FABSYNC_CONTINUATION_FIXTURE'):
        workspace.mutate('studio-lamp',lambda s:s['decisions'].clear())
    def provider(state, job, emit, stop):
        if job['channel'] == 'guide':
            return {'headline': 'Saved project progress', 'answer': 'The finish is awaiting human review. This answer does not change project work.'}
        emit('assignment', {'model':'browser-fixture','reason':'Deterministic UI test; no model call.'})
        emit('activity', {'title':'Project file access verified', 'detail':'Fixture access receipt; no real project files used.'})
        emit('activity', {'title':'Inspecting fixture evidence','detail':'A browser test update.'})
        if os.environ.get('FABSYNC_REQUEST_FIXTURE'):
            from copy import deepcopy
            result={'headline':'Human request assessed', 'summary':'Fixture request assessment.', 'detail':'No real agent or project.',
                    'status':'complete','decisions':[],'requirements':[],'suggestions':[],'assignments':[]}
            current=deepcopy(state['coordination_plan'])
            current['expected_revision']=current.pop('revision')
            d=next(d for d in state['decisions'] if d.get('coordination_key')=='camera-arrival')
            final=job.get('trigger')=='decision_batch' and 'Final cable description' in d.get('answer','')
            if final or job.get('trigger')=='decision_batch' or job['prompt']=='Refresh request instructions for browser verification':
                u={'authority_area':'personal_preference','id':d['id'],'expected_revision':d.get('request_revision',1),'expected_response_at':d.get('answered_at') or '',
                    'action':'resolve' if final else 'refresh', 'reason':'Received arrival status; only the saved cable description remains.',
                    'headline':'Share the remaining cable description', 'summary':'Provide the saved cable description only. Receipt confirmation is already recorded.',
                    'detail':'Do not repeat the arrival check or connect anything. An unavailable report is useful.',
                    'options':[], 'references':[{'kind':'decision','target':d['id'],'label':'Previous reply on this request'}], 'timing':'next_access', 'when':'At next package access; no urgent deadline.'}
                if final:
                    current['prerequisites'][0].update(status='resolved',references=[{'kind':'decision','target':d['id'],'label':'Complete human reply'}])
                    current['workstreams'][0]['status']='deferred'
                result.update(request_updates=[u],coordination_plans=[current])
            return result
        if os.environ.get('FABSYNC_CONTINUATION_FIXTURE'):
            result={'headline':'Review saved results', 'summary':'Manager evidence saved.', 'detail':'Fixture continuation report.',
                    'status':'complete','decisions':[],'requirements':[],'suggestions':[],'assignments':[]}
            def assigned(channel,task):
                return {'task':task,'model':'browser-fixture','model_reason':'Deterministic bounded fixture'}
            if job['trigger']=='project_start':
                result['assignments']=[assigned('discovery','Choose the part color'),assigned('designing','Pair the switch and light')]
            elif job['trigger']=='manager_results':
                returned=[j['channel'] for j in state['jobs'] if j['id'] in job['review_result_ids']]
                if 'designing' in returned:
                    result['assignments']=[assigned('procuring','Source the decided switch and light')]
                else:
                    result.update(status='blocked',summary='Waiting for the physical camera sample before hardware tests.')
            elif job['channel']=='owner':stop.wait(8)
            elif job['channel']=='owner':stop.wait(1)
            else:stop.wait(.3)
            return result
        if job['prompt']=='Long task fixture':
            emit('phase', {'turn_started_at':(datetime.now(timezone.utc)-timedelta(minutes=31)).isoformat(), 'long_running_at':datetime.now(timezone.utc).isoformat(), 'time_limit_seconds':10800})
            stop.wait(20)
        stop.wait(20 if job.get('trigger') == 'project_start' else .5)
        return {'headline':'Your direction is recorded', 'summary':'Fixture reply: '+job['prompt'], 'detail':'This response is produced by the browser test fixture.', 'status':'complete', 'decisions':[], 'requirements':[], 'suggestions':[], 'assignments':[]}
    if os.environ.get('FABSYNC_COORDINATION_FIXTURE') or os.environ.get('FABSYNC_REQUEST_FIXTURE'):
        from coordination_fixture import plan
        from fab_sync.web.coordination import apply_plan
        p=plan()
        if os.environ.get('FABSYNC_REQUEST_FIXTURE'):
            p['prerequisites'][0]['timing']='event'
            p['workstreams'][1]['status']='deferred'
        if os.environ.get('FABSYNC_WORKSTREAM_FILTER_FIXTURE'):
            p['workstreams'].extend([
                {'key':'reported-active','title':'Scoped evidence assessment','status':'active',
                 'prerequisite_keys':[],'reason':'Latest plan reports this assessment active.','next_step':'Review the saved result.'},
                {'key':'finished-comparison','title':'Completed route comparison','status':'complete',
                 'prerequisite_keys':[],'reason':'The bounded comparison is finished.','next_step':'Reuse its saved evidence.'}])
            workspace.mutate('second-lamp',lambda s:apply_plan(s,p,{'id':'fixture-review','channel':'orchestrator'}))
        workspace.mutate('studio-lamp',lambda s:apply_plan(s,p,{'id':'fixture-review','channel':'orchestrator'}))
    runtime = AgentRuntime(workspace, provider, max_sessions=int(os.environ.get('FABSYNC_MAX_AGENT_SESSIONS', '3')))
    server = WebServer(('127.0.0.1', 0), workspace, runtime)
    print(f'http://127.0.0.1:{server.server_address[1]}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        runtime.close()
