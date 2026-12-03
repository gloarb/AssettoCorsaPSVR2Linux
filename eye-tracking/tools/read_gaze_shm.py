"""Dumps the PS VR2 driver's raw gaze record twice and shows which fields changed in between.

usage: read_gaze_shm.py [interval_s=1.0]

Reads /dev/shm/CUSTOM_SHARE_VRT2_WIN, the shared memory in which the PSVR2Toolkit SteamVR driver
copies the headset's gaze status (hmd2_gaze_status_t, 0x148 bytes, magic "GS", followed by a packet
counter at 0x148). Use it to check that the driver receives the stream (cnt must advance) before
blaming anything downstream. Gaze directions are in the headset frame: x towards the wearer's LEFT,
y up, z forward.
"""
import mmap, struct, sys, time

f = open("/dev/shm/CUSTOM_SHARE_VRT2_WIN", "rb"); m = mmap.mmap(f.fileno(), 0x1000, prot=mmap.PROT_READ)

def read():
    b = m[:0x150]
    magic, ver, size, exp_l, exp_r, led, ecl, ecr, ledc, dsp = struct.unpack_from("<2sHIffIIIIi", b, 0)
    lens = struct.unpack_from("<6f", b, 0x24); calib, = struct.unpack_from("<I", b, 0x3c)
    fr = struct.unpack_from("<3f", b, 0x40); en, ms, mst = struct.unpack_from("<BBB", b, 0x4c)
    cnt, = struct.unpack_from("<i", b, 0x148)
    # wearable data at 0x50 (8-byte aligned); foveated gaze = last 0x38 bytes of the record
    fov = 0x148 - 0x38
    ts, fc, state = struct.unpack_from("<qII", b, fov); dirs = struct.unpack_from("<10f", b, fov + 16)
    wts, wfc = struct.unpack_from("<qI", b, 0x50)
    return dict(magic=magic, ver=ver, size=hex(size), exp=(exp_l, exp_r), led=led, dsp=dsp, lens=lens, calib=calib,
                fr=fr, eye=en, cnt=cnt, w_ts=wts, w_fc=wfc, f_ts=ts, f_fc=fc, state=state,
                gL=dirs[0:3], gR=dirs[3:6], gC=dirs[6:9], conv=dirs[9])

a = read(); time.sleep(float(sys.argv[1]) if len(sys.argv) > 1 else 1.0); b = read()
for k in a: print(k, a[k], "" if a[k] == b[k] else f"-> {b[k]}")
