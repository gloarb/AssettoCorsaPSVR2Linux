#!/usr/bin/env python3
"""Backs up / restores the PS VR2 driver's room state (room map, play area, SteamVR chaperone).

  room_map.py backup  DIR    copies the current state into DIR (do this while tracking is good)
  room_map.py restore DIR    saves the current state to DIR.replaced-<timestamp>, then puts DIR back
  room_map.py status         prints the map id stored in sceBoundaryMeta.bin

Run `restore` with SteamVR stopped. Typical use: the play area was redone while tracking was drifting
(that creates a universe in a wrong frame of reference), or the map was lost.

State files, in ~/.local/share/Steam/config/playstation_vr2/ :
  sceMapDb.bin            the room map
  sceBoundaryMeta.bin     72 bytes, starts with "BM"; bytes 8-11 = id of the map it belongs to
                          (ffffffff = "no map": the saved map is then ignored at the next start)
  chaperone_info.vrchap   SteamVR play area / universes
"""
import os, shutil, sys, time
C = os.path.expanduser("~/.local/share/Steam/config/playstation_vr2")
GOOD = os.path.expanduser("~/vr/psvr2/room-good")     # copy kept and restored by play-ac-vr.sh
FILES = ("sceMapDb.bin", "sceBoundaryMeta.bin", "chaperone_info.vrchap")

def map_id(path):
    meta = open(path, "rb").read()
    if len(meta) != 72 or meta[:2] != b"BM": sys.exit(f"{path}: not a valid sceBoundaryMeta.bin")
    return meta[8:12].hex()

def copy_all(src, dst):
    os.makedirs(dst, exist_ok=True)
    for f in os.listdir(src):
        if os.path.isfile(os.path.join(src, f)): shutil.copy2(os.path.join(src, f), dst)

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "status":
        print("map id:", map_id(C + "/sceBoundaryMeta.bin"))
    elif cmd == "backup" and len(sys.argv) == 3:
        if map_id(C + "/sceBoundaryMeta.bin") == "ffffffff": sys.exit("current state has no map (ffffffff): not worth backing up")
        copy_all(C, sys.argv[2]); print("backed up to", sys.argv[2])
    elif cmd == "restore" and len(sys.argv) == 3:
        src = sys.argv[2].rstrip("/")
        for f in FILES:
            if not os.path.exists(os.path.join(src, f)): sys.exit(f"missing in backup: {f}")
        if map_id(src + "/sceBoundaryMeta.bin") == "ffffffff": sys.exit("this backup has no map (ffffffff)")
        kept = src + ".replaced-" + time.strftime("%Y%m%d-%H%M%S")
        copy_all(C, kept)
        for f in FILES: shutil.copy2(os.path.join(src, f), C)
        os.makedirs(GOOD, exist_ok=True)
        for f in ("sceBoundaryMeta.bin", "chaperone_info.vrchap"): shutil.copy2(os.path.join(C, f), GOOD)
        print("restored; the state it replaced is kept in", kept)
    else:
        sys.exit(__doc__)
