"""Virtual controllers: pose of a hand (26 joints in the room) -> pose of a SteamVR controller (raw frame)."""
import numpy as np
from volant import manettes as mn


def _main(cote):
    """Flat hand, palm down, fingers towards -z. cote: +1 right hand (index finger on the left), -1 left hand."""
    p = np.zeros((26, 3)); p[:, 1] = 1.0
    p[0] = [0, 1.0, -0.05]; p[1] = [0, 1.0, 0.0]                     # palm, wrist
    p[12] = [0, 1.0, -0.09]                                          # base of the middle finger
    p[7], p[22] = [-0.025 * cote, 1.0, -0.09], [0.03 * cote, 1.0, -0.08]   # bases of the index and little fingers
    p[5], p[10] = [-0.06 * cote, 1.0, -0.04], [-0.025 * cote, 1.0, -0.17]  # tips of the thumb and index finger
    return p


def test_main_droite_a_plat_donne_une_manette_droite_dos_vers_le_haut():
    pos, R = mn.pose_main(_main(+1), "droite")
    assert np.allclose(pos, [0, 1.0, -0.05])
    assert np.allclose(R, np.eye(3), atol=1e-6)                      # controller -Z = finger direction, +Y = back of the hand


def test_main_gauche_a_plat_donne_la_meme_orientation():
    assert np.allclose(mn.pose_main(_main(-1), "gauche")[1], np.eye(3), atol=1e-6)


def test_rotation_reste_d_equerre_avec_une_main_quelconque():
    rng = np.random.default_rng(1); p = _main(+1) + rng.normal(0, 0.004, (26, 3))
    R = mn.pose_main(p, "droite")[1]
    assert np.allclose(R.T @ R, np.eye(3), atol=1e-9) and np.linalg.det(R) > 0.999


def test_quaternion_w_x_y_z():
    assert np.allclose(mn.quaternion(np.eye(3)), [1, 0, 0, 0])
    R = np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0.0]])               # +90° around y
    assert np.allclose(mn.quaternion(R), [np.sqrt(0.5), 0, np.sqrt(0.5), 0])
    R = np.diag([-1.0, 1.0, -1.0])                                   # 180° around y (negative trace)
    assert np.allclose(np.abs(mn.quaternion(R)), [0, 0, 1, 0], atol=1e-9)


def test_texte_passe_dans_le_repere_brut_et_marque_la_main_absente():
    S = np.eye(4); S[:3, :3] = [[0, 0, 1], [0, 1, 0], [-1, 0, 0]]; S[:3, 3] = [1.0, -0.5, 2.0]
    lignes = mn.texte({"droite": _main(+1).tolist()}, S).splitlines()
    assert lignes[0].split() == ["0", "0", "0", "0", "0", "1", "0", "0", "0", "0"]      # left hand absent
    v = [float(x) for x in lignes[1].split()]
    assert v[0] == 1 and v[1] == 1
    assert np.allclose(v[2:5], S[:3, :3] @ [0, 1.0, -0.05] + S[:3, 3], atol=1e-4)
    assert np.allclose(v[5:9], [np.sqrt(0.5), 0, np.sqrt(0.5), 0], atol=1e-4)
    assert v[9] == 0.0


def test_texte_sans_repere_ou_main_incomplete_ne_donne_aucune_manette():
    assert all(l.split()[1] == "0" for l in mn.texte({"droite": _main(+1).tolist()}, None).splitlines())
    assert all(l.split()[1] == "0" for l in mn.texte({"droite": _main(+1)[:10].tolist()}, np.eye(4)).splitlines())
    assert len(mn.texte({}, np.eye(4)).splitlines()) == 2


def test_correction_deplace_la_manette_dans_son_propre_repere():
    # flat right hand (controller = identity); correction: 90° around y, then 2 cm towards the back of the controller
    Rd = [[0, 0, 1], [0, 1, 0], [-1, 0, 0]]
    lignes = mn.texte({"droite": _main(+1).tolist()}, np.eye(4), {"droite": dict(R=Rd, t=[0, 0, 0.02])}).splitlines()
    v = [float(x) for x in lignes[1].split()]
    assert np.allclose(v[2:5], [0, 1.0, -0.03], atol=1e-4)
    assert np.allclose(v[5:9], [np.sqrt(0.5), 0, np.sqrt(0.5), 0], atol=1e-4)


def test_correction_illisible_est_ignoree():
    a = mn.texte({"droite": _main(+1).tolist()}, np.eye(4), {"droite": dict(R="x", t=[0, 0])})
    assert a == mn.texte({"droite": _main(+1).tolist()}, np.eye(4))


def test_reglage_retrouve_la_correction_a_partir_de_releves_du_jeu():
    from outils_essai import regle_pilote as rp
    rng = np.random.default_rng(3)
    a = np.radians(30); Rd = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]]); td = np.array([0.02, -0.01, 0.05])
    M = np.array([[-1, 0, 0], [0, 1, 0], [0, 0, -1.0]])              # game axes (side, up, look) expressed in the controller's axes
    releves = []
    for i in range(60):
        q, _r = np.linalg.qr(rng.normal(size=(3, 3))); q *= np.sign(np.linalg.det(q)); dep = rng.normal(0, 0.2, 3)
        pts = _main(+1) @ q.T + dep                                   # tracked hand, in the car
        pos, R = mn.pose_main(pts, "droite")
        # driver bones: where the tracked joints would be if the controller were corrected by the inverse of (Rd, td)
        Ri, ti = Rd.T, -Rd.T @ td
        os_ = {o: ((((pts[j] - pos) @ R) @ Ri.T + ti) @ R.T + pos).tolist() for o, j in zip(rp.OS["droite"], rp.ARTICULATIONS)}
        G = R @ M
        r = {o: [p, [0, 0, 0], [0, 0, 0], [0, 0, 0]] for o, p in os_.items()}
        r["manette1"] = dict(active=True, voiture=[pos.tolist(), G[:, 0].tolist(), G[:, 1].tolist(), G[:, 2].tolist()])
        r["droite"] = pts.tolist(); r["t"] = i * 0.011
        releves.append(r)
    c = rp.calcule(releves)["droite"]
    assert np.allclose(c["R"], Rd, atol=1e-6) and np.allclose(c["t"], td, atol=1e-6)
    assert c["dispersion_os_cm"] < 0.01 and c["reste_cm"] < 0.01


def _volant_et_main():
    from volant.manettes import Tenue
    v = dict(centre=[0.0, 1.0, -0.4], axe=[0.0, 0.0, 1.0], midi=[0.0, 1.0, 0.0], rayon=0.14)
    sur = [[-0.125 + 0.001 * i, 1.0, -0.4] for i in range(26)]            # palm at 9 o'clock on the rim
    loin = [[-0.125 + 0.001 * i, 1.0, -0.1] for i in range(26)]           # 30 cm in front of the wheel
    return Tenue(), v, sur, loin


def test_main_perdue_reste_sur_la_jante_et_tourne_avec_le_volant():
    t, v, sur, _ = _volant_et_main()
    assert t.passe({"gauche": sur}, v, 0.0, 0.0)["gauche"] == sur
    out = t.passe({}, v, 90.0, 5.0)["gauche"]                             # lost for 5 s, wheel turned a quarter turn
    assert np.allclose(out[0], [0.0, 1.0 - 0.125, -0.4], atol=1e-6)       # 9 o'clock -> 6 o'clock around the axis


def test_main_vue_loin_un_instant_reste_sur_la_jante_puis_est_liberee():
    t, v, sur, loin = _volant_et_main()
    t.passe({"gauche": sur}, v, 0.0, 0.0)
    assert t.passe({"gauche": loin}, v, 0.0, 0.1)["gauche"] == sur
    assert t.passe({"gauche": loin}, v, 0.0, 0.6)["gauche"] == sur
    assert t.passe({"gauche": loin}, v, 0.0, 1.2)["gauche"] == loin       # seen away for more than a second in a row


def test_fausse_detection_qui_saute_ne_libere_jamais_la_main():
    t, v, sur, loin = _volant_et_main()
    t.passe({"gauche": sur}, v, 0.0, 0.0)
    autre = [[p[0] + 0.3, p[1], p[2]] for p in loin]
    for k in range(40):                                                   # 4 s of detections jumping by 30 cm
        out = t.passe({"gauche": loin if k % 2 else autre}, v, 0.0, 0.1 * (k + 1))
    assert out["gauche"] == sur


def test_main_jamais_vue_sur_la_jante_est_donnee_telle_quelle():
    t, v, _, loin = _volant_et_main()
    assert t.passe({"droite": loin}, v, 0.0, 0.0)["droite"] == loin
    assert t.passe({}, v, 0.0, 0.1) == {}
