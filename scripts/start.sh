#!/usr/bin/env bash
set -euo pipefail
v3_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
v3_unit="fabsync-v3-$(printf '%s' "$v3_root" | sha256sum | cut -c1-12)"
if ! systemctl --user show-environment >/dev/null 2>&1; then
  cd "$v3_root"
  export PYTHONPATH="$v3_root/src"
  exec python3 -u -m fabsync_v3 "$@"
fi
if systemctl --user is-active --quiet "$v3_unit"; then
  printf 'FabSync v3 is already running at http://127.0.0.1:8767\n'
  exit 0
fi
systemd-run --user --unit="$v3_unit" --collect --description='FabSync v3 · Stage 1' \
  --property="WorkingDirectory=$v3_root" --property=Restart=on-failure --property=RestartSec=3 \
  --property=KillSignal=SIGINT --property=KillMode=mixed --property=TimeoutStopSec=30 \
  --setenv="PYTHONPATH=$v3_root/src" --setenv="PATH=$PATH" \
  "$(command -v python3)" -u -m fabsync_v3 "$@"
printf 'FabSync v3: http://127.0.0.1:8767\nUnit: %s\n' "$v3_unit"
