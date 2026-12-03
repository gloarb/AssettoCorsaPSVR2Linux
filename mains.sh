#!/bin/bash
# Starts (or stops) the continuous PS VR2 tracking services:
#   psvr2-flux   keeps the headset camera stream open
#   psvr2-mains  hand tracking (Mercury) -> /dev/shm/psvr2_mains.json
#   psvr2-piece  headset pose + wheel measurement -> /dev/shm/psvr2_piece.json (python -m volant.publie)
# usage: mains.sh start|stop|status
M=${PSVR2_VOLANT_DOSSIER:-$HOME/vr/mains}
case "$1" in
  start)
    grep -q '"enableCamera" *: *true' $HOME/.local/share/Steam/config/steamvr.vrsettings || { echo "SteamVR camera disabled: run camera_onoff.sh on first"; exit 1; }
    pgrep -x vrcompositor >/dev/null || { echo "SteamVR is not running"; exit 1; }
    systemctl --user stop psvr2-flux psvr2-mains psvr2-piece 2>/dev/null
    systemd-run --user --unit=psvr2-flux --collect --setenv=PSVR2_VOLANT_DOSSIER=$M python3 $M/tenir_flux.py 86400 >/dev/null
    sleep 2
    systemd-run --user --unit=psvr2-mains --collect --setenv=PSVR2_GRAINES_DIRECT=/dev/shm/psvr2_graines.txt $M/monado/build/psvr2_mains/psvr2_mains $M/mercury /dev/shm/psvr2_mains.json 86400 >/dev/null
    systemd-run --user --unit=psvr2-piece --collect --setenv=PSVR2_VOLANT_DOSSIER=$M --working-directory=$M/volant-depot $M/venv/bin/python -m volant.publie >/dev/null
    sleep 2; systemctl --user is-active psvr2-flux psvr2-mains psvr2-piece | tr '\n' ' '; echo ;;
  stop) systemctl --user stop psvr2-mains psvr2-flux psvr2-piece 2>/dev/null; rm -f /dev/shm/psvr2_mains.json /dev/shm/psvr2_piece.json; echo stopped ;;
  status) systemctl --user is-active psvr2-flux psvr2-mains psvr2-piece | tr '\n' ' '; echo; cat /dev/shm/psvr2_mains.json 2>/dev/null | cut -c1-120; echo; cat /dev/shm/psvr2_piece.json 2>/dev/null | cut -c1-160; echo ;;
  *) echo "usage: mains.sh start|stop|status"; exit 1 ;;
esac
