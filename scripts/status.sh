#!/usr/bin/env bash
set -euo pipefail
v3_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
v3_unit="fabsync-v3-$(printf '%s' "$v3_root" | sha256sum | cut -c1-12)"
systemctl --user status "$v3_unit" --no-pager
