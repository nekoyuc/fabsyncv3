"""Finite read-only observation of the authorized scheduler task; no native turns."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import time

OUT=Path('/home/yucblob/src/fab_sync_v3/validation/deferral-repair')
DB=Path('/home/yucblob/src/fab_sync_v3_projects/auto-photo-booth-9/artifacts/webui/workspace.sqlite3')
IDENTITY=json.loads((OUT/'resume-receipt.json').read_text())['task_id']


def observe():
    with sqlite3.connect('file:'+str(DB)+'?mode=ro',uri=True) as db:
        state=json.loads(db.execute('SELECT body FROM workspace WHERE id=1').fetchone()[0])
    job=next(j for j in state['jobs'] if j['id']==IDENTITY)
    new=[j for j in state['jobs'] if j.get('parent')==IDENTITY]
    before=OUT/'pre-deploy.json'
    count=json.loads(before.read_text())['projects']['auto-photo-booth-9']['job_count']
    record={'as_of':datetime.now(timezone.utc).isoformat(),
        'job':{k:job.get(k) for k in ('id','status','started_at','turn_started_at','finished_at','headline','error_kind','error')},
        'new_jobs':[{k:j.get(k) for k in ('id','parent','outcome_key','status','trigger','started_at','turn_started_at','finished_at','error')}
                    for j in state['jobs'][count:] if j['id']!=IDENTITY],
        'pending_requests':[{k:q.get(k) for k in ('id','headline','summary','request_kind','authority_area','request_state')}
                            for q in state['decisions'] if q['status']=='pending'],
        'current_disposition':{k:state.get('coordination_disposition',{}).get(k) for k in ('state','job_id','wait_for','economic_stop')}}
    (OUT/'live-latest.json').write_text(json.dumps(record,indent=2)+'\n')
    return record


if __name__=='__main__':
    deadline=time.monotonic()+40
    initial=observe()
    while time.monotonic()<deadline:
        current=observe()
        if (current['job']['status'] not in {'running','queued'}
                or any(j.get('outcome_key') and j.get('turn_started_at') for j in current['new_jobs'])
                or current['pending_requests']):break
        time.sleep(2)
    print(json.dumps(current,indent=2))
