"""Turns eye tracking on or off in the vrsfov settings of EVERY graphics profile and in the live file.

usage: gaze_profiles.py on|off [paint]
       paint = also add paint_gaze = 1 (test marker; run `gaze_profiles.py on` again to remove it)

Why: the launch script of this repository copies the active profile's vrsfov-settings.ini over
~/.config/vrsfov/settings.ini at every launch, so a setting written only in the live file is lost.
Profiles are looked up in $AC_PROFILES_DIR (default ~/vr/ac/profiles). Each file is saved once as
<file>.before-gaze. `on` always writes inner_radius = 0.20, outer_radius = 0.45 and smoothing = 0.0;
`off` removes those keys. The other keys (rates, horizontal_scale, eye_size) are not touched: set them per profile.
"""
import glob, os, re, shutil, sys

on = sys.argv[1] == "on"; paint = "paint" in sys.argv[2:]
profiles = os.environ.get("AC_PROFILES_DIR", os.path.expanduser("~/vr/ac/profiles"))
files = glob.glob(profiles + "/*/vrsfov-settings.ini") + [os.path.expanduser("~/.config/vrsfov/settings.ini")]
for f in files:
    if not os.path.exists(f + ".before-gaze"): shutil.copy2(f, f + ".before-gaze")
    L = [l for l in open(f).read().splitlines()
         if not re.match(r"\s*(eye_tracking|inner_radius|outer_radius|smoothing|paint_gaze)\s*=", l)]
    new = [f"eye_tracking = {1 if on else 0}              ; 1 = the full-quality zone follows the gaze (PS VR2 eye sensors)"]
    if on:
        new += ["inner_radius = 0.20           ; full-quality zone around the gaze",
                "outer_radius = 0.45", "smoothing = 0.0"]
    if paint: new += ["paint_gaze = 1                ; TEST: paints the full-quality zone (remove afterwards)"]
    i = next(n for n, l in enumerate(L) if l.strip() == "[global]") + 2
    open(f, "w").write("\n".join(L[:i] + new + L[i:]) + "\n")
    print(f.replace(os.path.expanduser("~"), "~"), ":", " | ".join(p.split(";")[0].strip() for p in new))
