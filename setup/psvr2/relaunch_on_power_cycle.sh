#!/bin/bash
# Waits for the headset to come back on USB (2 h at most), then relaunches the whole VR chain and
# announces it with a spoken message. Start it, then power-cycle the headset.
# Usage: relaunch_on_power_cycle.sh [profile, default tv2-120hz]
# The headset's USB port usually needs waking after a power cycle: play-ac-vr.sh does it only if the
# headset is absent when it starts, so wake the port yourself here if the headset never shows up.
PROFILE=${1:-tv2-120hz}
export XDG_RUNTIME_DIR=/run/user/$(id -u) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus
for _ in $(seq 1 3600); do lsusb | grep -q 054c:0cde && break; sleep 2; done
lsusb | grep -q 054c:0cde || exit 1
sleep 8
ptyxis --new-window --title "Assetto Corsa VR $PROFILE" -- bash $HOME/vr/play-ac-vr.sh "$PROFILE" &
sleep 20; for _ in $(seq 1 60); do pgrep -x vrcompositor >/dev/null && break; sleep 2; done
for _ in $(seq 1 40); do ps -eo comm | grep -q "^AssettoCorsa" && break; sleep 3; done; sleep 8
systemctl --user start vrsfov-gaze
spd-say -l en -w "Everything is running again. Put the headset on."
wait
