"""Load the tested change only while every FabSync execution/Guide/discussion is idle."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import time
import urllib.request

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BASE='http://127.0.0.1:8767'
UNIT='fabsync-v3-3a81d8705803.service'
ENV=dict(os.environ,DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/1000/bus',XDG_RUNTIME_DIR='/run/user/1000')


def get(route):
    with urllib.request.urlopen(BASE+route,timeout=15) as response:
        return json.load(response)


def idle():
    states={}
    for project in get('/api/bootstrap')['projects']:
        slug=project['slug'];state=get('/api/projects/'+slug)
        assert not any(j.get('status') in {'running','queued','stopping'} or j.get('execution_unsettled') for j in state['jobs']),slug+' has active execution'
        assert not any(j.get('status') in {'running','queued','stopping'} for j in state.get('guide_jobs',[])),slug+' has an active Guide'
        assert not any(state.get('work_pool',{}).get(k) for k in ('running','queued')),'Execution pool is busy'
        pool=get('/api/projects/'+slug+'/discussions').get('pool',{})
        assert not any(pool.get(k) for k in ('running','queued')),'Discussion pool is busy'
        states[slug]=state
    return states


def raw(project,backup=None):
    with sqlite3.connect('file:'+str(Path(project)/'artifacts/webui/workspace.sqlite3')+'?mode=ro',uri=True) as db:
        if backup:
            assert not backup.exists(),'Preserve the earlier deployment backup'
            with sqlite3.connect(backup) as destination:db.backup(destination)
        return json.loads(db.execute('select body from workspace where id=1').fetchone()[0])


def main():
    check=json.loads((ROOT/'validation/backend-tests.json').read_text())
    assert check['passed'],'Complete the required backend checks before deployment'
    states=idle();before={slug:raw(s['path'],HERE/(slug+'-before.sqlite3')) for slug,s in states.items()}
    old_pid=subprocess.check_output(['systemctl','--user','show',UNIT,'-p','MainPID','--value'],env=ENV,text=True).strip()
    idle()  # Check again immediately before restart; never interrupt work to deploy.
    subprocess.run(['systemctl','--user','restart',UNIT],env=ENV,check=True,timeout=45)
    for attempt in range(40):
        try:
            get('/api/bootstrap');break
        except (OSError,ValueError):
            if attempt==39:raise
            time.sleep(.25)
    new_pid=subprocess.check_output(['systemctl','--user','show',UNIT,'-p','MainPID','--value'],env=ENV,text=True).strip()
    assert old_pid!=new_pid and new_pid!='0','Service did not restart'
    preserved={}
    for slug,prior in before.items():
        after=raw(states[slug]['path'])
        changed=[k for k in set(prior)|set(after) if prior.get(k)!=after.get(k)]
        assert set(changed)<={'version','updated_at'},(slug,changed)
        preserved[slug]={'changed_keys':changed,'project_control':after.get('project_control'),
                         'jobs_unchanged':prior['jobs']==after['jobs'],
                         'plan_unchanged':prior.get('coordination_plan')==after.get('coordination_plan')}
    status=get('/api/projects/auto-photo-booth-9')['project_status']
    report={'deployed_at':datetime.now(timezone.utc).isoformat(),'service':UNIT,'old_pid':old_pid,'new_pid':new_pid,
            'all_execution_guide_discussion_idle_before_restart':True,'project_preservation':preserved,
            'booth9_status':status,'backend_tests':check,
            'source_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in
                             ['src/fab_sync/web/coordination.py','src/fab_sync/web/agents.py','src/fab_sync/web/v3_protocol.py']}}
    (HERE/'deployment.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in {'backend_tests','source_sha256'}},indent=2))


if __name__=='__main__':main()
