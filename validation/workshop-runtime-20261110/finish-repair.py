"""After the host profile is loaded: probe, switch launcher, restart idle app, recover saved intake."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess
import sys
import urllib.request

HERE = Path(__file__).resolve().parent
BASE = 'http://127.0.0.1:8767'
UNIT = 'fabsync-v3-3a81d8705803.service'
OVERRIDE = Path('/home/yucblob/.config/systemd/user') / (UNIT+'.d') / '50-codex-runtime.conf'
ENV = dict(os.environ, DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/1000/bus', XDG_RUNTIME_DIR='/run/user/1000')


def get(path):
    with urllib.request.urlopen(BASE+path, timeout=15) as response:
        return json.load(response)


def require_idle():
    for project in get('/api/bootstrap')['projects']:
        slug = project['slug']
        state = get('/api/projects/'+slug)
        assert not any(j.get('status') in {'running','queued','stopping'} or j.get('execution_unsettled') for j in state.get('jobs', [])), slug+' has active work; retry after it finishes.'
        assert not any(j.get('status') in {'running','queued','stopping'} for j in state.get('guide_jobs', [])), slug+' has an active Guide.'
        assert not any(state.get('work_pool', {}).get(k) for k in ('running','queued')), 'The scheduler is busy.'
        pool = get('/api/projects/'+slug+'/discussions').get('pool', {})
        assert not any(pool.get(k) for k in ('running','queued')), slug+' has an active discussion.'


def main():
    assert os.getuid() == 1000, 'Run this completion script as yucblob, without sudo.'
    # Failed probes leave service configuration, project state and original intake untouched.
    subprocess.run(['/usr/bin/python3', str(HERE/'probe.py')], check=True, env=ENV, timeout=240)
    require_idle()
    old = (HERE/'before-runtime.conf').read_text()
    new = (HERE/'runtime.conf').read_text()
    assert OVERRIDE.read_text() in (old, new), 'The service override changed; review before continuing.'
    state = get('/api/projects/auto-photo-booth-9')
    assert state.get('project_control', {}).get('last_action') not in {'pause','stop'}, 'Project is paused or stopped; preserve that instruction.'
    assert not state.get('communication_control', {}).get('resume_required'), 'Project coordination requires explicit resumption.'
    original = state['message_submissions']['workshop-event-63']
    assert original['receipt']['task_id'] == '9fa997ec4b264a00'
    original_job = next(j for j in state['jobs'] if j['id'] == original['receipt']['task_id'])
    assert original_job['status'] == 'failed' and not original_job.get('codex_turn_id')
    assert len(original['attachments']) == 3
    for file in original_job['input_attachments']:
        path = Path(state['path']) / file['path']
        assert hashlib.sha256(path.read_bytes()).hexdigest() == file['sha256'], 'A saved photograph changed.'
    payload = {'submission_id':'workshop-runtime-recovery-event-63', 'message':
        'Recover the already saved workshop-event-63 for request d066db64e2944550. '
        'Its intake task 9fa997ec4b264a00 and automatic recovery 76879407c2d1462f failed before any agent turn because a pinned Codex release executable had been removed by an update. '
        'The application now uses the stable Codex launcher; real sandbox write/boundary and approved MCP catalog checks pass. '
        'The three attachments are the same already-uploaded operator photographs; do not request duplicate uploads. '
        'Assess the original reply below against the current requirements, prepared RR2 package, prior returns and unchanged authority. '
        'Preserve the operator report separately from verified measurements and use estimates; the refusal to do more accounting is part of the returned evidence. '
        'Do not replay completed operations or infer new scope or funding from this runtime recovery. Coordinate the next useful authorized work and record its disposition.\n\n'
        + original['message'], 'attachments':original['attachments']}
    (HERE/'recovery-intake.json').write_text(json.dumps(payload, indent=2)+'\n')
    require_idle()
    temp = OVERRIDE.with_suffix('.conf.pending')
    temp.write_text(new)
    os.replace(temp, OVERRIDE)
    subprocess.run(['systemctl','--user','daemon-reload'], env=ENV, check=True)
    subprocess.run(['systemctl','--user','restart',UNIT], env=ENV, check=True, timeout=45)
    import time
    for attempt in range(40):
        try:
            token = get('/api/bootstrap')['token']
            break
        except (OSError, ValueError):
            if attempt == 39:
                raise
            time.sleep(.25)
    request = urllib.request.Request(BASE+'/api/projects/auto-photo-booth-9/intake/messages', data=json.dumps(payload).encode(), headers={'Content-Type':'application/json','Origin':BASE,'X-FabSync-Token':token}, method='POST')
    with urllib.request.urlopen(request, timeout=30) as response:
        receipt = json.load(response)
    report = {'updated_at':datetime.now(timezone.utc).isoformat(),'stable_launcher':'/home/yucblob/.local/bin/codex','resolved_binary':str(Path('/home/yucblob/.local/bin/codex').resolve()),'service_restarted':UNIT,'workshop_restarted':False,'active_work_interrupted':False,'saved_photo_count':3,'receipt':receipt}
    (HERE/'recovery-receipt.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report), flush=True)


if __name__ == '__main__':
    main()
