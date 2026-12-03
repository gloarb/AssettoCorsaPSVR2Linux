"""Diagnostic: records frames, headset poses and wheel angles so that detection can be tuned offline.
   usage: python -m volant.enregistre_brut DIRECTORY [duration_s=20]"""
import os, sys, time
import numpy as np
import cv2
from .acquisition import Source

if __name__ == "__main__":
    dossier = sys.argv[1]; duree = float(sys.argv[2]) if len(sys.argv) > 2 else 20.0
    os.makedirs(dossier, exist_ok=True)
    s = Source(); t0 = time.monotonic(); n = 0; meta = []
    while time.monotonic() - t0 < duree:
        r = s.lire()
        if r is None:
            time.sleep(0.001); continue
        n += 1
        if n % 3: continue                                   # one frame in three (20 per second)
        cv2.imwrite(f"{dossier}/img_{n:05d}.png", r["image"])
        meta.append((n, r["t"], r["angle_deg"] if r["angle_deg"] is not None else np.nan,
                     *(r["T_piece_tete"].reshape(-1) if r["T_piece_tete"] is not None else [np.nan] * 16)))
    np.save(f"{dossier}/meta.npy", np.array(meta))
    a = np.array(meta)[:, 2]
    print(f"{len(meta)} frames recorded; angle from {np.nanmin(a):+.0f}° to {np.nanmax(a):+.0f}°")
    sys.stdout.flush(); s.fermer(); os._exit(0)
