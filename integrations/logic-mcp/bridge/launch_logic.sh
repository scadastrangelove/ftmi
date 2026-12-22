#!/bin/sh
# Starts Logic Pro X 10.6.2 with the bridge loaded into Logic's own process (DYLD_INSERT_LIBRARIES). Nothing in the
# application is changed: started the usual way, Logic runs without the bridge.
# Afterwards logic_bridge, or `bridge.py ping`, must answer with process "Logic Pro X".
cd "$(dirname "$0")" || exit 1
app="${FTMI_LOGIC_APP:-/Applications/Logic Pro X.app}"
version=$(defaults read "$app/Contents/Info" CFBundleShortVersionString 2>/dev/null)
if [ "$version" != "10.6.2" ]; then
	echo "The bridge is for Logic Pro X 10.6.2; $app is ${version:-not there}. Use the network tools instead (NETWORK.md)." >&2
	exit 1
fi
if [ ! -f build/FTMIBridgeDylib.dylib ]; then echo "Run bridge/build.sh first." >&2; exit 1; fi
# A second instance would fight the first over the audio device and the project.
if pgrep -x "Logic Pro X" >/dev/null; then echo "Logic is running. Save and quit it first." >&2; exit 1; fi
DYLD_INSERT_LIBRARIES="$PWD/build/FTMIBridgeDylib.dylib" "$app/Contents/MacOS/Logic Pro X" >/dev/null 2>&1 &
echo "Logic launched with the bridge preloaded (pid $!)"
