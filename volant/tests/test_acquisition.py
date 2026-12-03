import numpy as np
from volant import acquisition as a


class _M34:
    def __init__(self, m): self.m = m
    def __getitem__(self, i): return self.m[i]


def test_matrice_pose_convertit_une_3x4_en_4x4():
    m = _M34([[1, 0, 0, 0.5], [0, 1, 0, 1.2], [0, 0, 1, -0.3]])
    T = a.matrice_pose(m)
    assert T.shape == (4, 4)
    assert np.allclose(T[:3, 3], [0.5, 1.2, -0.3]) and np.allclose(T[3], [0, 0, 0, 1])


def test_angle_du_volant_sur_900_degres():
    assert abs(a.angle_deg(0, 0, 65535) + 450) < 0.1
    assert abs(a.angle_deg(32767, 0, 65535)) < 0.1
    assert abs(a.angle_deg(65535, 0, 65535) - 450) < 0.1


def test_image_dechiree_est_refusee(tmp_path):
    f = tmp_path / "shm"; f.write_bytes(bytes(a.OCTETS))
    etat = {"n": 0}

    def entre_deux_lectures():
        etat["n"] += 1
        with open(f, "r+b") as h: h.write(bytes([etat["n"] % 250 + 1]) * 1000)   # the frame changes during the read

    lect = a.LecteurImages(str(f), pause=entre_deux_lectures)
    assert lect.lire() is None


def test_image_stable_est_rendue_une_seule_fois(tmp_path):
    f = tmp_path / "shm"; f.write_bytes(bytes([7]) * a.OCTETS)
    lect = a.LecteurImages(str(f), pause=lambda: None)
    img = lect.lire()
    assert img is not None and img.shape == (1016, 2032) and img[0, 0] == 7
    assert lect.lire() is None      # no new frame
