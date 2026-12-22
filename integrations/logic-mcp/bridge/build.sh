#!/bin/sh
# Builds FTMIBridge.component (the Audio Unit) and FTMIBridgeDylib.dylib (the
# DYLD_INSERT_LIBRARIES variant) into ./build, both ad-hoc signed, arm64 + x86_64.
#
#   ./build.sh            build
#   ./build.sh install    build, then copy the component to ~/Library/Audio/Plug-Ins/Components
#   ./build.sh remove     delete the component from there
#   ./build.sh test       build, then run minihost's checks against the installed component
set -eu
cd "$(dirname "$0")"
SDK=$(xcrun --show-sdk-path)
BUILD=build
COMPONENT="$BUILD/FTMIBridge.component"
INSTALLED="$HOME/Library/Audio/Plug-Ins/Components/FTMIBridge.component"
COMMON="-isysroot $SDK -mmacosx-version-min=10.15 -Os -Wall -Wextra -fobjc-arc"
UNIVERSAL="-arch arm64 -arch x86_64"

rm -rf "$BUILD"
mkdir -p "$COMPONENT/Contents/MacOS"
cat > "$COMPONENT/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>CFBundleDevelopmentRegion</key><string>en</string>
	<key>CFBundleExecutable</key><string>FTMIBridge</string>
	<key>CFBundleIdentifier</key><string>io.github.scadastrangelove.ftmibridge</string>
	<key>CFBundleName</key><string>FTMIBridge</string>
	<key>CFBundlePackageType</key><string>BNDL</string>
	<key>CFBundleShortVersionString</key><string>0.0.2</string>
	<key>CFBundleVersion</key><string>2</string>
	<key>CFBundleSignature</key><string>????</string>
	<key>AudioComponents</key>
	<array>
		<dict>
			<key>type</key><string>aufx</string>
			<key>subtype</key><string>FtBr</string>
			<key>manufacturer</key><string>Ftmi</string>
			<key>name</key><string>FTMI: FTMIBridge</string>
			<key>description</key><string>FTMIBridge</string>
			<key>factoryFunction</key><string>FTMIBridgeFactory</string>
			<key>version</key><integer>2</integer>
		</dict>
	</array>
</dict>
</plist>
EOF

clang $COMMON $UNIVERSAL -fvisibility=hidden -framework Foundation -framework AppKit -framework AudioToolbox \
	-dynamiclib -o "$COMPONENT/Contents/MacOS/FTMIBridge" bridge_au.m bridge_server.m
clang $COMMON $UNIVERSAL -framework Foundation -framework AppKit \
	-dynamiclib -o "$BUILD/FTMIBridgeDylib.dylib" bridge_dylib.m bridge_server.m
clang $COMMON -framework Foundation -framework AppKit -framework AudioToolbox -o "$BUILD/minihost" minihost.m
chmod +x bridge.py
codesign -s - --force "$COMPONENT" "$BUILD/FTMIBridgeDylib.dylib" 2>/dev/null

case "${1:-}" in
	install) rm -rf "$INSTALLED"; cp -R "$COMPONENT" "$INSTALLED"; echo "installed $INSTALLED" ;;
	remove) rm -rf "$INSTALLED"; echo "removed $INSTALLED" ;;
	test) "$BUILD/minihost" ;;
esac
