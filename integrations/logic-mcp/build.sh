#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p .build
/usr/bin/xcrun swiftc -target "$(uname -m)-apple-macosx13.0" Sources/*.swift -o .build/logic-ax.tmp
mv .build/logic-ax.tmp .build/logic-ax
/usr/bin/xcrun clang -mmacosx-version-min=13.0 -Wall -fblocks -framework CoreFoundation -framework CoreMIDI -dynamiclib MIDI.c Mackie.c -o .build/logic-midi.tmp
mv .build/logic-midi.tmp .build/logic-midi.dylib
/usr/bin/xcrun swiftc -parse-as-library -target "$(uname -m)-apple-macosx13.0" Audio/Capture.swift -o .build/logic-capture.tmp
mv .build/logic-capture.tmp .build/logic-capture
/usr/bin/xcrun swiftc -O -target "$(uname -m)-apple-macosx13.0" Audio/Sampler.swift -o .build/logic-sampler.tmp
mv .build/logic-sampler.tmp .build/logic-sampler
./remote/build.sh
