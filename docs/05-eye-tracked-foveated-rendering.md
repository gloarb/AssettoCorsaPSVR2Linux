# 05 — Eye-tracked foveated rendering

The PS VR2 measures where each eye looks. This chapter uses that to render Assetto Corsa at full
quality only around the gaze and at a coarser shading rate everywhere else, on Linux, through
Proton. The GPU time saved (about 8 points of GPU load compared with fixed foveation, about 20
compared with none, on the test machine) was spent on a higher render resolution.

All files are in [`eye-tracking/`](../eye-tracking/README.md).

Contents:

1. [How it works](#1-how-it-works)
2. [Requirements](#2-requirements)
3. [Build vrsfov with the patches](#3-build-vrsfov-with-the-patches)
4. [Install the layer for the game](#4-install-the-layer-for-the-game)
5. [The gaze publisher service](#5-the-gaze-publisher-service)
6. [Settings, and why](#6-settings-and-why)
7. [Verify that it works](#7-verify-that-it-works)
8. [Measurements](#8-measurements)
9. [Conclusions](#9-conclusions)
10. [Pitfalls](#10-pitfalls)
11. [Open points](#11-open-points)

## 1. How it works

```
PS VR2 eye sensors (gaze stream, ~120 Hz)
      │
      ▼
SteamVR + PS VR2 driver (PSVR2Toolkit)
      │  native path: IVRSystem::GetEyeTrackedFoveationCenter
      │  fallback:    driver shared memory /dev/shm/CUSTOM_SHARE_VRT2_WIN
      ▼
vrsfov-gaze  (publisher, separate process, systemd user service)
      │  /dev/shm/vrsfov-gaze : per-eye gaze centre (u, v) in the eye image
      ▼
vrsfov Vulkan layer, loaded in the game process (acs.exe → DXVK → Vulkan)
      │  VK_KHR_fragment_shading_rate: a shading-rate image attached to the eye render targets
      ▼
full rate (1x1) around the gaze, 2x1 in a ring, 2x2 beyond
```

- **Why a Vulkan layer.** Custom Shaders Patch has its own variable-rate shading, but it goes
  through NVAPI (`NvAPI_D3D_InitializeVRSHelper`), which dxvk-nvapi (v0.9.3 at the time) does not
  implement for D3D11: it is unavailable under Proton. [vrsfov](https://github.com/wakira/vrsfov)
  (MIT licence) works one level lower: the game's D3D11 calls become Vulkan through DXVK, and the
  layer attaches a shading-rate image to the render passes that draw the eyes. It handles the
  side-by-side eye target that Custom Shaders Patch's single-pass stereo produces.
- **Variable-rate shading** does not lower the resolution of the render target. It makes the GPU
  run the pixel shader once for a block of pixels (2x1 = one shading per two pixels, 2x2 = one per
  four) instead of once per pixel. Geometry edges keep their resolution.
- **Why a separate publisher.** vrsfov never creates a SteamVR client inside the game process. A
  small process, `vrsfov-gaze`, is the SteamVR client; it writes the gaze to a shared memory
  segment that the layer only reads.
- **What the patch adds.** Upstream `vrsfov-gaze` only knows SteamVR's
  `GetEyeTrackedFoveationCenter`. For four days of races that call never returned valid data with
  the PS VR2 on the test machine, although the driver was receiving the headset's gaze stream and
  copying it to `/dev/shm/CUSTOM_SHARE_VRT2_WIN`. The patch makes the publisher read that memory
  when the native call fails, and convert the gaze direction to a position in each eye image with
  the eye's projection (`GetProjectionRaw`).
- **Native path vs fallback today.** On the last day of work, `GetEyeTrackedFoveationCenter` started
  returning data (the publisher's journal shows `GetEyeTrackedFoveationCenter=ok` on connection).
  Two things had changed that day: an eye calibration had been created with PSVR2Toolkit's setup
  tool (it writes `gaze_calibration_blob.bin`), and the headset had been restarted. Which of the
  two mattered is not known. Since then the native path is the one in use and the shared-memory
  reader is only the fallback. The measurements and the in-headset confirmations below were made in
  that state.
- A second, unrelated patch fixes a crash of the layer inside the Steam Linux Runtime container
  (section 10).

Gran Turismo 7 on PS5 was the inspiration for this work (a sharp zone that follows the eyes). The
notes this guide is written from record nothing about how Gran Turismo 7 implements it, so no
technical comparison is made here.

## 2. Requirements

- Assetto Corsa running in VR on the PS VR2 through SteamVR and Proton, as set up in the earlier
  chapters, with the PS VR2 SteamVR driver (PSVR2Toolkit) that exposes eye tracking.
- A GPU and driver with attachment-based `VK_KHR_fragment_shading_rate`. Tested on an NVIDIA
  RTX 5070 Ti with the proprietary driver.
- `git`, `cmake`, a C++17 compiler (g++ 15 was used). `ninja` is optional.
- For the measurement scripts: `nvidia-smi`, and the in-game Lua app of this repository (it writes
  the frame rate to `/dev/shm/psvr2_app.json`).

## 3. Build vrsfov with the patches

`$REPO` is the path of this repository.

1. Clone vrsfov and check out the tested commit:

   ```sh
   git clone https://github.com/wakira/vrsfov ~/vr/vrsfov
   cd ~/vr/vrsfov
   git checkout 5d99899
   ```

2. Copy the gaze header and apply the patch. The patch contains both changes (PS VR2 gaze source
   and crash fix):

   ```sh
   cp $REPO/eye-tracking/psvr2_gaze.h src/common/
   patch -p1 < $REPO/eye-tracking/vrsfov-psvr2-gaze.patch
   ```

   Expected output:

   ```
   patching file src/common/openvr_gaze.cpp
   patching file src/common/openvr_gaze.h
   patching file src/vulkan/vk_layer.cpp
   patching file tools/gaze/main.cpp
   ```

   If you only want the crash fix (fixed foveation, no PS VR2 source), apply
   `vrsfov-null-instance-fix.patch` instead. Do not apply both.

3. Optional: run the unit tests of the gaze header (no headset needed):

   ```sh
   g++ -std=c++17 $REPO/eye-tracking/test_psvr2_gaze.cpp -o /tmp/test_psvr2_gaze && /tmp/test_psvr2_gaze
   ```

4. Configure. vrsfov's own tests are switched off because they do not link without the Vulkan
   development library:

   ```sh
   cmake -B build-pc -S . -DVRSFOV_PLATFORM=pc -DVRSFOV_BUILD_TESTS=OFF -DVRSFOV_BUILD_GPU_TESTS=OFF
   ```

   The original notes record the two `-DVRSFOV_BUILD_…=OFF` options and the `build-pc` directory,
   not the full command line; the line above is the one that matches vrsfov's `install.sh`.

5. Build and install with the upstream script (it reuses the `build-pc` configuration):

   ```sh
   ./install.sh
   ```

   Installed files:

   | Path | Content |
   |---|---|
   | `~/.local/share/vrsfov/libvrsfov.so` | the layer |
   | `~/.local/share/vrsfov/vrsfov-gaze` | the gaze publisher (symlink in `~/.local/bin/`) |
   | `~/.local/share/vulkan/implicit_layer.d/VkLayer_vrsfov.json` | implicit Vulkan layer manifest |
   | `~/.config/systemd/user/vrsfov-gaze.service` | publisher service |

To rebuild and replace only the publisher later:

```sh
cmake --build build-pc --target vrsfov-gaze
systemctl --user stop vrsfov-gaze
cp build-pc/vrsfov-gaze ~/.local/share/vrsfov/vrsfov-gaze
systemctl --user start vrsfov-gaze
```

## 4. Install the layer for the game

The layer is an *implicit* Vulkan layer: the loader finds it through the manifest, but it only
activates in a process that has `VRSFOV_ENABLE=1` in its environment.

1. In Steam: Assetto Corsa → Properties → General → Launch options:

   ```
   VRSFOV_ENABLE=1 WINE_DBGHELP_OLD_PDB=1 %command%
   ```

   `VRSFOV_ENABLE=1` is the only part that concerns this chapter (`WINE_DBGHELP_OLD_PDB=1` belongs
   to the base setup).

2. Restart Content Manager. The Steam Linux Runtime container fixes its list of Vulkan layers when
   Content Manager starts; adding, removing or renaming a manifest has no effect on an already
   running Content Manager.

3. Start a race and check that the layer loaded:

   ```sh
   grep -E "attaching rate image|ACTIVE" ~/.local/state/vrsfov/vrsfov.log | tail
   ```

To switch it off again: remove `VRSFOV_ENABLE=1` from the launch options (or set
`VRSFOV_DISABLE=1`). To uninstall: `./install.sh --uninstall` in the vrsfov tree.

## 5. The gaze publisher service

`install.sh` installs and starts a systemd user service; the same unit is in
[`eye-tracking/vrsfov-gaze.service`](../eye-tracking/vrsfov-gaze.service):

```ini
[Service]
Type=simple
ExecStart=%h/.local/share/vrsfov/vrsfov-gaze -q
Restart=on-failure
RestartSec=2
```

- The publisher idles until a game renders with the layer. The layer keeps the file
  `/dev/shm/vrsfov-gaze.want` fresh while it renders; only then does the publisher connect to
  SteamVR. It therefore never becomes a VR client at boot.
- `-q` logs only state changes. Read them with:

  ```sh
  journalctl --user -u vrsfov-gaze -f
  ```

  On connection it prints a `connected:` line (with `GetEyeTrackedFoveationCenter=ok` when the
  native path delivers) and `recommended per-eye size WxH`.
- If the native call fails, the patched publisher switches to the driver's shared memory and logs
  `PS VR2 gaze stream in use (eyes tracked)`. In that path a lost gaze is held for 300 ms (a blink),
  then the zone returns to "straight ahead", and every 10 s a summary line is logged.
- The summary line `PS VR2 10 s: eyes not seen` refers **only to the fallback path**. With the
  native path active it is misleading: during a 150 s race in which that kind of line was in the
  journal, the gaze was flowing normally (1343 distinct gaze samples out of 1343 read from
  `/dev/shm/vrsfov-gaze`). Judge the gaze with the methods of section 7, not with this line.
- Useful commands:

  ```sh
  systemctl --user status vrsfov-gaze
  systemctl --user restart vrsfov-gaze
  ```

  Do not run `vrsfov-gaze --help`: there is no help, it starts a second publisher.

## 6. Settings, and why

File: `~/.config/vrsfov/settings.ini`, hot-reloaded once per second, so most values can be changed
during a race. Example: [`eye-tracking/settings.ini`](../eye-tracking/settings.ini).

```ini
[global]
enabled = 1
eye_tracking = 1
inner_radius = 0.20
outer_radius = 0.45
smoothing = 0.0
fixed_inner_radius = 0.45
fixed_outer_radius = 0.95
horizontal_scale = 1.3
inner_rate = 1x1
middle_rate = 2x1
outer_rate = 2x2
eye_size = 3876x3952
log_level = info
```

| Setting | Value | Why |
|---|---|---|
| `enabled` | `1` | Master switch of the layer. `0` = no foveation (used as the reference in the measurements). |
| `eye_tracking` | `1` | The zone follows the gaze published by `vrsfov-gaze`. `0` = fixed foveation around the centre, using the `fixed_*` radii. |
| `inner_radius` | `0.20` | Radius of the full-quality zone around the gaze, in normalised eye-image units (0.30 is roughly ±19°). See the test history below. |
| `inner_rate` | `1x1` | Full shading rate inside `inner_radius`. |
| `outer_radius` | `0.45` | End of the transition ring. |
| `middle_rate` | `2x1` | Rate between `inner_radius` and `outer_radius`: one shading per two pixels. The ring is what makes a small inner zone acceptable. |
| `outer_rate` | `2x2` | Rate beyond `outer_radius`. 2x2 is the coarsest rate the NVIDIA driver accepts with 4x MSAA (the driver supports up to 4x4 with at most 16 coverage samples per shaded fragment), so there is nothing coarser to ask for. |
| `smoothing` | `0.0` | No smoothing of the gaze: the zone must be where the eye lands, without lag. |
| `horizontal_scale` | `1.3` | The zone is an ellipse, 1.3 times wider than tall: when driving, the eyes move sideways (into corners, to the mirrors) more than up and down. |
| `fixed_inner_radius`, `fixed_outer_radius` | `0.45`, `0.95` | Geometry used when eye tracking is off or unavailable: the earlier fixed-foveation setting, kept as the fallback. |
| `eye_size` | per resolution | Per-eye render size the game really uses. **Mandatory**, see below. |
| `log_level` | `info` | Enough for the log lines used in section 7. |
| `paint_gaze` | absent (`0`) | Test marker, see section 7. Never leave it on. |

`gaze_yflip` stays at its default (`0`): the conventions were checked with an injected gaze
(u grows to the right, v is measured from the top), no flip is needed.

### Zone sizes: test history

Each variant was judged by the driver in the headset.

| Variant | Verdict |
|---|---|
| Two zones, `inner_radius = 0.30` (1x1 inside, 2x2 outside) | Looked identical to no eye tracking. |
| Two zones, `inner_radius = 0.20` | Clearly worse: the step from 1x1 to 2x2 is too close to the gaze. |
| Three zones, `0.20` (1x1) / up to `0.45` (2x1) / beyond (2x2) | Looked good. This is the final setting. |

One caveat: for the 90 Hz profiles, that last verdict was given before the `eye_size` problem
described next was found, that is, while the zone was still centred in those profiles. The gaze
following itself was confirmed at 90 Hz afterwards (section 7); a fresh quality verdict at 90 Hz
with the zone really following the eyes is not recorded.

### `eye_size` must match the game's per-eye render size

Without a usable eye size, the layer cannot tell which render targets are the eyes. It logs

```
no usable eye size: every colour target will be foveated at the centre (set eye_size = WxH; ...)
```

and **the zone stays in the centre of the image and does not follow the gaze**, while everything
else looks as if it worked. Set `eye_size` to the size the game renders for one eye at your SteamVR
resolution:

| SteamVR resolution (per-application) | `eye_size` |
|---|---|
| 100 % (SteamVR's recommendation for the PS VR2) | `3400x3468` |
| 109 % | `3548x3620` |
| 120 % | `3724x3796` |
| 125 % | `3800x3876` |
| 130 % | `3876x3952` |
| 150 % | `4096x4244` |

The values up to 130 % are the 100 % size multiplied by the square root of the scale, rounded down
to a multiple of 4. At 150 % the same rule gives 4164 px of width, but the game caps the two-eye
target at 8192 px wide, hence 4096. The layer tolerates a small mismatch (`size_tolerance`,
`min_size_ratio` in vrsfov's README), but do not rely on it: change `eye_size` whenever you change
the SteamVR resolution.

To check the size in use, look at the `attaching rate image … to WxH` line of the layer log: the
second size is the render target (both eyes side by side, so about twice the eye width).

### Settings must be written into every graphics profile

The launch script of this repository ([`setup/play-ac-vr.sh`](../setup/play-ac-vr.sh)) applies a
graphics profile at every launch, and applying a profile copies that profile's
`vrsfov-settings.ini` over `~/.config/vrsfov/settings.ini`. A value changed only in the live file
is gone at the next launch. Therefore:

1. Put the final settings into the `vrsfov-settings.ini` of **every** profile, each with the
   `eye_size` of that profile's resolution.
2. For the eye-tracking keys, [`tools/gaze_profiles.py`](../eye-tracking/tools/gaze_profiles.py)
   does it in one go (profiles in `~/vr/ac/profiles`, or `$AC_PROFILES_DIR`):

   ```sh
   python3 $REPO/eye-tracking/tools/gaze_profiles.py on          # eye tracking on, 0.20 / 0.45
   python3 $REPO/eye-tracking/tools/gaze_profiles.py on paint    # same, plus the paint_gaze marker
   python3 $REPO/eye-tracking/tools/gaze_profiles.py off         # back to fixed foveation
   ```

   It does not touch the rates, `horizontal_scale` or `eye_size`.
3. The profile tool also saves the live files back into the profile that is active before it
   applies one. To change the profile that is currently active, edit the profile's file and clear
   the profile tool's "active profile" marker before relaunching; otherwise your edit is
   overwritten by the live file.

## 7. Verify that it works

Use at least the first two methods. A race that "looks fine" proves nothing: with a centred zone the
image also looks fine as long as you look ahead.

### 7.1 `paint_gaze`: see the zone in the headset

1. Set `paint_gaze = 1` (in the active profile, or with `gaze_profiles.py on paint`).
2. Start a race and put the headset on.
3. You must see **two coloured squares, one per eye** (the layer clears the inner zone: green in the
   left eye image, red in the right one), and they must follow your eyes in the right direction.
4. Remove `paint_gaze` afterwards (`gaze_profiles.py on`).

This was confirmed by the driver in the headset at both 120 Hz and 90 Hz.

Do not use the marker as evidence with the headset *not* worn: in driverless runs it appeared at
the image centre (0.5) while the publisher was writing 0.66 / 0.34. The cause was not found.

### 7.2 The layer log

File: `~/.local/state/vrsfov/vrsfov.log`.

```sh
grep -v classify ~/.local/state/vrsfov/vrsfov.log | grep -E "eye tracking active|attaching rate image|paint gaze|no usable eye size" | tail -20
```

What to look for:

| Line | Meaning |
|---|---|
| `standalone gaze: eye tracking active (publisher), centre left (…) right (…)` | The layer receives the gaze from `vrsfov-gaze`. |
| `attaching rate image … (2 region(s), inner 1x1 middle 2x1 outer 2x2)` | The rate image is attached to the eye target, two regions (two eyes), with the three expected rates. |
| `paint gaze: … tracked=1 eye L=(u,v) R=(u,v)` | With `paint_gaze = 1`, about once per second: `tracked=1` and positions that change from line to line. |
| `no usable eye size: …` | `eye_size` is missing or wrong: the zone is centred (section 6). |

In the 90 Hz check, 31 consecutive one-second `paint gaze` samples showed 31 distinct gaze
positions (x from 0.53 to 0.73, y from 0.39 to 0.80).

### 7.3 Watch what the publisher writes during a race

```sh
python3 $REPO/eye-tracking/tools/race_watch.py     # start it, then start a race
```

It samples `/dev/shm/vrsfov-gaze` ten times per second for up to 150 s and prints the number of
samples, distinct sequence numbers, distinct positions and valid flags. Healthy: as many distinct
positions as samples (1343 out of 1343 in the reference race).

### 7.4 Check the conventions without a wearer

```sh
systemctl --user stop vrsfov-gaze
python3 $REPO/eye-tracking/tools/fake_gaze.py 0.80 0.25 0.80 0.25 110   # u_left v_left u_right v_right seconds
systemctl --user start vrsfov-gaze
```

With `paint_gaze = 1` and a race running, the marker must sit up and to the right (u grows to the
right, v from the top). This is how the `eye_size` fix was verified.

### 7.5 Raw data from the driver, and a guided test

- `python3 $REPO/eye-tracking/tools/read_gaze_shm.py` dumps the driver's gaze record twice; the
  packet counter (`cnt`) must advance while the headset is on.
- `python3 $REPO/eye-tracking/tools/guided_gaze_test.py`, headset worn: a voice asks to look
  straight ahead, left, right, up and down, and the script prints the raw gaze next to the published
  position for each direction. Tell the wearer before starting it: the voice plays in the headset.

## 8. Measurements

### Method

- Machine: NVIDIA RTX 5070 Ti. One car, Brands Hatch, MSAA 4x unless noted.
- Driverless race: `acs.exe` is started directly on the last `race.ini`, nobody wears the headset and
  nobody drives, so the scene is the same for every case. The zone is therefore
  **centred** in every "gaze" case; the load depends on the size of the zones, not on where they
  are.
- One race per series. Every ~17 s the script rewrites the zone settings (hot-reloaded), waits 6 s,
  then averages 20 samples over 10 s.
- "Fixed" = fixed foveation, 1x1 inside radius 0.45, 2x2 beyond 0.95. "Gaze a/b" = eye-tracking
  geometry with `inner_radius` a and `outer_radius` b, 1x1 / 2x1 / 2x2. "Two zones" = 1x1 inside,
  2x2 outside, no ring.
- Tool: [`tools/measure_gpu_fps.sh`](../eye-tracking/tools/measure_gpu_fps.sh), for example:

  ```sh
  bash $REPO/eye-tracking/tools/measure_gpu_fps.sh 4 \
    "0 0 0.45 0.95 2x2 2x2 no-foveation" "1 0 0.45 0.95 2x2 2x2 fixed-0.45" \
    "1 1 0.20 0.45 2x1 2x2 gaze-0.20-0.45" "1 1 0.15 0.35 2x1 2x2 gaze-0.15-0.35"
  ```

**GPU utilisation alone is misleading.** When the game cannot hold the refresh rate, it drops to
half rate (45 fps at 90 Hz) and GPU utilisation *falls*. A lower percentage can therefore mean
"much worse". Always record the frame rate with it: the in-game Lua app writes `"ips"` (frames per
second) to `/dev/shm/psvr2_app.json`, and the script prints it next to the load. In the tables, a
percentage alone means the full frame rate was held; a cell with an fps value means it was not.

The dry runs used the weather `sol_02_few_clouds`, the "hurricane" runs `sol_46_hurricane`.

### 90 Hz, SteamVR 130 %, MSAA 4x

| Configuration | Dry | Hurricane |
|---|---|---|
| No foveation | 84 % | 45 fps (refresh rate missed) |
| Fixed (0.45) | 72 % | 97 % |
| Gaze 0.20 / 0.45 (final setting) | 64 % | 85 % |
| Gaze 0.15 / 0.40 | not measured | 84 % |
| Gaze 0.15 / 0.35 | 63 % | 83 % |
| Gaze 0.12 / 0.30 | not measured | 82 % |
| Two zones, 0.15 | not measured | 83 % |

### 90 Hz, SteamVR 130 %, MSAA 8x

| Configuration | Dry | Hurricane |
|---|---|---|
| No foveation | 100 % at 86 fps (refresh rate missed) | 45 fps |
| Fixed (0.45) | 95 % | 45 fps |
| Gaze 0.20 / 0.45 | 90 % | 45 fps |
| Gaze, 2x1 everywhere outside the inner zone | 90 % | 45 fps |
| Gaze 0.15 / 0.35 | 89 % | 45 fps |

Under hurricane weather, MSAA 8x ran at 45 fps in every configuration.

### 90 Hz, SteamVR 150 %, MSAA 4x, dry

| Configuration | GPU load |
|---|---|
| No foveation | 93 % |
| Fixed (0.45) | 80 % |
| Gaze 0.20 / 0.45 | 72 % |
| Gaze 0.15 / 0.35 | 71 % |

### 120 Hz, MSAA 4x, dry

| Configuration | SteamVR 109 % | SteamVR 125 % |
|---|---|---|
| No foveation | 91 % | 99 % (118.8 fps: refresh rate just missed) |
| Fixed (0.45) | 78 % | 84 % |
| Gaze 0.20 / 0.45 | 69 % | 75 % |
| Gaze 0.15 / 0.35 | 67 % | 74 % |

### Fixed foveation in a real race, for reference

Before eye tracking, fixed foveation (1x1 / 2x2, radii 0.45 / 0.95) had been validated in a driven
race, same car and track before and after:

| | Without vrsfov | Fixed foveation |
|---|---|---|
| Mean GPU load | 88 % | 74 % |
| Reprojected frames | 23 % | 0.6 % |
| GPU time per frame | 7.7 ms | 6.4 ms |

## 9. Conclusions

1. **Gaze foveation frees about 8 points compared with fixed foveation and about 20 compared with
   none** (90 Hz, 130 %, dry: 84 % → 72 % → 64 %; 120 Hz, 109 %: 91 % → 78 % → 69 %).
2. **Shrinking the zones further is not worth it.** From 0.20 / 0.45 down to 0.12 / 0.30 the gain
   is 1 to 2 points, because 2x2 is the coarsest rate the NVIDIA driver accepts with 4x MSAA and it
   is already used outside the ring. The setting stays at 0.20 / 0.45, which was the smallest one
   judged good in the headset.
3. **MSAA 8x is not sustainable.** It costs about 26 points in dry weather (64 % → 90 % with gaze
   foveation) and falls to 45 fps under hurricane weather whatever the foveation.
4. **The headroom was spent on resolution instead**, landing at the same GPU load as before eye
   tracking:

   | Profile | Before (fixed foveation) | After (gaze foveation) |
   |---|---|---|
   | 90 Hz | 130 %, 72 % GPU | 150 %, 72 % GPU, `eye_size = 4096x4244` |
   | 120 Hz | 109 %, 78 % GPU | 125 %, 75 % GPU, `eye_size = 3800x3876` |

   The goal was fewer jagged edges. In-headset verdict at 120 Hz / 125 %: smooth, and the image looks
   better. The 90 Hz / 150 % profile had not been judged in a race at the time of writing.

## 10. Pitfalls

- **Missing or wrong `eye_size`**: zone centred, nothing follows the gaze, and nothing looks broken.
  Check the log for `no usable eye size` (section 6).
- **Settings lost at the next launch**: the launch script copies the active profile's vrsfov
  settings over the live file. Write settings into every profile (section 6).
- **"eyes not seen" in the publisher's journal** only concerns the fallback path and is misleading
  when the native path works (section 5).
- **GPU utilisation without the frame rate** leads to wrong conclusions (section 8). An early
  load figure reported during this work could not be reproduced and was withdrawn; it is not in
  this chapter, and every figure of the tables in section 8 (except the real-race reference) was
  recorded together with the frame rate.
- **"Race cancelled" one second after launch**, with `vkCreateDevice Exception 0xc0000005 in Unix
  call` in the Proton log: inside the Steam Linux Runtime container, the `SteamVRLinuxFixes` layer
  comes before vrsfov and asks it for `vkCreateDevice` with a null instance; unpatched vrsfov
  answers `NULL`. Outside the container the layer order differs and the crash does not happen. The
  fix is part of `vrsfov-psvr2-gaze.patch` (and available alone as
  `vrsfov-null-instance-fix.patch`); it must be re-applied if you update vrsfov.
- **Layer list frozen by the container**: after installing, removing or renaming the layer manifest,
  restart Content Manager.
- **The driverless race closes Content Manager's link to Steam**: after `measure_gpu_fps.sh` or
  `driverless_race.sh`, restart Content Manager (`steam steam://rungameid/244210`).
- **The driverless race reuses the last `race.ini`**, weather included. Check which weather you are
  measuring.
- **`vrsfov-gaze --help` starts a second publisher.** The only option is `-q`.
- **Blinks**: in the fallback path the last gaze is held for 300 ms, then the zone goes back to
  straight ahead until the eyes are seen again.
- **Resolution cap**: at SteamVR 150 % the game caps the two-eye target at 8192 px wide; the
  `eye_size` is `4096x4244`, not the value the square-root rule gives.
- **The marker with nobody in the headset** sits at the image centre for an unexplained reason; do
  not draw conclusions from it (section 7.1).

## 11. Open points

- The driver's verdict on 150 % at 90 Hz is pending (125 % at 120 Hz was judged smooth and better looking).
- Not measured: a full grid of opponents (all figures are for one car), and hurricane weather at
  150 %.
- Why SteamVR's native gaze call started working (eye calibration or headset restart) is not known,
  so it is not known either whether the shared-memory fallback is still needed on a fresh setup.
  Keeping it costs nothing.
- All "gaze" load figures were taken with the zone centred. Looking far to one side moves part of
  the full-rate zone off the image, which should not cost more, but this was not measured.
