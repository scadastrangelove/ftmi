#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python || ! -x .build/logic-ax || ! -x .build/logic-capture || ! -f .build/logic-midi.dylib ]]; then
    printf 'FTMI needs a local build. Run "%s/setup.sh" on this Mac, then reconnect.\n' "$PWD" >&2
    exit 1
fi
exec "$PWD/.venv/bin/python" -I -B "$PWD/server.py"
