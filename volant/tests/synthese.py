"""Test helpers: builds synthetic frames of the two cameras from flat objects placed in the head frame."""
import numpy as np
import cv2
from volant.calibration import CAMS, EXT, TAILLE


def _rayons_camera(cam):
    c = CAMS[cam]; K = np.array([[c["f"], 0, c["cx"]], [0, c["f"], c["cy"]], [0, 0, 1.0]])
    u, v = np.meshgrid(np.arange(TAILLE, dtype=np.float64), np.arange(TAILLE, dtype=np.float64))
    n = cv2.fisheye.undistortPoints(np.stack([u, v], -1).reshape(-1, 1, 2), K, np.array(c["k"]))[:, 0]
    d = np.c_[n[:, 0], -n[:, 1], -np.ones(len(n))]                      # OpenGL
    return d @ EXT[cam][:, :3].T, EXT[cam][:, 3]                        # directions and origin in the head frame


def dessine_plan(vue, cam, centre, ex, ey, texture, taille_m):
    """Paints into `vue` a square of side taille_m (centre, unit axes ex/ey, head frame) carrying `texture`."""
    d, o = _rayons_camera(cam)
    n = np.cross(ex, ey); den = d @ n
    with np.errstate(divide="ignore", invalid="ignore"):
        t = ((np.asarray(centre) - o) @ n) / den
    p = o + d * t[:, None] - centre
    x, y = p @ ex / taille_m + 0.5, p @ ey / taille_m + 0.5
    ok = (t > 0) & (x >= 0) & (x < 1) & (y >= 0) & (y < 1)
    h, w = texture.shape
    ix, iy = np.clip((x * w).astype(int), 0, w - 1), np.clip(((1 - y) * h).astype(int), 0, h - 1)
    m = ok.reshape(TAILLE, TAILLE)
    vue[m] = texture[iy[ok], ix[ok]]            # writes into the view itself (a slice is not contiguous)


def image_vide(fond=30):
    return np.full((TAILLE, 2 * TAILLE), fond, np.uint8)


def vues(image):
    return image[:, :TAILLE], image[:, TAILLE:]
