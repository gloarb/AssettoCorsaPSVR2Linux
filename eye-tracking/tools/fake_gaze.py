"""Publishes a chosen, fixed gaze into /dev/shm/vrsfov-gaze (convention test, nobody in the headset).

usage: fake_gaze.py U_LEFT V_LEFT U_RIGHT V_RIGHT DURATION_S
example: fake_gaze.py 0.80 0.25 0.80 0.25 110     (both zones up and to the right)

Stop the real publisher first (systemctl --user stop vrsfov-gaze) and restart it afterwards; the
segment must already exist (the publisher creates it and its header). With paint_gaze = 1 the
painted squares must move to the requested position: u grows to the right, v is measured from the
top. The record also carries valid = 1, everValid = 1, clientType = 2 and a recommended eye size
of 3400x3468 (SteamVR's 100 % for the PS VR2).
"""
import mmap, struct, sys, time

u0, v0, u1, v1, duration = map(float, sys.argv[1:6])
f = open("/dev/shm/vrsfov-gaze", "r+b"); m = mmap.mmap(f.fileno(), 64)
seq = struct.unpack_from("<Q", m, 8)[0] | 1
end = time.time() + duration
while time.time() < end:
    seq += 1 if seq % 2 == 0 else 2          # odd while writing (seqlock)
    struct.pack_into("<Q", m, 8, seq | 1)
    struct.pack_into("<q4f5I", m, 16, time.monotonic_ns(), u0, v0, u1, v1, 1, 1, 2, 3400, 3468)
    seq = (seq | 1) + 1
    struct.pack_into("<Q", m, 8, seq)
    time.sleep(0.008)
