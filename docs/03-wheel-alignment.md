# 3. Wheel alignment: the game wheel exactly where your real wheel is

In Assetto Corsa VR, the steering wheel of the car is placed automatically where your real wheel is, for any car. You
reach for your wheel and you grab the one you see. Nothing to click during a race, and you never have to let go of the
wheel.

How it works, in one paragraph: a printed label on the hub of the real wheel is seen by the two bottom cameras of the
PS VR2 (chapter 2). Turning the wheel makes the label describe a circle whose centre and axis give the pose of the wheel
in the room. A service publishes the headset pose and the wheel pose. A Lua app inside the game compares, while the car
is stopped, where the headset is in the room and where it is in the car, deduces where the real wheel falls inside the
car, and asks the service to shift and rotate SteamVR's seated origin until the real wheel coincides with the rim of
the game wheel. Every 2 seconds the label is checked again; if the wheel or the tracking frame has moved, the wheel is
measured again in the background.

File names, identifiers and JSON keys are French (glossary in the top-level README). The most frequent here: `volant`
= steering wheel, `piece` = room, `casque` = headset, `etiquette` = label, `jante` = rim, `axe` = axis, `midi` = 12
o'clock direction, `rayon` = radius, `ecart` = offset, `lacet` = yaw, `calage` = alignment, `essai` = attempt,
`repere` = marker / reference frame, `demande` = request, `reglages` = settings, `mains` = hands.

## Contents

1. [What you need](#1-what-you-need)
2. [Install](#2-install)
3. [Print and stick the label](#3-print-and-stick-the-label)
4. [Choose the wheel](#4-choose-the-wheel)
5. [Measure the wheel](#5-measure-the-wheel)
6. [Every session](#6-every-session)
7. [The publisher service](#7-the-publisher-service-volantpublie)
8. [The in-game app](#8-the-in-game-app-psvr2mains)
9. [Moving the seated origin](#9-moving-the-seated-origin)
10. [The label check and the automatic re-measurement](#10-the-label-check-and-the-automatic-re-measurement)
11. [Thresholds and why they have these values](#11-thresholds-and-why-they-have-these-values)
12. [Test results](#12-test-results)
13. [Diagnostics](#13-diagnostics)
14. [Known limits](#14-known-limits)

## 1. What you need

- Linux, SteamVR, a PlayStation VR2 with the PC adapter, and the camera stream of chapter 2.
- Assetto Corsa with Content Manager and Custom Shaders Patch (CSP; tested with 0.3.1), rendering through OpenVR.
- A steering wheel seen by Linux as an input device. Only the Logitech G29 was tested.
- A printer.

## 2. Install

```bash
./installe.sh --check       # reports what is missing, changes nothing
./installe.sh               # installs
./installe.sh --uninstall   # removes the app and the Python environment, keeps your measurement and settings
```

What `installe.sh` does:

| Step | Result |
|---|---|
| Finds Assetto Corsa in the Steam libraries, checks that CSP is there (`extension/` folder) | stops if missing |
| Copies `volant/`, `pyproject.toml`, `etiquette-volant.pdf` | `~/vr/mains/volant-depot/` |
| Copies `mains.sh`, `tenir_flux.py`, `camera_onoff.sh` | `~/vr/mains/` |
| Creates a virtual environment with numpy, opencv-python-headless, pillow | `~/vr/mains/venv/` |
| Installs the Python `openvr` package | `~/vr/mains/lib/` |
| Copies the Lua app | `<Assetto Corsa>/apps/lua/PSVR2Mains/` |

The folder `~/vr/mains` can be changed with the environment variable `PSVR2_VOLANT_DOSSIER`.

All `python -m volant.…` commands below are run from `~/vr/mains/volant-depot` with `~/vr/mains/venv/bin/python`:

```bash
cd ~/vr/mains/volant-depot
alias vpy=~/vr/mains/venv/bin/python
```

## 3. Print and stick the label

1. Print `etiquette-volant.pdf` at **100 %** (no "fit to page") on **matte** paper. The page is A4 and holds two
   identical labels; the second one is a spare.
2. Check with a ruler that the black square measures 40 mm.
3. Cut one label along the grey line (the white margin around the black square is needed for detection).
4. Stick it flat on the centre of the wheel hub, facing the driver.

The label is ArUco marker number 0 of the 4 x 4 dictionary (`DICT_4X4_50`), 40 mm wide. The PDF can be regenerated with
`vpy -m volant.etiquette output.pdf`.

The label does not have to sit exactly on the rotation axis: the measurement finds the rotation centre and stores the
offset between the label and that centre (a label 8 mm off-centre is one of the unit-test cases). It must however stay
flat, and it must not move afterwards.

A bright tape on the rim was also planned as a marker. On real frames it drowned among 50 to 90 bright spots per view
(buttons, fingers, screens), so it is not needed and everything relies on the label. The code that looks for a tape
remains: if it finds one it measures the rim radius, otherwise the radius you enter in step 4 is used.

## 4. Choose the wheel

```bash
vpy -m volant.choisis_volant
```

The tool lists the connected input devices that have a steering (X) axis, then asks for:

| Question | Stored as | Default (G29) | Accepted range |
|---|---|---|---|
| Which device is your wheel | `nom_volant` | `Logitech G29 Driving Force Racing Wheel` | any listed device |
| Total rotation from lock to lock, in degrees | `course_deg` | 900 | 90 to 2520 |
| Rim diameter, outer edge to outer edge, in cm | `rayon_jante_m` (radius, m) | 28 cm | 16 to 50 cm |

Settings are saved in `~/vr/mains/reglages.json`. A value outside its range is replaced by the default. The same file
holds `mains_pilote` (chapter 4).

The wheel angle is read from the Linux input device (absolute X axis). Content Manager already sets the wheel's rotation
range to that of each car, so the real wheel and the game wheel turn together.

## 5. Measure the wheel

Do this once, and again whenever the wheel base is moved in the room or the label is re-stuck.

1. Close every screen that shows the label PDF: the cameras would read it too.
2. Start SteamVR, with the camera enabled (chapter 2). No game is needed.
3. Put the headset on and sit in your driving position.
4. Run:

   ```bash
   vpy -m volant.mesure_volant 30
   ```

5. For the next 30 seconds, look at the wheel and turn it slowly from one side to the other, well beyond 60° in total.
6. Read the report. Example of the format:

   ```
   <n> frames; <n> without headset pose; <n> without wheel angle; label read 688 times
   MEASUREMENT SAVED: centre [-0.066, 1.199, -0.363] m; centre obtained from the wheel rotation; <n> readings discarded; range 239°; dispersion 3.9 mm; diameter 28.0 cm (configured value, no tape found)
   ```

   (The figures shown are those of the reference measurement of this project; `<n>` stands for counts that were not
   recorded.)

The result is written to `~/vr/mains/volant.json`. If the measurement is rejected, the previous file is kept and the
reason is printed. Exit code: 0 saved, 1 rejected, 2 SteamVR or the cameras not responding.

If `psvr2-piece` (section 7) is already running, restart it after a manual measurement (`mains.sh start`): the service
reads `volant.json` only when it starts.

### What the measurement does

For every frame that has a valid headset pose and a wheel angle:

1. The label is searched in each of the two views (OpenCV ArUco detector). Its four corners are undistorted with the
   fisheye calibration and its pose is solved with `solvePnP` (`SOLVEPNP_IPPE_SQUARE`, 40 mm square).
2. If both cameras read it, the centre is **triangulated** from the two centre pixels. A single view is less accurate
   in depth (7.7 mm off in the synthetic test).
3. Centre, normal and in-plane x axis of the label are converted to the room with the headset pose.

Then, over all readings:

| Step | Rule |
|---|---|
| Minimum data | at least 20 readings of the label, otherwise rejected |
| Readings from elsewhere | only the largest group of readings within 4 cm is kept (a label on a screen is discarded) |
| Wheel axis | median of the label normals, turned towards the headset |
| Wheel centre, wheel turned by 60° or more | centre of the least-squares circle through the label centres, accepted if that circle has a radius under 3 cm and a fit error under 3 mm |
| Wheel centre, otherwise | median label centre, corrected by the label offset stored by an earlier measurement if there is one |
| Label offset (`decalage_etiquette`) | when the centre comes from the rotation: position of the rotation centre in the label's own frame; stored so that a single reading of the label gives the wheel centre later |
| 12 o'clock direction (`midi`) | the room vertical projected into the wheel plane (valid because at angle 0 the top of the wheel is up) |
| Rotation direction (`sens`) | +1 or -1, from how the label turns with the wheel angle; needs a range of 10° or more |
| Rim radius (`rayon`) | from a tape if one is found (wheel turned 60° or more, points at a constant radius within 6 mm), otherwise the value from the settings |
| `dispersion_mm` | RMS distance of the kept label centres to their median |

Fields of `volant.json`:

| Key | Meaning |
|---|---|
| `centre` | wheel centre in the room (SteamVR standing universe), metres |
| `axe` | unit axis of the wheel, pointing towards the driver |
| `midi` | unit vector from the centre to the top of the rim |
| `sens` | rotation direction of the wheel angle around `axe` |
| `rayon`, `rayon_mesure` | rim radius in metres, and whether it was measured or taken from the settings |
| `centre_par_rotation` | true if the centre comes from the circle fit |
| `decalage_etiquette` | label-to-centre offset, or null if never measured by rotation |
| `dispersion_mm`, `plage_angle_deg`, `nb_etiquettes`, `nb_ecartees`, `date` | quality figures: scatter, angle range, readings kept, readings discarded, date |

Turn the wheel enough during the first measurement. Without a rotation of 60° the label offset is not measured
(`decalage_etiquette` stays null) and the wheel centre is simply the label centre; any off-centre error of the label
then goes straight into the alignment, now and after every automatic re-measurement.

### Accuracy of the measurement

| Measurement | Result |
|---|---|
| Reference measurement: 30 s, range 239°, 688 readings | scatter 3.9 mm, centre from the rotation |
| Same wheel, analysis of an earlier recording | centre within 3 mm of the reference |
| Unit test: label 8 mm off-centre, 1 mm noise, 100° swings | centre within 3 mm, axis within 2° |
| Unit test: 40 % of the readings coming from a label on a screen | centre within 4 mm, the stray readings discarded |

## 6. Every session

1. Start SteamVR (camera enabled).
2. Start the services:

   ```bash
   ~/vr/mains/mains.sh start      # prints the state of the three services
   ~/vr/mains/mains.sh status
   ~/vr/mains/mains.sh stop
   ```

   `mains.sh start` refuses to start if the SteamVR camera is disabled or if `vrcompositor` is not running.

   | Service (systemd user unit) | Program | Role |
   |---|---|---|
   | `psvr2-flux` | `tenir_flux.py` | keeps the camera stream open |
   | `psvr2-mains` | `psvr2_mains` (chapter 4) | hand tracking; it fails harmlessly if the hand tracker is not built |
   | `psvr2-piece` | `python -m volant.publie` | headset pose, wheel pose, label check, origin moves |

   The services stop by themselves after 24 hours.

3. Start a race. The first time, enable the app **PSVR2 Mains** in the game's app bar (Custom Shaders Patch Lua app).
4. Stay stopped for a few seconds, hands on the wheel, looking roughly towards the wheel so that the cameras see the
   label. The view moves by itself until the two wheels coincide. Nothing is changed while the car is moving.

The app window shows the state, the remaining offset, and these controls:

| Control | Effect |
|---|---|
| Slider "Real wheel rim in front of the label" | distance between the label and the plane of the real rim, default 2.5 cm (-5 to 10 cm) |
| "Align the wheel automatically" | turns the automatic alignment on or off |
| "Glue the hands onto the game rim", "Show the hands" | chapter 4 |
| "Show the markers" | green circle = the real wheel as measured, red cross = centre of the game wheel |
| "Stop alignment" | turns automatic alignment off; recentre the view in SteamVR to return to the normal position |
| "Start over" | discards the room -> car estimate and the attempt counter |

The green circle is the quickest check of the measurement: with the headset on, it must sit on your real wheel.

## 7. The publisher service (`volant.publie`)

One Python process, three loops.

**Main loop, 120 Hz.** Reads the headset pose and writes `/dev/shm/psvr2_piece.json` atomically (write to a temporary
file, then rename):

| Key | Content |
|---|---|
| `t` | monotonic time of the write |
| `casque` | head -> room matrix, 3 x 4, row by row (12 numbers), or null if the headset is not tracked |
| `volant` | `centre`, `axe`, `midi`, `rayon` of the measured wheel, or null if there is no measurement |
| `repere_ok` | null = label not checked yet, true = label found where the measurement says, false = wheel or tracking frame has moved |
| `gauche`, `droite` | the tracked hands in the room, 26 joints each, when present (chapter 4) |

The same loop writes the hand search areas and the virtual controller poses used in chapter 4.

**Label check, every 2 s.** Section 10.

**Request listener, every 50 ms.** Reads `/dev/shm/psvr2_demande.json`, written by the game app, and moves SteamVR's
seated origin (section 9).

The game runs under Proton and reaches these files as `Z:\dev\shm\…`.

## 8. The in-game app (`PSVR2Mains`)

`lua/PSVR2Mains/PSVR2Mains.lua`, a Custom Shaders Patch Lua app. `collage.lua` holds the pure-Lua parts that are unit
tested outside the game.

### 8.1 Room -> car transform

The app knows the headset twice: in the room (from `psvr2_piece.json`) and in the car (from the game:
`sim.headsetPosition`, `headsetLook`, `headsetUp`, converted to the car frame). Both describe the same rigid body, so
one frame is enough to compute the rigid transform room -> car. To remove noise it is averaged:

| Rule | Value |
|---|---|
| Only when the car is stopped | speed under 2 km/h |
| Only when the head is still | position change between two game frames under 2 mm (sum over the three axes), and direction change under 0.0015 (same sum, on the head's back axis) |
| Ring buffer | the last 60 still samples |
| Hands may use the transform | from 3 samples |
| Transform declared ready | from 30 samples |
| Alignment acts | when the buffer holds 60 samples |

The average is re-orthonormalised, room vertical first.

Why only at standstill: while driving, the game reports the head one frame behind the car. The apparent offset grows
with speed and reached 35 cm in the first tests. While the car moves, the transform is kept as it is.

A **recentre** (SteamVR recentre, seat moved by hand, origin moved by someone else) is detected when the transform of
the current frame puts the real wheel more than 3 cm away from where the averaged transform puts it, for more than
0.5 s. The samples and the attempt counter are then discarded and the estimate starts again.

### 8.2 Where the game wheel is

The two wheels are compared at the **centre of the plane of their rim**, not at their hub.

- Game wheel: node `STEER_HR` of the car (or `STEER_LR`). The origin of that node is not reliable: on a single-seater
  it was about 18 cm behind the rim, and its bounding box was wrong (0.70 m). The plane and radius of the rim are
  therefore taken from the thumbs of the virtual driver, which wrap around the rim on every car: bones
  `DRIVER:HAND_L_Thumb2` and `DRIVER:HAND_R_Thumb2`, plus 1.5 cm (half the thickness of a rim). The result is accepted
  if the rim plane is at most 35 cm from the node origin on the driver's side, or at most 5 cm on the far side, and
  the radius is between 9 and 20 cm.
  Otherwise the bounding box of the node is used, and failing that a radius of 12.5 cm at the node origin. The method
  used is reported as `methode` (`thumbs`, `box` or `default`). It is computed once per session.
- Real wheel: the measured centre moved by 2.5 cm along the axis towards the driver (the rim plane is in front of the
  label; this is the slider of the app window).

Two quantities are computed in the car frame:

- `ecart`: game rim centre minus real rim centre (3 numbers, shown in cm);
- `lacet`: the angle around the room vertical that would bring the axis of the game wheel onto the axis of the real
  wheel.

Only a translation and a yaw are ever applied. Pitch and roll are never touched: the horizon would tilt.

### 8.3 Alignment loop

Each game frame at standstill, once the buffer is full:

1. If `repere_ok` is false: wait (the wheel is being measured again).
2. If `repere_ok` is null: wait until the label has been checked, but no longer than 10 s.
3. If the offset is under the threshold (8 mm and 0.5°; 2 cm and 2.5° once aligned): state `aligned`, attempt counter
   back to 0.
4. If the app was aligned before, the offset must stay above the threshold for 2 s before anything is moved.
5. After 6 attempts without success: stop.
6. If the offset exceeds 2.4 m on an axis or 31° of yaw: refuse.
7. Otherwise write a request to `/dev/shm/psvr2_demande.json`, discard the samples, wait 0.6 s, and estimate again.

The request:

```json
{"n": 176470000012, "piece": [0.0312, -0.0105, 0.2150], "lacet": 0.04014, "pivot": [-0.0627, 1.2132, -0.3349]}
```

| Key | Meaning |
|---|---|
| `n` | request number (time x 100 + counter); the service applies each number once |
| `piece` | the offset expressed along the room axes, metres |
| `lacet` | yaw in radians, 0 if the yaw is already within its threshold |
| `pivot` | centre of the real rim in the room: the yaw is applied around this point |

(The numbers in the example are illustrative.)

### 8.4 States shown by the app

The state is shown in the app window and written every second to `/dev/shm/psvr2_app.json` (key `etat`).

| State | Meaning | What to do |
|---|---|---|
| `starting` | the app has just loaded | - |
| `tracking stopped (no headset pose)` | `psvr2_piece.json` is missing or older than 0.5 s | run `mains.sh start` |
| `headset not tracked` | the service runs but SteamVR gives no valid headset pose | check tracking |
| `estimating the room -> car transform (n/30)` | collecting still samples | stay stopped, keep the head still |
| `driving: alignment will finish at standstill (n/30)` | the car moves and the estimate is not ready | stop the car when convenient |
| `waiting for the car to stop` | the estimate is ready, the wheels are not aligned yet, the car moves | stop the car |
| `checking where the real wheel is` | waiting for the first label check (10 s at most) | look towards the wheel |
| `the real wheel has moved: measuring it again` | the label is not where the measurement says; 40 new readings are being taken | keep looking at the wheel |
| `game wheel not found` | the car has no `STEER_HR` / `STEER_LR` node | this car cannot be aligned |
| `view moved by x / y / z cm, turned by a° (attempt n)` | a request has just been sent | wait |
| `aligned` | offset under the threshold | drive |
| `aligned (driving, nothing is touched)` | aligned and moving | - |
| `recentre detected` | the room -> car transform jumped; starting again | wait |
| `alignment stopped after 6 attempts` | no convergence | press "Start over"; check the green circle |
| `offset too large (…): nothing changed` | more than 2.4 m or 31° | recentre the view in SteamVR, check the measurement |
| `automatic alignment off (…)` | "Stop alignment" was pressed | tick "Align the wheel automatically" to resume |

The state text is only refreshed by the step that is currently active, so it can lag for a moment (for example between
30 and 60 samples).

## 9. Moving the seated origin

The first version moved the game's seat (`ac.setOnboardCameraParams`). That call clamps the fore-aft position: in the
first real test the lateral and vertical offsets were corrected to under 1 cm while the fore-aft offset stayed stuck at
15 cm. The app now leaves the seat alone and moves **SteamVR's seated origin**, which the game uses to place the head in
the car and which has no limit.

`volant/origine.py`, through OpenVR's `IVRChaperoneSetup`:

1. `revertWorkingCopy()`.
2. Read `Z` = seated zero pose -> raw tracking, and `S` = standing zero pose -> raw tracking.
3. Yaw, if any: `Z' = P · R · P⁻¹ · Z`, with `R` the rotation by `lacet` around the vertical and `P` the translation to
   the pivot expressed in the raw frame (`S · pivot`).
4. Translation: subtract `S_rot · piece` from the translation part of `Z'`.
5. `setWorkingSeatedZeroPoseToRawTrackingPose(Z')`, then `commitWorkingCopy(EChaperoneConfigFile_Live)`.

The change is live only: it is not written to disk, and a SteamVR restart or a manual recentre undoes it (the app then
aligns again by itself). Checked on the real system: 5 cm requested, 4.9 cm read back.

Guards on the service side (`origine.Suivi`); a request that fails one of them is ignored:

| Guard | Limit |
|---|---|
| Each request number is applied once; a request already present when the service starts is not replayed | - |
| Translation, per room axis | 2.5 m |
| Yaw | 0.6 rad (34°) |
| A yaw needs a pivot, and the pivot must be near the measured wheel | within 0.5 m |
| A yaw is refused if no wheel measurement is loaded | - |

There is deliberately no cap on the total displacement over a session: every race starts with a yaw offset of several
degrees that has to be corrected, and a cumulative cap would block alignment after a few races.

## 10. The label check and the automatic re-measurement

The stored measurement is expressed in SteamVR's standing universe. That frame is not guaranteed to stay where it was
(see "The tracking frame moves" below), and the wheel base itself can be pushed. So the measurement is verified
continuously.

**Check, every 2 s** (thread `surveille` of `volant.publie`):

1. Take one frame and the headset pose. If the label is not visible, do nothing.
2. Compute the wheel centre implied by this single reading (label centre + stored label offset) and its distance to
   the measured centre. The distance is logged every time:

   ```
   label check: 0.4 cm from the measured wheel position
   ```

3. Distance of 3 cm or less: `repere_ok` = true, and the counter of bad readings returns to 0.
4. Distance above 3 cm, 5 times in a row: `repere_ok` = false. A single bad reading changes nothing.

**Re-measurement, when `repere_ok` is false:**

1. The loop now runs every 0.1 s and collects readings of the label, without asking the driver to turn the wheel.
2. After 40 readings, the measurement of section 5 is run on them, using the stored label offset.
3. The result is accepted only if its `dispersion_mm` is **under 10 mm**. It is then saved to `volant.json`, the check
   starts again from scratch (`repere_ok` = null, then true at the next good reading), and the log shows:

   ```
   wheel measured again: [-0.062, 1.202, -0.357] (dispersion 9.5 mm)
   ```

4. Otherwise it is rejected and 40 new readings are collected:

   ```
   new wheel measurement rejected: dispersion 22.5 mm
   ```

The rim radius and the rotation direction of the previous measurement are kept, since a re-measurement without rotation
cannot determine them. The same path runs when there is no `volant.json` at all: the service then makes a first
measurement by itself from 40 readings, with the label centre as wheel centre (no label offset is known yet).

On the game side, a changed wheel centre (more than 5 mm) resets the attempt counter, and the alignment loop of
section 8.3 runs again with the new measurement.

**If the label is never seen** (hidden by a hand, head turned away), `repere_ok` stays null. The app then waits 10 s
and aligns on the stored measurement anyway, so that a hidden label does not block everything. If the tracking frame
had moved, that alignment is wrong; it is corrected as soon as the label is seen again.

### The tracking frame moves

Observed on the test system: between two SteamVR starts, the standing universe was found shifted by 1 to 23 cm. In an
earlier session the shift was much larger (the headset reported 1.45 m higher after a SteamVR restart). The cause is
not known. With the mechanism above this is absorbed without any action: the label check sees the wheel "elsewhere",
the wheel is measured again where it now appears, and the view is aligned on it.

## 11. Thresholds and why they have these values

In the game app (`PSVR2Mains.lua`, `collage.lua`):

| Constant | Value | Why |
|---|---|---|
| `VITESSE_MAX_KMH` | 2 km/h | the game head pose lags the car by one frame; apparent offset up to 35 cm at speed |
| `IMMOBILE_M` | 2 mm per frame | a moving head spoils the comparison of the two headset poses |
| `IMMOBILE_RAD` | 0.0015 per frame | added after yaw corrections bounced by ±1.5° when the head was turning |
| `ECHANTILLONS`, `MINIMUM` | 60, 30 | averaging; with 60 samples the offset was stable to 0.1 mm with the headset at rest |
| `MINIMUM_DESSIN` | 3 samples | lets the hands use the transform right after a correction (see below) |
| `SEUIL_REGLAGE_M` | 8 mm | first alignment stops under 8 mm |
| `SEUIL_LACET` | 0.5° | same, for yaw |
| `SEUIL_RETOUCHE_M` | 2 cm | once aligned: corrections of a few millimetres were using up the 6 attempts |
| `SEUIL_RETOUCHE_LACET` | 2.5° | once aligned: 1.5° was tried and produced back-and-forth corrections caused by measurement noise |
| `ATTENTE_RETOUCHE_S` | 2 s | once aligned, an offset must last before it is corrected; a single measurement can be spoilt by a head movement |
| `ESSAIS_MAX` | 6 | an iterative correction fixes its own estimation errors; 6 bounds the damage if something is wrong (for instance an inverted sign would double the error at each attempt) |
| `LIMITE_M` | 2.4 m per axis | SteamVR sometimes recentres the seated origin when the race starts while the headset is still held in the hand, leaving the player 1.4 m off (under the car). The first limits were 30 cm, then 45 cm |
| `LACET_MAX` | 0.55 rad (31°) | refuses absurd yaw values |
| `SAUT_M`, `SAUT_S` | 3 cm for 0.5 s | recentre detection |
| `ATTENTE_REPERE_S` | 10 s | a hidden label must not block alignment for ever |
| `TUBE_M` | 1.5 cm | half thickness of a rim: thumb bone or outer radius -> middle of the rim |
| `avanceReel` (slider) | 2.5 cm | estimated distance between the label and the rim plane of a G29; adjust it if the game wheel looks too near or too far |

In the service (`publie.py`, `origine.py`, `mesure_volant.py`):

| Constant | Value | Why |
|---|---|---|
| `PERIODE_CONTROLE_S` | 2 s | period of the label check |
| `ECART_MAX_M` | 3 cm | tolerance of the label check; note that a label unstuck or off-centre by more than this causes endless re-measurements |
| `ECARTS_DE_SUITE` | 5 | a single outlier must not trigger a re-measurement |
| 40 readings | - | readings needed for a background re-measurement (about 4 s at one reading every 0.1 s) |
| `DISPERSION_MAX_MM` | 10 mm | see below |
| `MAX_M` | 2.5 m | slightly above the app's 2.4 m |
| `LACET_MAX` | 0.6 rad (34°) | slightly above the app's 31° |
| `PIVOT_MAX_M` | 0.5 m | a rotation around a point far from the wheel would move the head by yaw x distance, beyond any limit |
| `ETIQUETTES_MIN` | 20 readings | minimum for any measurement |
| `RAYON_GROUPE_M` | 4 cm | discards readings of a second label (PDF on a screen) |
| `PLAGE_ROTATION_DEG` | 60° | below this range a circle fit is not trusted |
| `RETARD_S` | 30 ms default, 22 ms measured | chapter 2, section 6 |

**Why 10 mm for the re-measurement.** A high scatter means the tracking frame was still moving while the 40 readings
were taken, and the result is then meaningless. The limit was raised to 25 mm at one point; a wrong measurement with a
scatter of 22.5 mm was accepted, the view was aligned on it, and the player ended up outside the car. The limit went
back to 10 mm. A rejected measurement only costs the few seconds needed for 40 new readings.

**Why the hands only need 3 samples.** After each correction the samples are discarded and the transform is estimated
again, which needs 30 still samples (60 before another correction). Samples are only taken at standstill. A driver who
set off right after a correction therefore had no valid transform for the whole race, and the hands were drawn
attached to the head, without being glued to the rim. The hands now use the room -> car transform as soon as 3 still
samples exist. Alignment still requires the full average.

## 12. Test results

All on one machine, one headset, one Logitech G29, CSP 0.3.1.

Alignment in the game:

| Situation | Result |
|---|---|
| First test with the seated origin, GT3 car: initial offset 21.5 cm | 0.35 cm after a single move |
| Yaw correction, same car: initial +2.3° | -0.1° after one attempt, position within 2 mm |
| Single-seater (rim found by the thumbs: 16.8 cm from the node origin, towards the driver; radius 13.1 cm) | 2 mm and 0.2° |
| Third car | 1 mm and 0.03° in 2 attempts |
| Same car, with the label check before alignment | 5 s waiting for the label check, then 0.3 cm and 0.03° in 2 attempts |
| SteamVR recentred at race start with the headset in the hand (player 1.4 m off) | recovered in 1 to 2 attempts |
| Typical start of a race: yaw offset of about 9° (4 to 20° observed) | corrected in 1 to 3 attempts |
| Recorded session after the wheel was found "moved": background re-measurement | 5 s, 40 readings, scatter 9.5 mm |
| Same session: alignment reached | in 9 s, residual under 1 mm |

Supporting measurements:

| Check | Result |
|---|---|
| Seated origin move: 5 cm requested | 4.9 cm read back |
| Room -> car estimate, headset resting on a desk, 60 samples | offset stable to 0.1 mm |
| Game steering column against the car axis on the third car (`biais_jeu_deg`) | 0.00° |
| Wheel measurement (section 5) | 3.9 mm scatter, 3 mm repeatability |

Validated in the headset by the player:

- the green circle is on the real wheel;
- on the GT3 car: "the wheel is perfectly centred"; on the single-seater: "the wheel is at the right place";
- alignment was first validated car by car on three cars (a GT3 car, a single-seater and a GT car), then reported as
  working on every car tried afterwards. The number of cars beyond those three was not recorded.

Automated tests: `uv run pytest -q` runs 80 tests (geometry, synthetic camera images, measurement, publisher, origin
moves, settings, and the Lua gluing code loaded through `lupa`).

## 13. Diagnostics

Service log:

```bash
journalctl --user -u psvr2-piece -f
```

| Line | Meaning |
|---|---|
| `label check: X cm from the measured wheel position` | every 2 s while the label is visible |
| `wheel measured again: [...] (dispersion X mm)` | background re-measurement accepted |
| `new wheel measurement rejected: ...` | background re-measurement rejected (reason or scatter) |
| `SteamVR origin moved by [...] cm, turned by X °: ...` | a request from the app was applied |
| `hands over 10 s: {...}` | hand tracking summary (chapter 4) |

State of the app, written every second to `/dev/shm/psvr2_app.json`:

| Key | Meaning |
|---|---|
| `etat` | state text (section 8.4) |
| `pret`, `echantillons` | transform ready, number of samples |
| `essais` | attempts used |
| `ecart_cm`, `ecart_piece_cm` | offset in the car frame and along the room axes, cm |
| `lacet_deg` | yaw offset, degrees |
| `rayon_jeu`, `avance_jeu`, `methode` | game rim radius, rim plane position relative to the node origin, method used |
| `biais_jeu_deg` | angle between the game steering column and the car axis, seen from above |
| `colle` | gluing weights of the two hands (chapter 4) |
| `siege` | game seat position (not modified by the app) |
| `voiture`, `ips` | car identifier, game frames per second |

The app window is not visible in a captured VR mirror, which is why the state is also written to this file. To keep a
history:

```bash
while true; do [ -f /dev/shm/psvr2_app.json ] && echo "$(date +%T) $(cat /dev/shm/psvr2_app.json)" >> ~/vr/mains/app.log; sleep 1; done
```

To be told by voice, in the headset, whether the wheel was found (requires `spd-say`):

```bash
before=""
while sleep 0.5; do
  e=$(grep -o '"repere_ok":[a-z]*' /dev/shm/psvr2_piece.json 2>/dev/null | cut -d: -f2)
  [ -n "$e" ] && [ "$e" != "$before" ] || continue
  [ "$e" = true ]  && spd-say -w "Wheel found at its place."
  [ "$e" = false ] && spd-say -w "The wheel is not where expected. Look at its centre."
  before=$e
done
```

Common problems:

| Symptom | Likely cause |
|---|---|
| App window empty | Lua syntax error in the app files; check them before copying |
| `tracking stopped` | services not started, or stopped after 24 h |
| Green circle not on the real wheel | wheel or tracking frame moved and the label is hidden; or measurement made with a label PDF on a screen |
| Game wheel too near or too far by 1 to 3 cm | adjust the slider (label -> rim plane distance) |
| `new wheel measurement rejected` again and again | tracking unstable, or label partly hidden; see also `ECART_MAX_M` above |
| `python -m volant.mesure_volant` rejects the measurement | the reason is printed: no usable frame (headset not tracked, cameras silent), or too few readings of the label (not flat, not visible) |

## 14. Known limits

Scope:

- PlayStation VR2 on Linux and Assetto Corsa only; one headset, one wheel model (Logitech G29), one CSP version
  (0.3.1), OpenVR rendering.
- The camera calibration constants come from a single headset (chapter 2).
- The rim of the game wheel is located through the virtual driver's thumbs. On a car whose driver does not hold the
  wheel at 9 and 3 o'clock, the rim plane may be off.
- The label must be visible to the cameras at least briefly at the start of a session.

Behaviour to be aware of:

- A manual recentre in SteamVR cancels the alignment; it is redone automatically at the next standstill.
- Corrections only happen under 2 km/h. A recentre made while driving is corrected at the next stop.
- The origin move is live only and is lost when SteamVR restarts.
- If the tracking frame has moved and the label stays hidden, the alignment made after 10 s is wrong until the label
  is seen.
- `volant.publie` does not reload `volant.json` after a manual measurement: restart the service.
- The services stop after 24 hours.

Known imperfections in the code (found in review, not fixed):

- The yaw is applied around the Y axis of the raw tracking frame, not around the vertical of the standing frame.
- The translation of a request is computed with the axes from before the rotation (about 7 mm of error, removed by the
  next attempt).
- Nothing prevents two instances of `volant.publie`; two instances would apply every request twice.
- The "2 s above the threshold" timer is not reset while driving, so it can add up over two stops.
- The app does not check that the active camera is the cockpit camera of the player's car.
- The game rim is computed once per session.
- The app limits the offset per car axis, the service per room axis: a request accepted by one can be refused by the
  other.
- The label check does not compensate the 22 ms frame-to-pose delay.
- OpenVR is called from three threads of the service; this was only validated by use.
- There is no global cap on the sum of the origin moves in a session (deliberate, see section 9).
