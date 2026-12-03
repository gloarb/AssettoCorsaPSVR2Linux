"""Wheel selection: lists the connected wheels, asks which one to use, its rotation range and its rim diameter.
   usage: python -m volant.choisis_volant"""
import sys
from . import reglages


def _demande(question, defaut, conversion=str):
    while True:
        r = input(f"{question} [{defaut}]: ").strip()
        if not r:
            return defaut
        try:
            return conversion(r.replace(",", "."))
        except ValueError:
            print("  value not understood, try again")


def main():
    actuels = reglages.charge(); trouves = reglages.volants_branches()
    if not trouves:
        print("No wheel or gamepad connected. Plug in your wheel and run this again."); return 1
    print("Connected devices that have a steering axis:")
    for i, (nom, dev) in enumerate(trouves, 1):
        print(f"  {i}. {nom}   ({dev}){'   <- current' if nom == actuels['nom_volant'] else ''}")
    defaut = next((i for i, (nom, _) in enumerate(trouves, 1) if nom == actuels["nom_volant"]), 1)
    n = _demande("Number of your wheel", defaut, int)
    if not 1 <= n <= len(trouves):
        print("Number not in the list."); return 1
    course = _demande("Total wheel rotation from lock to lock, in degrees (900 for a G29)", actuels["course_deg"], float)
    diametre = _demande("Rim diameter, from outer edge to outer edge, in cm (28 for a G29)", round(actuels["rayon_jante_m"] * 200, 1), float)
    nouveau = dict(actuels, nom_volant=trouves[n - 1][0], course_deg=course, rayon_jante_m=diametre / 200.0)
    reglages.enregistre(nouveau)
    relu = reglages.charge()
    if relu != nouveau:
        print("Warning: an out-of-range value was replaced by its default:", relu)
    print("Saved to", reglages.FICHIER)
    print("If the wheel changed, measure it again: python -m volant.mesure_volant 30")
    return 0


if __name__ == "__main__":
    sys.exit(main())
