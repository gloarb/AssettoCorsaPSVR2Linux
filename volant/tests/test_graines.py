"""Seeds: areas where to look for the hands on the rim. Poses and angles taken from a real recording."""
import numpy as np
from volant import graines as gr

VOLANT = dict(centre=[-0.0656, 1.1985, -0.3631], axe=[0.1182, 0.4381, 0.8911], midi=[-0.0576, 0.8989, -0.4343], sens=-1.0, rayon=0.14)
T_DROIT = np.array([0.9725, -0.0385, 0.2298, -0.0291, 0.0476, 0.9983, -0.0341, 1.4389, -0.2281, 0.0441, 0.9727, 0.0534, 0, 0, 0, 1.0]).reshape(4, 4)
T_TOURNE = np.array([0.9963, -0.012, -0.0858, -0.0076, 0.0044, 0.9961, -0.0881, 1.4433, 0.0865, 0.0874, 0.9924, 0.054, 0, 0, 0, 1.0]).reshape(4, 4)


def _par(g):
    return {(v, h): (cx, cy, t) for v, h, cx, cy, t in g}


def test_volant_droit_la_main_gauche_est_a_gauche_dans_les_deux_vues():
    g = _par(gr.graines(VOLANT, 5.24, T_DROIT))
    assert len(g) == 4
    for vue in (0, 1):
        assert g[(vue, 0)][0] < g[(vue, 1)][0] - 0.15                # hand 0 = left
        assert all(abs(c) < 1 for h in (0, 1) for c in g[(vue, h)][:2])
        assert g[(vue, 0)][2] == gr.TAILLE


def test_volant_tourne_a_droite_la_main_gauche_monte_dans_l_image():
    # read off the frame: at +76° the left hand is at the top of the wheel, the right one at the bottom
    g = _par(gr.graines(VOLANT, 76.25, T_TOURNE))
    for vue in (0, 1):
        assert g[(vue, 0)][1] < g[(vue, 1)][1] - 0.25
    assert abs(g[(0, 0)][0] - (-0.02)) < 0.12 and abs(g[(0, 0)][1] - (-0.19)) < 0.12     # left hand seen at (500, 410) px in the left view


def test_sans_volant_ou_sans_pose_pas_de_graine():
    assert gr.graines(None, 0.0, T_DROIT) == [] and gr.graines(VOLANT, 0.0, None) == []
    assert len(gr.graines(VOLANT, None, T_DROIT)) == 4                 # unknown angle: wheel assumed straight


def test_point_hors_de_l_image_est_ecarte():
    T = T_DROIT.copy(); T[:3, :3] = T[:3, :3] @ np.diag([-1.0, 1.0, -1.0])     # head turned away from the wheel
    assert gr.graines(VOLANT, 0.0, T) == []


def test_texte_une_ligne_par_graine():
    assert gr.texte([(0, 1, 0.5, -0.25, 0.2)]) == "0 1 0.5000 -0.2500 0.200\n" and gr.texte([]) == ""
