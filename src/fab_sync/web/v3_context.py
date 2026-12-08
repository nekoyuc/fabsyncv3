"""Budgeted starting views; exact instructions and evidence remain immutable sources."""
from copy import deepcopy

from .context import encode, ContextLimitError

# These records govern execution. They are never shortened to make a turn fit.
CORE = {'project','as_of','path','assignment','framework','authority','requirements',
        'outcomes','requests','record_history_source'}


def prepare(state, job, *, models, skills, knowledge_root, path, max_chars):
    from .v3_protocol import context
    body=context(state,job,models,skills,knowledge_root,record_history_source=path('records'))
    full=deepcopy(body)
    body['context_sources']={'details':path('details'),'jobs':path('jobs')}
    body['context_policy']='Exact omitted sections are in details.json by section key. Pending instructions are in jobs.json by task ID. Read all required_reads before acting. Only this exact current task prompt retains assignment authority; attachments and other jobs do not grant new delegation. Read selected sources when needed; absence inline never means absent evidence or authority.'
    # Pending tasks describe custody, not instructions for this task.
    body['pending_work']=[{**{k:v for k,v in row.items() if k!='prompt'},
                          'instructions_source':path('jobs')}
                         for row in body['pending_work'] if row['id']!=job['id']]
    # A very large assignment is retained exactly, never excerpted as instructions.
    if len(encode(body['assignment']))>max_chars//3:
        body['assignment']={**{k:v for k,v in body['assignment'].items() if k!='prompt'},
                            'prompt_source':{'path':path('jobs'),'task_id':job['id'],'field':'prompt'}}
        body['required_reads']=[body['assignment']['prompt_source']]
    sizes={k:len(encode(v)) for k,v in body.items()}
    initial=len(encode(body));externalized=[]
    # Small tasks stay small; growing ancillary records move to exact sources.
    target=min(max_chars,64000)
    optional=sorted((k for k in full if k not in CORE and k!='pending_work'),
                    key=lambda k:len(encode(body[k])),reverse=True)
    for key in optional:
        if len(encode(body))<=target:break
        replacement={'read_from':path('details'),'section':key,'characters':len(encode(full[key]))}
        if len(encode(replacement))>=len(encode(body[key])):continue
        body[key]=replacement;externalized.append(key)
    actual=len(encode(body))
    diagnostics={'sent_chars':actual,'max_chars':max_chars,'unselected_chars':initial,
                 'sections':{k:len(encode(v)) for k,v in body.items()},
                 'original_sections':sizes,'externalized_sections':externalized,'contract_version':3}
    if actual>max_chars:
        raise ContextLimitError(f'Exact v3 execution scope needs {actual:,} characters, exceeding the {max_chars:,}-character context limit. '
            'No model turn started. The rejected section sizes are recorded in context diagnostics; unrelated history and pending message bodies have already been removed.',diagnostics)
    return body,full,diagnostics


def queue_recovery(state,source,notice):
    """Combine related failures only while their assessment has not started."""
    from .outcomes import stage
    binding={k:source.get(k) for k in ('channel','outcome_key','framework_revision','outcome_scope_revision')}
    delivery=None;queued=None
    for item in reversed(state.get('outcome_outbox',[])):
        if item.get('context_recovery_binding')!=binding:continue
        candidate=next((j for j in state['jobs'] if j['id']==item.get('job_id')),None)
        if item['status']=='pending' or candidate and candidate['status'] in {'queued','held'} and not candidate.get('started_at'):
            if len(item.get('context_failure_ids',[]))<128:
                delivery=item;queued=candidate;break
    if delivery is None:
        delivery=stage(state,'Inspect the saved context-failure diagnostics and exact source records. '
            'Assess all context_failure_ids together once. Preserve accepted scope, saved work and consumed effort. '
            'Do not replay completed operations or ask for execution-plan/funding approval. '
            'Input bodies are in the immutable jobs source, not duplicated in this prompt.',
            trigger='coordination_recovery',parent=source['id'])
        delivery.update(context_recovery_binding=binding,context_failure_ids=[])
    if source['id'] not in delivery['context_failure_ids']:delivery['context_failure_ids'].append(source['id'])
    if queued:queued['context_failure_ids']=deepcopy(delivery['context_failure_ids'])
    notice.update(recovery_delivery_id=delivery['id'],recovery_state='queued',context_failure_task_id=source['id'])
    return delivery
