"""Enough completed/held work to exercise pagination without running any agents."""
from datetime import datetime, timedelta, timezone


def activity_fixture(state):
    start=datetime(2026,1,1,tzinfo=timezone.utc)
    components=('research','designing','orchestrator')
    kinds=('update','error','evidence','assignment','decision')
    statuses=('complete','failed','cancelled','interrupted','held')
    state['activity']=[{'id':f'r33-event-{i:03}', 'at':(start+timedelta(minutes=i)).isoformat(),
        'channel':components[i%3], 'kind':kinds[i%5], 'title':f'Inspection {i:03}',
        'detail':f'Preserved event {i:03}. Group {"even" if i%2==0 else "odd"}.'} for i in range(68)]
    state['jobs']=[{'id':f'r33-task-{i:03}', 'created_at':(start+timedelta(minutes=i)).isoformat(),
        'started_at':(start+timedelta(minutes=i,seconds=1)).isoformat(),
        **({'finished_at':(start+timedelta(minutes=i,seconds=20)).isoformat()} if statuses[i%5]!='held' else {}),
        'channel':components[i%3], 'role':'manager','depth':1,'parent':None,'status':statuses[i%5],
        'prompt':f'Inspect sample {i:03}; preserve the source and report the result.',
        'headline':f'Inspection task {i:03}', 'summary':f'Fixture task {i:03}.',
        'model':'fixture-model', 'model_reason':'A deterministic browser fixture.',
        'error':'Fixture failure; retained outputs are available.' if statuses[i%5]=='failed' else ''} for i in range(68)]
    state['project_control']={'last_action':'pause','at':start.isoformat(),'paused_at':start.isoformat()}
