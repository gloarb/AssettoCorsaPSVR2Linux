import json, threading
import numpy as np
from volant import publie


def test_un_lecteur_concurrent_ne_voit_jamais_de_json_tronque(tmp_path):
    f = str(tmp_path / "piece.json"); publie.ecrit_atomique(f, {"t": 0})
    fini = threading.Event()

    def ecrivain():
        for i in range(3000):
            publie.ecrit_atomique(f, publie.message(i, np.eye(4), {"centre": [0.1] * 3, "axe": [0.2] * 3, "midi": [0.3] * 3, "rayon": 0.14}, True))
        fini.set()

    threading.Thread(target=ecrivain).start()
    lus = 0
    while lus < 1000 or not fini.is_set():
        json.loads(open(f).read()); lus += 1
    assert lus >= 1000


def test_pose_invalide_donne_casque_null():
    m = publie.message(1.5, None, None, None)
    assert m == {"t": 1.5, "casque": None, "volant": None, "repere_ok": None}


def test_casque_est_la_matrice_3x4_ligne_par_ligne():
    T = np.eye(4); T[:3, 3] = [1, 2, 3]
    assert publie.message(0, T, None, None)["casque"] == [1, 0, 0, 1, 0, 1, 0, 2, 0, 0, 1, 3]


def test_repere_faux_apres_cinq_ecarts_puis_vrai():
    c = publie.Controle()
    assert c.etat is None
    for _ in range(4):
        c.ajoute(0.05)
    assert c.etat is not False
    c.ajoute(0.05)
    assert c.etat is False
    c.ajoute(0.004)
    assert c.etat is True


def test_un_ecart_isole_ne_fait_pas_basculer():
    c = publie.Controle()
    for e in (0.005, 0.05, 0.005, 0.05, 0.05, 0.05, 0.05, 0.005):
        c.ajoute(e)
    assert c.etat is True


def _tete(t):
    """Swaying head: sinusoidal translation and yaw."""
    a = 0.4 * np.sin(2.1 * t); T = np.eye(4)
    T[:3, :3] = [[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]]
    T[:3, 3] = [0.08 * np.sin(1.7 * t), 1.4 + 0.02 * np.sin(3 * t), 0.05 * np.cos(1.3 * t)]
    return T


def _vu_de_la_tete(p, t):
    T = _tete(t); return T[:3, :3].T @ (p - T[:3, 3])


def test_estime_retard_retrouve_45_ms():
    fixe = np.array([0.1, 1.0, -0.5])
    poses = [(t, _tete(t)) for t in np.arange(0, 10, 0.002)]
    obs = [(t, _vu_de_la_tete(fixe, t - 0.045)) for t in np.arange(0.5, 9.5, 1 / 60)]
    assert abs(publie.estime_retard(dict(poses=poses, observations=obs)) - 0.045) < 0.005


def test_main_immobile_dans_la_piece_reste_stable_quand_la_tete_bouge():
    h = publie.Historique(); paume = np.array([-0.1, 1.05, -0.45]); sorties = []
    for t in np.arange(0, 4, 0.002):
        h.ajoute(t, _tete(t))
        if t > 0.5 and round(t / 0.002) % 8 == 0:                                   # one hand frame every 16 ms, seen 45 ms earlier
            j = [list(_vu_de_la_tete(paume, t - 0.045)) + [0, 0, 0, 1]] * 26
            sorties.append(publie.mains_piece({"gauche": j}, h.pose(t - 0.045))["gauche"][0])
    assert np.abs(np.array(sorties) - paume).max() < 0.005


def test_mains_absentes_ou_pose_inconnue():
    assert publie.mains_piece({"t": 1}, np.eye(4)) == {}
    assert publie.mains_piece({"gauche": [[0, 0, 0, 0, 0, 0, 1]] * 26}, None) == {}
    assert publie.Historique().pose(1.0) is None


def _main(p):
    return (np.zeros((26, 3)) + np.asarray(p, float)).tolist()


def test_filtre_un_saut_isole_est_ignore():
    f = publie.FiltreMains(); G = [0.0, 1.0, -0.4]
    for k in range(10):
        assert "gauche" in f.passe({"gauche": _main(G)}, k / 60)
    assert f.passe({"gauche": _main([0.5, 1.3, -0.9])}, 10 / 60) == {}          # the hand "goes elsewhere" for one frame
    assert "gauche" in f.passe({"gauche": _main(G)}, 11 / 60)


def test_filtre_un_vrai_deplacement_rapide_est_accepte_apres_confirmation():
    f = publie.FiltreMains(); t = 0.0
    for k in range(10):
        f.passe({"gauche": _main([0.0, 1.0, -0.4])}, t); t += 1 / 60
    vus = []
    for k in range(10):                                                           # the hand really is elsewhere, steadily
        vus.append("gauche" in f.passe({"gauche": _main([0.4, 1.2, -0.5])}, t)); t += 1 / 60
    assert not vus[0] and vus[-1] and sum(vus) >= 4


def test_filtre_mouvement_normal_passe_sans_delai():
    f = publie.FiltreMains()
    for k in range(60):                                                           # 1.2 m/s
        assert "droite" in f.passe({"droite": _main([0.02 * k, 1.0, -0.4])}, k / 60)


def test_filtre_etiquettes_gauche_droite_inversees_sont_remises():
    f = publie.FiltreMains(); G, D = [-0.15, 1.0, -0.4], [0.15, 1.0, -0.4]
    for k in range(10):
        f.passe({"gauche": _main(G), "droite": _main(D)}, k / 60)
    r = f.passe({"gauche": _main(D), "droite": _main(G)}, 10 / 60)
    assert np.allclose(r["gauche"][0], G) and np.allclose(r["droite"][0], D)
    r = f.passe({"gauche": _main(D)}, 11 / 60)                                    # a single hand, mislabelled
    assert "gauche" not in r and np.allclose(r["droite"][0], D)


def test_filtre_apres_une_longue_absence_la_main_est_reprise_ou_qu_elle_soit():
    f = publie.FiltreMains()
    f.passe({"gauche": _main([0.0, 1.0, -0.4])}, 0.0)
    assert "gauche" in f.passe({"gauche": _main([0.4, 1.2, -0.5])}, 1.0)


def test_ecrit_texte_remplace_le_fichier_d_un_coup(tmp_path):
    from volant import publie
    f = tmp_path / "g.txt"
    publie.ecrit_texte(str(f), "0 0 0.1000 0.2000 0.200\n"); publie.ecrit_texte(str(f), "")
    assert f.read_text() == "" and [x.name for x in tmp_path.iterdir()] == ["g.txt"]
