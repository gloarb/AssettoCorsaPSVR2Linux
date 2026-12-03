import json
from volant import reglages as rg


def test_sans_fichier_les_reglages_sont_ceux_du_g29(tmp_path):
    r = rg.charge(str(tmp_path / "absent.json"))
    assert r == dict(nom_volant="Logitech G29 Driving Force Racing Wheel", course_deg=900.0, rayon_jante_m=0.14, mains_pilote=False)


def test_fichier_partiel_complete_par_les_valeurs_par_defaut(tmp_path):
    f = tmp_path / "r.json"; f.write_text(json.dumps({"nom_volant": "Thrustmaster T300RS", "course_deg": 1080}))
    r = rg.charge(str(f))
    assert r["nom_volant"] == "Thrustmaster T300RS" and r["course_deg"] == 1080.0 and r["rayon_jante_m"] == 0.14


def test_valeurs_absurdes_ou_fichier_illisible_sont_ignores(tmp_path):
    f = tmp_path / "r.json"; f.write_text(json.dumps({"course_deg": 5, "rayon_jante_m": 2.0, "nom_volant": ""}))
    assert rg.charge(str(f)) == rg.DEFAUT
    f.write_text("{not json")
    assert rg.charge(str(f)) == rg.DEFAUT


def test_enregistre_puis_charge(tmp_path):
    f = str(tmp_path / "r.json")
    rg.enregistre(dict(nom_volant="Fanatec CSL DD", course_deg=1080.0, rayon_jante_m=0.15), f)
    assert rg.charge(f) == dict(nom_volant="Fanatec CSL DD", course_deg=1080.0, rayon_jante_m=0.15, mains_pilote=False)


def _peripherique(racine, n, nom, abs_hex):
    d = racine / f"event{n}" / "device"; (d / "capabilities").mkdir(parents=True)
    (d / "name").write_text(nom + "\n"); (d / "capabilities" / "abs").write_text(abs_hex + "\n")


def test_volants_branches_ne_liste_que_les_peripheriques_a_axe_x(tmp_path):
    _peripherique(tmp_path, 3, "Keyboard", "0")
    _peripherique(tmp_path, 22, "Logitech G29 Driving Force Racing Wheel", "30027")
    _peripherique(tmp_path, 7, "Pedals only", "6")                     # Y and Z axes, no X
    assert rg.volants_branches(str(tmp_path)) == [("Logitech G29 Driving Force Racing Wheel", "/dev/input/event22")]


def test_trouve_volant_suit_le_nom_des_reglages(tmp_path):
    from volant import acquisition
    _peripherique(tmp_path, 4, "Thrustmaster T300RS", "3")
    _peripherique(tmp_path, 22, "Logitech G29 Driving Force Racing Wheel", "30027")
    assert acquisition.trouve_volant("Thrustmaster T300RS", racine=str(tmp_path)) == "/dev/input/event4"
    assert acquisition.trouve_volant("Unknown", racine=str(tmp_path)) is None


def test_angle_utilise_la_course_des_reglages():
    from volant import acquisition
    assert acquisition.angle_deg(65535, 0, 65535, course=1080.0) == 540.0


def test_mains_pilote_est_coupe_par_defaut_et_ne_s_active_que_sur_un_vrai_booleen(tmp_path):
    import json
    from volant import reglages
    f = tmp_path / "r.json"
    assert reglages.charge(str(f))["mains_pilote"] is False
    f.write_text(json.dumps({"mains_pilote": True})); assert reglages.charge(str(f))["mains_pilote"] is True
    f.write_text(json.dumps({"mains_pilote": "yes"})); assert reglages.charge(str(f))["mains_pilote"] is False
