#!/bin/bash
# usage: camera_onoff.sh on|off  - enables/disables the SteamVR camera (restarts SteamVR)
# The four variables below only matter when the script is run from outside the desktop session (ssh, systemd):
# Steam needs the session bus and the X authority file of the running desktop (the last one is for GNOME on Wayland).
export XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
export DBUS_SESSION_BUS_ADDRESS=${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}
export DISPLAY=${DISPLAY:-:0}
if [ -z "${XAUTHORITY:-}" ]; then x=$(ls "$XDG_RUNTIME_DIR"/.mutter-Xwaylandauth.* 2>/dev/null | head -1); [ -n "$x" ] && export XAUTHORITY=$x; fi
case "${1:-}" in on|off) ;; *) echo "usage: camera_onoff.sh on|off"; exit 1 ;; esac
pgrep -f "acs.ex[e]" >/dev/null && { echo "a race is running"; exit 1; }
# stop SteamVR completely (the patterns are written so that pkill -f does not match this script itself)
pkill -INT -x vrmonitor; sleep 6; for p in vrmonitor vrserver vrcompositor; do pkill -9 -x $p; done; pkill -9 -f "SteamVR/bin/linux64/vrserve[r]"; pkill -9 -f "AppId=25082[0]"; pkill -9 -f "vrwebhelpe[r]"; pkill -9 -f "ignition_serve[r]"; sleep 2
python3 -I - "$1" <<'PY'
import json, os, sys
p = os.path.expanduser("~/.local/share/Steam/config/steamvr.vrsettings"); j = json.load(open(p))
if sys.argv[1] == "on": j.setdefault("camera", {})["enableCamera"] = True
else:
    j.get("camera", {}).pop("enableCamera", None)
    if not j.get("camera"): j.pop("camera", None)
json.dump(j, open(p, "w"), indent=3); print("camera:", j.get("camera", "disabled"))
PY
steam steam://run/250820 >/dev/null 2>&1 &
for i in $(seq 1 50); do pgrep -x vrcompositor >/dev/null && break; sleep 2; done; sleep 15
echo "vrcompositor: $(pgrep -c -x vrcompositor)"
