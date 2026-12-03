"""Geometry: camera rays in the room, triangulation, 3D circle fit."""
import numpy as np
import cv2
from .calibration import CAMS, EXT


def _K(cam):
    c = CAMS[cam]
    return np.array([[c["f"], 0, c["cx"]], [0, c["f"], c["cy"]], [0, 0, 1.0]]), np.array(c["k"], float)


def projette(cam, p_tete):
    """3D point in the head frame -> pixel (u, v) of the camera (KB4 fisheye model)."""
    R, t = EXT[cam][:, :3], EXT[cam][:, 3]
    x, y, z = R.T @ (np.asarray(p_tete, float) - t)          # OpenGL camera frame
    x, y, z = x, -y, -z                                       # -> OpenCV (z forward)
    c = CAMS[cam]; r = np.hypot(x, y); th = np.arctan2(r, z); t2 = th * th
    k1, k2, k3, k4 = c["k"]
    rt = th * (1 + t2 * (k1 + t2 * (k2 + t2 * (k3 + t2 * k4))))
    s = rt / r if r > 1e-12 else 1.0
    return c["f"] * x * s + c["cx"], c["f"] * y * s + c["cy"]


def rayon_piece(cam, u, v, T_piece_tete):
    """Pixel -> ray (origin, unit direction) in the room frame."""
    K, D = _K(cam)
    p = cv2.fisheye.undistortPoints(np.array([[[u, v]]], np.float64), K, D)[0, 0]
    d = np.array([p[0], -p[1], -1.0]); d /= np.linalg.norm(d)   # OpenCV -> OpenGL
    R, t = EXT[cam][:, :3], EXT[cam][:, 3]
    T = np.asarray(T_piece_tete, float)
    return T[:3, :3] @ t + T[:3, 3], T[:3, :3] @ (R @ d)


def triangule(o1, d1, o2, d2):
    """Midpoint of the shortest segment between two rays, and the length of that segment (m)."""
    w = o1 - o2
    a, b, c, d, e = d1 @ d1, d1 @ d2, d2 @ d2, d1 @ w, d2 @ w
    den = a * c - b * b
    if abs(den) < 1e-12:
        return (o1 + o2) / 2, float("inf")
    s, t = (b * e - c * d) / den, (a * e - b * d) / den
    p1, p2 = o1 + s * d1, o2 + t * d2
    return (p1 + p2) / 2, float(np.linalg.norm(p1 - p2))


def _base_du_plan(axe):
    ref = np.array([0.0, 1.0, 0.0]) if abs(axe[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    e1 = np.cross(axe, ref); e1 /= np.linalg.norm(e1)
    return e1, np.cross(axe, e1)


def ajuste_cercle(points, vers=None):
    """Least-squares 3D circle. `vers`: point the axis must face (the driver)."""
    P = np.asarray(points, float)
    m = P.mean(0)
    axe = np.linalg.svd(P - m)[2][2]
    e1, e2 = _base_du_plan(axe)
    x, y = (P - m) @ e1, (P - m) @ e2
    A = np.c_[2 * x, 2 * y, np.ones(len(P))]
    cx, cy, k = np.linalg.lstsq(A, x * x + y * y, rcond=None)[0]
    rayon = float(np.sqrt(k + cx * cx + cy * cy))
    centre = m + cx * e1 + cy * e2
    if vers is not None and (np.asarray(vers, float) - centre) @ axe < 0:
        axe = -axe
    d_plan = (P - centre) @ axe
    d_rad = np.linalg.norm((P - centre) - np.outer(d_plan, axe), axis=1) - rayon
    return dict(centre=centre, axe=axe, rayon=rayon, erreur_rms=float(np.sqrt(np.mean(d_plan ** 2 + d_rad ** 2))))


def midi_et_sens(centre, axe, points, angles_deg):
    """Unit direction centre -> marker when the wheel angle is 0, and rotation direction (+1/-1) around the axis."""
    e1, e2 = _base_du_plan(axe)
    Q = np.asarray(points, float) - centre
    phi = np.arctan2(Q @ e2, Q @ e1)
    th = np.radians(np.asarray(angles_deg, float))
    meilleur = None
    for s in (1.0, -1.0):
        z = np.exp(1j * (phi - s * th)).mean()
        if meilleur is None or abs(z) > meilleur[0]:
            meilleur = (abs(z), np.angle(z), s)
    _, phi0, s = meilleur
    return np.cos(phi0) * e1 + np.sin(phi0) * e2, s


def midi(centre, axe, points, angles_deg):
    return midi_et_sens(centre, axe, points, angles_deg)[0]
