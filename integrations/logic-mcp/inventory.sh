#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
exec "$PWD/.venv/bin/python" -I -B "$PWD/inventory.py" "$@"
