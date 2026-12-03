import numpy as np
import cv2
from volant import reperes
from volant.tests.synthese import dessine_plan, image_vide, vues

T = np.eye(4); T[:3, 3] = [0.3, 1.1, -0.2]
EX, EY = np.array([1.0, 0, 0]), np.array([0, 0.8, 0.6])           # plane tilted like a steering wheel
BLANC = np.full((8, 8), 230, np.uint8)


def test_un_seul_point_pour_le_ruban_malgre_les_parasites():
    img = image_vide(); g, d = vues(img)
    ruban = np.array([0.02, -0.12, -0.45])
    for cam, vue in ((0, g), (1, d)):
        dessine_plan(vue, cam, ruban, EX, EY, BLANC, 0.03)
    for k, p in enumerate(([-0.2, 0.0, -0.6], [0.25, -0.05, -0.7], [0.0, 0.15, -0.8])):   # seen by a single camera
        dessine_plan((g, d)[k % 2], k % 2, np.array(p), EX, EY, BLANC, 0.03)
    pts = reperes.points_piece(img, T)
    assert len(pts) == 1
    assert np.linalg.norm(pts[0] - (ruban + T[:3, 3])) < 0.005


def test_aucun_point_sur_une_image_sans_tache():
    assert reperes.points_piece(image_vide(), T) == []


def test_etiquette_vue_de_face_donne_son_centre():
    img = image_vide(); g, d = vues(img)
    centre = np.array([0.0, -0.15, -0.40])
    tag = cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50), 0, 240)
    tex = np.full((320, 320), 255, np.uint8); tex[40:280, 40:280] = tag           # white margin
    for cam, vue in ((0, g), (1, d)):
        dessine_plan(vue, cam, centre, EX, EY, tex, 0.04 * 320 / 240)
    r = reperes.etiquette_pose(img, T)
    assert r is not None
    assert np.linalg.norm(r["centre"] - (centre + T[:3, 3])) < 0.005
    n = np.cross(EX, EY)
    assert abs(np.dot(r["axe"], n)) > np.cos(np.radians(10))
    assert abs(np.dot(r["x"], EX)) > np.cos(np.radians(10))      # orientation of the label in its plane


def test_pas_d_etiquette_rend_none():
    assert reperes.etiquette_pose(image_vide(), T) is None
