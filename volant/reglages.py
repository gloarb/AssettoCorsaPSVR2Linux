"""Per-installation settings: which wheel, its rotation range, its rim radius. File: DOSSIER/reglages.json."""
import glob, json, os

DOSSIER = os.path.expanduser(os.environ.get("PSVR2_VOLANT_DOSSIER", "~/vr/mains"))
FICHIER = os.path.join(DOSSIER, "reglages.json")
DEFAUT = dict(nom_volant="Logitech G29 Driving Force Racing Wheel", course_deg=900.0, rayon_jante_m=0.14, mains_pilote=False)
BORNES = dict(course_deg=(90.0, 2520.0), rayon_jante_m=(0.08, 0.25))


def charge(chemin=None):
    """Saved settings, completed with the G29 defaults; an absurd value or an unreadable file is ignored."""
    r = dict(DEFAUT)
    try:
        lu = json.load(open(chemin or FICHIER))
    except (OSError, ValueError):
        return r
    if isinstance(lu, dict):
        if isinstance(lu.get("nom_volant"), str) and lu["nom_volant"].strip():
            r["nom_volant"] = lu["nom_volant"].strip()
        for cle, (mini, maxi) in BORNES.items():
            try:
                v = float(lu.get(cle))
            except (TypeError, ValueError):
                continue
            if mini <= v <= maxi:
                r[cle] = v
        r["mains_pilote"] = lu.get("mains_pilote") is True      # hands presented to SteamVR as two controllers
    return r


def enregistre(reglages, chemin=None):
    chemin = chemin or FICHIER; tmp = chemin + ".tmp"
    with open(tmp, "w") as f:
        json.dump(reglages, f, indent=1, ensure_ascii=False)
    os.replace(tmp, chemin)


def volants_branches(racine="/sys/class/input"):
    """(name, device) of the input devices that have an X axis: wheels, but gamepads too."""
    trouves = []
    for d in sorted(glob.glob(racine + "/event*"), key=lambda p: int(p.rsplit("event", 1)[1])):
        try:
            nom = open(d + "/device/name").read().strip()
            axes = int(open(d + "/device/capabilities/abs").read().split()[-1], 16)
        except (OSError, ValueError, IndexError):
            continue
        if axes & 1:
            trouves.append((nom, "/dev/input/" + os.path.basename(d)))
    return trouves
