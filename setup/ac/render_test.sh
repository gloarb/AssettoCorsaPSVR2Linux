#!/bin/bash
# Starts acs.exe directly (the race described by race.ini) inside the Steam container, captures the
# game's VR mirror window, then closes the game. Lets you judge a filter or measure GPU load without
# wearing the headset. SteamVR must be running.
# usage: render_test.sh NAME [wait_s=50] [number_of_captures=2] [interval_s=5]
# Run it through:  systemd-run --user --collect --wait --pipe bash ~/vr/ac/render_test.sh NAME
# WARNING: running acs.exe outside Steam breaks Content Manager's Steam link (and closes Content
# Manager): run relaunch_ac.sh "launch options" afterwards, or CM closes after each race.
# Save/restore race.ini and video.ini around your tests.
NAME=${1:?name}; WAIT=${2:-50}; NB=${3:-2}; GAP=${4:-5}
GE_NAME=${GE_NAME:-GE-Proton11-14-x86_64}
S=$HOME/.local/share/Steam; GE=$S/compatibilitytools.d/$GE_NAME; T=$HOME/vr/ac
U=$(id -u)
export DISPLAY=:0 XAUTHORITY=$(ls /run/user/$U/.mutter-Xwaylandauth.* | head -1) XDG_RUNTIME_DIR=/run/user/$U
export STEAM_COMPAT_DATA_PATH=$S/steamapps/compatdata/244210 STEAM_COMPAT_CLIENT_INSTALL_PATH=$S
export SteamAppId=244210 SteamGameId=244210 STEAM_COMPAT_APP_ID=244210 WINE_DBGHELP_OLD_PDB=1 VRSFOV_ENABLE=1
mkdir -p $T/shots
pkill -9 -f "acs.ex[e]" 2>/dev/null
cd $S/steamapps/common/assettocorsa || exit 1
timeout -k 5 $((WAIT + NB * GAP + 60)) $S/steamapps/common/SteamLinuxRuntime_4/run -- $GE/proton run acs.exe > $T/render_test.out 2>&1 &
for i in $(seq 1 90); do python3 $T/capture_x.py --list 2>/dev/null | grep -q "'Assetto Corsa'" && break; sleep 1; done
python3 $T/capture_x.py --list 2>/dev/null | grep -q "'Assetto Corsa'" || { echo "the game window never appeared"; tail -5 $T/render_test.out; pkill -9 -f "acs.ex[e]"; exit 1; }
sleep $WAIT
for n in $(seq 1 $NB); do python3 $T/capture_x.py "Assetto Corsa" $T/shots/$NAME-$n.png 1600 2>&1 | tail -1; [ $n -lt $NB ] && sleep $GAP; done
pkill -9 -f "acs.ex[e]"; sleep 1
WINEPREFIX=$S/steamapps/compatdata/244210/pfx $GE/files/bin/wineserver -k 2>/dev/null
echo done
