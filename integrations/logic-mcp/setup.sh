#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then
    python3.12 -m venv .venv
fi
.venv/bin/python -m pip --disable-pip-version-check install --only-binary=:all: -r requirements.lock
./build.sh
