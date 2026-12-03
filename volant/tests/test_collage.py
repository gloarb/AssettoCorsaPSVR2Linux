"""The gluing formula is written only once, in Lua (lua/PSVR2Mains/collage.lua), and tested here as is."""
import os
import numpy as np
import lupa

RACINE = os.path.join(os.path.dirname(__file__), "..", "..", "lua", "PSVR2Mains")
lua = lupa.LuaRuntime(unpack_returned_tuples=True)
collage = lua.execute(open(os.path.join(RACINE, "collage.lua")).read())


def _unit(v):
    v = np.asarray(v, float); return v / np.linalg.norm(v)


def _volant(centre, inclinaison_deg, rayon):
    a = np.radians(inclinaison_deg)
    axe = np.array([0.0, np.sin(a), -np.cos(a)])            # towards the driver (car z points forward)
    midi = np.array([0.0, np.cos(a), np.sin(a)])
    return dict(centre=np.asarray(centre, float), axe=axe, midi=midi, rayon=rayon)


def _sur(v, heure, dr=0.0, dz=0.0):
    """Point at the given clock position (12 = top, clockwise seen from the driver)."""
    phi = np.radians(heure * 30.0)
    droite = np.cross(v["axe"], v["midi"])
    return v["centre"] + (v["rayon"] + dr) * (np.cos(phi) * v["midi"] - np.sin(phi) * droite) + dz * v["axe"]


def _lua(v):
    return lua.table_from({k: (lua.table_from(list(map(float, x))) if k != "rayon" else float(x)) for k, x in v.items()})


def _colle(points, reel, jeu):
    r, w = collage.colle(lua.table_from([lua.table_from(list(map(float, p))) for p in points]), _lua(reel), _lua(jeu))
    return np.array([[r[i + 1][1], r[i + 1][2], r[i + 1][3]] for i in range(len(points))]), w


REEL = _volant([0.35, 0.64, 0.35], 26, 0.125)
JEU = _volant([0.352, 0.642, 0.351], 26 - 15, 0.12)
MAIN = np.array([[0, 0, 0], [0.0, -0.06, 0.02], [0.03, 0.05, -0.01], [-0.02, 0.08, 0.0]])       # palm then three other points


def test_paume_sur_la_jante_a_10_h_est_collee_sur_la_jante_du_jeu_a_10_h():
    r, w = _colle(_sur(REEL, 10) + MAIN, REEL, JEU)
    assert w == 1.0
    assert np.linalg.norm(r[0] - _sur(JEU, 10)) < 0.002


def test_ecarts_radial_et_axial_conserves():
    r, _ = _colle(_sur(REEL, 3, dr=0.02, dz=0.03) + MAIN, REEL, JEU)
    assert np.linalg.norm(r[0] - _sur(JEU, 3, dr=0.02, dz=0.03)) < 0.002


def test_main_loin_de_la_jante_inchangee():
    p = _sur(REEL, 2, dr=0.20) + MAIN
    r, w = _colle(p, REEL, JEU)
    assert w == 0.0 and np.allclose(r, p)


def test_a_9_cm_la_main_est_entre_les_deux():
    p = _sur(REEL, 2, dr=0.09) + MAIN
    r, w = _colle(p, REEL, JEU)
    assert 0.3 < w < 0.7
    plein = _sur(JEU, 2, dr=0.09)
    assert np.linalg.norm(r[0] - (p[0] + w * (plein - p[0]))) < 0.002


def test_la_main_reste_rigide():
    p = _sur(REEL, 10) + MAIN
    r, _ = _colle(p, REEL, JEU)
    for i in range(1, len(MAIN)):
        assert abs(np.linalg.norm(r[i] - r[0]) - np.linalg.norm(p[i] - p[0])) < 1e-6


def test_continuite_pas_de_saut():
    prec = None
    for dr in np.arange(-0.05, 0.25, 0.001):
        r, _ = _colle(_sur(REEL, 10, dr=dr) + MAIN, REEL, JEU)
        if prec is not None:
            assert np.abs(r - prec).max() < 0.005
        prec = r


def test_main_au_centre_du_moyeu_ne_plante_pas():
    p = REEL["centre"] + MAIN * 0
    r, w = _colle(p, REEL, JEU)
    assert w == 0.0 and np.isfinite(r).all()


def test_tourne_fait_glisser_la_main_le_long_de_la_jante():
    pts = lua.table_from([lua.table_from(list(map(float, _sur(JEU, 12))))])
    r = collage.tourne(pts, _lua(JEU), -np.radians(90))          # a quarter turn to the right, seen from the driver
    assert np.linalg.norm(np.array([r[1][1], r[1][2], r[1][3]]) - _sur(JEU, 3)) < 1e-6


def test_calage_attend_le_controle_du_repere_puis_se_passe_de_lui():
    assert collage.repereVerifie(True, 0.0)
    assert not collage.repereVerifie(False, 100.0)          # the wheel has moved: never
    assert not collage.repereVerifie(None, 3.0)             # no check yet: wait
    assert collage.repereVerifie(None, 15.0)                # label never seen: do not block forever


def test_donnees_trop_vieilles_ne_sont_pas_dessinees():
    assert collage.frais(0.1) and not collage.frais(0.6) and not collage.frais(None)


def test_main_collee_puis_vue_loin_un_instant_reste_collee():
    # a single detection away from the rim is not enough to unglue a hand that was holding the wheel
    assert collage.garde(1.0, 0.0, 0.1) is True
    assert collage.garde(1.0, 0.3, collage.DOUTE_S - 0.01) is True


def test_main_vue_loin_assez_longtemps_est_liberee():
    assert collage.garde(1.0, 0.0, collage.DOUTE_S + 0.01) is False


def test_main_jamais_collee_ou_encore_collee_n_est_pas_retenue():
    assert collage.garde(0.2, 0.0, 0.0) is False      # it was not on the rim
    assert collage.garde(None, 0.0, 0.0) is False     # never seen
    assert collage.garde(1.0, 0.9, 0.0) is False      # still on the rim: the pose as seen is used


def test_passage_utilisable_pour_le_dessin_avant_d_etre_valide_pour_le_calage():
    assert collage.dessinable(False, collage.MINIMUM_DESSIN) is True
    assert collage.dessinable(False, collage.MINIMUM_DESSIN - 1) is False
    assert collage.dessinable(True, 0) is True


def test_une_detection_qui_saute_remet_le_doute_a_zero():
    assert collage.doute(0.4, 0.1, 0.01) == 0.5            # seen away consistently: the doubt grows
    assert collage.doute(0.4, 0.1, collage.SAUT_M + 0.01) == 0     # it jumped: false detection, start again from zero
    assert collage.doute(0.0, 0.1, None) == 0.1            # first frame seen away
