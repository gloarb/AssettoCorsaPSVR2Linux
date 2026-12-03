"""Seeds for an offline replay: one seed file per recorded frame, computed like the live service does (volant.graines).
usage: python -m outils_essai.graines_rejeu DIR [volant.json]
DIR = recording made by `python -m volant.enregistre_brut DIR` (img_XXXXX.png + meta.npy: frame number, time, wheel angle,
4x4 head pose in the room). Writes DIR/graines/img_XXXXX.txt, four lines "view hand cx cy size" (cx, cy in [-1, 1]).
Replay them with PSVR2_GRAINES=DIR/graines (see essai_jour.py). The wheel measurement (volant.json) must be the one that
was valid when the recording was made: the room frame can move from one SteamVR session to the next.
TAILLE_GRAINE=0.28 overrides the size of the search zone, to compare several sizes."""
import json, os, sys
import numpy as np
from volant import graines as gr, reglages

if __name__ == "__main__":
    d = sys.argv[1]
    volant = json.load(open(sys.argv[2] if len(sys.argv) > 2 else os.path.join(reglages.DOSSIER, "volant.json")))
    taille = float(os.environ.get("TAILLE_GRAINE", gr.TAILLE))
    os.makedirs(d + "/graines", exist_ok=True); n_ecrits = 0
    for row in np.load(d + "/meta.npy"):
        n, angle, T = int(row[0]), row[2], row[3:19].reshape(4, 4)
        if np.isnan(T).any() or np.isnan(angle):
            continue                                      # headset not tracked or wheel angle unknown: no seed for this frame
        g = [(vue, main, cx, cy, taille) for vue, main, cx, cy, _ in gr.graines(volant, angle, T)]
        open(f"{d}/graines/img_{n:05d}.txt", "w").write(gr.texte(g)); n_ecrits += 1
    print("seed files written:", n_ecrits)
