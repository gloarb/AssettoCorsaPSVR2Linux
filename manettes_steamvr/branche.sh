#!/bin/bash
# Enables or disables the "driver hands": SteamVR driver for the virtual controllers + game settings.
# usage: branche.sh on|off|etat      (etat = status; run it with SteamVR and the game closed; takes effect the next time SteamVR starts)
set -e
ICI=$(cd "$(dirname "$0")" && pwd)
S=$HOME/.local/share/Steam
REG="$S/steamapps/common/SteamVR/bin/linux64/vrpathreg"
INI="$S/steamapps/compatdata/244210/pfx/drive_c/users/steamuser/Documents/Assetto Corsa/cfg/extension/vr_tweaks.ini"
DOSSIER=${PSVR2_VOLANT_DOSSIER:-$HOME/vr/mains}
# optional: if a launcher copies a graphics profile over the game settings at every start, every profile must carry the setting
# (PSVR2_PROFILS_AC = directory holding <profile>/extension/vr_tweaks.ini; ignored when it does not exist)
PROFILS=${PSVR2_PROFILS_AC:-$HOME/vr/ac/profils}
inis() { [ -f "$INI" ] && echo "$INI"; ls "$PROFILS"/*/extension/vr_tweaks.ini 2>/dev/null || true; }
partout() { inis | while IFS= read -r f; do [ "$1" = 1 ] && cp --update=none "$f" "$f.avant-manettes"; section "$1" "$f"; done; }
vrpathreg() { LD_LIBRARY_PATH="$(dirname "$REG")" "$REG" "$@"; }
regle() {   # regle true|false: mains_pilote in reglages.json
  python3 -I - "$DOSSIER/reglages.json" "$1" <<'PY'
import json, os, sys
f, v = sys.argv[1], sys.argv[2] == "true"
try: r = json.load(open(f))
except (OSError, ValueError): r = {}
r["mains_pilote"] = v
json.dump(r, open(f + ".tmp", "w"), indent=1, ensure_ascii=False); os.replace(f + ".tmp", f)
PY
}
section() { # section 1|0 file: the game's [CONTROLLERS_INTEGRATION] section (other sections are left alone)
  python3 -I - "$2" "$1" <<'PY'
import re, sys
f, on = sys.argv[1], sys.argv[2] == "1"
s = open(f).read()
s = re.sub(r"\n*\[CONTROLLERS_INTEGRATION\][^\[]*", "\n", s).rstrip("\n") + "\n"
if on:   # driver's arms animated by the controllers; no mouse pointer and no blue lines drawn by the game
    s += "\n[CONTROLLERS_INTEGRATION]\nCONTROLLERS_RIG=1\nINTERACT_WITH_UI=0\nINTERACT_WITH_MIRRORS=0\nSHOW_CONTROLLERS_POINTS=0\nSHOW_CONTROLLERS_LINE=0\n"
open(f, "w").write(s)
PY
}
case "$1" in
  on)
    [ -f "$ICI/psvr2_manettes/bin/linux64/driver_psvr2_manettes.so" ] || "$ICI/construit.sh"
    pgrep -x vrserver >/dev/null && echo "warning: SteamVR is running, the change only takes effect the next time it starts"
    cp --update=none "$HOME/.config/openvr/openvrpaths.vrpath" "$HOME/.config/openvr/openvrpaths.vrpath.avant-manettes"
    vrpathreg adddriver "$ICI/psvr2_manettes"; regle true; partout 1
    echo "driver hands: enabled" ;;
  off)
    vrpathreg removedriver "$ICI/psvr2_manettes" || true; regle false; partout 0
    rm -f /dev/shm/psvr2_manettes.txt
    echo "driver hands: disabled" ;;
  etat)
    vrpathreg show | grep -q psvr2_manettes && echo "SteamVR driver: registered" || echo "SteamVR driver: not registered"
    grep -o '"mains_pilote": *[a-z]*' "$DOSSIER/reglages.json" 2>/dev/null || echo '"mains_pilote": false'
    inis | while IFS= read -r f; do grep -q "^CONTROLLERS_RIG=1" "$f" && echo "driver arms enabled: $f" || echo "default setting: $f"; done ;;
  *) echo "usage: branche.sh on|off|etat"; exit 1 ;;
esac
