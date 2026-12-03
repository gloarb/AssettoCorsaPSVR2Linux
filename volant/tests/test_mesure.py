import json
import numpy as np
from volant import mesure_volant as mv

CENTRE = np.array([0.1, 1.0, -0.5]); AXE = np.array([0.0, np.sin(np.radians(25)), np.cos(np.radians(25))])
U = np.cross(AXE, [0.0, 1.0, 0.0]); U /= np.linalg.norm(U); V = np.cross(AXE, U)
HAUT = np.array([0.0, 1.0, 0.0])
MIDI = HAUT - (HAUT @ AXE) * AXE; MIDI /= np.linalg.norm(MIDI)


def _sur_volant(angle_deg, rayon, phase=0.0):
    a = np.radians(angle_deg + phase)
    return CENTRE + rayon * (np.cos(a) * U + np.sin(a) * V)


def _observations(plage=100, n=240, graine=1, avec_ruban=True, avec_etiquette=True, decalage_etiquette=0.008):
    rng = np.random.default_rng(graine); obs = []
    for ang in plage * np.sin(np.linspace(0, 4 * np.pi, n)):
        pts = [np.array([0.6, 1.3, -0.9]), np.array([-0.4, 1.5, -1.0]),                 # fixed clutter far away
               _sur_volant(0, 0.05, 40) + rng.normal(0, 0.002, 3)]                       # clutter near the hub
        if avec_ruban and rng.random() > 0.2:
            pts.append(_sur_volant(ang, 0.14, 90) + rng.normal(0, 0.0015, 3))
        etq = None
        if avec_etiquette and rng.random() > 0.05:
            a = np.radians(ang)
            axe = AXE + rng.normal(0, 0.03, 3)
            etq = dict(centre=_sur_volant(ang, decalage_etiquette, 10) + rng.normal(0, 0.001, 3),
                       axe=axe / np.linalg.norm(axe), x=np.cos(a) * U + np.sin(a) * V)
        obs.append(dict(angle=float(ang), points=pts, etiquette=etq))
    return obs


def _angle(a, b):
    return np.degrees(np.arccos(np.clip(np.dot(a, b) / np.linalg.norm(a) / np.linalg.norm(b), -1, 1)))


def test_etiquette_decentree_de_8_mm_centre_retrouve_par_la_rotation():
    r = mv.mesure(_observations(), tete=CENTRE + 0.5 * AXE)
    assert r["ok"], r.get("raison")
    assert np.linalg.norm(np.array(r["centre"]) - CENTRE) < 0.003
    assert _angle(r["axe"], AXE) < 2
    assert _angle(r["midi"], MIDI) < 3
    assert r["sens"] in (1.0, -1.0)


def test_rayon_mesure_par_le_ruban():
    r = mv.mesure(_observations(), tete=CENTRE + 0.5 * AXE)
    assert r["rayon_mesure"] is True and abs(r["rayon"] - 0.14) < 0.005


def test_sans_ruban_le_rayon_du_g29_est_pris_par_defaut():
    r = mv.mesure(_observations(avec_ruban=False), tete=CENTRE + 0.5 * AXE)
    assert r["ok"] and r["rayon_mesure"] is False and r["rayon"] == 0.14


def test_volant_peu_tourne_prend_le_centre_de_l_etiquette():
    r = mv.mesure(_observations(plage=8), tete=CENTRE + 0.5 * AXE)
    assert r["ok"]
    assert np.linalg.norm(np.array(r["centre"]) - CENTRE) < 0.012        # up to the sticking error of the label (8 mm)
    assert r["centre_par_rotation"] is False


def test_sans_etiquette_refus_et_ancien_fichier_conserve(tmp_path):
    f = tmp_path / "volant.json"; f.write_text('{"ancien": true}')
    r = mv.mesure(_observations(avec_etiquette=False), tete=CENTRE + 0.5 * AXE)
    assert not r["ok"] and "label" in r["raison"]
    assert mv.enregistre(r, str(f)) is False
    assert json.loads(f.read_text()) == {"ancien": True}


def test_sans_observation_est_refuse_avec_message():
    r = mv.mesure([], tete=None)
    assert not r["ok"] and r["raison"]


def test_enregistre_ecrit_une_mesure_valide(tmp_path):
    f = tmp_path / "volant.json"
    assert mv.enregistre(mv.mesure(_observations(), tete=CENTRE + 0.5 * AXE), str(f)) is True
    d = json.loads(f.read_text())
    assert set(d) >= {"centre", "axe", "midi", "sens", "rayon", "rayon_mesure", "centre_par_rotation", "dispersion_mm", "plage_angle_deg", "nb_etiquettes", "date"}


def test_etiquettes_lues_ailleurs_sont_ecartees():
    """Real case: the label PDF shown on a screen was read 40 % of the time."""
    obs = _observations()
    rng = np.random.default_rng(5)
    for o in obs[::5] + obs[1::5]:
        o["etiquette"] = dict(centre=np.array([-0.24, 1.14, -0.83]) + rng.normal(0, 0.002, 3), axe=np.array([0.0, 0.0, 1.0]), x=np.array([1.0, 0, 0]))
    r = mv.mesure(obs, tete=CENTRE + 0.5 * AXE)
    assert r["ok"], r.get("raison")
    assert np.linalg.norm(np.array(r["centre"]) - CENTRE) < 0.004
    assert r["dispersion_mm"] < 15
    assert r["nb_ecartees"] > 80


def test_points_clairs_disperses_ne_passent_pas_pour_le_ruban():
    """Real case: buttons and fingers near the rim gave a diameter of 24.7 then 30.6 cm."""
    obs = _observations(avec_ruban=False)
    rng = np.random.default_rng(3)
    for o in obs:
        o["points"].append(_sur_volant(o["angle"], rng.uniform(0.105, 0.165), 90))
    r = mv.mesure(obs, tete=CENTRE + 0.5 * AXE)
    assert r["rayon_mesure"] is False and r["rayon"] == 0.14


def test_le_decalage_de_l_etiquette_permet_de_retrouver_le_centre_d_une_seule_lecture():
    obs = _observations()
    r = mv.mesure(obs, tete=CENTRE + 0.5 * AXE)
    assert r["decalage_etiquette"] is not None
    e = next(o["etiquette"] for o in obs if o["etiquette"])
    assert np.linalg.norm(mv.centre_par_etiquette(e, r["decalage_etiquette"]) - CENTRE) < 0.004


def test_volant_peu_tourne_avec_decalage_connu_retrouve_le_vrai_centre():
    """New SteamVR session: the room frame has changed, the wheel is located again without turning it."""
    d = mv.mesure(_observations(), tete=CENTRE + 0.5 * AXE)["decalage_etiquette"]
    r = mv.mesure(_observations(plage=8, graine=7), tete=CENTRE + 0.5 * AXE, decalage=d)
    assert r["ok"] and np.linalg.norm(np.array(r["centre"]) - CENTRE) < 0.003
    assert r["decalage_etiquette"] == d


TETE = CENTRE + 0.5 * AXE


def test_volant_presque_immobile_un_point_fixe_a_bon_rayon_ne_passe_pas_pour_le_ruban():
    # without rotation every fixed point "follows the angle": a button 12 cm from the centre must not give the rim radius
    obs = _observations(plage=3, avec_ruban=False)
    for o in obs:
        o["points"].append(_sur_volant(0, 0.12, 200))
    r = mv.mesure(obs, tete=TETE)
    assert r["ok"] and not r["rayon_mesure"] and r["rayon"] == mv.RAYON_G29_M


def test_nouvelle_mesure_sans_ruban_garde_le_rayon_et_le_sens_deja_mesures():
    ancien = dict(rayon=0.152, rayon_mesure=True, sens=-1.0)
    r = mv.mesure(_observations(plage=3, avec_ruban=False), tete=TETE)
    c = mv.complete(r, ancien)
    assert c["rayon"] == 0.152 and c["rayon_mesure"] is True and c["sens"] == -1.0
    assert c["centre"] == r["centre"]
    r2 = mv.mesure(_observations(plage=100), tete=TETE)                      # a real measurement is not overwritten by the old one
    c2 = mv.complete(r2, ancien)
    assert c2["rayon"] == r2["rayon"] and c2["sens"] == r2["sens"]
    assert mv.complete(r, None) == r
