#!/bin/sh
# Builds the MultipeerConnectivity probe (light: one source file, system frameworks only).
cd "$(dirname "$0")" && mkdir -p build && clang -fobjc-arc -Wall -framework Foundation -framework MultipeerConnectivity -lz -o build/mcprobe mcprobe.m && echo "built build/mcprobe"
