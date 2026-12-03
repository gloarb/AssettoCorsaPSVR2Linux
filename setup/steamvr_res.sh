#!/bin/bash
# Closes AC/Content Manager + SteamVR, sets a manual SteamVR resolution (instead of the automatic one,
# which picked 144 % here), then restarts SteamVR, the headset audio and Content Manager.
# Usage: steamvr_res.sh [per-app resolution scale in %, default 109]
# Run it through:  systemd-run --user --collect --wait --pipe bash ~/vr/steamvr_res.sh

# ---------------------------------------------------------------- machine-specific values (see play-ac-vr.sh)
AUDIO_CARD_MATCH=${AUDIO_CARD_MATCH:-GB203}
AUDIO_PROFILE_INDEX=${AUDIO_PROFILE_INDEX:-2}
GE_NAME=${GE_NAME:-GE-Proton11-14-x86_64}
# -------------------------------------------------------------------------------------------------------------
SCALE=${1:-109}
S=$HOME/.local/share/Steam; V=$S/config/steamvr.vrsettings
U=$(id -u)
export XDG_RUNTIME_DIR=/run/user/$U DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$U/bus DISPLAY=:0
export XAUTHORITY=$(ls /run/user/$U/.mutter-Xwaylandauth.* | head -1)
WINEPREFIX=$S/steamapps/compatdata/244210/pfx $S/compatibilitytools.d/$GE_NAME/files/bin/wineserver -k 2>/dev/null; sleep 4
pkill -INT -x vrmonitor; sleep 8
for p in vrmonitor vrserver vrcompositor; do pkill -9 -x $p; done; pkill -9 -f "vrwebhelpe[r]"; pkill -9 -f "ignition_serve[r]"; sleep 3
cp $V $V.before-resolution
jq --argjson scale "$SCALE" '.steamvr.supersampleManualOverride=true | .steamvr.supersampleScale=1.0 | .steamvr.allowSupersampleFiltering=false | .steamvr.motionSmoothing=false | .["steam.app.244210"].resolutionScale=$scale' $V > $V.tmp && mv $V.tmp $V
steam steam://run/250820 >/dev/null 2>&1 &
for i in $(seq 1 50); do pgrep -x vrcompositor >/dev/null && break; sleep 2; done; sleep 20
pgrep -x vrcompositor >/dev/null && echo steamvr-ok || echo STEAMVR-ABSENT
c=$(wpctl status | grep -E "$AUDIO_CARD_MATCH.*\[alsa\]" | grep -oE "[0-9]+\." | head -1 | tr -d .); wpctl set-profile $c $AUDIO_PROFILE_INDEX; sleep 2
id=$(wpctl status | sed -n "/Sinks:/,/Sources:/p" | grep "$AUDIO_CARD_MATCH" | grep -oE "[0-9]+\." | head -1 | tr -d .); wpctl set-default $id; wpctl set-volume $id 0.6
steam steam://rungameid/244210 >/dev/null 2>&1 &
for i in $(seq 1 60); do ps -eo comm | grep -q "^AssettoCorsa" && break; sleep 4; done
ps -eo comm | grep -c "^AssettoCorsa"
jq -c '.steamvr | {supersampleManualOverride,supersampleScale}, .["steam.app.244210"]' $V
