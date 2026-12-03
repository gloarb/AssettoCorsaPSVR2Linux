#!/bin/bash
# Starts acs.exe directly (the race described by the last race.ini) inside the Steam Linux
# Runtime container with the vrsfov layer enabled, lets it run, then closes it.
# Nobody needs to wear the headset or drive, which gives a fixed scene for GPU measurements. SteamVR must already be running.
#
# usage: driverless_race.sh [duration_s=120]
#
# Run it through `systemd-run --user --collect` (measure_gpu_fps.sh does) so it survives the
# terminal. Starting acs.exe outside Steam while Content Manager is open breaks Content
# Manager's Steam link: restart it afterwards (steam steam://rungameid/244210).
# The race reuses the last race.ini, including its weather.
#
# Derived from the script used for the published measurements, which also took screenshots of
# the game window and waited for that window; this version waits for the acs.exe process.
DURATION=${1:-120}
S=${STEAM_DIR:-$HOME/.local/share/Steam}
PROTON_DIR=${PROTON_DIR:-$S/compatibilitytools.d/GE-Proton11-14-x86_64}
OUT=${RACE_LOG:-${XDG_STATE_HOME:-$HOME/.local/state}/vrsfov/driverless_race.out}
export XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
export DISPLAY=${DISPLAY:-:0}
[ -n "${XAUTHORITY:-}" ] || export XAUTHORITY=$(ls "$XDG_RUNTIME_DIR"/.mutter-Xwaylandauth.* 2>/dev/null | head -1)
export STEAM_COMPAT_DATA_PATH=$S/steamapps/compatdata/244210 STEAM_COMPAT_CLIENT_INSTALL_PATH=$S
export SteamAppId=244210 SteamGameId=244210 STEAM_COMPAT_APP_ID=244210 WINE_DBGHELP_OLD_PDB=1 VRSFOV_ENABLE=1
mkdir -p "$(dirname "$OUT")"
pkill -9 -f "acs.ex[e]" 2>/dev/null
cd "$S/steamapps/common/assettocorsa" || exit 1
timeout -k 5 $((DURATION + 150)) "$S/steamapps/common/SteamLinuxRuntime_4/run" -- "$PROTON_DIR/proton" run acs.exe > "$OUT" 2>&1 &
for _ in $(seq 1 90); do pgrep -f "acs.ex[e]" >/dev/null && break; sleep 1; done
pgrep -f "acs.ex[e]" >/dev/null || { echo "the game never started"; tail -5 "$OUT"; exit 1; }
sleep "$DURATION"
pkill -9 -f "acs.ex[e]"; sleep 1
WINEPREFIX=$S/steamapps/compatdata/244210/pfx "$PROTON_DIR/files/bin/wineserver" -k 2>/dev/null
echo done
