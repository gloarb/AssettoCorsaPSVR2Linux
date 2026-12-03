"""Detection of the wheel markers: bright tape (blobs) and the ArUco label on the centre of the hub."""
import numpy as np
import cv2
from .calibration import CAMS, EXT, TAILLE
from .geometrie import rayon_piece, triangule

AIRE_MIN, AIRE_MAX = 20, 2500
CONTRASTE = 40                 # grey levels above the neighbourhood
ECART_MAX_M = 0.01             # maximum disagreement between the two rays
DIST_MIN_M, DIST_MAX_M = 0.2, 1.0
COTE_ETIQUETTE_M = 0.04
_NOYAU = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (61, 61))
_DICO = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
_DETECTEUR = cv2.aruco.ArucoDetector(_DICO, cv2.aruco.DetectorParameters())


def taches(vue):
    """Small areas clearly brighter than their neighbourhood: list of (u, v, area)."""
    relief = cv2.morphologyEx(vue, cv2.MORPH_TOPHAT, _NOYAU)
    _, masque = cv2.threshold(relief, CONTRASTE, 255, cv2.THRESH_BINARY)
    n, _, stats, centres = cv2.connectedComponentsWithStats(masque, connectivity=8)
    return [(float(centres[i][0]), float(centres[i][1]), int(stats[i, cv2.CC_STAT_AREA]))
            for i in range(1, n) if AIRE_MIN <= stats[i, cv2.CC_STAT_AREA] <= AIRE_MAX]


def points_piece(image, T_piece_tete):
    """Blobs seen by both cameras at the same place in space, in room coordinates."""
    g, d = image[:, :TAILLE], image[:, TAILLE:]
    tg, td = taches(g), taches(d)
    tete = np.asarray(T_piece_tete, float)[:3, 3]
    candidats = []
    for i, (u1, v1, _) in enumerate(tg):
        o1, d1 = rayon_piece(0, u1, v1, T_piece_tete)
        for j, (u2, v2, _) in enumerate(td):
            o2, d2 = rayon_piece(1, u2, v2, T_piece_tete)
            p, ecart = triangule(o1, d1, o2, d2)
            dist = np.linalg.norm(p - tete)
            if ecart < ECART_MAX_M and DIST_MIN_M < dist < DIST_MAX_M and (p - o1) @ d1 > 0:
                candidats.append((ecart, i, j, p))
    pris_g, pris_d, pts = set(), set(), []
    for ecart, i, j, p in sorted(candidats, key=lambda c: c[0]):      # best agreement first, one blob = one point
        if i in pris_g or j in pris_d:
            continue
        pris_g.add(i); pris_d.add(j); pts.append(p)
    return pts


def _pose_etiquette(vue, cam):
    coins, ids, _ = _DETECTEUR.detectMarkers(vue)
    if ids is None or 0 not in ids.flatten():
        return None
    c = coins[list(ids.flatten()).index(0)].reshape(4, 2).astype(np.float64)
    k = CAMS[cam]; K = np.array([[k["f"], 0, k["cx"]], [0, k["f"], k["cy"]], [0, 0, 1.0]])
    norm = cv2.fisheye.undistortPoints(c.reshape(-1, 1, 2), K, np.array(k["k"]))
    s = COTE_ETIQUETTE_M / 2
    objet = np.array([[-s, s, 0], [s, s, 0], [s, -s, 0], [-s, -s, 0]], np.float64)
    ok, rvec, tvec = cv2.solvePnP(objet, norm, np.eye(3), None, flags=cv2.SOLVEPNP_IPPE_SQUARE)
    if not ok:
        return None
    R = cv2.Rodrigues(rvec)[0]
    F = np.diag([1.0, -1.0, -1.0])                                    # OpenCV -> OpenGL
    centre_cam, normale_cam = F @ tvec.reshape(3), F @ R[:, 2]
    Rc, tc = EXT[cam][:, :3], EXT[cam][:, 3]
    # centre of the label in the image: intersection of the diagonals
    a, b, c2, d2 = c
    den = (a[0] - c2[0]) * (b[1] - d2[1]) - (a[1] - c2[1]) * (b[0] - d2[0])
    t = ((a[0] - b[0]) * (b[1] - d2[1]) - (a[1] - b[1]) * (b[0] - d2[0])) / den
    px = a + t * (c2 - a)
    return Rc @ centre_cam + tc, Rc @ normale_cam, px, Rc @ (F @ R[:, 0])   # head frame: centre, normal, pixel of the centre, x axis of the label


def etiquette_pose(image, T_piece_tete):
    """Centre and axis (normal facing the cameras) of the label, in the room; None if it is not read."""
    T = np.asarray(T_piece_tete, float)
    par_vue = {cam: r for cam, r in ((0, _pose_etiquette(image[:, :TAILLE], 0)), (1, _pose_etiquette(image[:, TAILLE:], 1))) if r is not None}
    if not par_vue:
        return None
    axe = np.mean([r[1] for r in par_vue.values()], axis=0); axe /= np.linalg.norm(axe)
    if len(par_vue) == 2:       # two views: the centre is triangulated, far more accurate in depth than a single view
        I = np.eye(4)
        centre, _ = triangule(*rayon_piece(0, *par_vue[0][2], I), *rayon_piece(1, *par_vue[1][2], I))
    else:
        centre = next(iter(par_vue.values()))[0]
    centre_p, axe_p = T[:3, :3] @ centre + T[:3, 3], T[:3, :3] @ axe
    if (T[:3, 3] - centre_p) @ axe_p < 0:
        axe_p = -axe_p
    x = T[:3, :3] @ np.mean([r[3] for r in par_vue.values()], axis=0)
    x -= (x @ axe_p) * axe_p; x /= np.linalg.norm(x)
    return dict(centre=centre_p, axe=axe_p, x=x)
