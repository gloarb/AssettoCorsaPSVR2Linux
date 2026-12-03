# 2. Reading the PS VR2 tracking cameras on Linux

The wheel alignment (chapter 3) and the hand tracking (chapter 4) both work from the raw images of the two bottom
tracking cameras of the PlayStation VR2. This chapter explains how to get those images on Linux, what they look like,
and which calibration is used to turn a pixel into a direction in the room.

It assumes the headset already works in SteamVR on Linux through Ignition and PSVR2Toolkit (see the top-level README
and `setup/`). File and identifier names in the code are French; the glossary is in the top-level README.

## Summary

| Item | Value |
|---|---|
| Source of the frames | shared memory `/dev/shm/ignition_bq__lighthouse_camera_raw_frames_shm` |
| Frame format | 8-bit greyscale, 2032 x 1016 pixels, no header used, read from offset 0 |
| Layout | two 1016 x 1016 views side by side; left half = camera 0, right half = camera 1 |
| Cameras | the two bottom cameras of the headset |
| Frame rate | about 60 frames/s (measured: 60.0 frames/s) |
| Lens model | fisheye, Kannala-Brandt with 4 coefficients (KB4) |
| Timestamps | none known; the frame-to-pose delay was measured instead (22 ms) |
| Conditions | camera enabled in SteamVR, and one client holding the camera stream open |

## 1. Enable the camera in SteamVR

The camera is off by default. It is enabled by one key in SteamVR's settings file,
`~/.local/share/Steam/config/steamvr.vrsettings`:

```json
"camera": {
   "enableCamera": true
}
```

SteamVR only reads this at start-up, so it has to be restarted. `outils/camera_onoff.sh` does the whole sequence:

```bash
outils/camera_onoff.sh on     # stops SteamVR, sets enableCamera, starts SteamVR again
outils/camera_onoff.sh off    # removes the key again
```

What the script does, in order:

1. Refuses to run while a race is running (`acs.exe` present).
2. Stops SteamVR completely (`vrmonitor`, `vrserver`, `vrcompositor`, `vrwebhelper`, `ignition_server`).
3. Edits `steamvr.vrsettings`.
4. Starts SteamVR again through Steam (`steam steam://run/250820`) and waits for `vrcompositor`.

`mains.sh start` checks the same key and refuses to start if the camera is disabled.

## 2. The shared-memory stream

With the camera enabled and SteamVR running, the frames appear in

```
/dev/shm/ignition_bq__lighthouse_camera_raw_frames_shm
```

`./installe.sh --check` reports whether this file exists.

This project reads the first 2032 x 1016 = 2,064,512 bytes of that file as one 8-bit greyscale image. The left
1016 x 1016 half is camera 0, the right half is camera 1. What the rest of the segment contains, if anything, was not
investigated.

Minimal reader (this is what `volant/acquisition.py` does):

```python
import mmap, numpy as np

SHM = "/dev/shm/ignition_bq__lighthouse_camera_raw_frames_shm"
W, H = 2032, 1016
f = open(SHM, "rb")
m = mmap.mmap(f.fileno(), W * H, prot=mmap.PROT_READ)
frame = np.frombuffer(m[0:W * H], np.uint8).reshape(H, W)
left, right = frame[:, :1016], frame[:, 1016:]      # camera 0, camera 1
```

### Torn frames

No "frame complete" signal is used. `LecteurImages.lire()` therefore:

1. copies the buffer;
2. returns nothing if it is identical to the previous frame (no new frame yet);
3. waits 2 ms and reads again;
4. returns the frame only if both reads are identical (otherwise the writer was in the middle of a frame).

Quick check of the whole chain (frames, headset pose, wheel angle), headset on and SteamVR running:

```bash
cd ~/vr/mains/volant-depot && ~/vr/mains/venv/bin/python -m volant.acquisition 5
# prints: frames/s, number of valid headset poses, the wheel device found, the angle range seen
```

Measured on the test machine: 60.0 frames/s, headset pose valid on 300 frames out of 300.

## 3. Keep the stream alive

The driver only sends frames while some client holds the SteamVR camera stream open. No frame has to be read through
that API; holding the handle is enough:

```python
import openvr
openvr.init(openvr.VRApplication_Background)
cam = openvr.VRTrackedCamera()
h = cam.acquireVideoStreamingService(openvr.k_unTrackedDeviceIndex_Hmd)
# ... frames now arrive in the shared memory ...
cam.releaseVideoStreamingService(h); openvr.shutdown()
```

- `outils/tenir_flux.py [seconds]` does exactly this. `mains.sh start` runs it as the user service `psvr2-flux` for
  86400 s.
- The Python class `volant.acquisition.Source` also holds the stream itself (and waits 1.5 s after acquiring it before
  reading), so the measurement tool works even when `psvr2-flux` is not running.
- The services started by `mains.sh` stop by themselves after 24 hours. Run `mains.sh start` again before a session if
  the machine stayed on.

The Python `openvr` package is installed by `installe.sh` into `~/vr/mains/lib`; `tenir_flux.py` and
`volant.acquisition` add that folder to `sys.path` themselves.

## 4. Headset pose

Every frame is paired with the headset pose in the room, read through OpenVR in SteamVR's **standing** universe:

```python
poses = openvr.VRSystem().getDeviceToAbsoluteTrackingPose(openvr.TrackingUniverseStanding, 0, openvr.k_unMaxTrackedDeviceCount)
p = poses[0]            # device 0 = headset; p.mDeviceToAbsoluteTracking is a 3x4 head -> room matrix
```

A pose is only used when `bPoseIsValid` is true and `eTrackingResult` is `TrackingResult_Running_OK`. One read takes
about 4 µs, so the pose can be polled at any rate (the publisher of chapter 3 runs at 120 Hz).

Head frame convention (OpenVR): x to the right, y up, -z forward. Units are metres.

## 5. Camera calibration

All constants are in `volant/calibration.py` (and duplicated in `psvr2_mains/main.cpp` for the hand tracker).

> These values were read from **one** headset. Another unit will most likely report slightly different values.
> Check them against your own headset (see "Where the values come from") before trusting millimetres.

### Intrinsics and distortion

Each view is 1016 x 1016 pixels. One focal length per camera (fx = fy), fisheye KB4 distortion:

| | f (px) | cx (px) | cy (px) | k1 | k2 | k3 | k4 |
|---|---|---|---|---|---|---|---|
| Camera 0 (left half) | 382.2428 | 508.9839 | 506.8507 | 0.021025 | -0.004324 | 0.000132 | -0.000573 |
| Camera 1 (right half) | 383.94388 | 502.85754 | 507.32803 | 0.022998 | -0.007550 | 0.002658 | -0.001483 |

Projection of a point (x, y, z) expressed in the OpenCV camera frame (x right, y down, z forward):

```
r     = sqrt(x² + y²)
theta = atan2(r, z)
rd    = theta * (1 + k1 theta² + k2 theta⁴ + k3 theta⁶ + k4 theta⁸)
u     = f * x * rd / r + cx
v     = f * y * rd / r + cy
```

This is the model of `cv2.fisheye`; `cv2.fisheye.undistortPoints` is used for the inverse (pixel to ray).

### Extrinsics (camera to head)

3 x 4 matrices `[R | t]`, camera frame to head frame, translation in metres. The camera frame is in the **OpenGL**
convention here (x right, y up, -z forward), the same convention as the head pose:

Camera 0:

```
 0.9655   0.0032   0.2605  -0.0400
-0.1335   0.8648   0.4841  -0.0392
-0.2237  -0.5021   0.8354  -0.0809
```

Camera 1:

```
 0.9661   0.0112  -0.2579   0.0390
 0.1187   0.8677   0.4827  -0.0400
 0.2292  -0.4969   0.8370  -0.0804
```

Reading the matrices: the two cameras sit about 4 cm left and right of the head origin, 4 cm below it and 8 cm in
front of it (baseline about 7.9 cm). They look forward and downward, each one turned outward.

To go between the two camera conventions, multiply by `F = diag(1, -1, -1)` (OpenCV <-> OpenGL).

### From a pixel to a ray in the room

`volant/geometrie.py`, function `rayon_piece(cam, u, v, T_piece_tete)`:

1. undistort the pixel with `cv2.fisheye.undistortPoints` (normalised OpenCV coordinates `(a, b)`);
2. direction in the OpenGL camera frame: `d = normalise(a, -b, -1)`;
3. direction in the head frame: `R d`; origin in the head frame: `t`;
4. into the room with the head pose `T` (head -> room): origin `T_rot t + T_pos`, direction `T_rot R d`.

Two rays (one per camera) are triangulated as the midpoint of the shortest segment between them (`triangule`); the
length of that segment is the disagreement between the two cameras and is used as a quality test.

### Where the values come from

| Values | Source |
|---|---|
| f, cx, cy, k1..k4 | printed by PSVR2Toolkit into SteamVR's log `~/.local/share/Steam/logs/vrserver.txt` |
| camera -> head matrices | SteamVR device property `Prop_CameraToHeadTransforms_Matrix34_Array` of the headset |

The sources of this project do not record the exact wording of the log lines. Look for the camera lines after SteamVR
has started with the camera enabled:

```bash
grep -a -i camera ~/.local/share/Steam/logs/vrserver.txt | grep -v -i localizer | tail -20
```

The extrinsics can be read with a few lines of Python (SteamVR running):

```python
import ctypes, os, sys
sys.path.insert(0, os.path.expanduser("~/vr/mains/lib"))
import openvr

openvr.init(openvr.VRApplication_Background)
s, hmd = openvr.VRSystem(), openvr.k_unTrackedDeviceIndex_Hmd
buf = (ctypes.c_uint8 * 4096)()
n = s.getArrayTrackedDeviceProperty(hmd, openvr.Prop_CameraToHeadTransforms_Matrix34_Array,
                                    openvr.k_unHmdMatrix34PropertyTag, buf, 4096)
f = (ctypes.c_float * (n // 4)).from_buffer(buf)
for k in range(n // 48):                     # one 3x4 float matrix = 48 bytes
    print(k, [[round(f[k * 12 + i * 4 + j], 4) for j in range(4)] for i in range(3)])
openvr.shutdown()
```

The source notes do not say how many matrices this property returned, nor in which order; the two used here are the
ones that match the two halves of the frame. If your values differ, edit `CAMS` and `EXT` in `volant/calibration.py`,
and the same constants in `psvr2_mains/main.cpp` if you use the hand tracker.

## 6. Delay between a frame and the headset pose

The frames carry no known timestamp, and a frame read "now" was exposed a little earlier than the pose read "now".
The delay was measured rather than assumed: `volant.publie.estime_retard()` looks for the delay that makes a fixed
object (the label of chapter 3), seen while the head moves, stay the most still in the room.

| Quantity | Value |
|---|---|
| Measured frame -> pose delay | 22 ms (on a 240-reading recording of the label) |
| Scatter of the label position in the room, without / with the delay | 5.8 mm / 4.2 mm |
| Default used by the code when `~/vr/mains/retard.json` is absent | 30 ms |
| Extra delay added for the hands | 17 ms (one frame of hand-tracking computation; assumed, not measured) |

To use a measured value, create `~/vr/mains/retard.json`:

```json
{"retard_s": 0.022}
```

There is no command-line tool for this measurement; `estime_retard` is a function, covered by a unit test (a synthetic
45 ms delay is recovered to within 5 ms). The delay is applied to the hands. It is **not** applied to the wheel
measurement nor to the 2-second label check, which use the pose read together with the frame.

## 7. How the calibration was validated

Synthetic checks (unit tests, `uv run pytest -q`):

| Test | Result required |
|---|---|
| Project a 3D point into both cameras, triangulate it back | within 1 mm, ray disagreement under 1 mm |
| Synthetic image of the label 40 cm away, seen by both cameras | centre within 5 mm, normal and in-plane axis within 10° |
| Synthetic bright patch plus three single-camera decoys | exactly one 3D point, within 5 mm |

The synthetic images are rendered with the same calibration, so these tests check the mathematics and the conventions,
not the constants themselves. With a single view, the depth of the label centre was off by 7.7 mm; this is why the
centre is triangulated whenever both cameras read the label.

Checks on the real headset:

| Check | Result |
|---|---|
| Label detection on real frames | read on 28 of 29 first attempts; 688 of 688 readings during a 30 s measurement |
| Wheel centre from a 239° rotation of the wheel | scatter of the label positions 3.9 mm |
| Same recording analysed again / second measurement | centres agree within 3 mm |
| Wheel drawn in the game at the measured place (green circle) | on the real wheel, confirmed by the player in the headset |
| Final wheel alignment in the game (chapter 3) | 1 to 3.5 mm residual on three cars |

These results validate the constants for this one headset, at the distance of a steering wheel (about 0.5 m from the
headset in the test setup). Nothing was measured at other distances or near the edges of the images.

## 8. Recording frames for offline work

```bash
cd ~/vr/mains/volant-depot
~/vr/mains/venv/bin/python -m volant.enregistre_brut ~/vr/mains/rec1 20
```

This writes one frame in three (20 per second) as `img_NNNNN.png`, and `meta.npy` with, per frame: frame number, time,
wheel angle and the 4 x 4 head pose. A recording can be fed back to the wheel measurement without the headset:

```bash
~/vr/mains/venv/bin/python -m volant.mesure_volant --replay ~/vr/mains/rec1 /tmp/wheel-replay.json
```

## 9. Limits and pitfalls

- **One headset.** Every constant above comes from a single unit.
- **No timestamps.** Frame timing relies on the measured 22 ms delay, which may differ on another machine.
- **Stream needs a client.** No client holding the camera stream, no new frames.
- **Only two cameras are used.** Whether the other tracking cameras can be obtained the same way was not investigated.
- **Light.** A window behind the wheel puts the hands in strong backlight, which defeats the hand detector
  (chapter 4). No such failure is recorded for the label.
- **A bright tape on the rim does not work as a marker.** On real frames the bright-blob detector returned 50 to 90
  candidates per view (buttons, fingers, screens). Everything relies on the printed label.
- **The cameras also read screens.** The label PDF displayed on a monitor was read as a second label in 40 % of the
  frames of one recording. Close it before measuring; the measurement also discards readings that are not grouped
  within 4 cm.
- **The room frame is not stable between SteamVR sessions** (chapter 3, "The tracking frame moves").
- **SteamVR updates.** The stream was still available after a SteamVR update to 2.19.6. Nothing guarantees the
  shared-memory name or format in other versions of SteamVR, Ignition or PSVR2Toolkit.
