"""Back up and load the change only while all execution/Guide/discussion work is idle."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import time
import urllib.request

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = 'http://127.0.0.1:8767'
UNIT = 'fabsync-v3-3a81d8705803.service'
ENV = dict(os.environ, DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/1000/bus', XDG_RUNTIME_DIR='/run/user/1000')


def get(route):
    start = time.perf_counter()
    with urllib.request.urlopen(BASE+route, timeout=60) as response:
        body = response.read()
    return json.loads(body), {'seconds': time.perf_counter()-start, 'bytes': len(body)}


def idle():
    projects, _ = get('/api/bootstrap')
    states = {}
    for project in projects['projects']:
        slug = project['slug']
        state, _ = get('/api/projects/'+slug)
        assert not any(j.get('status') in {'running','queued','stopping'} or j.get('execution_unsettled') for j in state['jobs']), slug+' execution is busy'
        assert not any(j.get('status') in {'running','queued','stopping'} for j in state.get('guide_jobs',[])), slug+' Guide is busy'
        assert not any(state.get('work_pool',{}).get(k) for k in ('running','queued')), 'Execution pool is busy'
        discussions, _ = get('/api/projects/'+slug+'/discussions')
        assert not any(discussions.get('pool',{}).get(k) for k in ('running','queued')), 'Discussion pool is busy'
        states[slug] = state
    return states


def raw(project, backup=None):
    path = Path(project)/'artifacts/webui/workspace.sqlite3'
    with sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True) as db:
        if backup:
            assert not backup.exists(), 'Preserve the prior backup'
            with sqlite3.connect(backup) as dest: db.backup(dest)
        state = json.loads(db.execute('SELECT body FROM workspace WHERE id=1').fetchone()[0])
        keys = dict(db.execute('SELECT path,file_key FROM file_key_paths'))
        assert db.execute('PRAGMA quick_check').fetchone()[0] == 'ok'
    return state, keys


def main():
    tests = json.loads((ROOT/'validation/backend-tests.json').read_text())
    frontend = json.loads((HERE/'frontend-tests.json').read_text())
    assert tests['passed'] and tests['tests'] >= 587 and frontend['passed']
    states = idle()
    before = {slug: raw(state['path'], HERE/(slug+'-before.sqlite3')) for slug,state in states.items()}
    old_pid = subprocess.check_output(['systemctl','--user','show',UNIT,'-p','MainPID','--value'],env=ENV,text=True).strip()
    idle()
    subprocess.run(['systemctl','--user','restart',UNIT],env=ENV,check=True,timeout=45)
    for attempt in range(60):
        try:
            get('/api/bootstrap');break
        except (OSError,ValueError):
            if attempt == 59: raise
            time.sleep(.25)
    new_pid = subprocess.check_output(['systemctl','--user','show',UNIT,'-p','MainPID','--value'],env=ENV,text=True).strip()
    assert new_pid != old_pid and new_pid != '0'
    preserved = {}
    for slug, (prior, keys) in before.items():
        full, full_timing = get('/api/projects/'+slug)
        update, update_timing = get('/api/projects/'+slug+'/updates?version='+str(full['version'])+'&after_activity='+str(full['sync']['activity_cursor']))
        assert update['version'] == full['version']
        assert update['project_status'] == full['project_status']
        assert update['channel_status'] == full['channel_status']
        assert update['sync']['epoch'] == full['sync']['epoch']
        catalog, catalog_timing = get('/api/projects/'+slug+'/catalog')
        _, warm_timing = get('/api/projects/'+slug+'/catalog')
        after, after_keys = raw(states[slug]['path'])
        changed = [k for k in set(prior)|set(after) if prior.get(k) != after.get(k)]
        assert set(changed) <= {'version','updated_at'}, (slug, changed)
        assert all(after_keys.get(p) == key for p,key in keys.items())
        assert after.get('project_control') == prior.get('project_control')
        preserved[slug] = {'changed_keys':changed,'project_control':after.get('project_control'),
            'existing_file_ids_preserved':len(keys),'status':full['project_status']['label'],
            'snapshot_http':full_timing,'updates_http':update_timing,'catalog_http':catalog_timing,
            'cached_catalog_http':warm_timing,'catalog_files':len(catalog['files'])}
    idle()
    report = {'deployed_at':datetime.now(timezone.utc).isoformat(),'service':UNIT,'old_pid':old_pid,'new_pid':new_pid,
        'all_execution_guide_discussion_idle_before_restart':True,'project_preservation':preserved,
        'backend_tests':{'tests':tests['tests'],'skipped':len(tests['skipped']),'passed':tests['passed']},
        'frontend_tests':frontend,
        'source_sha256':{str(path.relative_to(ROOT)):hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT/'src/fab_sync/web').rglob('*') if path.is_file() and '__pycache__' not in path.parts}}
    (HERE/'deployment.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in {'source_sha256','frontend_tests'}},indent=2))


if __name__ == '__main__': main()
