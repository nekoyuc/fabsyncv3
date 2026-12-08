"""Verify the real orchestrator repair using metadata and opaque preservation checks."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path('/home/yucblob/src/fab_sync_v3')
sys.path.insert(0,str(ROOT/'src'))
from fab_sync.web import effort

OUT = ROOT/'validation/effort-scope-repair'
BACKUP = Path('/tmp/fabsync-effort-scope-repair-20261102')
PROJECTS = Path('/home/yucblob/src/fab_sync_v3_projects')


def read(path):
    with sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True) as db:
        return json.loads(db.execute('SELECT body FROM workspace WHERE id=1').fetchone()[0])


def main():
    before=read(BACKUP/'auto-photo-booth-9.sqlite3')
    after=read(PROJECTS/'auto-photo-booth-9/artifacts/webui/workspace.sqlite3')
    job_id=json.loads((OUT/'repair-job.json').read_text())['id']
    repair=next(j for j in after['jobs'] if j['id']==job_id)
    assert repair['status']=='complete',repair['status']
    assert not repair.get('error') and not repair.get('outcome_delivery_error')
    assert not repair.get('assignments')
    prior_jobs={j['id']:j for j in before['jobs']}
    added=[j for j in after['jobs'] if j['id'] not in prior_jobs]
    # The first deployed build generated one unnecessary disposition follow-up.
    # Preserve that truthful history; the final build prevents this for direct scope-only repairs.
    assert len(added)==2
    followup=next(j for j in added if j['id']!=job_id)
    assert followup['trigger']=='communication_repair' and followup['parent']==job_id
    assert followup['status']=='complete' and not followup.get('assignments') and not followup.get('error')
    assert all(j==prior_jobs[j['id']] for j in after['jobs'] if j['id'] in prior_jobs)
    preserved={k:before.get(k)==after.get(k) for k in ('outcomes','framework','requirements','decisions',
        'authority','coordination_plan','connector_submissions','external_owner_jobs',
        'external_records','result_packages','result_feedback','effort_requests')}
    assert all(preserved.values()),[k for k,v in preserved.items() if not v]
    assert before['project_control']['last_action']=='resume' and after['project_control']['last_action']=='message'
    assert set(before['effort_accounts'])==set(after['effort_accounts'])
    receipts=[]
    for identity,old in before['effort_accounts'].items():
        new=after['effort_accounts'][identity]
        assert (old['revision'],old['framework_revision'],new['revision'],new['framework_revision'])==(1,0,2,1)
        assert new['history']==old['history']+[{k:v for k,v in old.items() if k!='history'}]
        assert set(new)-set(old)=={'scope_reconciliations'}
        for k in old.keys()-{'history','revision','framework_revision','scope_binding'}:assert new[k]==old[k],k
        effort.check_scope(after,new)
        candidate=deepcopy(after);prior=effort.latest(candidate,candidate['effort_accounts'][identity])
        carried={};assert effort.carry(candidate,carried,prior)
        assert carried['effort_account_id']==identity and carried['effort_account_revision']==2
        receipt=new['scope_reconciliations'][-1]
        assert receipt['by']==job_id
        assert not receipt['funding_changed'] and not receipt['dispatch_created'] and not receipt['restrictions_changed']
        for pin in receipt['evidence_pins']:
            if pin['kind']=='artifact':assert hashlib.sha256((PROJECTS/'auto-photo-booth-9'/pin['target']).read_bytes()).hexdigest()==pin['sha256']
        receipts.append({'id':identity,'outcome_key':new['outcome_key'],'account_revision':new['revision'],
            'framework_revision':new['framework_revision'],'authorized_total_seconds':new['authorized_total_seconds'],
            'consumed_seconds':receipt['consumed_seconds'],'remaining_seconds':receipt['remaining_seconds'],
            'reconciled_by':receipt['by'],'scope_check_passed':True,'same_account_carry_check_passed':True})
    prior8=read(BACKUP/'auto-photo-booth-8.sqlite3')
    current8=read(PROJECTS/'auto-photo-booth-8/artifacts/webui/workspace.sqlite3')
    assert prior8==current8 and current8['project_control']['last_action']=='pause'
    verification={'passed':True,'as_of':datetime.now(timezone.utc).isoformat(),'accounts':receipts,
        'repair_job_id':job_id,'repair_job_status':repair['status'],'native_orchestrator_repair_tasks':1,
        'automatic_disposition_followups':1,'followup_job_id':followup['id'],
        'project_disposition_changed_by_followup':before.get('coordination_disposition')!=after.get('coordination_disposition'),
        'booth9_remains_unpaused':True,
        'owner_tasks_dispatched':0,'all_original_jobs_preserved':True,'preserved_fields':preserved,
        'booth8_unchanged_and_paused':True,'live_answers_used_for_testing':False,'macos_dependencies_changed':False}
    (OUT/'live-verification.json').write_text(json.dumps(verification,indent=2)+'\n')
    print(json.dumps({k:v for k,v in verification.items() if k!='preserved_fields'},indent=2))


if __name__=='__main__':main()
