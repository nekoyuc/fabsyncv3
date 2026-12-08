"""Read-only inventory and probes supporting the unified knowledge proposal."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import collections
import hashlib
import json
import sqlite3
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from fab_sync.web.learning import LearningLibrary
from fab_sync.web.v3_protocol import schema


def load(p):return json.loads(p.read_text())
def rows(family,identity):
    result=[]
    for path in sorted((ROOT/'knowledge'/family).glob('*.json')):
        data=load(path)
        result += data.get(family,[]) if family in data else ([data] if identity in data else [])
    return result


def main():
    knowledge=ROOT/'knowledge';index=load(knowledge/'index.json')
    records={name:rows(name,key) for name,key in [('lessons','lesson_id'),('observations','observation_id'),('cases','case_id'),('memories','memory_id')]}
    reviews=[load(p) for p in (knowledge/'learning/reviews').glob('*.json')]
    library=LearningLibrary(ROOT)
    probes=[]
    for row in records['lessons']:
        try:
            # _seed and _validate read existing data and never acquire/write the library lock.
            draft=library._seed(row,library._record(row['lesson_id']),'Read-only investigation')
            library._validate(draft)
            probes.append({'lesson_id':row['lesson_id'],'seed_and_draft_validation':'pass'})
        except Exception as exc:
            probes.append({'lesson_id':row['lesson_id'],'seed_and_draft_validation':'fail','error':type(exc).__name__+': '+str(exc)})
    method_rows=[];project_counts=[]
    for parent in ('fab_sync_projects','fab_sync_v2_projects'):
        for path in sorted((ROOT.parent/parent).glob('*/artifacts/webui/workspace.sqlite3')):
            db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True)
            try:state=json.loads(db.execute('SELECT body FROM workspace WHERE id=1').fetchone()[0])
            finally:db.close()
            methods=state.get('methods',[])
            project_counts.append({'project':state.get('slug'), 'path':str(path),'methods':len(methods),
                'uses':sum(len(m.get('uses',[])) for m in methods),'published':sum(bool(m.get('publication')) for m in methods)})
            for method in methods:method_rows.append({'source_project':state['slug'],'source_path':str(path),**method})
    published=list((knowledge/'methods').rglob('*.md'))
    actions={role:[a['properties']['kind']['enum'][0] for a in schema(role)['properties']['actions']['items']['anyOf']] for role in ('owner','orchestrator')}
    paths=[ROOT/'knowledge/index.json',ROOT/'knowledge/source-catalog.json',ROOT/'knowledge/README.md',ROOT/'knowledge/learning/README.md',
        ROOT/'knowledge/LEARNING_WORKFLOW.md',ROOT/'knowledge/templates/lesson.json',ROOT/'knowledge/templates/observation.json',
        *[ROOT/'src/fab_sync/web'/name for name in ('learning.py','v3_protocol.py','v3_actions.py','v3_runtime.py','workspace.py','design.py','method_revisions.py','agents.py','v3_policy.py','delegation.py')],
        ROOT/'src/fab_sync/knowledge_sources.py',ROOT/'knowledge/validate.py']
    report={'as_of':datetime.now(ZoneInfo('America/Los_Angeles')).isoformat(), 'scope':'One knowledge system; no production edits or project imports.',
        'record_counts':{k:len(v) for k,v in records.items()},
        'lesson_statuses':dict(collections.Counter(r.get('status') for r in records['lessons'])),
        'quality_profile_shapes':dict(collections.Counter(type(r.get('quality_assessments')).__name__ for r in records['lessons'])),
        'learning_records':len(reviews),'learning_drafts':sum(bool(r.get('draft')) for r in reviews),
        'learning_completions':sum(len(r.get('completions',[])) for r in reviews),
        'evaluation_definitions':len(index.get('evaluations',[])),
        'evaluation_statuses':dict(collections.Counter(e['status'] for e in index.get('evaluations',[]))),
        'recorded_evaluation_run_files':[str(p.relative_to(ROOT)) for p in knowledge.rglob('*') if p.is_file() and 'runs' in p.relative_to(knowledge).parts],
        'recorded_applied_project_links':sum(len(r.get('applied_in_project_ids',[])) for r in records['lessons']),
        'lesson_physical_sample_counts':dict(collections.Counter(str(r.get('physical_sample_count')) for r in records['lessons'])),
        'source_registers':len(list((knowledge/'sources').glob('*.json'))),
        'registered_sources':sum(len(load(p).get('sources',[])) for p in (knowledge/'sources').glob('*.json')),
        'knowledge_markdown_files':len(list(knowledge.rglob('*.md'))),
        'review_seed_probes':probes,'agent_actions':actions,
        'methods':{'records':len(method_rows),'reported_uses':sum(len(m.get('uses',[])) for m in method_rows),
            'statuses':dict(collections.Counter(m.get('status') for m in method_rows)),
            'published_copied_notes':len(published),'projects':project_counts,
            'distinct_title_counts':[{'project':m['source_project'],'key':m['key'],'uses':len(m.get('uses',[])),
                'distinct_titles':len({u.get('title') for u in m.get('uses',[])})} for m in method_rows if len({u.get('title') for u in m.get('uses',[])})>3]},
        'sources':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        'limits':['Reported method uses are not independent trials or observed reuse benefit.','Absence of recorded application evidence does not prove nobody manually consulted the files.','Read-only probes do not complete a learning or modify its canonical data.']}
    out=Path(__file__).parent
    (out/'inventory.json').write_text(json.dumps(report,indent=2)+'\n')
    (out/'method-records.json').write_text(json.dumps(method_rows,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ('record_counts','quality_profile_shapes','learning_completions','evaluation_statuses','recorded_applied_project_links')}))
    print('Review seed failures:',[(p['lesson_id'],p.get('error')) for p in probes if p['seed_and_draft_validation']=='fail'])
    print('Methods:',report['methods']['records'],'uses:',report['methods']['reported_uses'])

if __name__=='__main__':main()
