"""Reconcile only the two runtime notices covered by this verified workshop recovery."""
from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone
import json
import sqlite3
import sys
import urllib.request

ROOT = Path('/home/yucblob/src/fab_sync_v3')
PROJECT = Path('/home/yucblob/src/fab_sync_v3_projects/auto-photo-booth-9')
HERE = Path(__file__).resolve().parent
SLUG = 'auto-photo-booth-9'
ORIGINAL = '9fa997ec4b264a00'
AUTO_RECOVERY = '76879407c2d1462f'
RECOVERY = '0d7c2ba5ee2844e8'
OWNER = '932571925fea479c'
CHECKPOINT = 'a802570650324b2f'
REQUEST = 'ca05164c03e84ba9'
NOTICE_IDS = ['coordinator:'+ORIGINAL, 'coordinator:'+AUTO_RECOVERY]
sys.path.insert(0, str(ROOT/'src'))
from fab_sync.web.workspace import Workspace, event, now, project_status


def read_raw():
    with sqlite3.connect('file:'+str(PROJECT/'artifacts/webui/workspace.sqlite3')+'?mode=ro', uri=True) as db:
        return json.loads(db.execute('select body from workspace where id=1').fetchone()[0])


def reconcile(state):
    before = deepcopy(state)
    jobs = {job['id']:job for job in state['jobs']}
    for identity in (ORIGINAL, AUTO_RECOVERY):
        job = jobs[identity]
        assert job['status']=='failed' and not job.get('codex_turn_id') and not job.get('turn_started_at')
        assert not job.get('execution_unsettled')
        assert job['error'].startswith('Could not start Codex App Server: [Errno 2] No such file or directory:')
        assert '/0.166.0-x86_64-unknown-linux-musl/bin/codex' in job['error']
    assert jobs[AUTO_RECOVERY]['parent']==ORIGINAL
    for identity in (RECOVERY, OWNER, CHECKPOINT):
        job=jobs[identity]
        assert job['status']=='complete' and not job.get('error') and not job.get('execution_unsettled')
        assert job.get('turn_started_at') and job.get('codex_turn_id')
    assert jobs[OWNER]['parent']==RECOVERY and jobs[CHECKPOINT]['parent']==OWNER
    original=state['message_submissions']['workshop-event-63']
    recovery=state['message_submissions']['workshop-runtime-recovery-event-63']
    assert original['receipt']['task_id']==ORIGINAL and recovery['receipt']['task_id']==RECOVERY
    assert recovery['message'].endswith(original['message'])
    assert original['attachments']==recovery['attachments'] and len(original['attachments'])==3
    assert jobs[RECOVERY]['input_attachments']==jobs[ORIGINAL]['input_attachments']
    assert state['coordination_disposition']['job_id']==CHECKPOINT
    assert state['coordination_disposition']['state']=='waiting'
    assert state['coordination_disposition']['wait_for']==[{'kind':'external_return','id':REQUEST}]
    assert not any(job.get('status') in {'running','queued','stopping'} or job.get('execution_unsettled') for job in state['jobs'])
    with urllib.request.urlopen('http://127.0.0.1:8778/api/requests/'+REQUEST, timeout=10) as response:
        request=json.load(response)
    assert request['status']=='queued' and request['origin']['task_id']==CHECKPOINT
    changed=[]
    for identity in NOTICE_IDS:
        notice=state['communication_alerts'][identity]
        if notice['status']=='resolved':
            assert notice.get('resolved_by')==RECOVERY
            continue
        assert notice['status']=='open'
        notice.update(status='resolved',resolved_at=now(),resolved_by=RECOVERY,
            resolution='The original saved workshop message and the same three pinned photos were processed successfully by '+RECOVERY+'. Its owner assessment '+OWNER+' and checkpoint '+CHECKPOINT+' completed; workshop request '+REQUEST+' now owns the next action. The earlier failure records remain unchanged.')
        changed.append(identity)
    if changed:
        event(state,'orchestrator','Runtime recovery confirmed',
            'Resolved only the two missing-executable notices covered by successful recovery '+RECOVERY+'. Current workshop wait: '+REQUEST+'.')
    other_before={k:v for k,v in before.items() if k not in {'communication_alerts','activity'}}
    other_after={k:v for k,v in state.items() if k not in {'communication_alerts','activity'}}
    assert other_before==other_after
    for identity,notice in before.get('communication_alerts',{}).items():
        if identity not in NOTICE_IDS:assert state['communication_alerts'][identity]==notice
    status=project_status(state)
    assert status['state']=='waiting',status
    return {'resolved_notices':changed,'resolved_by':RECOVERY,'project_status':status,'jobs_requirements_outcomes_and_requests_unchanged':True,'workshop_request':REQUEST}


def main():
    before=read_raw()
    result=reconcile(deepcopy(before))
    if '--apply' in sys.argv:
        source=sqlite3.connect('file:'+str(PROJECT/'artifacts/webui/workspace.sqlite3')+'?mode=ro',uri=True)
        destination=sqlite3.connect(HERE/'before-workspace.sqlite3')
        source.backup(destination);destination.close();source.close()
        (HERE/'before-state.json').write_text(json.dumps(before,indent=2)+'\n')
        def apply(state):
            assert state['version']==before['version'],'Project changed since review; no reconciliation was applied.'
            return reconcile(state)
        result=Workspace(ROOT).mutate(SLUG,apply)
        after=read_raw()
        changed_keys=[key for key in set(before)|set(after) if before.get(key)!=after.get(key)]
        assert set(changed_keys)<= {'communication_alerts','activity','version','updated_at'},changed_keys
        result.update(changed_keys=sorted(changed_keys),applied_at=datetime.now(timezone.utc).isoformat())
        (HERE/'verification.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    main()
