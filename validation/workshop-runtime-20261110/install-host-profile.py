"""Install only the reviewed Codex AppArmor attachment; requires administrator rights."""
from pathlib import Path
import hashlib
import os
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
TARGET = Path('/etc/apparmor.d/codex-local-userns-1000')
BEFORE = (HERE / 'before-apparmor-profile').read_bytes()
AFTER = (HERE / 'codex-local-userns-1000').read_bytes()
EXPECTED = b'''# Local Codex namespace exception. Scope: this user's installed Codex binaries.
# The attachment covers release upgrades; Codex still enforces its filesystem/network sandbox.
abi <abi/4.0>,
include <tunables/global>

profile codex-local-userns-1000 "/home/yucblob/.codex/packages/standalone/releases/*-x86_64-unknown-linux-musl/bin/codex" flags=(unconfined) {
  userns,
}
'''


def atomic_write(body):
    fd, name = tempfile.mkstemp(prefix='.codex-profile-', dir=TARGET.parent)
    try:
        with os.fdopen(fd, 'wb') as output:
            output.write(body)
            output.flush()
            os.fsync(output.fileno())
        os.chmod(name, 0o644)
        os.replace(name, TARGET)
    finally:
        Path(name).unlink(missing_ok=True)


def main():
    if os.geteuid() != 0:
        raise SystemExit('Administrator authentication required: run this script with sudo.')
    assert AFTER == EXPECTED, 'The prepared profile changed; review it before continuing.'
    assert not TARGET.is_symlink(), 'Unexpected profile symlink; no change made.'
    current = TARGET.read_bytes()
    assert current in (BEFORE, AFTER), 'The host profile changed since diagnosis; no change made.'
    subprocess.run(['/usr/sbin/apparmor_parser', '--skip-kernel-load', '--skip-cache', str(HERE / 'codex-local-userns-1000')], check=True)
    if current != AFTER:
        backup = Path('/var/backups') / ('codex-local-userns-1000.' + hashlib.sha256(current).hexdigest()[:16] + '.bak')
        if backup.exists():
            assert backup.read_bytes() == current
        else:
            fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'wb') as output:
                output.write(current)
        atomic_write(AFTER)
    try:
        subprocess.run(['/usr/sbin/apparmor_parser', '--replace', '--skip-cache', str(TARGET)], check=True)
    except BaseException:
        if current != AFTER:
            atomic_write(current)
            subprocess.run(['/usr/sbin/apparmor_parser', '--replace', '--skip-cache', str(TARGET)], check=False)
        raise
    print('Loaded the Codex-specific profile for installed release versions. Global AppArmor restrictions remain enabled.')


if __name__ == '__main__':
    main()
