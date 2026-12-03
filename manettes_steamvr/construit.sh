#!/bin/bash
# Builds the SteamVR driver for the virtual controllers. usage: construit.sh [directory of the OpenVR headers]
set -e
ICI=$(cd "$(dirname "$0")" && pwd)
ENTETES=${1:-$HOME/vr/mains/monado/src/external/openvr_includes}
[ -f "$ENTETES/openvr_driver.h" ] || { echo "openvr_driver.h not found in $ENTETES"; exit 1; }
mkdir -p "$ICI/psvr2_manettes/bin/linux64"
cp "$ICI/driver.vrdrivermanifest" "$ICI/psvr2_manettes/"
g++ -std=c++17 -O2 -Wall -fPIC -shared -fvisibility=hidden -I"$ENTETES" "$ICI/pilote.cpp" -o "$ICI/psvr2_manettes/bin/linux64/driver_psvr2_manettes.so" -lpthread
echo "driver built: $ICI/psvr2_manettes"
