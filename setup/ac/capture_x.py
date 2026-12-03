#!/usr/bin/env python3
"""Captures the content of an X11 (XWayland) window into a PNG.
   capture_x.py "Exact title" output.png [max_width]
   capture_x.py --list
Needs python-xlib and Pillow (Debian/Ubuntu packages: python3-xlib, python3-pil)."""
import os, sys, glob
os.environ.setdefault("DISPLAY", ":0")
os.environ.setdefault("XAUTHORITY", (glob.glob(f"/run/user/{os.getuid()}/.mutter-Xwaylandauth.*") or [""])[0])
from Xlib import X, display
from PIL import Image
d = display.Display(); root = d.screen().root
A = d.intern_atom
def name(w):
    try:
        p = w.get_full_property(A("_NET_WM_NAME"), 0)
        return p.value.decode(errors="replace") if p else (w.get_wm_name() or "")
    except Exception: return "?"
wins = []
p = root.get_full_property(A("_NET_CLIENT_LIST"), X.AnyPropertyType)
for wid in (p.value if p else []):
    w = d.create_resource_object("window", wid)
    try: wins.append((w, name(w), (w.get_wm_class() or ("", ""))[0], w.get_geometry()))
    except Exception: pass
if sys.argv[1] == "--list":
    for w, n, c, g in wins: print(hex(w.id), c, repr(n), f"{g.width}x{g.height}")
    sys.exit(0)
target = [x for x in wins if x[1].strip() == sys.argv[1]]
if not target: sys.exit("window not found: " + sys.argv[1])
w, n, c, g = max(target, key=lambda x: x[3].width * x[3].height)
raw = w.get_image(0, 0, g.width, g.height, X.ZPixmap, 0xffffffff)
im = Image.frombytes("RGB", (g.width, g.height), raw.data, "raw", "BGRX")
if len(sys.argv) > 3 and im.width > int(sys.argv[3]):
    r = int(sys.argv[3]) / im.width; im = im.resize((int(im.width * r), int(im.height * r)), Image.LANCZOS)
im.save(sys.argv[2]); ex = im.convert("L").getextrema()
print(f"{sys.argv[2]} {im.width}x{im.height} luminance min/max {ex}")
