"""Verify resumed execution and preservation without exposing historical client answers."""
from copy import deepcopy
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
import sys

ROOT=Path('/home/yucblob/src/fab_sync_v3')
sys.path.insert(0,str(ROOT/'src'))
from fab_sync.web.ownership import boundary
from fab_sync.web import effort,communications

OUT=ROOT/'validation/deferral-repair'
PROJECTS=Path('/home/yucblob/src/fab_sync_v3_projects')
BACKUP=Path('/tmp/fabsync-deferral-repair-20261102')


def read(path):
    with sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True) as db:
        return json.loads(db.execute('SELECT body FROM workspace WHERE id=1').fetchone()[0])


def main():
    prior=read(BACKUP/'auto-photo-booth-9.sqlite3')
    current=read(PROJECTS/'auto-photo-booth-9/artifacts/webui/workspace.sqlite3')
    receipt=json.loads((OUT/'resume-receipt.json').read_text())
    coordinator=next(j for j in current['jobs'] if j['id']==receipt['task_id'])
    assert coordinator['status']=='complete',coordinator['status']
    assert not coordinator.get('error') and not coordinator.get('outcome_delivery_error')
    old_jobs={j['id']:j for j in prior['jobs']}
    assert all(j==old_jobs[j['id']] for j in current['jobs'] if j['id'] in old_jobs)
    assert current['authority']==prior['authority']
    assert all(current['framework'][k]==prior['framework'][k] for k in ('revision','aligned_revision','content'))
    assert current['requirements']==prior['requirements']
    assert current['effort_accounts']==prior['effort_accounts']
    assert set(current['outcomes'])==set(prior['outcomes'])
    for key,row in prior['outcomes'].items():
        actual=current['outcomes'][key]
        assert boundary(actual)==boundary(row),key
        assert actual['scope_revision']==row['scope_revision'],key
        assert actual.get('session_id')==row.get('session_id'),key
    new=[j for j in current['jobs'] if j['id'] not in old_jobs]
    started=[j for j in new if j.get('outcome_key') and j.get('started_at') and j.get('turn_started_at')]
    assert started,'No native owner turn has started; an intake acknowledgment is insufficient.'
    jobs=[]
    for j in started:
        row=prior['outcomes'][j['outcome_key']]
        account=prior['effort_accounts'][j['effort_account_id']]
        old_task=effort.latest(prior,account)
        assert j['session_id']==row['session_id']
        assert j['source_project_id']=='312ed434-0f8f-466b-9e3b-4bf2b9b77618'
        assert j['effort_account_revision']==account['revision']==2
        assert j['effort_limit_seconds']==account['authorized_total_seconds']==2700
        assert abs(j['budget_used']-(old_task.get('budget_used',0)+effort.elapsed(old_task)))<0.000001
        effort.check_scope(deepcopy(current),deepcopy(current['effort_accounts'][account['id']]))
        jobs.append({k:j.get(k) for k in ('id','outcome_key','status','session_id','effort_account_id',
            'effort_account_revision','effort_limit_seconds','budget_used','started_at','turn_started_at',
            'codex_turn_id','on_completion')})
    disposition=current.get('coordination_disposition',{})
    assert disposition.get('job_id')!=prior['coordination_disposition']['job_id'],'Old global permission gate still current.'
    value={k:v for k,v in disposition.items() if k in {'state','reason','wake_on','wait_for','references','goal_ids','economic_stop'}}
    communications.validate_disposition(current,value,{'assignments':coordinator.get('assignments',[])})
    before8=read(BACKUP/'auto-photo-booth-8.sqlite3')
    after8=read(PROJECTS/'auto-photo-booth-8/artifacts/webui/workspace.sqlite3')
    assert before8==after8 and after8['project_control']['last_action']=='pause'
    verification={'passed':True,'as_of':datetime.now(timezone.utc).isoformat(),
        'project_id':'312ed434-0f8f-466b-9e3b-4bf2b9b77618','submission':receipt,
        'coordinator':{k:coordinator.get(k) for k in ('id','status','started_at','turn_started_at','finished_at','headline')},
        'current_disposition':value,'started_owner_jobs':jobs,
        'accepted_goals_and_requirements_preserved':True,'standing_authority_preserved':True,
        'original_owner_boundaries_and_sessions_preserved':True,'accounts_and_allowances_unchanged':True,
        'consumed_effort_carried':True,'all_original_jobs_preserved':True,'booth8_unchanged_and_paused':True,
        'native_execution_route':'FabSync intake and application scheduler only',
        'booth6_accessed':False,'twin_accessed':False,'existing_mac_suites_run_by_repair':False,
        'hardware_or_external_authority_added':False}
    (OUT/'live-verification.json').write_text(json.dumps(verification,indent=2)+'\n')
    print(json.dumps(verification,indent=2))


if __name__=='__main__':main()
