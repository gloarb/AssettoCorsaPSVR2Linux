#!/bin/bash
# Restores a config saved by save_config.sh, then relaunches the VR chain.  Usage: restore_config.sh NAME
# Run it through: systemd-run --user --collect --unit=restore-ac --wait --pipe bash ~/vr/ac/restore_config.sh NAME
GE_NAME=${GE_NAME:-GE-Proton11-14-x86_64}
S=$HOME/.local/share/Steam; P=$S/steamapps/compatdata/244210/pfx/drive_c/users/steamuser
B=$HOME/vr/ac/configs/$1; [ -d "$B/cfg" ] || { echo "unknown config: $1"; ls $HOME/vr/ac/configs; exit 1; }
pgrep -f "acs.ex[e]" >/dev/null && { echo "the game is running: leave the race first"; exit 1; }
export XDG_RUNTIME_DIR=/run/user/$(id -u) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus
# close everything (Content Manager and SteamVR rewrite their files when they quit)
WINEPREFIX=$S/steamapps/compatdata/244210/pfx $S/compatibilitytools.d/$GE_NAME/files/bin/wineserver -k 2>/dev/null; sleep 4
pkill -INT -x vrmonitor; sleep 6
for p in vrmonitor vrserver vrcompositor; do pkill -9 -x $p; done; pkill -9 -f "vrwebhelpe[r]"; pkill -9 -f "ignition_serve[r]"; sleep 2
rsync -a --delete "$B/cfg/" "$P/Documents/Assetto Corsa/cfg/"
cp -a "$B/steamvr.vrsettings" $S/config/steamvr.vrsettings
cp -a "$B/vrsfov-settings.ini" $HOME/.config/vrsfov/settings.ini
CM="$P/AppData/Local/AcTools Content Manager"
for f in Values.data Presets; do [ -e "$B/cm/$f" ] && rsync -a --delete "$B/cm/$f" "$CM/"; done
echo "config \"$1\" restored"
exec bash $HOME/vr/relaunch_ac.sh "$(cat "$B/launch-options.txt")"
