"""Waits for a race (acs.exe), then records for up to 150 s what the gaze publisher writes.

usage: race_watch.py        (start it before the race; it waits up to 50 minutes)

Reads /dev/shm/vrsfov-gaze ten times per second and reports how many samples were taken, how many
distinct sequence numbers and distinct gaze positions were seen, and the `valid` flags. A healthy
eye-tracked race shows as many distinct positions as samples. This is the reliable check: the
publisher's journal line "eyes not seen" only describes its fallback path.

It also notes the calibration states published by this repository's in-game Lua app in
/dev/shm/psvr2_app.json (keys "etat" = state and "ecart_cm" = gap in cm), if the app is running.

Layout of /dev/shm/vrsfov-gaze (struct GazeShm in vrsfov's src/gaze/gaze_shm.h):
  0 magic u32 | 4 version u32 | 8 seq u64 | 16 monoNs i64 | 24 u0 v0 u1 v1 (4 x f32)
  40 valid u32 | 44 everValid u32 | 48 clientType u32 | 52 recommendedW u32 | 56 recommendedH u32
"""
import collections, json, struct, subprocess, time

_seen = [0.0]
def racing():
    if subprocess.run("ps -eo comm,args | grep -v grep | grep -q -i 'acs\\.exe'", shell=True).returncode == 0:
        _seen[0] = time.time()
    return time.time() - _seen[0] < 15

t0 = time.time()
while not racing():
    if time.time() - t0 > 3000:
        print("no race within 50 min"); raise SystemExit
    time.sleep(1)
print("race started", time.strftime("%T"))
samples = []; states = collections.OrderedDict(); t1 = time.time()
while racing() and time.time() - t1 < 150:
    try:
        b = open("/dev/shm/vrsfov-gaze", "rb").read(64)
        samples.append((struct.unpack_from("<Q", b, 8)[0], struct.unpack_from("<4f", b, 24),
                        struct.unpack_from("<I", b, 40)[0]))
    except Exception:
        pass
    try:
        a = json.load(open("/dev/shm/psvr2_app.json")); e = a.get("etat")
        if e not in states: states[e] = (round(time.time() - t1), a.get("ecart_cm"))
    except Exception:
        pass
    time.sleep(0.1)
print("end of recording", time.strftime("%T"), "race still running" if racing() else "race left")
print("calibration states (s since start, gap in cm):", dict(states))
n = len(samples)
if n:
    seqs = len(set(s[0] for s in samples)); positions = len(set(s[1] for s in samples))
    valid = collections.Counter(s[2] for s in samples)
    print(f"gaze: {n} samples, {seqs} distinct sequence numbers, {positions} distinct positions, valid flags {dict(valid)}")
    for i in (0, n // 4, n // 2, 3 * n // 4, n - 1):
        print("  ", [round(x, 3) for x in samples[i][1]], "valid" if samples[i][2] else "not valid")
