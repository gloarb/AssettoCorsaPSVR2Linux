"""Presents the tracked hands as two SteamVR controllers (read by the manettes_steamvr driver): the game can then
animate the driver's arms and react to the cars' touch screens.
File: one line per hand (left then right): "hand valid x y z qw qx qy qz trigger", SteamVR raw tracking frame."""
import os
import numpy as np
from . import reglages

FICHIER = "/dev/shm/psvr2_manettes.txt"
CORRECTION = os.path.join(reglages.DOSSIER, "pilote.json")      # written by outils_essai/regle_pilote.py
NOMS = ("gauche", "droite")
PAUME, POIGNET, INDEX, MAJEUR, AURICULAIRE = 0, 1, 7, 12, 22      # joints (finger bases)
ABSENTE = "%d 0 0 0 0 1 0 0 0 0\n"


def pose_main(points, nom):
    """points: 26 joints [x, y, z]. Returns (palm position, 3x3 controller rotation) in the same frame.
    Controller: -Z = finger direction, +Y = back of the hand, +X = to the right."""
    p = np.asarray(points, float)
    avant = p[MAJEUR] - p[POIGNET]; avant /= np.linalg.norm(avant)
    dos = np.cross(avant, p[INDEX] - p[AURICULAIRE]) * (1.0 if nom == "droite" else -1.0)
    z = -avant
    x = np.cross(dos, z); x /= np.linalg.norm(x)
    return p[PAUME].copy(), np.column_stack([x, np.cross(z, x), z])


def quaternion(R):
    """Rotation 3x3 -> (w, x, y, z)."""
    R = np.asarray(R, float); t = np.trace(R)
    if t > 0:
        s = np.sqrt(t + 1.0) * 2; q = [s / 4, (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s]
    else:
        i = int(np.argmax(np.diag(R))); j, k = (i + 1) % 3, (i + 2) % 3
        s = np.sqrt(1.0 + R[i, i] - R[j, j] - R[k, k]) * 2
        q = [0.0] * 4; q[0] = (R[k, j] - R[j, k]) / s; q[1 + i] = s / 4
        q[1 + j] = (R[j, i] + R[i, j]) / s; q[1 + k] = (R[k, i] + R[i, k]) / s
    return np.array(q)


def texte(mains, S, correction=None):
    """mains: dict gauche/droite (left/right) -> 26 points in the room. S: 4x4 matrix room (standing origin) -> raw frame.
    correction: dict gauche/droite -> dict(R, t), controller offset in its own frame (tuning of the driver's hands)."""
    out = ""
    for i, nom in enumerate(NOMS):
        j = (mains or {}).get(nom)
        if S is None or not j or len(j) < 26:
            out += ABSENTE % i; continue
        try:
            pos, R = pose_main(j, nom)
            try:
                c = (correction or {}).get(nom)
                Rc, tc = np.asarray(c["R"], float), np.asarray(c["t"], float)
                if Rc.shape == (3, 3) and tc.shape == (3,) and np.isfinite(Rc).all() and np.isfinite(tc).all():
                    pos, R = pos + R @ tc, R @ Rc
            except (ValueError, TypeError, KeyError, AttributeError):
                pass                                                  # correction missing or unreadable: controller left uncorrected
            S = np.asarray(S, float); pos = S[:3, :3] @ pos + S[:3, 3]; q = quaternion(S[:3, :3] @ R)
            if not (np.isfinite(pos).all() and np.isfinite(q).all()):
                raise ValueError
        except (ValueError, TypeError, KeyError, FloatingPointError, IndexError):
            out += ABSENTE % i; continue
        out += "%d 1 %.4f %.4f %.4f %.5f %.5f %.5f %.5f %.2f\n" % (i, *pos, *q, 0.0)
    return out


class Tenue:
    """When in doubt, the hand stays on the wheel. A hand seen on the rim is remembered; if tracking loses it, or sees it
    elsewhere for a short moment (false detection), its last pose on the rim keeps being reported, rotated with the wheel.
    It is released only when it has been seen away from the rim consistently for DOUTE_S."""
    LOIN_M, DOUTE_S, SAUT_M, TUBE_M = 0.12, 1.0, 0.05, 0.015

    def __init__(self):
        self._m = {}          # name -> dict(points, angle, loin, vu, p)

    @classmethod
    def distance_jante(cls, paume, volant):
        """Distance from the palm to the centre line of the rim of the real wheel."""
        c, axe = np.asarray(volant["centre"], float), np.asarray(volant["axe"], float)
        q = np.asarray(paume, float) - c; h = float(q @ axe)
        return float(np.hypot(np.linalg.norm(q - h * axe) - (volant["rayon"] - cls.TUBE_M), h))

    @staticmethod
    def _tourne(points, volant, angle_rad):
        c, k = np.asarray(volant["centre"], float), np.asarray(volant["axe"], float)
        q = np.asarray(points, float) - c; co, si = np.cos(angle_rad), np.sin(angle_rad)
        return (c + q * co + np.cross(k, q) * si + np.outer(q @ k, k) * (1 - co)).tolist()

    def passe(self, mains, volant, angle_deg, t):
        """mains: dict name -> 26 joints (room frame). Returns the dict of hands to present to the game."""
        if volant is None:
            self._m.clear(); return dict(mains or {})
        out = {}
        for nom in NOMS:
            j, d = (mains or {}).get(nom), self._m.get(nom)
            if j and len(j) >= 26 and self.distance_jante(j[PAUME], volant) <= self.LOIN_M:
                self._m[nom] = dict(points=j, angle=angle_deg, loin=0.0, vu=None, p=None); out[nom] = j
                continue
            if j and len(j) >= 26 and d is not None:        # seen elsewhere: do we believe it?
                p = np.asarray(j[PAUME], float)
                saute = d["p"] is not None and np.linalg.norm(p - d["p"]) > self.SAUT_M
                d["loin"] = 0.0 if saute else d["loin"] + (t - d["vu"] if d["vu"] is not None else 0.0)
                d["vu"], d["p"] = t, p
                if d["loin"] >= self.DOUTE_S:
                    del self._m[nom]; d = None
            elif d is not None:
                d["vu"], d["p"] = None, None                 # a frame without the hand does not count as "seen away"
            if d is not None:
                a = 0.0 if angle_deg is None or d["angle"] is None else np.radians(angle_deg - d["angle"]) * volant.get("sens", 1.0)
                out[nom] = self._tourne(d["points"], volant, a)
            elif j and len(j) >= 26:
                out[nom] = j
        return out
