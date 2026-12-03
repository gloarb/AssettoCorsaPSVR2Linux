#!/bin/bash
# Calibrates the driver hands with nothing to do on screen: waits until a race is running and the wheel is aligned,
# says in the headset what to do (speech-dispatcher, spd-say), records, computes and applies the correction, then says the result.
# usage: regle_pilote_auto.sh [recording length in s = 40] [maximum wait in s = 3600]
D=${PSVR2_VOLANT_DOSSIER:-$HOME/vr/mains}; DUREE=${1:-40}; ATTENTE=${2:-3600}
APP=/dev/shm/psvr2_app.json; DRAPEAU=/dev/shm/psvr2_releve_pilote; REL=$D/releve_pilote.jsonl
dit() { echo "$(date +%T) $1"; spd-say -w -l en -r -10 "$1" 2>/dev/null; }
en_piste() { [ -f $APP ] && [ $(( $(date +%s) - $(stat -c %Y $APP) )) -le 3 ] && grep -q '"pret":true' $APP; }
fin=$(( $(date +%s) + ATTENTE ))
until en_piste; do [ $(date +%s) -gt $fin ] && { echo "no race"; exit 2; }; sleep 1; done
sleep 4
dit "Measuring the hands. Keep both hands on the wheel."
touch $DRAPEAU; : > $REL; debut=$(date +%s); annonce=0
while [ $(( $(date +%s) - debut )) -lt $DUREE ]; do
  cat /dev/shm/psvr2_pilote.json >> $REL 2>/dev/null; sleep 0.9
  if [ $annonce = 0 ] && [ $(( $(date +%s) - debut )) -ge 12 ]; then annonce=1; dit "Now slowly move one hand, then the other, while turning your wrists." & fi
done
rm -f $DRAPEAU; sort -u $REL -o $REL
cd $D/volant-depot && $D/venv/bin/python -m outils_essai.regle_pilote $REL $D/pilote.json; code=$?
if [ $code = 0 ]; then dit "Correction applied. Check whether the driver's hands are on your hands."
else dit "Not enough data. Nothing was changed for at least one hand."; fi
exit $code
