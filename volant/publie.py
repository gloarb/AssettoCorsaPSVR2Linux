"""Publishes at 120 Hz the headset pose in the room and the wheel measurement, for the in-game app.
Checks every 2 s that the label is where the measurement says; otherwise measures the wheel again in the background.
   usage: python -m volant.publie"""
import json, os, sys, threading, time
import numpy as np

SORTIE = "/dev/shm/psvr2_piece.json"
ECART_MAX_M, ECARTS_DE_SUITE = 0.03, 5
DISPERSION_MAX_MM = 10.0     # above this the tracking frame is moving during the measurement, which is worthless (25 mm was tried: a wrong 22.5 mm one got through)
MAINS = "/dev/shm/psvr2_mains.json"
from . import reglages
FICHIER_RETARD = os.path.join(reglages.DOSSIER, "retard.json")
RETARD_S = 0.03                # frame -> headset pose delay, default value
RETARD_MERCURY_S = 0.017       # plus one frame of hand-tracking computation
PERIODE_CONTROLE_S = 2.0


def ecrit_atomique(chemin, objet):
    tmp = f"{chemin}.{threading.get_ident()}.tmp"
    with open(tmp, "w") as f:
        json.dump(objet, f, separators=(",", ":"))
    os.replace(tmp, chemin)


def ecrit_texte(chemin, texte):
    tmp = f"{chemin}.{threading.get_ident()}.tmp"
    with open(tmp, "w") as f:
        f.write(texte)
    os.replace(tmp, chemin)


def message(t, T_piece_tete, volant, repere_ok, mains=None):
    casque = None if T_piece_tete is None else [round(float(x), 5) for x in np.asarray(T_piece_tete)[:3, :4].reshape(-1)]
    v = None if volant is None else {k: volant[k] for k in ("centre", "axe", "midi", "rayon")}
    m = {"t": round(float(t), 4), "casque": casque, "volant": v, "repere_ok": repere_ok}
    m.update(mains or {})
    return m


class Controle:
    """etat: None until the first check, False after ECARTS_DE_SUITE consecutive offsets that are too large, True otherwise."""

    def __init__(self):
        self.etat, self._suite = None, 0

    def ajoute(self, ecart_m):
        if ecart_m > ECART_MAX_M:
            self._suite += 1
            if self._suite >= ECARTS_DE_SUITE:
                self.etat = False
            elif self.etat is None:
                pass
        else:
            self._suite, self.etat = 0, True
        return self.etat


class Historique:
    """Recent headset poses; pose(t) interpolates between the two poses surrounding t."""

    def __init__(self, duree=2.0):
        self._duree, self._t, self._T = duree, [], []

    def ajoute(self, t, T):
        self._t.append(t); self._T.append(np.asarray(T, float))
        while self._t and self._t[0] < t - self._duree:
            self._t.pop(0); self._T.pop(0)

    def pose(self, t):
        if not self._t:
            return None
        i = int(np.searchsorted(self._t, t))
        if i <= 0:
            return self._T[0]
        if i >= len(self._t):
            return self._T[-1]
        k = (t - self._t[i - 1]) / max(self._t[i] - self._t[i - 1], 1e-9)
        M = (1 - k) * self._T[i - 1] + k * self._T[i]
        u, _, vt = np.linalg.svd(M[:3, :3]); M[:3, :3] = u @ vt          # rotation re-orthonormalised
        return M


def mains_piece(mains, T_piece_tete):
    """Hand joints (head frame) -> points [x, y, z] in the room."""
    if T_piece_tete is None or not mains:
        return {}
    R, t = np.asarray(T_piece_tete)[:3, :3], np.asarray(T_piece_tete)[:3, 3]
    out = {}
    for nom in ("gauche", "droite"):
        j = mains.get(nom)
        if j and len(j) >= 26:
            out[nom] = np.round(np.array([a[:3] for a in j[:26]], float) @ R.T + t, 4).tolist()
    return out


class FiltreMains:
    """Discards false detections of the hand tracker: single-frame jumps, swapped left/right labels.
    A hand that "jumps" is only accepted again if it stays at the new place for CONFIRMATION frames in a row."""
    VITESSE_MAX, MARGE_M = 3.0, 0.05           # move allowed between two frames: speed x duration + margin
    CONFIRMATION, OUBLI_S, MEME_ENDROIT_M = 6, 0.5, 0.06

    def __init__(self):
        self._ok = {}                          # name -> (palm, t) of the last accepted position
        self._cand = {}                        # name -> (palm, number of agreeing frames)

    def _cout(self, nom, paume, t):
        d = self._ok.get(nom)
        return 0.0 if d is None or t - d[1] > self.OUBLI_S else float(np.linalg.norm(paume - d[0]))

    def passe(self, mains, t):
        m = {n: mains[n] for n in ("gauche", "droite") if mains.get(n)}
        paume = {n: np.asarray(j[0], float) for n, j in m.items()}
        # swapped labels: if swapping brings the hands clearly closer to their last positions, swap them
        autre = {"gauche": "droite", "droite": "gauche"}
        tel = sum(self._cout(n, p, t) for n, p in paume.items())
        inv = sum(self._cout(autre[n], p, t) for n, p in paume.items())
        connu = all(autre[n] in self._ok and t - self._ok[autre[n]][1] <= self.OUBLI_S for n in paume)
        if paume and connu and inv + 0.10 < tel:
            m = {autre[n]: j for n, j in m.items()}; paume = {autre[n]: p for n, p in paume.items()}
        out = {}
        for n, p in paume.items():
            d = self._ok.get(n)
            if d is None or t - d[1] > self.OUBLI_S or np.linalg.norm(p - d[0]) <= self.VITESSE_MAX * (t - d[1]) + self.MARGE_M:
                self._ok[n] = (p, t); self._cand.pop(n, None); out[n] = m[n]
                continue
            c = self._cand.get(n)
            k = c[1] + 1 if c is not None and np.linalg.norm(p - c[0]) <= self.MEME_ENDROIT_M else 1
            self._cand[n] = (p, k)
            if k >= self.CONFIRMATION:
                self._ok[n] = (p, t); self._cand.pop(n, None); out[n] = m[n]
        return out


def estime_retard(enregistrement, maxi=0.15, pas=0.001):
    """Delay between a frame and the headset pose: the one that makes a fixed point, observed (in the head frame)
    while the head moves, stay the most still in the room.
    enregistrement: dict(poses=[(t, T 4x4)], observations=[(t_read, point in the head frame)])."""
    h = Historique(duree=float("inf"))
    for t, T in enregistrement["poses"]:
        h.ajoute(t, T)
    meilleur = (float("inf"), 0.0)
    for r in np.arange(0.0, maxi + pas / 2, pas):
        P = []
        for t, p in enregistrement["observations"]:
            T = h.pose(t - r); P.append(T[:3, :3] @ np.asarray(p, float) + T[:3, 3])
        v = float(np.var(np.array(P), axis=0).sum())
        if v < meilleur[0]:
            meilleur = (v, float(r))
    return meilleur[1]


def _charge(chemin):
    try:
        return json.load(open(chemin))
    except (OSError, ValueError):
        return None


def main():
    from .acquisition import Source, LecteurImages
    from .reperes import etiquette_pose
    from . import mesure_volant as mv
    from . import graines as gr
    from . import manettes as mn
    s = Source()
    etat = dict(volant=_charge(mv.FICHIER), ctrl=Controle(), obs=[], fin=False)

    def surveille():
        while not etat["fin"]:
            time.sleep(PERIODE_CONTROLE_S if etat["ctrl"].etat is not False else 0.1)
            try:
                T, ang, img = s.pose(), s.angle(), s._images.lire()
                if T is None or img is None:
                    continue
                e = etiquette_pose(img, T)
                if e is None:
                    continue
                v = etat["volant"]
                if v is not None and etat["ctrl"].etat is not False:
                    ecart = float(np.linalg.norm(mv.centre_par_etiquette(e, v.get("decalage_etiquette")) - np.array(v["centre"])))
                    etat["ctrl"].ajoute(ecart)
                    print(f"label check: {ecart * 100:.1f} cm from the measured wheel position", flush=True)
                    continue
                etat["obs"].append(dict(angle=ang or 0.0, etiquette=e, points=[]))      # new measurement in the background
                if len(etat["obs"]) >= 40:
                    r = mv.complete(mv.mesure(etat["obs"], tete=T[:3, 3], decalage=(v or {}).get("decalage_etiquette"), rayon_defaut=reglages.charge()["rayon_jante_m"]), v); etat["obs"] = []
                    if r["ok"] and r["dispersion_mm"] < DISPERSION_MAX_MM and mv.enregistre(r):
                        etat["volant"], etat["ctrl"] = _charge(mv.FICHIER), Controle()
                        print("wheel measured again:", np.round(r["centre"], 3).tolist(), f"(dispersion {r['dispersion_mm']:.1f} mm)", flush=True)
                    else:
                        print("new wheel measurement rejected:", r.get("raison") or f"dispersion {r['dispersion_mm']:.1f} mm", flush=True)
            except Exception as ex:
                print("label check error:", type(ex).__name__, ex, flush=True)

    from . import origine
    suivi = origine.Suivi(vu=(origine.lis_demande() or {}).get("n"))        # an old request is not replayed

    def ecoute():
        while not etat["fin"]:
            time.sleep(0.05)
            try:
                d = suivi.a_appliquer(origine.lis_demande(), detail=True, centre=(etat["volant"] or {}).get("centre"))
                if d is not None:
                    print("SteamVR origin moved by", np.round(d["piece"] * 100, 1).tolist(), "cm, turned by", round(float(np.degrees(d["lacet"])), 1), "°:",
                          origine.applique(s._vr, d["piece"], d["lacet"], d["pivot"]), flush=True)
            except Exception as ex:
                print("origin error:", type(ex).__name__, ex, flush=True)

    threading.Thread(target=ecoute, daemon=True).start()
    threading.Thread(target=surveille, daemon=True).start()
    duree = float(sys.argv[1]) if len(sys.argv) > 1 else float("inf")
    t0 = time.monotonic(); n = 0
    hist, mains, t_mains, vu_mains, filtre = Historique(), {}, None, 0.0, FiltreMains()
    stat = dict(debut=time.monotonic(), images=0, gauche_vue=0, gauche_gardee=0, droite_vue=0, droite_gardee=0)
    retard = float((_charge(FICHIER_RETARD) or {}).get("retard_s", RETARD_S)) + RETARD_MERCURY_S
    tenue = mn.Tenue()
    pilote, S_brut, correction = reglages.charge()["mains_pilote"], None, None      # driver's hands: controller poses for SteamVR
    while time.monotonic() - t0 < duree:
        maintenant = time.monotonic(); T = s.pose()
        if T is not None:
            hist.ajoute(maintenant, T)
        try:
            m = json.load(open(MAINS))
        except (OSError, ValueError):
            m = None
        if m and m.get("t") != t_mains:
            t_mains, vu_mains = m.get("t"), maintenant
            brutes = mains_piece(m, hist.pose(maintenant - retard))
            mains = filtre.passe(brutes, maintenant)
            stat["images"] += 1
            for nom in ("gauche", "droite"):
                stat[nom + "_vue"] += nom in brutes; stat[nom + "_gardee"] += nom in mains
            if maintenant - stat["debut"] >= 10:      # summary every 10 s in the service log
                if stat["gauche_vue"] + stat["droite_vue"]:
                    print("hands over 10 s:", {k: v for k, v in stat.items() if k != "debut"}, flush=True)
                stat = dict(debut=maintenant, images=0, gauche_vue=0, gauche_gardee=0, droite_vue=0, droite_gardee=0)
        elif maintenant - vu_mains > 0.3:
            mains = {}
        ecrit_atomique(SORTIE, message(maintenant, T, etat["volant"], etat["ctrl"].etat, mains))
        # where to look for the hands on the rim (read by the hand tracker); nothing if the real wheel has moved
        try:
            ecrit_texte(gr.FICHIER, gr.texte(gr.graines(etat["volant"] if etat["ctrl"].etat is not False else None, s.angle(), T)))
        except Exception as ex:
            if n % 1200 == 0:
                print("seeds error:", type(ex).__name__, ex, flush=True)
        if pilote:
            try:
                if n % 600 == 0:
                    z = s._vr.VRChaperoneSetup().getWorkingStandingZeroPoseToRawTrackingPose()
                    S_brut = origine._np(z[1] if isinstance(z, tuple) else z)
                if n % 120 == 0:
                    correction = _charge(mn.CORRECTION)
                # when in doubt, the driver's hands stay where they were holding the wheel
                sur_volant = tenue.passe(mains, etat["volant"] if etat["ctrl"].etat is not False else None, s.angle(), maintenant)
                ecrit_texte(mn.FICHIER, mn.texte(sur_volant, S_brut, correction))
            except Exception as ex:
                if n % 1200 == 0:
                    print("controllers error:", type(ex).__name__, ex, flush=True)
        n += 1
        time.sleep(max(0.0, t0 + n / 120.0 - time.monotonic()))
    etat["fin"] = True
    print(f"{n / duree:.0f} writes/s; repere_ok = {etat['ctrl'].etat}", flush=True)
    os._exit(0)


if __name__ == "__main__":
    main()
