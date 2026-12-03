import numpy as np
from volant import geometrie as g


def _cercle(centre, axe, rayon, angles_deg, bruit=0.0, graine=0):
    axe = np.asarray(axe, float) / np.linalg.norm(axe)
    u = np.cross(axe, [0.0, 1.0, 0.0]); u /= np.linalg.norm(u)
    v = np.cross(axe, u)
    a = np.radians(angles_deg)[:, None]
    p = np.asarray(centre) + rayon * (np.cos(a) * u + np.sin(a) * v)
    return p + np.random.default_rng(graine).normal(0, bruit, p.shape)


CENTRE = np.array([0.1, 1.0, -0.5])
AXE = np.array([0.0, np.sin(np.radians(25)), np.cos(np.radians(25))])


def _angle_deg(a, b):
    return np.degrees(np.arccos(np.clip(abs(np.dot(a, b)) / np.linalg.norm(a) / np.linalg.norm(b), -1, 1)))


def test_ajuste_cercle_complet():
    pts = _cercle(CENTRE, AXE, 0.14, np.linspace(0, 351, 40), bruit=0.002)
    r = g.ajuste_cercle(pts)
    assert np.linalg.norm(r["centre"] - CENTRE) < 0.003
    assert _angle_deg(r["axe"], AXE) < 2
    assert abs(r["rayon"] - 0.14) < 0.003
    assert r["erreur_rms"] < 0.004


def test_ajuste_cercle_arc_de_120_degres():
    pts = _cercle(CENTRE, AXE, 0.14, np.linspace(-60, 60, 40), bruit=0.002)
    r = g.ajuste_cercle(pts)
    assert np.linalg.norm(r["centre"] - CENTRE) < 0.008


def test_projette_puis_triangule_retrouve_le_point():
    T = np.eye(4); T[:3, 3] = [0.2, 1.2, 0.1]
    p_tete = np.array([0.05, -0.20, -0.45])
    rayons = [g.rayon_piece(c, *g.projette(c, p_tete), T) for c in (0, 1)]
    p, ecart = g.triangule(*rayons[0], *rayons[1])
    assert np.linalg.norm(p - (p_tete + T[:3, 3])) < 0.001
    assert ecart < 0.001


def test_midi_retrouve_la_direction_du_ruban_a_angle_nul():
    angles = np.linspace(-100, 100, 30)
    pts = _cercle(CENTRE, AXE, 0.14, angles + 37.0, bruit=0.001)   # the marker is at 37° in the arbitrary frame of the circle
    attendu = _cercle(CENTRE, AXE, 1.0, np.array([37.0]))[0] - CENTRE
    r = g.ajuste_cercle(pts)
    d = g.midi(r["centre"], r["axe"], pts, angles)
    assert np.degrees(np.arccos(np.clip(np.dot(d, attendu), -1, 1))) < 2
