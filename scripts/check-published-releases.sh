#!/usr/bin/env bash
# Read-only verification of actual official-action release bytes and sidecar.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
exec python3 scripts/check-published-releases.py "$@"
