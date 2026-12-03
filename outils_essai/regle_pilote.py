"""Computes, from in-game recordings (lines of psvr2_pilote.json), the correction to apply to the virtual controllers
so that the in-game driver's hands land on the tracked hands.
usage: python -m outils_essai.regle_pilote recordings.jsonl [output.json]
Names: releve = recording, manette = controller, os = bone, gauche = left, droite = right, voiture = car."""
import json, sys
import numpy as np
from volant import manettes as mn

OS = dict(gauche=["RIG_HAND_L", "HAND_Index1", "HAND_Middle1", "HAND_Pinkie1"], droite=["RIG_HAND_R", "HAND_Index4", "HAND_Middle4", "HAND_Pinkie4"])
ARTICULATIONS = [mn.POIGNET, mn.INDEX, mn.MAJEUR, mn.AURICULAIRE]
DISPERSION_MAX_CM, RESTE_MAX_CM, RELEVES_MIN = 1.5, 2.5, 30


def rigide(A, B):
    """Rotation R and translation t such that B ≈ R A + t (points as rows)."""
    ca, cb = A.mean(0), B.mean(0)
    u, _, vt = np.linalg.svd((A - ca).T @ (B - cb))
    R = vt.T @ np.diag([1, 1, np.sign(np.linalg.det(vt.T @ u.T))]) @ u.T
    return R, cb - R @ ca


VITESSE_LIBRE, VITESSE_IMMOBILE, GROUPE_M = 0.03, 0.05, 0.015      # m/s, m/s, m


def _rotation_moyenne(Rs):
    u, _, vt = np.linalg.svd(np.median(np.array(Rs), 0))
    return u @ np.diag([1, 1, np.sign(np.linalg.det(u @ vt))]) @ vt


def calcule(releves):
    """Per hand: R, t such that (corrected controller) = (controller sent) x (R, t), plus figures to judge the measurement.
    The game only makes the driver's hand follow the controller away from the wheel (on the wheel, the hand stays put):
    only the frames where the hand bone moves with the controller are used."""
    out = {}
    releves = sorted(releves, key=lambda r: r.get("t", 0.0))
    for h, nom in enumerate(mn.NOMS):
        L = []
        for r in releves:
            m = r.get("manette%d" % h)
            if nom not in r or not m or not m.get("active") or any(o not in r for o in OS[nom]):
                continue
            pos, R = mn.pose_main(r[nom], nom)                       # controller sent, in the car frame
            pj = np.array(m["voiture"][0]); G = np.array(m["voiture"][1:4]).T        # controller as seen by the game: columns side, up, look
            os_ = np.array([r[o][0] for o in OS[nom]])
            L.append(dict(t=r.get("t", 0.0), pj=pj, os=os_, k=(os_ - pj) @ G, q=(np.array(r[nom])[ARTICULATIONS] - pos) @ R, ER=R.T @ G, Et=R.T @ (pj - pos)))
        if len(L) < RELEVES_MIN:
            out[nom] = dict(ok=False, n=len(L), raison="too few samples with the hand tracked and the controller active"); continue
        dt = np.maximum(np.diff([l["t"] for l in L]), 1e-3)
        v_os = np.append(np.linalg.norm(np.diff([l["os"][0] for l in L], axis=0), axis=1) / dt, 0.0)
        v_man = np.append(np.linalg.norm(np.diff([l["pj"] for l in L], axis=0), axis=1) / dt, 0.0)
        # transform controller sent -> controller seen by the game (constant), measured with the hand still so that tracking latency does not matter
        im = [l for l, v in zip(L, v_man) if v < VITESSE_IMMOBILE]
        im = im if len(im) >= RELEVES_MIN else L
        ER, Et = _rotation_moyenne([l["ER"] for l in im]), np.median([l["Et"] for l in im], 0)
        libres = [l for l, v in zip(L, v_os) if v > VITESSE_LIBRE]
        if len(libres) >= RELEVES_MIN:
            centre = np.median([l["k"][0] for l in libres], 0)
            libres = [l for l in libres if np.linalg.norm(l["k"][0] - centre) < GROUPE_M]
        if len(libres) < RELEVES_MIN:
            out[nom] = dict(ok=False, n=len(libres), raison="the hand did not move enough away from the wheel"); continue
        K = np.array([l["k"] for l in libres])
        k = np.median(K, 0) @ ER.T + Et                              # bones of the driver's hand, in the frame of the controller sent
        q = np.median([l["q"] for l in libres], 0)
        R, t = rigide(q, k)                                           # the tracked hand, seen as the bone: k ≈ R q + t
        R, t = R.T, -R.T @ t                                          # correction: its inverse
        dispersion = float(np.std(K, 0).max() * 100); reste = float(np.linalg.norm(k @ R.T + t - q, axis=1).mean() * 100)
        out[nom] = dict(ok=dispersion < DISPERSION_MAX_CM and reste < RESTE_MAX_CM, R=R.tolist(), t=t.tolist(), n=len(libres), dispersion_os_cm=dispersion,
                        reste_cm=reste, ecart_avant_cm=float(np.linalg.norm(k - q, axis=1).mean() * 100), jeu_vs_envoi_cm=np.round(Et * 100, 1).tolist(),
                        jeu_vs_envoi_deg=float(np.degrees(np.arccos(np.clip((np.trace(ER) - 1) / 2, -1, 1)))),
                        angle_deg=float(np.degrees(np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1)))))
    return out


def compose(ancienne, nouvelle):
    """Chains a correction already applied with the one just measured on top of it."""
    if not ancienne:
        return nouvelle
    Ra, ta, Rn, tn = np.array(ancienne["R"]), np.array(ancienne["t"]), np.array(nouvelle["R"]), np.array(nouvelle["t"])
    return dict(R=(Ra @ Rn).tolist(), t=(Ra @ tn + ta).tolist())


if __name__ == "__main__":
    rel = []
    for ligne in open(sys.argv[1]):
        try: rel.append(json.loads(ligne))
        except ValueError: pass
    c = calcule(rel)
    for nom, v in c.items():
        print(nom, {k: (round(x, 2) if isinstance(x, float) else x) for k, x in v.items() if k != "R"}, flush=True)
    if len(sys.argv) > 2:
        try: anc = json.load(open(sys.argv[2]))
        except (OSError, ValueError): anc = {}
        for nom, v in c.items():
            if v["ok"]:
                anc[nom] = compose(anc.get(nom), v)
        json.dump(anc, open(sys.argv[2] + ".tmp", "w")); __import__("os").replace(sys.argv[2] + ".tmp", sys.argv[2])
    sys.exit(0 if c and all(v["ok"] for v in c.values()) else 1)
