"""Seeds ("graines"): where to look for each hand when it holds the wheel. Mercury's hand detector fails on a hand
closed around the rim or lit from behind; it is pointed at the rim at 9 and 3 o'clock, rotated by the wheel angle and
projected into each camera. The joint estimation then decides whether there really is a hand at that place."""
import numpy as np
from .calibration import TAILLE as LARGEUR_PX
from .geometrie import projette

TAILLE = 0.20          # side of the search area, as a fraction of the image (tuned on a backlit daytime recording)
AVANCE_M = 0.02        # the palm is slightly in front of the rim plane, on the driver's side
FICHIER = "/dev/shm/psvr2_graines.txt"


def graines(volant, angle_deg, T_piece_tete):
    """List of (view, hand, cx, cy, size); hand 0 = left, 1 = right; cx, cy in [-1, 1]. Empty if nothing is certain."""
    if volant is None or T_piece_tete is None:
        return []
    c, axe, midi = (np.asarray(volant[k], float) for k in ("centre", "axe", "midi"))
    cote = np.cross(axe, midi)
    a = np.radians(angle_deg or 0.0) * volant.get("sens", 1.0)
    Ti = np.linalg.inv(np.asarray(T_piece_tete, float)); g = []
    for main, signe in ((0, 1.0), (1, -1.0)):                 # left at 9 o'clock, right at 3 o'clock
        phi = signe * np.pi / 2 + a
        p = c + volant["rayon"] * (np.cos(phi) * midi + np.sin(phi) * cote) + AVANCE_M * axe
        pt = (Ti @ np.append(p, 1.0))[:3]
        if pt[2] > -0.05:                                     # behind the head: the fisheye projection would be meaningless
            return []
        for vue in (0, 1):
            u, v = projette(vue, pt)
            cx, cy = u / LARGEUR_PX * 2 - 1, v / LARGEUR_PX * 2 - 1
            if not (abs(cx) < 0.95 and abs(cy) < 0.95):
                return []
            g.append((vue, main, float(cx), float(cy), TAILLE))
    return g


def texte(g):
    return "".join("%d %d %.4f %.4f %.3f\n" % x for x in g)
