#!/bin/bash
# Saves the Assetto Corsa VR settings under a name (a frozen snapshot, independent of the profiles).
# Usage: save_config.sh NAME ["description"]
set -e
[ -n "$1" ] || { echo "usage: $0 NAME [description]"; exit 1; }
S=$HOME/.local/share/Steam; P=$S/steamapps/compatdata/244210/pfx/drive_c/users/steamuser
# Steam account directory under userdata/ (a number). Auto-detected when there is only one account.
STEAM_USER_ID=${STEAM_USER_ID:-$(ls "$S/userdata" 2>/dev/null | grep -E '^[0-9]+$' | grep -vx 0 | head -1)}
B=$HOME/vr/ac/configs/$1; mkdir -p "$B"
rsync -a --delete "$P/Documents/Assetto Corsa/cfg/" "$B/cfg/"
cp -a $S/config/steamvr.vrsettings "$B/"
cp -a $HOME/.config/vrsfov/settings.ini "$B/vrsfov-settings.ini"
CM="$P/AppData/Local/AcTools Content Manager"
mkdir -p "$B/cm"; for f in Values.data Presets; do [ -e "$CM/$f" ] && rsync -a --delete "$CM/$f" "$B/cm/"; done
grep -o '"LaunchOptions"[^\n]*DBGHELP[^"]*"' $S/userdata/$STEAM_USER_ID/config/localconfig.vdf | head -1 | sed 's/^"LaunchOptions"[[:space:]]*"//; s/"$//' > "$B/launch-options.txt"
grep -A2 '"244210"' $S/config/config.vdf | grep -o 'GE-Proton[^"]*' | head -1 > "$B/proton.txt"
{ echo "Config \"$1\" saved on $(date '+%F %T')"; [ -n "$2" ] && echo "$2"; echo "Restore: ~/vr/ac/restore_config.sh $1 (everything must be closed; the script relaunches the chain)"; } > "$B/README.txt"
du -sh "$B" | cut -f1; cat "$B/launch-options.txt" "$B/proton.txt"
