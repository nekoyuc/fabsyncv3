"""Durable, nonblocking knowledge intents owned by the producing task."""
from copy import deepcopy
from .knowledge import KnowledgeLibrary,digest
from .workspace import now

KINDS={'knowledge_update','knowledge_use'}


def stage(state,actions,job):
    pending=state.setdefault('knowledge_outbox',{})
    for action in actions:
        identity=digest([job['id'],action])[:32]
        if identity in pending:continue
        pending[identity]={'id':identity,'task_id':job['id'],'kind':action['kind'],'value':deepcopy(action['value']),
            'origin':{'actor':'Agent','project_id':state.get('project_id') or job.get('source_project_id'),'project_slug':state['slug'],
                'task_id':job['id'],'outcome_key':job.get('outcome_key'),'app_version':'3',
                'scope_revision':job.get('outcome_scope_revision')},'status':'pending','attempts':0,'at':now()}


def deliver(workspace,slug):
    state=workspace.snapshot(slug)
    rows=[r for r in state.get('knowledge_outbox',{}).values() if r['status']=='pending']
    if not rows:return 0
    library=KnowledgeLibrary(workspace.root);count=0
    for item in rows:
        source=next((j for j in state['jobs'] if j['id']==item['task_id']),{})
        if source.get('status') not in {'complete','failed','interrupted','cancelled','rejected'}:continue
        try:
            receipt=library.apply(item['kind'],item['value'],item['origin'],item['id'],state=state,project=workspace.location(slug))
            fields={'status':'saved','receipt':receipt,'saved_at':now()};count+=1
        except (ValueError,KeyError,TypeError,FileNotFoundError) as exc:
            fields={'status':'needs_revision','error':str(exc)[:2000]}
        except Exception as exc:
            fields={'status':'blocked' if item['attempts']>=2 else 'pending','error':str(exc)[:2000]}
        def acknowledge(s):
            row=s['knowledge_outbox'][item['id']]
            row.update(fields);row['attempts']+=1
        workspace.mutate(slug,acknowledge)
    return count
