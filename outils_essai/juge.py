"""Scores a replay: share of the frames where each hand is found near the wheel (true) or elsewhere (false).
usage: juge.py /dev/shm/essai_NAME.txt...   (files written by essai_jour.py; G = left hand, D = right hand)"""
import re, sys, numpy as np
REF = {"G": np.array([-0.21, -0.15, -0.39]), "D": np.array([0.08, -0.16, -0.41])}   # hands on the wheel, head frame (metres): adjust to your own seating position
for f in sys.argv[1:]:
    L = open(f).read().splitlines(); n = max(len(L), 1); s = []
    for k in "GD":
        v = np.array([[float(m.group(i)) for i in (1, 2, 3)] for l in L
                      for m in re.finditer(r" %s brut\([^)]*\) tete\(([-0-9.]+),([-0-9.]+),([-0-9.]+)\)" % k, l)]).reshape(-1, 3)
        ok = (np.linalg.norm(v - REF[k], axis=1) < 0.20).sum() if len(v) else 0
        s.append(f"{k} true {100*ok/n:5.1f} %  false {100*(len(v)-ok)/n:5.1f} %")
    print(f"{f.split('essai_')[-1][:-4]:14s}", "   ".join(s))
