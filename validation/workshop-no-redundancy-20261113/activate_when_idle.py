"""Reload revised instructions when all app-managed work is idle."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess
import time
import urllib.request

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BASE='http://127.0.0.1:8767'
ENV=dict(os.environ,DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/1000/bus',XDG_RUNTIME_DIR='/run/user/1000')
SOURCES=[ROOT/'src/fab_sync/web/v3_protocol.py',ROOT/'src/fab_sync/workshop_contract.py',Path('/home/yucblob/src/fabsync_physical_workshop/contract.py')]
EXPECTED={str(path):hashlib.sha256(path.read_bytes()).hexdigest() for path in SOURCES}


def record(status,**fields):
    value={'status':status,'updated_at':datetime.now(timezone.utc).isoformat(),'active_work_interrupted':False,**fields}
    pending=HERE/'activation.pending'
    pending.write_text(json.dumps(value,indent=2)+'\n');os.replace(pending,HERE/'activation.json')


def get(path):
    with urllib.request.urlopen(BASE+path,timeout=15) as response:return json.load(response)


def idle():
    for project in get('/api/bootstrap')['projects']:
        slug=project['slug'];state=get('/api/projects/'+slug)
        if any(j.get('status') in {'running','queued','stopping'} or j.get('execution_unsettled') for j in state.get('jobs',[])):return False
        if any(j.get('status') in {'running','queued','stopping'} for j in state.get('guide_jobs',[])):return False
        if any(state.get('work_pool',{}).get(k) for k in ('running','queued')):return False
        pool=get('/api/projects/'+slug+'/discussions').get('pool',{})
        if any(pool.get(k) for k in ('running','queued')):return False
    return True


def main():
    record('waiting_for_idle');quiet=False
    while True:
        try:
            if {str(path):hashlib.sha256(path.read_bytes()).hexdigest() for path in SOURCES}!=EXPECTED:
                record('superseded',reason='Instruction files changed after this reload was prepared.');return
            ready=idle()
            if ready and quiet and idle():break
            quiet=ready
            record('confirming_idle' if ready else 'waiting_for_idle')
        except (OSError,ValueError) as error:
            quiet=False;record('waiting_for_service',error=str(error)[:500])
        time.sleep(5)
    record('reloading')
    subprocess.run(['systemctl','--user','restart','fabsync-v3-3a81d8705803.service'],env=ENV,check=True,timeout=45)
    for attempt in range(40):
        try:get('/api/bootstrap');break
        except OSError:
            if attempt==39:raise
            time.sleep(.25)
    subprocess.run(['systemctl','--user','restart','physical-workshop.service'],env=ENV,check=True,timeout=30)
    for attempt in range(40):
        try:
            with urllib.request.urlopen('http://127.0.0.1:8778/api/state',timeout=3) as response:assert response.status==200
            break
        except OSError:
            if attempt==39:raise
            time.sleep(.25)
    record('active',source_hashes=EXPECTED)


if __name__=='__main__':
    try:main()
    except Exception as error:
        record('activation_failed',error=str(error)[:1000]);raise
