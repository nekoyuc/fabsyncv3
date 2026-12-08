"""Native child activity as bounded metadata, without child reasoning or transcripts."""
from .workspace import now


def observations(item):
    if item.get('type')=='subAgentActivity':
        status={'started':'running','completed':'complete','interrupted':'interrupted'}.get(item.get('kind'))
        return [{'id':item['agentThreadId'],'agent_path':item.get('agentPath',''),'model':item.get('model'),
            'reasoning_effort':item.get('reasoningEffort'),'status':status}] if item.get('agentThreadId') else []
    if item.get('type')!='collabAgentToolCall':return []
    rows=[]
    for identity in set(item.get('receiverThreadIds',[]))|set(item.get('agentsStates',{})):
        value=item.get('agentsStates',{}).get(identity,{})
        status=value.get('status')
        if status is None and item.get('tool')=='spawnAgent' and item.get('status')=='completed':status='running'
        status={'completed':'complete','errored':'failed','shutdown':'closed','pendingInit':'starting'}.get(status,status)
        rows.append({'id':identity,'model':item.get('model'),'reasoning_effort':item.get('reasoningEffort'),
            'status':status,'purpose':str(item.get('prompt') or '').split('\n\n',1)[0][:500]})
    return rows


def record(job,items):
    rows=job.setdefault('subagents',[])
    for item in items:
        row=next((r for r in rows if r['id']==item['id']),None)
        if row is None:
            if len(rows)>=100:continue
            row={'id':item['id'],'first_seen_at':now()};rows.append(row)
        row.update({k:v for k,v in item.items() if v not in {None,''}})
        row['last_activity']=now()
        if row.get('status') in {'running','starting'}:row.pop('finished_at',None)
        if row.get('status') in {'complete','failed','interrupted','closed'}:row.setdefault('finished_at',now())


def finish(job):
    for row in job.get('subagents',[]):
        if row.get('status') in {'running','starting',None}:
            row.update(status='session_ended',finished_at=now())
