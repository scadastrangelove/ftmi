#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
./build.sh
./bridge/build.sh
.venv/bin/python -I -B Tests/offline.py
.venv/bin/python -I -B Tests/saved_project.py
.venv/bin/python -I -B Tests/pad.py
.venv/bin/python -I -B Tests/music.py
.venv/bin/python -I -B Tests/studio.py
.venv/bin/python -I -B Tests/parity.py
.venv/bin/python -I -B Tests/inproc.py
.venv/bin/python -I -B Tests/dialogs.py
.venv/bin/python -I -B Tests/netremote.py
.venv/bin/python -I -B Tests/netdesk.py
.venv/bin/python -I -B Tests/operations.py
/usr/bin/xcrun clang -mmacosx-version-min=13.0 -fblocks -DSELFTEST MIDI.c -framework CoreFoundation -framework CoreMIDI -o .build/midi-test
.build/midi-test
echo "CoreMIDI private loopback OK"
/usr/bin/xcrun clang -mmacosx-version-min=13.0 -fblocks -DSELFTEST Mackie.c -framework CoreFoundation -framework CoreMIDI -o .build/mcu-test
.build/mcu-test
echo "MCU private loopback OK"
node Tests/scripter.cjs
if [[ "${1:-}" == "--live" ]]; then
    .venv/bin/python -I -B Tests/live.py
else
    .venv/bin/python -I -B Tests/live.py --offline
fi
