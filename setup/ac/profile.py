#!/usr/bin/env python3
"""Graphics profiles for Assetto Corsa VR (headset refresh rate, resolution, quality, filter, vrsfov).
  profile.py capture NAME   saves the current settings into profile NAME
  profile.py apply NAME     first saves the current settings into the active profile, then applies NAME
  profile.py active         prints the active profile
Use it with SteamVR and Content Manager closed (they rewrite their files)."""
import os, sys, json, glob, shutil
H = os.path.expanduser("~"); S = H + "/.local/share/Steam"
CFG = S + "/steamapps/compatdata/244210/pfx/drive_c/users/steamuser/Documents/Assetto Corsa/cfg"
VRS = S + "/config/steamvr.vrsettings"; FOV = H + "/.config/vrsfov/settings.ini"
P = H + "/vr/ac/profiles"; ACTIVE = P + "/.active"

def active(): return open(ACTIVE).read().strip() if os.path.exists(ACTIVE) else ""

def capture(name):
    d = f"{P}/{name}"; os.makedirs(d + "/extension", exist_ok=True)
    shutil.copy2(CFG + "/video.ini", d + "/video.ini")
    for f in glob.glob(d + "/extension/*.ini"): os.remove(f)
    for f in glob.glob(CFG + "/extension/*.ini"): shutil.copy2(f, d + "/extension/")
    j = json.load(open(VRS))
    json.dump({"preferredRefreshRate": j["steamvr"].get("preferredRefreshRate", 120),
               "resolutionScale": j.get("steam.app.244210", {}).get("resolutionScale", 100)},
              open(d + "/steamvr.json", "w"), indent=1)
    shutil.copy2(FOV, d + "/vrsfov-settings.ini")

def apply(name):
    d = f"{P}/{name}"
    if not os.path.exists(d + "/video.ini"): sys.exit(f"unknown profile: {name}")
    a = active()
    if a and os.path.isdir(f"{P}/{a}"): capture(a)      # keeps the tweaks made in the profile being left
    if a != name:
        shutil.copy2(d + "/video.ini", CFG + "/video.ini")
        for f in glob.glob(d + "/extension/*.ini"): shutil.copy2(f, CFG + "/extension/")
        shutil.copy2(d + "/vrsfov-settings.ini", FOV)
    v = json.load(open(d + "/steamvr.json")); j = json.load(open(VRS))
    j["steamvr"]["preferredRefreshRate"] = v["preferredRefreshRate"]
    j["steamvr"]["supersampleManualOverride"] = True
    j.setdefault("steam.app.244210", {})["resolutionScale"] = v["resolutionScale"]
    json.dump(j, open(VRS, "w"), indent=3)
    open(ACTIVE, "w").write(name)
    print(f"{v['preferredRefreshRate']} Hz, resolution {v['resolutionScale']} %")

if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else ""
    if c == "active": print(active())
    elif c == "capture" and len(sys.argv) == 3: capture(sys.argv[2]); print("profile saved:", sys.argv[2])
    elif c == "apply" and len(sys.argv) == 3: apply(sys.argv[2])
    else: sys.exit(__doc__)
