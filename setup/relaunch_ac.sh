#!/bin/bash
# Clean relaunch of the AC VR chain: closes everything, (optionally) changes the Steam launch options,
# then Steam -> SteamVR -> audio -> Content Manager.
# Usage: relaunch_ac.sh ["launch options"]   (no argument: launch options are left alone, Steam is not restarted)
# Run it through:  systemd-run --user --collect --wait --pipe bash ~/vr/relaunch_ac.sh ["launch options"]
# (its pkill commands would kill an ssh session it is started from directly).
# When Steam is closed, always pass the launch options: otherwise Steam starts inside the transient
# unit and dies with it.
# Note: unlike play-ac-vr.sh, this script only waits 6 s after asking SteamVR to stop.

# ---------------------------------------------------------------- machine-specific values (see play-ac-vr.sh)
AUDIO_CARD_MATCH=${AUDIO_CARD_MATCH:-GB203}
AUDIO_PROFILE_INDEX=${AUDIO_PROFILE_INDEX:-2}
AUDIO_SINK_MATCH=${AUDIO_SINK_MATCH:-HDMI 2}
GE_NAME=${GE_NAME:-GE-Proton11-14-x86_64}
S=$HOME/.local/share/Steam
# Steam account directory under userdata/ (a number). Auto-detected when there is only one account.
STEAM_USER_ID=${STEAM_USER_ID:-$(ls "$S/userdata" 2>/dev/null | grep -E '^[0-9]+$' | grep -vx 0 | head -1)}
# -------------------------------------------------------------------------------------------------------------
U=$(id -u)
export XDG_RUNTIME_DIR=/run/user/$U DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$U/bus DISPLAY=:0
export XAUTHORITY=$(ls /run/user/$U/.mutter-Xwaylandauth.* | head -1)
lsusb | grep -q "054c:0cde" || echo "WARNING: PS VR2 headset absent on USB (switch it on, then sudo ~/vr/psvr2/usb-wake.sh <xhci-pci-address>)"
WINEPREFIX=$S/steamapps/compatdata/244210/pfx $S/compatibilitytools.d/$GE_NAME/files/bin/wineserver -k 2>/dev/null; sleep 4
pkill -INT -x vrmonitor; sleep 6
for p in vrmonitor vrserver vrcompositor; do pkill -9 -x $p; done; pkill -9 -f "vrwebhelpe[r]"; pkill -9 -f "ignition_serve[r]"
if [ $# -ge 1 ]; then
  steam -shutdown >/dev/null 2>&1; for i in $(seq 1 30); do pgrep -x steam >/dev/null || break; sleep 2; done
  pgrep -x steam >/dev/null && { pkill -9 -x steam; sleep 3; }
  pkill -9 -f "AppId=24421[0]"; sleep 2
  python3 -I $HOME/vr/ac/set_ge.py $S/config/config.vdf $S/userdata/$STEAM_USER_ID/config/localconfig.vdf $GE_NAME "$1"
  systemd-run --user --collect --unit=steam-desktop-r$$ --setenv=DISPLAY=:0 --setenv=XAUTHORITY=$XAUTHORITY --setenv=WAYLAND_DISPLAY=wayland-0 /usr/bin/steam >/dev/null 2>&1
  for i in $(seq 1 60); do pgrep -f "steamwebhelpe[r]" >/dev/null && break; sleep 2; done; sleep 25
fi
steam steam://run/250820 >/dev/null 2>&1 &
for i in $(seq 1 50); do pgrep -x vrcompositor >/dev/null && break; sleep 2; done; sleep 20
pgrep -x vrcompositor >/dev/null && echo "steamvr: ok" || echo "steamvr: ABSENT"
c=$(wpctl status | grep -E "$AUDIO_CARD_MATCH.*\[alsa\]" | grep -oE "[0-9]+\." | head -1 | tr -d .); wpctl set-profile $c $AUDIO_PROFILE_INDEX; sleep 2
id=$(wpctl status | sed -n "/Sinks:/,/Sources:/p" | grep "$AUDIO_CARD_MATCH" | grep -oE "[0-9]+\." | head -1 | tr -d .); wpctl set-default $id; wpctl set-volume $id 0.6
wpctl status | sed -n "/Sinks:/,/Sources:/p" | grep "\*" | grep -q "$AUDIO_SINK_MATCH" && echo "audio: headset" || echo "audio: NOT on the headset"
steam steam://rungameid/244210 >/dev/null 2>&1 &
for i in $(seq 1 60); do ps -eo comm | grep -q "^AssettoCorsa" && break; sleep 4; done
ps -eo comm | grep -q "^AssettoCorsa" && echo "content manager: ok" || echo "content manager: ABSENT"
grep -o '"LaunchOptions"[^\n]*DBGHELP[^"]*"' $S/userdata/$STEAM_USER_ID/config/localconfig.vdf | head -1
