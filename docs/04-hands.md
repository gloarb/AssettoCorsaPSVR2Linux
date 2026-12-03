# 4. Hands: camera hand tracking, skeleton hands and the driver's animated hands

This chapter covers everything between the PS VR2's tracking cameras and the hands you see in Assetto Corsa:

1. `psvr2_mains/`: a small C++ front end that runs Monado's "Mercury" hand tracker standalone, on the raw camera
   frames, and publishes 26 joints per hand.
2. The Lua app `lua/PSVR2Mains/`: draws skeleton hands in the car and glues them onto the rim of the game's steering
   wheel.
3. `manettes_steamvr/`: a SteamVR driver that presents the tracked hands as two virtual controllers, so that Custom
   Shaders Patch (CSP) animates the arms and hands of the 3D driver model.
4. `outils_essai/`: offline replay and calibration tools, and how they were used.
5. All recorded test results, and the known limits.

The wheel alignment (real wheel = game wheel) works without any of this; only the hands depend on it. The hands, in
turn, need the wheel measurement and the `psvr2-piece` service (`volant.publie`) described in the wheel chapter.

File names, identifiers and JSON keys in the code are French. The ones used in this chapter:

| Name | Meaning | Name | Meaning |
|---|---|---|---|
| `mains` | hands | `volant` | steering wheel |
| `gauche` / `droite` | left / right | `jante` | rim |
| `graine` | seed | `piece` | room |
| `tete` / `casque` | head / headset | `voiture` | car |
| `brut` | raw | `collage` / `colle` | gluing / glue |
| `manette` | controller | `pilote` | driver (SteamVR driver, or the in-game driver) |
| `reglages` | settings | `releve` | recording |
| `essai` | test | `rejeu` | replay |
| `branche` | plug in (enable) | `construit` | build |
| `etat` | status | `juge` | judge (score) |

## 4.1 Data flow

```
PS VR2 bottom cameras
  └─ /dev/shm/ignition_bq__lighthouse_camera_raw_frames_shm      (PSVR2 toolkit, raw frames)
       └─ psvr2_mains  (Mercury)  ──► /dev/shm/psvr2_mains.json   hands, head frame
            ▲                              │
            │ /dev/shm/psvr2_graines.txt   ▼
            └──────────────── psvr2-piece (volant.publie, 120 Hz)
                                 ├─► /dev/shm/psvr2_piece.json     headset, wheel, hands in room coordinates
                                 │      └─ Lua app PSVR2Mains: skeleton hands, glued onto the game rim
                                 └─► /dev/shm/psvr2_manettes.txt   controller poses (optional)
                                        └─ SteamVR driver psvr2_manettes ─► CSP animates the driver's arms
```

## 4.2 Requirements

- The camera stream of the headset must be available: the shared memory file
  `/dev/shm/ignition_bq__lighthouse_camera_raw_frames_shm` holds one 8-bit grey frame of 2032x1016 pixels, i.e. two
  1016x1016 fisheye views side by side (left half = camera 0), at about 60 frames per second. This requires the camera
  to be enabled in SteamVR (`camera.enableCamera` in `steamvr.vrsettings`; `outils/camera_onoff.sh on` sets it) and a
  client that keeps the video stream open (`outils/tenir_flux.py`); the launcher below takes care of the latter.
- A build environment for Monado (CMake, Ninja, a C++ compiler and Monado's own build dependencies, see Monado's
  documentation), plus **OpenCV**, **ONNX Runtime** and **Eigen**. Upstream Monado only builds Mercury when its CMake
  finds ONNX Runtime and OpenCV; if the `t_ht_mercury` target does not exist after configuring, check those two first.
  ONNX Runtime: your distribution's development package, or a release from
  <https://github.com/microsoft/onnxruntime/releases>.
- The Mercury model files (not included in this repository, see 4.4).

The paths below (`~/vr/mains/...`) are the ones the launcher `mains.sh` expects at the time of writing.

## 4.3 Fetch Monado, patch Mercury, build `psvr2_mains`

The patch was made against Monado commit `ce2b721` of <https://gitlab.freedesktop.org/monado/monado.git>.

1. Fetch Monado at that commit:

   ```bash
   mkdir -p ~/vr/mains && cd ~/vr/mains
   git clone https://gitlab.freedesktop.org/monado/monado.git
   cd monado
   git checkout ce2b721
   ```

2. Apply the patch (replace `REPO` with the path of this repository):

   ```bash
   git apply --check REPO/psvr2_mains/mercury.patch     # prints nothing if it applies cleanly
   git apply REPO/psvr2_mains/mercury.patch
   ```

   The patch touches `src/xrt/tracking/hand/mercury/hg_sync.cpp` (pre-image blob `9efeba6`) and `hg_model.cpp`
   (pre-image blob `f4f0667`). On a newer Monado the hunks may need to be re-applied by hand; section 4.5 says what
   each one does.

3. Put the front end next to Monado and add it to Monado's build:

   ```bash
   cp -r REPO/psvr2_mains ~/vr/mains/psvr2_mains
   echo 'add_subdirectory(${CMAKE_SOURCE_DIR}/../psvr2_mains ${CMAKE_BINARY_DIR}/psvr2_mains)' >> CMakeLists.txt
   ```

4. Configure and build only the `psvr2_mains` target:

   ```bash
   cmake -G Ninja -B build -DCMAKE_BUILD_TYPE=Release
   ninja -C build psvr2_mains
   ```

   The result is `~/vr/mains/monado/build/psvr2_mains/psvr2_mains`. The build type used for the recorded tests was not
   written down; `Release` is a suggestion (an unoptimised build may not keep up with 60 frames per second).
   `psvr2_mains/CMakeLists.txt` links the Monado targets `t_ht_mercury`, `aux_util`, `aux_tracking`, `aux_os` and
   `aux_math`.

Nothing of Monado is installed or run as an OpenXR runtime: only the Mercury library is linked into the front end.

## 4.4 Mercury models

`psvr2_mains` takes the directory holding Mercury's ONNX models as its first argument; the launcher uses
`~/vr/mains/mercury`. The models are not redistributed here. Upstream publishes them in
<https://gitlab.freedesktop.org/monado/utilities/hand-tracking-models> (Git LFS; Monado's `scripts/get-ht-models.sh`
downloads that repository). Copy its `.onnx` files into `~/vr/mains/mercury`:

```bash
git clone https://gitlab.freedesktop.org/monado/utilities/hand-tracking-models ~/vr/mains/hand-tracking-models   # needs git-lfs
mkdir -p ~/vr/mains/mercury && cp ~/vr/mains/hand-tracking-models/*.onnx ~/vr/mains/mercury/
```

The notes this chapter is based on do not record how the models were obtained originally, nor their exact file names;
if `psvr2_mains` reports `could not create the Mercury tracker`, check which files `hg_model.cpp` tries to open.

## 4.5 What `mercury.patch` changes

| Where | Change | Why |
|---|---|---|
| `hg_model.cpp`, `run_hand_detection_unsafe` | With `PSVR2_DETDBG` set, prints the detector's confidence, centre and size for each view and hand to stderr. | Diagnosis only: this is how the per-camera confidences in 4.11 were read. |
| `hg_sync.cpp`, before `dispatch_and_process_hand_detections` | Adds two globals with C linkage: `float psvr2_graine[2][2][4]` (`[view][hand] = {valid, cx, cy, size}`) and the counter `psvr2_graines_utilisees`. | The seeds, filled in by the front end (4.7). |
| `hg_sync.cpp`, `dispatch_and_process_hand_detections` | The hard-coded threshold `0.92` on the detection confidence averaged over the two views becomes `PSVR2_CONF` (default still 0.92). A hand is now also dropped when one of the two views did not find it. | Tuning. Lowering the threshold was tried and rejected (4.11); the default is unchanged. |
| same function | **Seeding**: if the detector rejects a hand, that hand was not tracked in the previous frame, and both views have a valid seed, the detection is replaced by the seed: `found = true`, confidence 1, centre `((cx+1)/2·W, (cy+1)/2·W)` and size `size·2·W` pixels, `W` being the width of the image given to the detector. | The detector fails on a backlit hand and on a hand closed around the rim. Mercury's keypoint estimation and reprojection check still run afterwards and decide whether a hand is really there. |
| `hg_sync.cpp`, `t_hand_tracking_sync_mercury_create` | `mpiou_double_detection` 0.4 → 0.6 (`PSVR2_IOU2`), `mpiou_single_detection` 0.2 → 0.5 (`PSVR2_IOU1`). | These are Mercury's limits on how much the regions of the two hands may overlap. They were raised because on a steering wheel the hands are close together. No measurement of their effect on its own is recorded. |

Seeds only start a track: once a hand is tracked, Mercury follows it from frame to frame as usual, and the seed is not
consulted again until the hand is lost.

## 4.6 The front end `psvr2_mains`

```
psvr2_mains MODELS_DIR OUTPUT_JSON DURATION_S [transpose_R]
```

For every new camera frame it:

1. copies the frame out of the shared memory (a frame is used only when two reads 1.5 ms apart are identical, i.e. it
   is not being written);
2. shrinks each view to 320x320 with area averaging (`PSVR2_TAILLE`). Mercury would shrink the frame to 160 pixels
   itself, but without smoothing;
3. reloads the seeds (4.7);
4. runs Mercury (`t_ht_sync_process`) on the stereo pair;
5. converts the joints from the left camera's frame to the head frame and writes the output file.

The stereo calibration is compiled in: focal lengths, principal points and Kannala-Brandt (KB4) fisheye coefficients
as published by the PSVR2 toolkit in `vrserver.txt`, and the camera-to-head transforms reported by SteamVR
(`Prop_CameraToHeadTransforms`). They come from a single headset; the same values are in `volant/calibration.py`. If
they differ on your headset, expect a loss of accuracy. The optional fourth argument `1` transposes the stereo rotation
(a development aid; the service does not use it).

### Output format

`OUTPUT_JSON` (`/dev/shm/psvr2_mains.json` in service) is rewritten for every frame, through a temporary file and a
rename, so a reader never sees a partial file:

```json
{"t": 12.3456,
 "gauche": [[x, y, z, qx, qy, qz, qw], ... 26 joints ...],
 "droite": [[x, y, z, qx, qy, qz, qw], ... 26 joints ...]}
```

- `t`: seconds since the program started. Readers use it only to tell a new frame from an old one.
- `gauche` (left) and `droite` (right) are present only when that hand is tracked in this frame.
- 26 joints in OpenXR order: 0 palm, 1 wrist, 2-5 thumb, 6-10 index, 11-15 middle, 16-20 ring, 21-25 little finger.
- `x, y, z`: metres in the OpenVR head frame (x right, y up, -z forward).
- `qx, qy, qz, qw`: Mercury's joint orientation, left as is in the left camera's frame (not rotated into the head
  frame). Nothing downstream uses it.

When the program ends it prints the frame rate, Mercury's average time per frame, the number of seeds used and the
share of frames in which each hand was active.

### Environment variables

| Variable | Default | Effect |
|---|---|---|
| `PSVR2_GRAINES_DIRECT` | unset | Live seed file, re-read for every frame; ignored when older than 0.5 s. |
| `PSVR2_TAILLE` | 320 | Side of the image handed to Mercury, in pixels. |
| `PSVR2_SHM` | the Ignition file above | Shared-memory file to read the frames from. |
| `PSVR2_REC` | unset | Directory: every 15th frame is saved as `img_NNNNN.png`, with a line in `mercury.txt` (palm, wrist and middle-finger joint of each tracked hand, or `-`). |
| `PSVR2_ECLAIR` | off | Brightening before Mercury: `gamma:0.5`, `clahe` or `clahe+gamma:0.6`. Did not help (4.11). |
| `PSVR2_IMAGES` | unset | Replay mode: glob pattern of recorded frames (4.10). |
| `PSVR2_GRAINES` | unset | Replay mode: directory of per-frame seed files. |
| `PSVR2_NREP` | 8 | Replay mode: number of times each frame is fed to Mercury. |
| `PSVR2_DBG` | unset | Replay mode: per-frame diagnostics on stderr. |
| `PSVR2_CONF`, `PSVR2_IOU1`, `PSVR2_IOU2`, `PSVR2_DETDBG` | see 4.5 | Read by the patched Mercury. |

## 4.7 Seeding: looking where the hand should be

The wheel's position in the room is known (wheel chapter), and so is its angle (read from the wheel's input device).
A hand holding the wheel is therefore expected at a known place. The `psvr2-piece` service (`volant/graines.py`)
computes it for every cycle:

1. Take the point on the rim at 9 o'clock for the left hand and at 3 o'clock for the right hand, rotated by the current
   wheel angle, 2 cm in front of the rim plane on the driver's side.
2. Transform it into the head frame with the current headset pose and project it into each camera with the KB4 model.
3. Normalise the pixel position to `[-1, 1]` and write one line per view and hand to `/dev/shm/psvr2_graines.txt`:

   ```
   view hand cx cy size        # view 0/1 = left/right camera, hand 0/1 = left/right, size = 0.20
   ```

No seed is written if the wheel measurement is missing, if the label check says the wheel has moved, if a point is
behind the head, or if a projection falls outside ±0.95 of the image. The front end additionally ignores a seed file
older than 0.5 s and seeds with implausible values.

`size` is the side of the search zone as a fraction of the image. 0.20 was kept after trying 0.14 to 0.45 on a backlit
recording (4.11).

## 4.8 Running it as a service

`mains.sh` starts three transient user services with `systemd-run` (SteamVR must be running and the camera enabled):

```bash
~/vr/mains/mains.sh start     # also: stop, status
```

| Unit | Command | Role |
|---|---|---|
| `psvr2-flux` | `python3 ~/vr/mains/tenir_flux.py 86400` | Keeps the headset's camera stream open. |
| `psvr2-mains` | `PSVR2_GRAINES_DIRECT=/dev/shm/psvr2_graines.txt ~/vr/mains/monado/build/psvr2_mains/psvr2_mains ~/vr/mains/mercury /dev/shm/psvr2_mains.json 86400` | Hand tracking. |
| `psvr2-piece` | `~/vr/mains/venv/bin/python -m volant.publie` (working directory `~/vr/mains/volant-depot`) | Headset pose, wheel, hands in the room, seeds, controller poses. |

Things to know:

- `psvr2-flux` and `psvr2-mains` are started for 86400 s, so they stop by themselves after 24 hours. Run
  `mains.sh start` again before a session if the machine has been up for longer.
- `mains.sh status` shows the state of the three units and the beginning of the two JSON files.
- `psvr2-piece` writes a summary to its journal every 10 s, as soon as a hand was seen:
  `journalctl --user -u psvr2-piece | grep "mains sur"`. `images` is the number of hand frames received (600 at
  60 frames per second), `gauche_vue` / `droite_vue` the frames in which Mercury reported the left / right hand, and
  `gauche_gardee` / `droite_gardee` the frames kept by the filter below. The detection rates in 4.11 come from these
  lines.

### What `psvr2-piece` does with the hands

- **Room coordinates.** Each hand is transformed from the head frame to SteamVR's standing frame with the headset pose
  of the moment the picture was taken, not the current one. The delay between a camera frame and the headset pose was
  measured once at 22 ms (by finding the delay that makes a fixed point of the room stand still while the head moves);
  17 ms are added for Mercury's computation (one frame, an assumption, not a measurement). The headset poses are kept
  in a 120 Hz history and interpolated.
- **Filter** (`FiltreMains`). A jump larger than 3 m/s x elapsed time + 5 cm is ignored until the hand has stayed at
  the new place for 6 frames in a row; left and right are swapped back when swapping brings the hands at least 10 cm
  closer to their last positions; a hand not seen for 0.5 s is forgotten.
- **Output.** `/dev/shm/psvr2_piece.json` carries, besides the headset pose (`casque`), the wheel (`volant`) and the
  label check (`repere_ok`), the keys `gauche` and `droite`: 26 points `[x, y, z]` in room coordinates. A hand
  disappears from the file when no new hand frame has arrived for 0.3 s.

## 4.9 Skeleton hands in the game (Lua app `PSVR2Mains`)

The app reads `psvr2_piece.json` (through Wine's `Z:` drive) on every frame.

### From the room to the car

The app estimates the rigid transform room → car by comparing the headset pose given by SteamVR (in the room) with the
headset pose given by the game (in the car). A sample is taken only when the car is slower than 2 km/h and the head is
still (less than 2 mm of movement and almost no rotation between two frames): while driving, the game reports the head
one frame late relative to the car, which adds an apparent error proportional to speed. The samples are averaged; the
transform is kept unchanged while driving.

The hands are drawn through this transform, so they are attached to the room and do not slide when the head moves.
Each hand is drawn as a skeleton: debug lines for the 27 bone segments and small spheres on the joints.

Fallback: as long as the room → car transform is not available, the app draws the hands from `psvr2_mains.json`
directly, attached to the head. In that mode nothing is glued and the hands follow head movements with the tracking
delay. Data older than 0.5 s is never drawn.

### Gluing onto the game's rim

The game's wheel rarely has the size or the tilt of the real one. Near the rim, the hand is therefore moved to the same
place **on the game's rim**. The formula is in `lua/PSVR2Mains/collage.lua` (plain Lua, unit-tested from Python).

A wheel is described by its centre `c`, its axis `n` (towards the driver), its twelve-o'clock direction `m` (in the rim
plane) and the radius `R` of the middle of the rim. Let `e = n × m`. Subscript `r` is the real wheel brought into car
coordinates, `g` the game's wheel.

For the palm `p` (joint 0):

```
q   = p - c_r
a   = q · m_r        b = q · e_r        h = q · n_r      (components in the real wheel's basis)
ρ   = sqrt(a² + b²)                                       (distance from the wheel axis)
dr  = ρ - R_r                                             (radial offset from the rim)
d   = sqrt(dr² + h²)                                      (distance from the rim's centre line)
```

Weight, with `NEAR = 0.06 m` and `FAR = 0.12 m` (`PRES` and `LOIN` in the code):

```
w = 1                      if d <= NEAR
w = 0                      if d >= FAR
w = t² (3 - 2t)            otherwise, with t = (FAR - d) / (FAR - NEAR)      (smoothstep)
```

Glued palm: same clock angle, same radial and axial offsets, on the game's wheel:

```
k   = (R_g + dr) / ρ
p_g = c_g + (a·k) m_g + (b·k) e_g + h n_g
```

Every joint `p_i` keeps its offset from the palm, rotated rigidly from the real wheel's basis to the game wheel's basis
(the hand is not deformed), and the result is blended with the tracked position:

```
r_i   = ((p_i - p)·m_r) m_g + ((p_i - p)·e_r) e_g + ((p_i - p)·n_r) n_g
out_i = p_i + w · (p_g + r_i - p_i)
```

So within 6 cm of the rim the hand is fully on the game's rim, beyond 12 cm it is at its tracked position, and it moves
continuously in between.

Where the two wheels come from:

- Real wheel: the measurement published by `psvr2-piece`. Its rim plane is taken 2.5 cm in front of the label (slider
  in the app window), and the middle of the rim 1.5 cm inside the measured outer radius.
- Game wheel: the plane and radius of the rim are taken from the thumb bones of the in-game driver
  (`DRIVER:HAND_L_Thumb2`, `DRIVER:HAND_R_Thumb2`, plus 1.5 cm). The origin and bounding box of the steering-wheel node
  `STEER_HR` are wrong on some cars (on the Ferrari SF70H the origin is about 18 cm behind the rim), so the bounding
  box is only a fallback. Twelve o'clock is the car's up direction projected into the rim plane.

### When tracking loses a hand

Mercury often loses a hand that grips the wheel, because the wheel hides most of it. The app handles this as follows:

- A hand that was glued (last weight > 0.5) and is no longer reported **stays on the rim and turns with the wheel**: its
  last glued pose is rotated around the game wheel's axis by the change of steering angle since then. It stays until
  tracking sees it again.
- A hand that was in the air and is lost is kept at its last position for 0.5 s, then disappears.
- When in doubt, the hand stays on the wheel: a hand that was holding the rim is released only if tracking sees it away
  from the rim (weight ≤ 0.5) for 1.0 s continuously (`DOUTE_S`). A false detection typically jumps from place to place,
  so a move of more than 5 cm between two frames (`SAUT_M`) resets that count: only a hand seen away *consistently* is
  released. The price is that a hand that really leaves the wheel follows 1 s late.
- If there is no reliable position at all (the room → car transform is being recomputed after a correction, or the
  tracking data is more than 0.5 s old), hands that were holding the rim are still drawn on it, turning with the wheel,
  instead of dropping to the head-attached fallback.
- Every release and every change of drawing mode is appended, with the time and the reason, to
  `/dev/shm/psvr2_mains_evenements.txt`, so a hand that lets go can be explained afterwards.

History of this rule: the first version (0.6 s, no jump filter) was not enough. In the next race the right hand was
seen on only 85 to 513 frames out of 600 per 10 s (the left one on nearly all of them), three alignment touch-ups
happened during the race, and the player still saw hands leaving the wheel. The jump filter, the 1.0 s delay, the
"held without a reliable position" mode and the event log were added in response.

### A bug fixed late: hands stuck in fallback mode

After every alignment correction the app discards the room → car transform and estimates it again, because the origin
has just moved. It used to require 30 still samples before using the new transform for anything. Driving off before
those 30 samples were collected (samples are only taken below 2 km/h) left the hands in fallback mode, attached to the
head and never glued, for the whole race.

Now the transform is usable **for drawing** after 3 samples (`MINIMUM_DESSIN`); the wheel alignment itself still waits
for the full average. The release rule above was added at the same time. Both are covered by unit tests
(`volant/tests/test_collage.py`: `test_passage_utilisable_pour_le_dessin_avant_d_etre_valide_pour_le_calage`,
`test_main_collee_puis_vue_loin_un_instant_reste_collee`, `test_main_vue_loin_assez_longtemps_est_liberee`,
`test_main_jamais_collee_ou_encore_collee_n_est_pas_retenue`). **At the time of writing this fix had not yet been
confirmed in the headset.**

## 4.10 The driver's animated hands (virtual SteamVR controllers)

CSP's Lua API offers nothing to drive the bones of the driver model, but CSP can already animate the driver's arms from
VR controllers (`CONTROLLERS_RIG`, marked experimental by CSP). CSP also has a hand-tracking option, but only in OpenXR
mode; this setup runs the game through OpenVR. So the tracked hands are presented to SteamVR as two controllers:

```
psvr2-piece (volant/manettes.py) ─► /dev/shm/psvr2_manettes.txt ─► driver psvr2_manettes ─► SteamVR ─► CSP
```

### Controller poses

When `"mains_pilote": true` is set in `~/vr/mains/reglages.json`, `psvr2-piece` writes, 120 times per second, one line
per hand:

```
hand valid x y z qw qx qy qz trigger      # hand 0 = left, 1 = right; valid 0/1; metres; raw tracking frame
```

- Position: the palm joint. Orientation: -Z along the fingers (wrist → base of the middle finger), +Y out of the back
  of the hand, +X to the right.
- An optional per-hand correction (rotation and translation in the controller's own frame) from
  `~/vr/mains/pilote.json` is applied; the file is re-read every second (see "Calibrating" below).
- The pose is converted from the standing frame to SteamVR's raw tracking frame (the transform is refreshed every 5 s).
- `trigger` is always 0 for now. A pinch gesture to press touch screens in cars was planned and is not implemented.

### The SteamVR driver

`manettes_steamvr/pilote.cpp` is a minimal OpenVR driver. It registers two controllers (serials `psvr2_main_gauche`
and `psvr2_main_droite`) that identify themselves as HTC Vive controllers, with left and right role hints. A thread
reads the file every 8 ms. A hand marked invalid, or a file older than 0.3 s, yields a connected but untracked
controller, which the game ignores: the driver model then goes back to its normal animation.

1. Build it (needs `g++` and the OpenVR driver header `openvr_driver.h`; by default the copy shipped in the Monado tree,
   `~/vr/mains/monado/src/external/openvr_includes`, is used):

   ```bash
   manettes_steamvr/construit.sh                      # or: construit.sh /path/to/openvr/headers
   ```

   This creates `manettes_steamvr/psvr2_manettes/` with `driver.vrdrivermanifest` and
   `bin/linux64/driver_psvr2_manettes.so`. Build it where it will stay: SteamVR is given this path. In the original
   installation the `manettes_steamvr/` and `outils_essai/` directories were copied into `~/vr/mains/volant-depot/`.

2. With the game and SteamVR closed, enable everything in one command:

   ```bash
   manettes_steamvr/branche.sh on        # off to undo, etat to show the status
   ```

   `on` does three things (and `off` reverts them):

   - registers the driver with SteamVR: `vrpathreg adddriver .../psvr2_manettes` (a copy of
     `~/.config/openvr/openvrpaths.vrpath` is kept as `openvrpaths.vrpath.avant-manettes`);
   - sets `"mains_pilote": true` in `reglages.json`;
   - writes the CSP setting below (a copy of each file is kept as `vr_tweaks.ini.avant-manettes`).

3. Start SteamVR, `mains.sh start`, and the game.

### The CSP setting

In the user's CSP configuration, i.e. under the game's Proton prefix,
`.../steamapps/compatdata/244210/pfx/drive_c/users/steamuser/Documents/Assetto Corsa/cfg/extension/vr_tweaks.ini`:

```ini
[CONTROLLERS_INTEGRATION]
CONTROLLERS_RIG=1
INTERACT_WITH_UI=0
INTERACT_WITH_MIRRORS=0
SHOW_CONTROLLERS_POINTS=0
SHOW_CONTROLLERS_LINE=0
```

`CONTROLLERS_RIG=1` makes the driver's hands follow the controllers. The other lines stop the hands from moving the
mouse pointer and hide the pointer lines the game would draw.

If you start the game with a launcher that copies a settings profile over the game's configuration at every start,
the setting must be in **every** profile, otherwise it is silently lost. `branche.sh` also patches every
`<profile>/extension/vr_tweaks.ini` under `$PSVR2_PROFILS_AC` (default `~/vr/ac/profils`). This was a real failure: with
the setting in only one profile, the driver's hands no longer left the wheel in the others.

### How CSP behaves

Measured with the recordings described below:

- CSP makes the driver's hand follow the controller only **away from the wheel**. Near the wheel it leaves the hand on
  the wheel, with the game's normal steering animation.
- Away from the wheel, the link controller → hand bone is rigid (0.2 cm of scatter).

### Calibrating controller → hand

Out of the box the driver's hand does not land on the tracked hand: CSP holds the hand at some offset from the
controller. `outils_essai/regle_pilote.py` measures that offset from data recorded in the game.

- When the file `/dev/shm/psvr2_releve_pilote` exists, the Lua app writes to `/dev/shm/psvr2_pilote.json`, once per
  second, one JSON line per rendered frame: the controllers as the game sees them, the bones of the driver's hands
  (`RIG_HAND_L/R`, base of index, middle and little finger) and the tracked joints, all in car coordinates.
- `regle_pilote.py` keeps the frames where the hand bone moves (faster than 3 cm/s, i.e. the hand is away from the
  wheel and follows the controller), fits the rigid transform between the tracked joints (wrist and three finger bases)
  and the bones, and writes its inverse to `pilote.json`. A hand is accepted only with at least 30 usable frames, a
  bone scatter below 1.5 cm and a residual below 2.5 cm. A new measurement is composed with the correction already in
  place.

Automated run, nothing to click, instructions spoken in the headset through `spd-say` (speech-dispatcher):

```bash
outils_essai/regle_pilote_auto.sh        # [recording length = 40 s] [maximum wait = 3600 s]
```

It waits for a race with the wheel aligned, asks you to keep both hands on the wheel, then to move one hand and the
other slowly while turning the wrists, computes and applies the correction, and announces the result. It expects the
repository's Python package in `~/vr/mains/volant-depot` and the virtual environment in `~/vr/mains/venv`.

## 4.11 Offline replay and how the tuning was done

Tuning in the headset is slow and not repeatable, so the detection was tuned on recordings.

1. **Record** a session (frames, headset poses, wheel angles), headset on, hands on the wheel:

   ```bash
   cd ~/vr/mains/volant-depot && ~/vr/mains/venv/bin/python -m volant.enregistre_brut ~/vr/mains/rec1 60
   ```

   It keeps one frame out of three (20 per second) as `img_NNNNN.png`, plus `meta.npy`. Alternatively, `PSVR2_REC=DIR`
   makes the running `psvr2_mains` save every 15th frame.

2. **Replay** frames through the same binary. Each line of the output is one frame, with `G` (left) and `D` (right)
   followed by the palm position in the left camera's frame (`brut`) and in the head frame (`tete`), or `-`:

   ```bash
   PSVR2_IMAGES="$HOME/vr/mains/rec1/img_*.png" \
     ~/vr/mains/monado/build/psvr2_mains/psvr2_mains ~/vr/mains/mercury /dev/null 1
   ```

   Mercury tracks from frame to frame, so each frame is fed several times (`PSVR2_NREP`) and only the last result is
   printed.

3. **Generate per-frame seeds** for a recording that has `meta.npy`:

   ```bash
   ~/vr/mains/venv/bin/python -m outils_essai.graines_rejeu ~/vr/mains/rec1      # writes rec1/graines/img_NNNNN.txt
   ```

4. **Compare variants** with `outils_essai/essai_jour.py`. It preprocesses the frames in several ways, replays each
   variant in parallel and prints the share of frames with a left and a right hand:

   ```bash
   cd REPO
   PAS=1 DEBUT=0 N=400 NREP=3 PSVR2_GRAINES=$HOME/vr/mains/rec1/graines \
     ~/vr/mains/venv/bin/python -m outils_essai.essai_jour ~/vr/mains/rec1 brut gain masque retinex
   ```

   Variants: `brut` (unchanged), `gain`, `masque` (bright areas replaced by dark, then gain), `masque_flou`, `retinex`,
   `retinex_masque`, `log`, `clahe_fort`. Results go to `/dev/shm/essai_VARIANT.txt`.

5. **Score** the replays with `outils_essai/juge.py`: for each hand, the share of frames where it is found within
   20 cm of where a hand on the wheel should be ("true") or elsewhere ("false"). The reference positions at the top of
   the file are for one seating position; adjust them to yours.

   ```bash
   ~/vr/mains/venv/bin/python outils_essai/juge.py /dev/shm/essai_*.txt
   ```

Lessons learned while tuning:

- **Replay consecutive frames** (`PAS=1`) with a small `NREP` (3); otherwise the results are wrong. The records do not
  say why. A likely reason is that seeds only act when the hand was not tracked in the previous frame, and tracking
  then carries on from frame to frame, which skipped and repeated frames do not reproduce.
- With a locale that uses a decimal comma, `awk` misreads values such as `0.88` in the debug output; use `LC_ALL=C`.
- The detector's confidence per camera (`PSVR2_DETDBG=1`) shows directly why a hand is rejected (step 3 below).

How the backlight problem was worked through:

1. The filter was ruled out first: the 10 s summaries showed "seen = kept" everywhere, so the hands were lost by
   Mercury's detection.
2. Brightening (gamma 0.6 and 0.45, CLAHE, CLAHE + gamma) recovered nothing on the backlit recording.
3. Brightening or masking the bright window raised the detector's confidence for the left camera from 0.05 to about
   0.5, but not for the right camera, and Mercury requires an average of at least 0.92 over both views.
4. Lowering that threshold (`PSVR2_CONF`) brought the right hand back but put the left hand in the wrong place.
5. Seeding (4.7) was then implemented and the size of the search zone tuned on the same recording.

## 4.12 Test results

All figures come from one installation: one PS VR2, one Logitech G29, one room, CSP 0.3.1. "Per 10 s" figures are the
service's summaries (4.8); the others are offline replays.

### Detection rates by lighting

| Condition | Seeds | Measurement | Result |
|---|---|---|---|
| Evening, no backlight (recording) | no | frames with a hand, offline | 113 / 120 |
| No backlight, race, Ferrari SF70H: hands gripping the wheel | no | frames with the hand, live | 0 to 30 % |
| Same session: hand waved in the air | no | live | left 100 %, right 35 to 55 % |
| Evening, race, Ferrari SF70H, 242 s | no | time with the hand published | left 117 s, right never |
| Daylight, bright window behind the wheel (backlit) | no | frames with a hand, offline | 0 / 481, also with gamma 0.6, gamma 0.45, CLAHE, CLAHE + gamma |
| Same room and hour, backlight blocked, race 1 | no | per 10 s, live | 75 to 100 %, most often 100 % |
| Same, race 2 | no | per 10 s, live | 50 to 100 %; average left 82 %, right 81 % |
| Backlit recording, 400 consecutive frames | yes | offline | left 48 to 78 %, right 49 to 63 % (the records give these ranges without saying what varies between runs; another note says 50 to 78 %) |
| Backlit, race, later in the afternoon | yes | per 10 s, live | 77 to 100 %, most often 100 % |
| Front lighting, race | yes (service default) | per 10 s, live | both hands on 600 / 600 frames |

Notes:

- The live backlit test with seeds was done when the daylight was fading and the window was no longer saturating the
  cameras; it is an easier case than the 0 / 481 recording. A repeat at midday with a saturated window is not recorded.
- The two Ferrari SF70H sessions without seeds are from different days. The records disagree on the time of day of the
  first one (a summary says evening, the test log says mid-morning); in both versions there was no backlight complaint.
- The filter in `psvr2-piece` rejected 6 frames out of about 7000 in race 2 above: it is not what loses hands.
- On one passage of the backlit recording where the right hand leaves the wheel, seeding did not invent a hand on the
  rim. This was checked on that one passage only.

### Before and after

| What | Before | After |
|---|---|---|
| Backlit recording, offline | 0 % (0 / 481) | 48 to 78 % left, 49 to 63 % right with seeds |
| Backlit, live | no hand displayed | 77 to 100 % per 10 s with seeds (fading daylight, see above) |
| Hand lost while gripping the wheel | shown for 2 s on the rim, then gone | stays on the rim and turns with the wheel until seen again |
| Driver's hand vs tracked hand, left | 7.8 cm apart | fit residual 0.7 cm (1175 frames, bone scatter 0.17 cm, rotation correction 103°) |
| Driver's hand vs tracked hand, right | 8.2 cm apart | fit residual 0.6 cm (958 frames, bone scatter 0.22 cm, rotation correction 100°) |
| Drawing after an alignment correction | 30 still samples needed, else fallback mode for the whole race | 3 samples (unit-tested, not yet confirmed in the headset) |

The driver-hand figures are the calibration tool's own fit statistics, not an independent measurement in the headset.

### Other measurements

| Quantity | Value |
|---|---|
| Camera frame rate | 60.0 frames per second |
| Delay camera frame → headset pose | 22 ms (scatter of a fixed point 5.8 mm → 4.2 mm once compensated) |
| Extra delay assumed for Mercury | 17 ms (not measured) |
| Controller → hand bone link, away from the wheel | rigid, 0.2 cm |
| Controller as sent vs as seen by the game | about 30° and 3 cm, constant |

Mercury's computation time per frame is printed by `psvr2_mains` when it exits; no value was recorded.

### What was validated in the headset

| Item | Cars | Verdict |
|---|---|---|
| Skeleton hands, backlight blocked | `rss_gtm_furiano` | "The hands are in the right place"; a released hand follows well; hands disappear when moved elsewhere; "it drops out sometimes but in general it is good". |
| Skeleton hands with seeds, backlit (fading daylight) | not recorded | "The hands were good." |
| Wheel alignment and hands together | Audi R8 LMS, Ferrari SF70H and `rss_gtm_furiano` are named in the records; the full list of cars tried later is not | "It works with all the cars." |
| Driver's animated hands, before calibration | not recorded | "They move, twisted." |
| Driver's animated hands, after calibration, setting in all profiles | not recorded | "They follow, a good base, to be improved later." |
| SteamVR update to 2.19.6 | n/a | The `psvr2_manettes` driver still loads; cameras and hand tracking still work. |

Not validated in the headset at the time of writing:

- the fix of 4.9 (transform usable for drawing after 3 samples) and the final release rule (1.0 s, jump filter, hands
  held without a reliable position);
- the same rule applied to the game's own driver hands. The player asked to see only the driver's hands, placed on
  his own hands, so the skeletons and markers are hidden by default (`actif = false`, `reperes = false`; switch them
  on in the app window). The virtual-controller path now goes through `volant.manettes.Tenue`: a hand seen within
  12 cm of the real rim is remembered; if tracking loses it, or sees it elsewhere without that lasting 1 s in a row
  (a jump of more than 5 cm between two frames resets the count), the controller keeps its last pose on the rim,
  rotated about the real wheel axis by the change of steering angle. Covered by 4 unit tests; not yet tried in a race;
- seeds at midday with a saturated window behind the wheel;
- the direction in which a held hand turns with the wheel (positive steering assumed clockwise) was never checked on
  its own;
- whether to keep the skeletons once the driver's hands are good enough (left undecided).

## 4.13 Known limits

- **Skeletons, not meshes.** The tracked hands are drawn with debug lines and spheres. The only modelled hands are the
  game's own driver hands (4.10).
- **Backlight.** With a strong light source behind the wheel the detector fails; seeding helps for hands on the wheel
  only, and tracking stays less reliable than with light from the front. Light the hands from the front if you can.
- **9-and-3 grip assumed.** Seeds are placed at 9 and 3 o'clock on the rim, turned with the wheel. A 10-and-2 grip, or
  one hand at the bottom of the wheel, gets no help and relies on the detector alone. The game rim is also located from
  the driver model's thumbs, which assumes the model holds the wheel at 9 and 3.
- **Hands gripping the wheel are hard for Mercury** even in good light, because the wheel hides them. The app covers
  this by keeping a lost hand on the rim; the hand you see there is then the last pose seen, turned with the wheel, not
  a live pose.
- **A hand that leaves the wheel outside the cameras' view stays drawn on the wheel** until tracking sees it again.
- **A hand that is not really there could be drawn on the wheel** if seeding produces a false positive. This was not
  observed, but it was only checked on one recorded passage.
- **Driver's hands follow only away from the wheel**; on the wheel CSP keeps its own animation. `CONTROLLERS_RIG` is
  experimental in CSP. The trigger is never pressed, so touch screens and buttons in cars cannot be operated yet.
  Whether the real Sense controllers can be switched on at the same time was not tested.
- **One headset, one wheel.** The camera calibration compiled into `psvr2_mains` and `volant/calibration.py` comes from
  a single PS VR2; everything was tried with a single wheel (Logitech G29). PS VR2 on Linux and Assetto Corsa only.
- **Services stop after 24 hours** (4.8).
- Minor: `psvr2_mains` does not check the result of opening its output files; the joint orientations in its output are
  not expressed in the head frame.
