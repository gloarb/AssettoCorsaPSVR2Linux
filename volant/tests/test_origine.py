import numpy as np
from volant import origine


def _rigide(lacet_deg, t):
    a = np.radians(lacet_deg); M = np.eye(4)
    M[:3, :3] = [[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]]; M[:3, 3] = t
    return M


def test_la_tete_assise_se_deplace_du_vecteur_demande_exprime_dans_la_piece():
    Z, S = _rigide(171, [-0.1, 0.26, -0.56]), _rigide(-179.5, [-0.16, -1.15, -0.71])     # seated and standing origins -> raw
    tete_brut = np.array([0.3, 1.2, -0.4, 1.0]); d = np.array([0.02, -0.01, 0.16])
    Z2 = origine.nouvelle_origine(Z, S, d)
    avant, apres = np.linalg.inv(Z) @ tete_brut, np.linalg.inv(Z2) @ tete_brut
    # the move, brought into the raw frame, must be the one requested in the room (standing frame)
    assert np.allclose(Z[:3, :3] @ (apres - avant)[:3], S[:3, :3] @ d, atol=1e-9)
    assert np.allclose(Z2[:3, :3], Z[:3, :3])


def test_demande_deja_vue_ou_trop_grande_est_ignoree():
    s = origine.Suivi(vu=7)
    assert s.a_appliquer({"n": 7, "piece": [0.1, 0, 0]}) is None
    assert s.a_appliquer({"n": 8, "piece": [0.1, 0, 2.6]}) is None           # more than 2.5 m: rejected
    assert np.allclose(origine.Suivi().a_appliquer({"n": 1, "piece": [-0.23, 1.38, -0.86]}), [-0.23, 1.38, -0.86])   # SteamVR recentred with the headset held in the hand
    assert np.allclose(s.a_appliquer({"n": 9, "piece": [0.1, 0, 0.2]}), [0.1, 0, 0.2])
    assert s.a_appliquer({"n": 9, "piece": [0.1, 0, 0.2]}) is None
    assert s.a_appliquer(None) is None


def test_lacet_tourne_le_monde_du_jeu_autour_du_volant():
    Z, S = _rigide(171, [-0.1, 0.26, -0.56]), _rigide(-179.5, [-0.16, -1.15, -0.71])
    pivot = np.array([-0.07, 1.2, -0.36]); th = np.radians(7.0)
    Z2 = origine.nouvelle_origine(Z, S, np.zeros(3), lacet=th, pivot=pivot)
    # a fixed direction of the game world (seated frame) turns by +7° around the vertical, seen from the room
    d_s = np.array([0.0, 0.0, -1.0])
    avant, apres = S[:3, :3].T @ Z[:3, :3] @ d_s, S[:3, :3].T @ Z2[:3, :3] @ d_s
    assert abs(np.degrees(np.arctan2(np.cross(avant, apres)[1], avant @ apres)) - 7.0) < 1e-6
    # the point of the game world that was at the pivot stays there
    pivot_brut = S @ np.append(pivot, 1)
    assert np.allclose(Z2 @ (np.linalg.inv(Z) @ pivot_brut), pivot_brut, atol=1e-9)


def test_demande_avec_lacet_et_garde_fous():
    s = origine.Suivi()
    r = s.a_appliquer({"n": 1, "piece": [0, 0, 0.1], "lacet": 0.1, "pivot": [0, 1, 0]}, detail=True, centre=[0, 1, 0])
    assert np.allclose(r["piece"], [0, 0, 0.1]) and r["lacet"] == 0.1 and np.allclose(r["pivot"], [0, 1, 0])
    assert s.a_appliquer({"n": 2, "piece": [0, 0, 0.1], "lacet": 1.0, "pivot": [0, 1, 0]}, detail=True) is None     # 57°: rejected
    assert s.a_appliquer({"n": 3, "piece": [0, 0, 0.1]}, detail=True)["lacet"] == 0.0


def test_rotation_sans_pivot_ou_avec_pivot_loin_du_volant_est_refusee():
    centre = [0.0, 1.2, -0.4]
    s = origine.Suivi()
    assert s.a_appliquer({"n": 1, "piece": [0, 0, 0], "lacet": 0.1}, detail=True, centre=centre) is None            # no pivot
    assert s.a_appliquer({"n": 2, "piece": [0, 0, 0], "lacet": 0.1, "pivot": [0, 0, 0]}, detail=True, centre=centre) is None   # 1.26 m from the wheel
    assert s.a_appliquer({"n": 3, "piece": [0, 0, 0], "lacet": 0.1, "pivot": [0.0, 1.21, -0.37]}, detail=True, centre=centre) is not None
    assert s.a_appliquer({"n": 4, "piece": [0, 0, 0.05]}, detail=True, centre=centre) is not None                    # translation only: no pivot required
    assert s.a_appliquer({"n": 5, "piece": [0, 0, 0], "lacet": 0.1, "pivot": [0, 1, 0]}, detail=True, centre=None) is None  # unknown wheel: no rotation
