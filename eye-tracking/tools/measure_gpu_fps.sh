#!/bin/bash
# GPU load AND frame rate for a list of foveation settings, in one driverless race.
#
# usage: measure_gpu_fps.sh MSAA "case1" "case2" ...
#        case = "enabled eye_tracking inner_radius outer_radius middle_rate outer_rate name"
# example:
#   measure_gpu_fps.sh 4 "0 0 0.45 0.95 2x2 2x2 no-foveation" "1 0 0.45 0.95 2x2 2x2 fixed-0.45" \
#                        "1 1 0.20 0.45 2x1 2x2 gaze-0.20-0.45" "1 1 0.15 0.35 2x1 2x2 gaze-0.15-0.35"
#
# Every ~17 s the zones are changed (vrsfov hot-reloads its settings) and 20 samples (10 s) of GPU
# utilisation, power and frames per second are averaged. GPU utilisation alone is misleading: when the
# game misses the refresh rate it drops to half rate and utilisation FALLS, so the frame rate is always
# printed next to it. Frames per second come from the in-game Lua app of this repository, which writes
# "ips" (frames per second) to /dev/shm/psvr2_app.json.
#
# Requirements: NVIDIA GPU (nvidia-smi), SteamVR running, the settings file must already contain the
# keys enabled, eye_tracking, inner_radius, outer_radius, middle_rate and outer_rate (they are edited
# in place with sed). With eye_tracking = 0 the layer uses fixed_inner_radius / fixed_outer_radius.
# video.ini and settings.ini are saved first and restored at the end.
export XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
export DBUS_SESSION_BUS_ADDRESS=${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}
export DISPLAY=${DISPLAY:-:0}
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
RACE=${RACE_SCRIPT:-$HERE/driverless_race.sh}
S=${STEAM_DIR:-$HOME/.local/share/Steam}
V="$S/steamapps/compatdata/244210/pfx/drive_c/users/steamuser/Documents/Assetto Corsa/cfg/video.ini"
F=${XDG_CONFIG_HOME:-$HOME/.config}/vrsfov/settings.ini
LOG=${XDG_STATE_HOME:-$HOME/.local/state}/vrsfov/vrsfov.log
[ $# -ge 2 ] || { sed -n '2,8p' "$0"; exit 2; }
SAVE=$(mktemp -d); cp "$F" "$SAVE/settings.ini"; cp "$V" "$SAVE/video.ini"
MSAA=$1; shift
sed -i "s/^AASAMPLES=.*/AASAMPLES=$MSAA/" "$V"
apply() { sed -i "s/^enabled = .*/enabled = $1/; s/^eye_tracking = .*/eye_tracking = $2/; s/^inner_radius = [0-9.]*/inner_radius = $3/; s/^outer_radius = [0-9.]*/outer_radius = $4/; s/^middle_rate = [0-9x]*/middle_rate = $5/; s/^outer_rate = [0-9x]*/outer_rate = $6/" "$F"; }
N=$#; DURATION=$((50 + N * 17 + 10))
systemctl --user reset-failed gpu-test 2>/dev/null
systemd-run --user --collect --unit=gpu-test --quiet bash "$RACE" "$DURATION"
sleep 50
echo "MSAA $MSAA  $(grep -E 'supersampleScale|preferredRefreshRate' "$S/config/steamvr.vrsettings" | tr -d ' \n')"
for c in "$@"; do
  set -- $c; apply "$1" "$2" "$3" "$4" "$5" "$6"; sleep 6
  for k in $(seq 1 20); do echo "$(nvidia-smi --query-gpu=utilization.gpu,power.draw --format=csv,noheader,nounits),$(grep -o '"ips":[0-9]*' /dev/shm/psvr2_app.json | cut -d: -f2)"; sleep 0.5; done | awk -F, -v n="$7" '{u+=$1; p+=$2; f+=$3; if(min==""||$3<min)min=$3; k++} END{printf "%-22s GPU %3.0f %%  %3.0f W  %5.1f frames/s (min %d)\n", n, u/k, p/k, f/k, min}'
done
grep -v classify "$LOG" | grep -E "ACTIVE|clamp|not supported|unsupported|recommended" | tail -3 | cut -c1-260
cp "$SAVE/settings.ini" "$F"; cp "$SAVE/video.ini" "$V"; rm -rf "$SAVE"
for i in $(seq 1 40); do systemctl --user is-active gpu-test >/dev/null || break; sleep 2; done; sleep 3
echo done
