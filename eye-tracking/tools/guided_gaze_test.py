"""Headset worn: compares the headset's raw gaze with what the vrsfov-gaze publisher sends to the game.

usage: guided_gaze_test.py      (SteamVR running, vrsfov-gaze service active, no race needed)

Spoken prompts (spd-say, from speech-dispatcher) ask the wearer to look straight ahead, left,
right, up and down, 4 s each. For each direction it prints the mean raw direction of the left eye
(driver shared memory; x positive to the left, y positive up) and the mean position published in
/dev/shm/vrsfov-gaze (u left, v left, u right, v right; u grows to the right, v from the top).
Looking left must lower u, looking up must lower v.

While it runs it keeps /dev/shm/vrsfov-gaze.want fresh, which is what the layer does during a race:
the publisher only connects to SteamVR while that file is fresh.
Warn the wearer before starting: the voice plays in the headset, and the test starts 20 s later.
"""
import mmap, struct, subprocess, threading, time

def say(text): subprocess.run(["spd-say", "-l", "en", "-w", text])

f = open("/dev/shm/CUSTOM_SHARE_VRT2_WIN", "rb"); m = mmap.mmap(f.fileno(), 0x1000, prot=mmap.PROT_READ)
stop = False
def keep_wanted():
    while not stop:
        open("/dev/shm/vrsfov-gaze.want", "w").write("1"); time.sleep(0.08)

say("Put the headset on. The eye test starts in twenty seconds. Keep your head still, only your eyes move.")
time.sleep(20)
threading.Thread(target=keep_wanted, daemon=True).start(); time.sleep(2)
g = open("/dev/shm/vrsfov-gaze", "rb"); gm = mmap.mmap(g.fileno(), 64, prot=mmap.PROT_READ)
for name in ["straight ahead", "left", "right", "up", "down"]:
    say("Look " + name + ".")
    time.sleep(1.0); t0 = time.monotonic(); raw = []; pub = []
    while time.monotonic() - t0 < 4.0:
        b = m[0:0x14c]
        if struct.unpack_from("<I", b, 0x4c + 16 + 16)[0] == 1:          # left eye: is_gaze_dir_valid
            raw.append(struct.unpack_from("<3f", b, 0x4c + 16 + 20))      # left eye: gaze_dir_norm
        u0, v0, u1, v1, valid = struct.unpack_from("<4fI", gm[0:64], 24)
        if valid: pub.append((u0, v0, u1, v1))
        time.sleep(0.01)
    mean = lambda X: tuple(round(sum(c) / len(X), 3) for c in zip(*X)) if X else None
    print(f"{name:14s} raw left eye (x left+, y up+, z) {mean(raw)} n={len(raw)} | publisher (uL,vL,uR,vR) {mean(pub)} n={len(pub)}", flush=True)
stop = True
say("Finished. You can take the headset off.")
