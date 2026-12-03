"""Offline tests: preprocessing of backlit frames, replayed through Mercury. usage: essai_jour.py SOURCE variant...
SOURCE = directory of img_*.png frames recorded by volant.enregistre_brut or by psvr2_mains (PSVR2_REC).
Environment: DEBUT = first frame, N = number of frames, PAS = step (PAS=1 replays consecutive frames), NREP = repeats per frame;
PSVR2_GRAINES and the other PSVR2_* variables are passed on to psvr2_mains. Results: /dev/shm/essai_VARIANT.txt (see juge.py)."""
import glob, os, subprocess, sys
import numpy as np, cv2
M = os.path.expanduser(os.environ.get("PSVR2_VOLANT_DOSSIER", "~/vr/mains")); B = M + "/monado/build/psvr2_mains/psvr2_mains"

def gain(v, cible=110, ref=None):
    """Raises the median level of the dark areas towards the target."""
    m = np.median(v[v < 120]) if ref is None else ref
    return np.clip(v.astype(np.float32) * (cible / max(m, 1.0)), 0, 255).astype(np.uint8)

def variante(nom, v):
    if nom == "brut": return v
    if nom == "gain": return gain(v)                                   # strong gain, the window saturates
    if nom == "masque":                                                 # bright areas (window, screens) replaced by dark, then gain
        f = cv2.dilate((v > 110).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
        o = v.copy(); o[f] = np.median(v[~f]); return gain(o)
    if nom == "masque_flou":
        f = cv2.dilate((v > 110).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
        o = v.copy(); o[f] = np.median(v[~f]); o = gain(o)
        return cv2.GaussianBlur(o, (0, 0), 1.5)
    if nom == "retinex":                                                # local contrast: image / blurred illumination
        f = v.astype(np.float32) + 4
        r = f / cv2.GaussianBlur(f, (0, 0), 60)
        return np.clip(r * 90, 0, 255).astype(np.uint8)
    if nom == "retinex_masque":
        fen = cv2.dilate((v > 110).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
        o = v.copy(); o[fen] = np.median(v[~fen]); f = o.astype(np.float32) + 4
        r = f / cv2.GaussianBlur(f, (0, 0), 60)
        return np.clip(r * 90, 0, 255).astype(np.uint8)
    if nom == "log":
        return (255 * np.log1p(v.astype(np.float32)) / np.log(256)).astype(np.uint8)
    if nom == "clahe_fort":
        return cv2.createCLAHE(8.0, (4, 4)).apply(gain(np.minimum(v, 110)))
    raise SystemExit("unknown variant " + nom)

src = sys.argv[1]; pas = int(os.environ.get("PAS", "4"))
D = int(os.environ.get("DEBUT", "0")); N = int(os.environ.get("N", "100000")); fichiers = sorted(glob.glob(src + "/img_*.png"))[D:D + N * pas:pas]
procs = []
for nom in sys.argv[2:]:
    d = f"/dev/shm/essai_{nom}"; os.makedirs(d, exist_ok=True)
    for f in glob.glob(d + "/*.png"): os.remove(f)
    for f in fichiers:
        im = cv2.imread(f, 0)
        o = np.hstack([variante(nom, im[:, :1016]), variante(nom, im[:, 1016:])])
        cv2.imwrite(d + "/" + os.path.basename(f), o)
    env = dict(os.environ, PSVR2_IMAGES=d + "/img_*.png", PSVR2_NREP=os.environ.get("NREP", "6"), PSVR2_ECLAIR="0")
    procs.append((nom, subprocess.Popen([B, M + "/mercury", "/dev/null", "1"], env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)))
for nom, p in procs:
    out = p.communicate()[0].splitlines()
    g = sum(" G " in l for l in out); dr = sum(" D " in l for l in out)
    print(f"{nom:16s} frames {len(out):4d}  left {100*g/max(len(out),1):5.1f} %  right {100*dr/max(len(out),1):5.1f} %", flush=True)
    open(f"/dev/shm/essai_{nom}.txt", "w").write("\n".join(out))
