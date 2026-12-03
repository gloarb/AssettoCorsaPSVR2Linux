"""Measures where the real wheel is in the room: the wheel is turned, the label on its hub describes a circle.
   usage: python -m volant.mesure_volant [duration_s=30]
          python -m volant.mesure_volant --replay DIRECTORY [output.json]     (offline, on an enregistre_brut recording)"""
import datetime, json, os, sys, time
import numpy as np
from .geometrie import ajuste_cercle, midi_et_sens

from . import reglages
FICHIER = os.path.join(reglages.DOSSIER, "volant.json")
ETIQUETTES_MIN = 20
RAYON_GROUPE_M = 0.04
PLAGE_ROTATION_DEG = 60.0       # above this range, the centre is that of the circle described by the label
RAYON_G29_M = 0.14
RUBAN_R_MIN, RUBAN_R_MAX, RUBAN_DZ = 0.10, 0.17, 0.03
RUBAN_MIN = 20
HAUT = np.array([0.0, 1.0, 0.0])


def _refus(raison, **extra):
    return dict(ok=False, raison=raison, **extra)


def _rayon_par_le_ruban(obs, centre, axe, sens):
    """Rim radius: distance to the centre of the bright points close to the wheel plane that rotate with it."""
    e1 = np.cross(axe, HAUT); e1 /= np.linalg.norm(e1); e2 = np.cross(axe, e1)
    r, dphi = [], []
    for o in obs:
        for p in o["points"]:
            q = np.asarray(p, float) - centre; dz = q @ axe; qr = q - dz * axe; d = np.linalg.norm(qr)
            if abs(dz) < RUBAN_DZ and RUBAN_R_MIN < d < RUBAN_R_MAX:
                r.append(d); dphi.append(np.arctan2(qr @ e2, qr @ e1) - sens * np.radians(o["angle"]))
    if len(r) < RUBAN_MIN:
        return None
    r, z = np.array(r), np.exp(1j * np.array(dphi))
    ecart = np.abs(np.angle(z / np.exp(1j * np.angle(z.mean()))))
    bons = ecart < np.radians(15)                       # same position on the wheel at every angle = the tape
    if bons.sum() < RUBAN_MIN:
        return None
    if np.std(r[bons]) > 0.006:                         # a tape sits at a constant radius; otherwise these are buttons or fingers
        return None
    return float(np.median(r[bons]))


def centre_par_etiquette(e, decalage):
    """Rotation centre of the wheel from one reading of the label and its offset (label frame: x, axis^x, axis)."""
    c, x, axe = (np.asarray(e[k], float) for k in ("centre", "x", "axe"))
    if decalage is None:
        return c
    return c + decalage[0] * x + decalage[1] * np.cross(axe, x) + decalage[2] * axe


def mesure(observations, tete=None, decalage=None, rayon_defaut=RAYON_G29_M):
    """observations: list of dict(angle=degrees, points=[3D points in the room], etiquette=dict(centre, axe, x) or None).
    tete: headset position in the room (orients the axis towards the driver)."""
    if not observations:
        return _refus("no usable frame (headset not tracked or cameras silent)")
    E = [o for o in observations if o.get("etiquette")]
    if len(E) < ETIQUETTES_MIN:
        return _refus(f"label read on only {len(E)} frames (minimum {ETIQUETTES_MIN}): is it flat and visible?", nb_etiquettes=len(E))
    C = np.array([o["etiquette"]["centre"] for o in E])
    # the label may be read somewhere else (its PDF shown on a screen): keep the largest cluster, within 4 cm
    ech = C[:: max(1, len(C) // 200)]
    germe = ech[np.argmax([(np.linalg.norm(C - c, axis=1) < RAYON_GROUPE_M).sum() for c in ech])]
    garde = np.linalg.norm(C - germe, axis=1) < RAYON_GROUPE_M
    nb_ecartees = int((~garde).sum())
    E = [o for o, g in zip(E, garde) if g]
    if len(E) < ETIQUETTES_MIN:
        return _refus(f"label read at the same place on only {len(E)} frames (minimum {ETIQUETTES_MIN})", nb_etiquettes=len(E))
    C = C[garde]; angles = np.array([o["angle"] for o in E])
    axe = np.median([o["etiquette"]["axe"] for o in E], axis=0); axe /= np.linalg.norm(axe)
    plage = float(angles.max() - angles.min())
    centre, par_rotation = np.median(C, axis=0), False
    if plage >= PLAGE_ROTATION_DEG:
        c = ajuste_cercle(C)
        if c["rayon"] < 0.03 and c["erreur_rms"] < 0.003:
            centre, par_rotation = c["centre"], True
    if par_rotation:      # constant offset between the label and the rotation centre, in the label frame
        D = [(centre - o["etiquette"]["centre"]) for o in E]
        decalage = np.median([[d @ o["etiquette"]["x"], d @ np.cross(o["etiquette"]["axe"], o["etiquette"]["x"]), d @ o["etiquette"]["axe"]]
                              for d, o in zip(D, E)], axis=0).tolist()
    elif decalage is not None:
        centre = np.median([centre_par_etiquette(o["etiquette"], decalage) for o in E], axis=0)
    if tete is not None and (np.asarray(tete, float) - centre) @ axe < 0:
        axe = -axe
    dispersion = float(np.sqrt(np.mean(np.sum((C - np.median(C, axis=0)) ** 2, axis=1))))
    midi = HAUT - (HAUT @ axe) * axe; midi /= np.linalg.norm(midi)
    sens = midi_et_sens(centre, axe, centre + np.array([o["etiquette"]["x"] for o in E]), angles)[1] if plage >= 10 else 1.0
    # without real rotation any fixed point "follows the angle": the tape is only trusted if the wheel has turned
    rayon = _rayon_par_le_ruban(observations, centre, axe, sens) if plage >= PLAGE_ROTATION_DEG else None
    return dict(ok=True, centre=np.asarray(centre).tolist(), axe=axe.tolist(), midi=midi.tolist(), sens=sens,
                rayon=rayon if rayon else rayon_defaut, rayon_mesure=rayon is not None, centre_par_rotation=par_rotation,
                dispersion_mm=dispersion * 1000, decalage_etiquette=decalage, plage_angle_deg=plage, nb_etiquettes=len(E), nb_ecartees=nb_ecartees,
                date=datetime.datetime.now().isoformat(timespec="seconds"))


def complete(resultat, ancien):
    """A measurement made without tape or without rotation keeps the radius and direction already measured (old file)."""
    if not ancien or not resultat.get("ok"):
        return resultat
    r = dict(resultat)
    if not r["rayon_mesure"] and ancien.get("rayon_mesure"):
        r["rayon"], r["rayon_mesure"] = ancien["rayon"], True
    if r["plage_angle_deg"] < 10 and "sens" in ancien:
        r["sens"] = ancien["sens"]
    return r


def enregistre(resultat, chemin=FICHIER):
    """Writes the measurement (atomically) only if it is valid; otherwise the old file is kept."""
    if not resultat.get("ok"):
        return False
    tmp = chemin + ".tmp"
    with open(tmp, "w") as f:
        json.dump({k: v for k, v in resultat.items() if k != "ok"}, f, indent=1)
    os.replace(tmp, chemin)
    return True


def analyse(obs, tete, n=0, sans_pose=0, sans_angle=0, chemin=FICHIER):
    """Computes, saves if valid, and prints the report."""
    lues = sum(1 for o in obs if o["etiquette"])
    print(f"{n} frames; {sans_pose} without headset pose; {sans_angle} without wheel angle; label read {lues} times")
    res = mesure(obs, tete=tete, rayon_defaut=reglages.charge()["rayon_jante_m"])
    if not res["ok"]:
        print("MEASUREMENT REJECTED:", res["raison"], "- the previous measurement is kept.")
    else:
        enregistre(res, chemin)
        print(f"MEASUREMENT SAVED: centre {np.round(res['centre'], 3).tolist()} m; "
              f"centre obtained from {'the wheel rotation' if res['centre_par_rotation'] else 'the label position'}; "
              f"{res['nb_ecartees']} readings discarded; range {res['plage_angle_deg']:.0f}°; dispersion {res['dispersion_mm']:.1f} mm; "
              f"diameter {res['rayon'] * 200:.1f} cm ({'measured from the tape' if res['rayon_mesure'] else 'configured value, no tape found'})")
    return res


def main(duree=30.0):
    from .acquisition import Source
    from .reperes import points_piece, etiquette_pose
    try:
        s = Source()
    except Exception as e:
        print(f"SteamVR or the cameras are not responding ({type(e).__name__}): nothing was changed."); return 2
    obs, tete, n, sans_pose, sans_angle = [], None, 0, 0, 0
    t0 = time.monotonic()
    while time.monotonic() - t0 < duree:
        r = s.lire()
        if r is None:
            time.sleep(0.001); continue
        n += 1
        if r["T_piece_tete"] is None: sans_pose += 1; continue
        if r["angle_deg"] is None: sans_angle += 1; continue
        tete = r["T_piece_tete"][:3, 3]
        obs.append(dict(angle=r["angle_deg"], etiquette=etiquette_pose(r["image"], r["T_piece_tete"]),
                        points=points_piece(r["image"], r["T_piece_tete"]) if n % 4 == 0 else []))
    res = analyse(obs, tete, n, sans_pose, sans_angle)
    sys.stdout.flush(); s.fermer()
    return 0 if res["ok"] else 1


def rejoue(dossier, chemin):
    """Redoes the measurement on a raw recording (enregistre_brut.py), without the headset."""
    import glob, cv2
    from .reperes import points_piece, etiquette_pose
    meta = np.load(dossier + "/meta.npy"); obs = []; tete = None
    for ligne, f in zip(meta, sorted(glob.glob(dossier + "/img_*.png"))):
        T = ligne[3:].reshape(4, 4)
        if np.isnan(T).any() or np.isnan(ligne[2]): continue
        img = cv2.imread(f, 0); tete = T[:3, 3]
        obs.append(dict(angle=float(ligne[2]), etiquette=etiquette_pose(img, T), points=points_piece(img, T)))
    return analyse(obs, tete, len(meta), chemin=chemin)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] in ("--replay", "--rejoue"):
        r = rejoue(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "/tmp/volant-rejoue.json")
        sys.stdout.flush(); os._exit(0 if r["ok"] else 1)
    code = main(float(sys.argv[1]) if len(sys.argv) > 1 else 30.0)
    os._exit(code)
