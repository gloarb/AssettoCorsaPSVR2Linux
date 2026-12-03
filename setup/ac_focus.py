#!/usr/bin/env python3
"""Gives keyboard/wheel focus to the Assetto Corsa game window (acs.exe) whenever it exists.
Without focus, DirectInput (wheel, force feedback) is ignored by the game. Log: ~/vr/monitor/focus.log
Needs python-xlib (Debian/Ubuntu package: python3-xlib). Works through XWayland."""
import os, sys, time, glob
os.environ.setdefault("DISPLAY", ":0")
os.environ.setdefault("XAUTHORITY", (glob.glob(f"/run/user/{os.getuid()}/.mutter-Xwaylandauth.*") or [""])[0])
from Xlib import X, display, protocol
d = display.Display(); root = d.screen().root
A = lambda n: d.intern_atom(n)
os.makedirs(os.path.expanduser("~/vr/monitor"), exist_ok=True)
log = open(os.path.expanduser("~/vr/monitor/focus.log"), "a", buffering=1)
def name(w):
    try:
        p = w.get_full_property(A("_NET_WM_NAME"), 0)
        return p.value.decode(errors="replace") if p else (w.get_wm_name() or "")
    except Exception: return "?"
def game():
    p = root.get_full_property(A("_NET_CLIENT_LIST"), X.AnyPropertyType)
    for wid in (p.value if p else []):
        w = d.create_resource_object("window", wid)
        try:
            c = w.get_wm_class()
            if c and c[0] == "steam_app_244210" and name(w).strip() == TARGET: return w
        except Exception: pass
TARGET = sys.argv[1] if len(sys.argv) > 1 else "Assetto Corsa"

# Optional: keep the game's windows on the primary screen (x from 0 to PRIMARY_WIDTH - 1). Useful when a
# second output that nobody looks at (for example a dummy display plug) sits to the right of it:
# Content Manager sometimes opened there, invisible. Set PRIMARY_WIDTH to your primary screen's width,
# or to 0 to disable this.
GAMES = ("steam_app_244210",)
PRIMARY_WIDTH = 1920
tries = {}
def on_primary():
    if not PRIMARY_WIDTH: return
    p = root.get_full_property(A("_NET_CLIENT_LIST"), X.AnyPropertyType)
    for wid in (p.value if p else []):
        w = d.create_resource_object("window", wid)
        try:
            c = w.get_wm_class()
            if not c or c[0] not in GAMES: continue
            g = w.get_geometry(); t = w.translate_coords(root, 0, 0); x = -t.x
            if g.width < 200 or (x < PRIMARY_WIDTH and x + g.width <= PRIMARY_WIDTH + 40): continue
            if tries.get(wid, 0) >= 5: continue
            tries[wid] = tries.get(wid, 0) + 1
            def msg(typ, data):
                root.send_event(protocol.event.ClientMessage(window=w, client_type=A(typ), data=(32, data)), event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask); d.flush()
            msg("_NET_WM_STATE", [0, A("_NET_WM_STATE_MAXIMIZED_VERT"), A("_NET_WM_STATE_MAXIMIZED_HORZ"), 2, 0])
            msg("_NET_WM_STATE", [0, A("_NET_WM_STATE_FULLSCREEN"), 0, 2, 0]); time.sleep(0.5)
            w.configure(x=120, y=80, width=1600, height=900); d.flush(); time.sleep(0.5)
            msg("_NET_MOVERESIZE_WINDOW", [(1 << 8) | (1 << 9) | (1 << 10) | (1 << 11) | (2 << 12), 120, 80, 1600, 900])
            log.write(f"{time.strftime('%H:%M:%S')} window '{name(w)}' outside the primary screen ({g.width}x{g.height} at x={x}) -> moved back\n")
        except Exception: pass
last = None
while True:
    try:
        on_primary()
        w = game()
        if w is not None:
            p = root.get_full_property(A("_NET_ACTIVE_WINDOW"), X.AnyPropertyType)
            act = p.value[0] if p else 0
            if act != w.id:
                an = name(d.create_resource_object("window", act)) if act else "(none / Wayland window)"
                log.write(f"{time.strftime('%H:%M:%S')} game without focus (active: {an}) -> activating\n")
                ev = protocol.event.ClientMessage(window=w, client_type=A("_NET_ACTIVE_WINDOW"), data=(32, [2, X.CurrentTime, 0, 0, 0]))
                root.send_event(ev, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask); d.flush()
                last = "without"
            elif last != "ok":
                log.write(f"{time.strftime('%H:%M:%S')} game has focus\n"); last = "ok"
        else: last = None
    except Exception as e:
        log.write(f"error {e!r}\n"); time.sleep(3)
    time.sleep(1)
