#!/usr/bin/env bash
# Installs (or updates) the steering wheel alignment and the hand display for Assetto Corsa VR (PS VR2, Linux).
#   ./installe.sh              installs into ~/vr/mains and into the game folder
#   ./installe.sh --check      changes nothing, only reports what is missing     (alias: --verifie)
#   ./installe.sh --uninstall                                                    (alias: --desinstalle)
# Does not build the hand tracker (Mercury): see the README, hand tracking section.
set -u
ICI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DOSSIER="${PSVR2_VOLANT_DOSSIER:-$HOME/vr/mains}"
MODE="${1:-}"
manque=0
dit() { printf '%-28s %s\n' "$1" "$2"; }

# Assetto Corsa folder: every known Steam library
jeu=""
for vdf in "$HOME/.local/share/Steam/steamapps/libraryfolders.vdf" "$HOME/.steam/steam/steamapps/libraryfolders.vdf"; do
    [ -f "$vdf" ] || continue
    while IFS= read -r bib; do
        [ -d "$bib/steamapps/common/assettocorsa" ] && jeu="$bib/steamapps/common/assettocorsa" && break 2
    done < <(grep '"path"' "$vdf" | sed 's/.*"path"[[:space:]]*"\(.*\)"/\1/')
done
[ -n "$jeu" ] && dit "Assetto Corsa" "$jeu" || { dit "Assetto Corsa" "NOT FOUND in the Steam libraries"; manque=1; }
[ -n "$jeu" ] && { [ -d "$jeu/extension" ] && dit "Custom Shaders Patch" "present" || { dit "Custom Shaders Patch" "MISSING (install it with Content Manager)"; manque=1; }; }
command -v python3 >/dev/null && dit "Python" "$(python3 --version 2>&1)" || { dit "Python" "MISSING"; manque=1; }
[ -e /dev/shm/ignition_bq__lighthouse_camera_raw_frames_shm ] && dit "Headset cameras" "stream present" || dit "Headset cameras" "no stream (normal if SteamVR is stopped or the camera is disabled)"
[ -x "$DOSSIER/monado/build/psvr2_mains/psvr2_mains" ] && dit "Hand tracking" "built" || dit "Hand tracking" "not built: wheel alignment will work, the hand display will not"
[ -d "$DOSSIER/lib/openvr" ] && dit "OpenVR library" "present" || dit "OpenVR library" "missing: will be installed"

if [ "$MODE" = --check ] || [ "$MODE" = --verifie ]; then [ $manque = 0 ] && echo "Everything required is there." || echo "Required items are missing (see above)."; exit $manque; fi

if [ "$MODE" = --uninstall ] || [ "$MODE" = --desinstalle ]; then
    [ -x "$DOSSIER/mains.sh" ] && "$DOSSIER/mains.sh" stop
    [ -n "$jeu" ] && rm -rf "$jeu/apps/lua/PSVR2Mains"
    rm -rf "$DOSSIER/volant-depot" "$DOSSIER/venv"
    echo "Uninstalled. Kept: $DOSSIER/volant.json, reglages.json and the built hand tracker."
    exit 0
fi

[ $manque = 0 ] || { echo "Installation stopped: fix what is missing first."; exit 1; }
mkdir -p "$DOSSIER/volant-depot" "$DOSSIER/lib"
cp -r "$ICI/volant" "$ICI/pyproject.toml" "$ICI/etiquette-volant.pdf" "$DOSSIER/volant-depot/" || exit 1
[ -f "$DOSSIER/mains.sh" ] && cp "$DOSSIER/mains.sh" "$DOSSIER/mains.sh.precedent"
cp "$ICI/mains.sh" "$DOSSIER/mains.sh" && chmod +x "$DOSSIER/mains.sh"
cp "$ICI"/outils/tenir_flux.py "$ICI"/outils/camera_onoff.sh "$DOSSIER/" && chmod +x "$DOSSIER/camera_onoff.sh"
if [ ! -x "$DOSSIER/venv/bin/python" ]; then python3 -m venv "$DOSSIER/venv" || exit 1; fi
"$DOSSIER/venv/bin/pip" install -q numpy opencv-python-headless pillow || exit 1
[ -d "$DOSSIER/lib/openvr" ] || "$DOSSIER/venv/bin/pip" install -q --target "$DOSSIER/lib" openvr || exit 1
mkdir -p "$jeu/apps/lua/PSVR2Mains" && cp "$ICI"/lua/PSVR2Mains/* "$jeu/apps/lua/PSVR2Mains/" || exit 1
echo
echo "Installed. Next steps (details in docs/03-wheel-alignment.md):"
echo "  1. print $DOSSIER/volant-depot/etiquette-volant.pdf and stick one label on the centre of the wheel"
echo "  2. choose the wheel:     cd $DOSSIER/volant-depot && $DOSSIER/venv/bin/python -m volant.choisis_volant"
echo "  3. measure the wheel:    cd $DOSSIER/volant-depot && $DOSSIER/venv/bin/python -m volant.mesure_volant 30"
echo "  4. start tracking:       $DOSSIER/mains.sh start     (after SteamVR)"
echo "  5. in the game, enable the \"PSVR2 Mains\" app in the app bar"
