#!/bin/bash
# Assetto Corsa in VR (PS VR2) - starts the whole chain in the right order:
#   headset on USB (wakes the port if needed) -> Steam -> SteamVR -> audio to the headset -> Content Manager
# Started by the "Assetto Corsa VR..." desktop launchers.
#   play-ac-vr.sh                 keep the current graphics profile
#   play-ac-vr.sh 120hz           120 Hz profile (resolution 109 %)
#   play-ac-vr.sh gt7-90hz        90 Hz "GT7" profile (resolution 130 %, shadows/reflections maxed, VR2-Q4-GT7 filter)
#   play-ac-vr.sh tv1-90hz        90 Hz, "TV onboard camera" look, first version (TV_CAM_V1 filter)
#   play-ac-vr.sh tv2-90hz        same, matched to real onboard footage (TV_CAM_V2 filter, resolution 150 %)
#   play-ac-vr.sh tv2-120hz       120 Hz with the TV_CAM_V2 filter (resolution 125 %)
#   play-ac-vr.sh tv2-rain-90hz   90 Hz, TV_CAM_V2, lightened for rain with opponents (resolution 120 %)
# Profiles: ~/vr/ac/profiles/ (managed by ~/vr/ac/profile.py)

# ---------------------------------------------------------------- machine-specific values: EDIT THESE
# PCI address of the xHCI (USB) controller the PS VR2 adapter is plugged into. Only used by the fallback
# below when the root helper /usr/local/sbin/psvr2-usb-wake is not installed. See setup/README.md.
PSVR2_XHCI=${PSVR2_XHCI:-0000:XX:XX.X}
# How the GPU's HDMI/DisplayPort audio card and its sink appear in `wpctl status` (GB203 = RTX 5070 Ti).
AUDIO_CARD_MATCH=${AUDIO_CARD_MATCH:-GB203}
# Index of the card profile that routes audio to the DisplayPort output the headset is on, and the
# name fragment of the resulting sink (see `wpctl status` / `pw-dump`).
AUDIO_PROFILE_INDEX=${AUDIO_PROFILE_INDEX:-2}
AUDIO_SINK_MATCH=${AUDIO_SINK_MATCH:-HDMI 2}
# Proton build Assetto Corsa is mapped to (used to stop its wineserver).
GE_NAME=${GE_NAME:-GE-Proton11-14-x86_64}
# Optional wheel/hand tracking start script (other part of this repository). Skipped if absent.
HANDS_SCRIPT=${HANDS_SCRIPT:-$HOME/vr/mains/mains.sh}
# ----------------------------------------------------------------------------------------------------

PROFILE=${1:-}
S=$HOME/.local/share/Steam
GE=$S/compatibilitytools.d/$GE_NAME
WAKE=/usr/local/sbin/psvr2-usb-wake
export XDG_RUNTIME_DIR=/run/user/$(id -u) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus
export DISPLAY=${DISPLAY:-:0}
[ -n "${XAUTHORITY:-}" ] || export XAUTHORITY=$(ls /run/user/$(id -u)/.mutter-Xwaylandauth.* 2>/dev/null | head -1)

step()    { printf '\n\033[1;36m[%s] %s\033[0m\n' "$1" "$2"; }
ok()      { printf '  \033[1;32mOK\033[0m  %s\n' "$1"; }
warn()    { printf '  \033[1;33m!!\033[0m  %s\n' "$1"; }
headset() { lsusb | grep -q "054c:0cde"; }
finish()  { echo; read -r -n 1 -s -p "Press any key to close this window..."; echo; exit "${1:-0}"; }

echo "=== Assetto Corsa VR${PROFILE:+ - profile $PROFILE} ==="

# ------------------------------------------------------------------ 1. headset
step 1/5 "PS VR2 headset"
if ! headset; then
  echo "  Headset not seen on USB: switch it on (button under the headset), waking the USB port."
  for try in 1 2 3; do
    if [ -x "$WAKE" ] && sudo -n "$WAKE" >/dev/null 2>&1; then :
    elif [ -x "$WAKE" ]; then pkexec "$WAKE" >/dev/null 2>&1
    else pkexec "$HOME/vr/psvr2/usb-wake.sh" "$PSVR2_XHCI" >/dev/null 2>&1
    fi
    for _ in $(seq 1 10); do headset && break; sleep 1; done
    headset && break
    warn "still absent (try $try/3) - check that it is switched on and plugged in"
    sleep 5
  done
fi
if headset; then ok "headset detected"; else
  warn "Headset not found. Switch it on, then start this launcher again."
  finish 1
fi

# ------------------------------------------------------------------ 2. cleanup + Steam
step 2/5 "Steam"
# Start from a clean state: an old half-dead SteamVR/Content Manager blocks everything.
WINEPREFIX=$S/steamapps/compatdata/244210/pfx "$GE/files/bin/wineserver" -k 2>/dev/null
# Clean stop: when it shuts down, the headset driver saves its room map (sceMapDb.bin).
# Killing it during that write wipes the map (seen once: unstable tracking, player 125 m away from the car).
if pkill -INT -x vrmonitor 2>/dev/null; then
  for _ in $(seq 1 30); do pgrep -x vrserver >/dev/null || break; sleep 1; done
  sleep 1
fi
for p in vrmonitor vrserver vrcompositor; do pkill -9 -x $p 2>/dev/null; done
pkill -9 -f "vrwebhelpe[r]" 2>/dev/null; pkill -9 -f "ignition_serve[r]" 2>/dev/null
pkill -9 -f "AppId=24421[0]" 2>/dev/null
# Headset room map: at shutdown the driver sometimes writes "no map" (ffffffff) into
# sceBoundaryMeta.bin; at the next start the map is ignored and tracking drifts.
# So keep a copy of the last valid file and put it back when needed.
ZC=$S/config/playstation_vr2; ZB=$HOME/vr/psvr2/room-good
if [ -f "$ZC/sceBoundaryMeta.bin" ]; then
  if [ "$(xxd -s 8 -l 4 -p "$ZC/sceBoundaryMeta.bin")" != ffffffff ]; then
    mkdir -p "$ZB" && cp "$ZC/sceBoundaryMeta.bin" "$ZC/chaperone_info.vrchap" "$ZB/" 2>/dev/null
  elif [ -f "$ZB/sceBoundaryMeta.bin" ]; then
    cp "$ZB/sceBoundaryMeta.bin" "$ZC/sceBoundaryMeta.bin" && ok "headset room map put back"
  else
    warn "the headset lost its play area: redo it with ~/vr/psvr2/toolkit/unitysetup/PSVR2Toolkit.UnitySetup.x86_64"
  fi
fi
# Graphics profile: must be applied here, while SteamVR and Content Manager are closed.
if [ -n "$PROFILE" ]; then
  sleep 2
  if r=$(python3 -I "$HOME/vr/ac/profile.py" apply "$PROFILE" 2>&1); then ok "profile $PROFILE applied: $r"
  else warn "profile $PROFILE not applied: $r"; finish 1; fi
fi
HZ_WANTED=$(python3 -I -c "import json,os;print(json.load(open(os.path.expanduser('~/.local/share/Steam/config/steamvr.vrsettings')))['steamvr'].get('preferredRefreshRate',''))" 2>/dev/null)
# Steam sometimes exits by itself a few seconds after SteamVR is closed: give it time to do so
# before checking whether it runs; step 3 restarts it if needed.
sleep 6
start_steam() {
  echo "  starting Steam..."
  systemd-run --user --collect --quiet --unit="steam-acvr-$$-$RANDOM" \
    --setenv=DISPLAY="$DISPLAY" --setenv=XAUTHORITY="$XAUTHORITY" --setenv=WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}" \
    /usr/bin/steam -silent >/dev/null 2>&1
  for _ in $(seq 1 60); do pgrep -f "steamwebhelpe[r]" >/dev/null && break; sleep 2; done
  sleep 20
}
pgrep -x steam >/dev/null || start_steam
pgrep -x steam >/dev/null && ok "Steam running" || { warn "Steam does not start"; finish 1; }

# ------------------------------------------------------------------ 3. SteamVR
step 3/5 "SteamVR (always BEFORE Content Manager)"
CAP=$S/steamapps/common/SteamVR/bin/linux64/vrcompositor-launcher
getcap "$CAP" 2>/dev/null | grep -q cap_sys_nice || warn "cap_sys_nice capability lost (SteamVR update): sudo setcap CAP_SYS_NICE+ep $CAP"
steam steam://run/250820 >/dev/null 2>&1 &
for _ in $(seq 1 60); do
  pgrep -x vrcompositor >/dev/null && break
  if ! pgrep -x steam >/dev/null; then
    warn "Steam exited: restarting it"; start_steam; steam steam://run/250820 >/dev/null 2>&1 &
  fi
  sleep 2
done
if pgrep -x vrcompositor >/dev/null; then sleep 15; ok "SteamVR running"
  hz=$(grep -a "Updated HMD Prop_DisplayFrequency_Float" "$S/logs/vrcompositor.txt" | tail -1 | grep -oE "[0-9]+\.[0-9]+$")
  if [ -n "$hz" ] && [ -n "$HZ_WANTED" ]; then
    if [ "$(LC_ALL=C printf '%.0f' "$hz")" = "$HZ_WANTED" ]; then ok "headset at $(LC_ALL=C printf '%.0f' "$hz") Hz"
    else warn "headset at $(LC_ALL=C printf '%.0f' "$hz") Hz instead of $HZ_WANTED Hz"; fi
  fi
  # wheel and hand tracking (headset cameras): optional, never blocks the launch
  if [ -f "$HANDS_SCRIPT" ]; then
    if timeout 30 bash "$HANDS_SCRIPT" start >/dev/null 2>&1; then ok "wheel and hand tracking started"; else warn "wheel and hand tracking not started (the game works anyway)"; fi
  fi
else
  warn "SteamVR did not start (see ~/.local/share/Steam/logs/vrserver.txt)"; finish 1
fi

# ------------------------------------------------------------------ 4. audio
step 4/5 "Audio to the headset"
c=$(wpctl status | grep -E "$AUDIO_CARD_MATCH.*\[alsa\]" | grep -oE "[0-9]+\." | head -1 | tr -d .)
[ -n "$c" ] && wpctl set-profile "$c" "$AUDIO_PROFILE_INDEX"; sleep 2
id=$(wpctl status | sed -n "/Sinks:/,/Sources:/p" | grep "$AUDIO_CARD_MATCH" | grep -oE "[0-9]+\." | head -1 | tr -d .)
[ -n "$id" ] && { wpctl set-default "$id"; wpctl set-volume "$id" 0.6; }
wpctl status | sed -n "/Sinks:/,/Sources:/p" | grep "\*" | grep -q "$AUDIO_SINK_MATCH" && ok "audio output = headset" || warn "audio is NOT on the headset (fix it in the sound settings)"

# ------------------------------------------------------------------ 5. Content Manager
step 5/5 "Content Manager"
steam steam://rungameid/244210 >/dev/null 2>&1 &
for _ in $(seq 1 60); do ps -eo comm | grep -q "^AssettoCorsa" && break; sleep 3; done
if ps -eo comm | grep -q "^AssettoCorsa"; then ok "Content Manager is open - have a good race!"; sleep 6; exit 0; fi
warn "Content Manager did not open (a dialog box may be waiting on the screen)"
finish 1
