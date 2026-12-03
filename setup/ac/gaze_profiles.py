"""Turns eye tracking on or off in the vrsfov settings of ALL profiles (profile.py copies them over the
live settings at every launch, so a change made only in ~/.config/vrsfov/settings.ini does not last).
usage: gaze_profiles.py on|off [paint]
  paint = also colour the sharp zone (paint_gaze), to check by eye that it follows the gaze; remove it afterwards."""
import glob, os, re, shutil, sys
on = sys.argv[1] == "on"; paint = "paint" in sys.argv[2:]
F = glob.glob(os.path.expanduser("~/vr/ac/profiles/*/vrsfov-settings.ini")) + [os.path.expanduser("~/.config/vrsfov/settings.ini")]
for f in F:
    if not os.path.exists(f + ".before-gaze"): shutil.copy2(f, f + ".before-gaze")
    L = [l for l in open(f).read().splitlines() if not re.match(r"\s*(eye_tracking|inner_radius|outer_radius|smoothing|paint_gaze)\s*=", l)]
    val = lambda k, d: next((re.split(r"[=;]", l)[1].strip() for l in L if re.match(rf"\s*{k}\s*=", l)), d)
    plus = [f"eye_tracking = {1 if on else 0}              ; 1 = the sharp zone follows the gaze (PS VR2 eye sensors)"]
    if on:
        plus += [f"inner_radius = {val('inner_radius', '0.20')}           ; sharp zone around the gaze point",
                 f"outer_radius = {val('outer_radius', '0.45')}", "smoothing = 0.0"]
    if paint: plus += ["paint_gaze = 1                ; TEST: colours the sharp zone (remove afterwards)"]
    i = next(n for n, l in enumerate(L) if l.strip() == "[global]") + 2
    open(f, "w").write("\n".join(L[:i] + plus + L[i:]) + "\n")
    print(f.replace(os.path.expanduser("~"), "~"), ":", " | ".join(p.split(";")[0].strip() for p in plus))
