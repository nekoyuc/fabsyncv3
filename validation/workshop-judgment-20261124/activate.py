"""One-time idle activation of updated FabSync Workshop instructions."""
import hashlib
import json
from pathlib import Path
import subprocess
import time
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
BASE = 'http://127.0.0.1:8767'
UNIT = 'fabsync-v3-3a81d8705803.service'
EXPECTED = json.loads((HERE / 'expected.json').read_text())


def get(path):
    with urlopen(BASE + path, timeout=10) as response:
        return json.load(response)


def idle():
    for project in get('/api/bootstrap')['projects']:
        path = '/api/projects/' + project['slug']
        state = get(path)
        channels = [state['project_status'], state['channel_status']['guide'], get(path + '/discussions')['pool']]
        if any(channel.get(key) for channel in channels for key in ('running', 'queued', 'stopping')):
            return False
        if any(job.get('execution_unsettled') and job['status'] in {'running','stopping'} for job in state['jobs']):
            return False
    return True


def matching_sources():
    return all(hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
               for path, digest in EXPECTED.items())


def main():
    print('Waiting for FabSync to be idle.', flush=True)
    deadline = time.monotonic() + 7200
    while time.monotonic() < deadline and matching_sources():
        try:
            if idle():
                time.sleep(5)
                if matching_sources() and idle():
                    break
        except OSError:
            pass
        time.sleep(10)
    else:
        raise SystemExit('Idle activation expired or instruction files changed.')
    subprocess.run(['systemctl','--user','restart',UNIT], check=True, timeout=45)
    for _ in range(20):
        try:
            get('/api/bootstrap')
            print('FabSync Workshop instructions active.', flush=True)
            return
        except OSError:
            time.sleep(1)
    raise SystemExit('FabSync did not answer the health check after restart.')


if __name__ == '__main__':
    main()
