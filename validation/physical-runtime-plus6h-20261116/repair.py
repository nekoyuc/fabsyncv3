from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import sys

ROOT = Path('/home/yucblob/src/fab_sync_v3')
HERE = Path(__file__).parent
sys.path.insert(0, str(ROOT/'src'))
from fab_sync.web.workspace import Workspace, event, now

TARGETS = ['coordinator:7213e93e671d409d', 'coordinator:d5650cd7db814cb1']
workspace = Workspace(ROOT)
project = workspace.location('auto-photo-booth-9')

def reconcile(state):
    assert not any(j['status'] in ('running', 'queued', 'stopping') for j in state['jobs'])
    publisher = next(j for j in state['jobs'] if j['id']=='5fed71bbbd2c4741')
    assert publisher['status']=='complete'
    package = state['result_packages']['1709b6430c3e4ef3']
    assert package['published_by']==publisher['id']
    assert package['criteria'][0]['assessment']=='provisional'
    assert not any(c['assessment']=='verified' for c in package['criteria'])
    assert {r['target'] for r in package['criteria'][0]['references']} == {'fd1e7d3c820c4dd4@1','8dd091c8b0584592@1'}
    for criterion in package['criteria']:
        for pin in criterion.get('pinned_evidence', []):
            assert hashlib.sha256((project/pin['archived_path']).read_bytes()).hexdigest()==pin['sha256']
    assert state['coordination_disposition']['job_id']==publisher['id']
    assert state['coordination_disposition']['state']=='deferred'
    original = next(j for j in state['jobs'] if j['id']=='808afe34744e4fa4')
    assert original['status']=='failed' and not original.get('execution_unsettled')
    before = {identity:deepcopy(state['communication_alerts'][identity]) for identity in TARGETS}
    (HERE/'alerts-before.json').write_text(json.dumps(before,indent=2)+'\n')
    (HERE/'account-before.json').write_text(json.dumps(state['effort_accounts']['b40dd683929045b8'],indent=2)+'\n')
    for identity in TARGETS:
        notice=state['communication_alerts'][identity]
        assert notice['status']=='open'
        notice.update(status='resolved', resolved_at=now(), resolved_by='user-authorized-maintenance-20261116-plus6h',
                      recovery_state='reconciled',
                      resolution='Superseded by completed task 5fed71bbbd2c4741, provisional result 1709b6430c3e4ef3 and its explicit deferred disposition. Archived evidence hashes verified. Failed tasks and unverified physical properties retained.')
    event(state,'orchestrator','Stale coordination errors reconciled',
          'User-authorized maintenance verified the saved provisional wheel/cap result and deferred disposition. Resolved only the two superseded coordinator alerts; retained failed task history and physical uncertainties.')
    return {identity:deepcopy(state['communication_alerts'][identity]) for identity in TARGETS}

if sys.argv[1]=='config':
    config=Path('/home/yucblob/.config/systemd/user/fabsync-v3-3a81d8705803.service.d/60-effort-allowance.conf')
    old=config.read_text()
    assert old.count('--max-account-effort-seconds 216000')==1
    (HERE/'60-effort-allowance.before.conf').write_text(old)
    new=('# Extended by six hours at the user request on 2026-11-16; 66 hours cumulative.\n'
         '# Account allocations and consumed effort remain recorded by FabSync.\n'
         '[Service]\nExecStart=\n'
         'ExecStart=/usr/bin/python3 -u -m fabsync_v3 --codex-binary /home/yucblob/.local/bin/codex --max-account-effort-seconds 237600\n')
    config.write_text(new)
    print('Configured maximum: 237600 seconds (66 hours).')
elif sys.argv[1]=='reconcile':
    result=workspace.mutate('auto-photo-booth-9',reconcile)
    (HERE/'alerts-after.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({identity:r['status'] for identity,r in result.items()}))
