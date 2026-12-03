# Eye-tracked foveated rendering (PS VR2, Linux, Assetto Corsa)

Files for making the full-quality zone of [vrsfov](https://github.com/wakira/vrsfov) follow the
PS VR2's eye tracking in Assetto Corsa VR (Proton/DXVK). The full how-to, the reasoning behind every
setting and the measurements are in
[`docs/05-eye-tracked-foveated-rendering.md`](../docs/05-eye-tracked-foveated-rendering.md).

vrsfov is a Vulkan layer (MIT licence) that applies variable-rate shading
(`VK_KHR_fragment_shading_rate`) to the game's eye render targets. Its publisher process,
`vrsfov-gaze`, asks SteamVR for the gaze (`IVRSystem::GetEyeTrackedFoveationCenter`) and writes per-eye
gaze centres to `/dev/shm/vrsfov-gaze`, which the layer reads. The patch here adds a second gaze
source to the publisher, used when SteamVR returns nothing: the shared memory
`/dev/shm/CUSTOM_SHARE_VRT2_WIN` in which the PS VR2 SteamVR driver (PSVR2Toolkit) copies the
headset's gaze stream.

Everything applies to upstream commit `5d99899`. No binaries are shipped: build vrsfov yourself.

## Files

| File | What it is |
|---|---|
| `vrsfov-psvr2-gaze.patch` | The complete change against vrsfov `5d99899`: PS VR2 gaze source in the publisher (`tools/gaze/main.cpp`, `src/common/openvr_gaze.*`) **and** the null-instance crash fix (`src/vulkan/vk_layer.cpp`). Needs `psvr2_gaze.h` copied to `src/common/`. |
| `vrsfov-null-instance-fix.patch` | Only the crash fix, for a build without the PS VR2 source. Already contained in the patch above: do not apply both. |
| `psvr2_gaze.h` | Header-only gaze source: packet structures, gaze direction → position in each eye image, hold during a blink, fall back to "straight ahead" when the eyes are lost, reader of the driver's shared memory. |
| `test_psvr2_gaze.cpp` | Unit tests of the header, no headset needed. |
| `integrate.py` | Alternative to the patch for the publisher part: the same edits done by text replacement. Does not include the crash fix. Run once on a clean tree. |
| `settings.ini` | Example `~/.config/vrsfov/settings.ini` with the final zone settings. |
| `vrsfov-gaze.service` | systemd user unit of the publisher (what vrsfov's `install.sh` generates, with `%h` for the home directory). |
| `tools/measure_gpu_fps.sh` | GPU utilisation, power **and frame rate** for a list of foveation settings, in one driverless race. |
| `tools/driverless_race.sh` | Starts `acs.exe` directly on the last `race.ini` for a given time (nobody in the headset), used by the script above. |
| `tools/race_watch.py` | Waits for a race, then records for 150 s what the publisher writes (distinct gaze positions, valid flags). |
| `tools/read_gaze_shm.py` | Dumps the driver's raw gaze record twice and shows what changed. |
| `tools/fake_gaze.py` | Injects a fixed, chosen gaze into `/dev/shm/vrsfov-gaze` (convention test without a wearer). |
| `tools/guided_gaze_test.py` | Headset worn: spoken prompts, then raw gaze vs published gaze for five directions. |
| `tools/gaze_profiles.py` | Turns eye tracking on/off (optionally with the `paint_gaze` marker) in every graphics profile and in the live settings file. |

## What the two changes do

**PS VR2 gaze source** (publisher). After each `openvrGazeRead()` that fails, and if the eye projection
is known (`GetProjectionRaw`), the publisher reads the driver's record, checks that its packet counter
advanced within the last 500 ms, converts the per-eye gaze direction to a UV position in the eye image
and publishes it. A lost gaze is held for 300 ms (a blink), then the centre returns to "straight
ahead" (u = 0.66 in the left eye image, 0.34 in the right one: the optical axis of the PS VR2 is
off-centre towards the nose). The sampling rate goes from 60 to 120 Hz, the rate of the headset's
gaze stream. Every 10 s the fallback path logs the share of time the eyes were seen and the gaze
range.

Two comments inside the patch are worth knowing about (the hunks are kept as built and tested):

- `// PS VR2: SteamVR has no foveation centre, the driver's shared memory has the gaze.` This was
  true when the patch was written. Later, SteamVR started returning the foveation centre on the same
  machine (see the how-to), so this path is now a fallback.
- The 10 s line `PS VR2 10 s: eyes not seen` only describes the fallback path. When SteamVR's
  native path delivers the gaze, the line is misleading: use `tools/race_watch.py` or the layer log
  instead.

**Null-instance fix** (layer). Inside the Steam Linux Runtime container, the `SteamVRLinuxFixes` layer
sits above vrsfov and calls `vkGetInstanceProcAddr(NULL, "vkCreateDevice")`. Upstream answers `NULL`,
the caller jumps to a null pointer and the game dies one second after launch ("Race cancelled",
`vkCreateDevice Exception 0xc0000005 in Unix call` in the Proton log). The fix answers with the
layer's own hook or forwards the query to the next layer.

## Build and install

Requirements: `git`, `cmake`, a C++17 compiler (g++ 15 was used), optionally `ninja`. By default the
vrsfov build downloads the Vulkan/OpenXR/OpenVR headers it needs.

1. Get vrsfov at the tested commit:

   ```sh
   git clone https://github.com/wakira/vrsfov ~/vr/vrsfov
   cd ~/vr/vrsfov
   git checkout 5d99899
   ```

2. Apply the changes (`$REPO` = this repository):

   ```sh
   cp $REPO/eye-tracking/psvr2_gaze.h src/common/
   patch -p1 < $REPO/eye-tracking/vrsfov-psvr2-gaze.patch
   ```

   Alternative for the publisher part, if upstream moved and the patch no longer applies:

   ```sh
   cp $REPO/eye-tracking/psvr2_gaze.h src/common/
   patch -p1 < $REPO/eye-tracking/vrsfov-null-instance-fix.patch
   python3 $REPO/eye-tracking/integrate.py .
   ```

3. Optional: run the header's tests.

   ```sh
   g++ -std=c++17 $REPO/eye-tracking/test_psvr2_gaze.cpp -o /tmp/test_psvr2_gaze && /tmp/test_psvr2_gaze
   # psvr2_gaze: all tests pass
   ```

4. Configure without vrsfov's own tests (they do not link without the Vulkan development library),
   then let the upstream script build and install:

   ```sh
   cmake -B build-pc -S . -DVRSFOV_PLATFORM=pc -DVRSFOV_BUILD_TESTS=OFF -DVRSFOV_BUILD_GPU_TESTS=OFF
   ./install.sh
   ```

   This installs `libvrsfov.so` and `vrsfov-gaze` in `~/.local/share/vrsfov/`, the implicit Vulkan
   layer manifest `~/.local/share/vulkan/implicit_layer.d/VkLayer_vrsfov.json`, and the user service
   `~/.config/systemd/user/vrsfov-gaze.service` (same content as `vrsfov-gaze.service` here).

5. Check the service:

   ```sh
   systemctl --user status vrsfov-gaze
   ```

6. Enable the layer for the game: Steam → Assetto Corsa → Properties → Launch options:

   ```
   VRSFOV_ENABLE=1 WINE_DBGHELP_OLD_PDB=1 %command%
   ```

   Only `VRSFOV_ENABLE=1` concerns vrsfov; the layer is implicit but stays off without it.

7. Install the settings: copy `settings.ini` to `~/.config/vrsfov/settings.ini`, set `eye_size` for
   your SteamVR resolution, and copy the same file as `vrsfov-settings.ini` into every graphics
   profile (the launch script copies the active profile's file over the live one at each launch).

To rebuild only the publisher after a change:

```sh
cmake --build build-pc --target vrsfov-gaze
systemctl --user stop vrsfov-gaze
cp build-pc/vrsfov-gaze ~/.local/share/vrsfov/vrsfov-gaze
systemctl --user start vrsfov-gaze
```

Uninstall: `./install.sh --uninstall` in the vrsfov tree, and remove `VRSFOV_ENABLE=1` from the launch
options. Back to fixed foveation without uninstalling: `eye_tracking = 0`.

Never run `vrsfov-gaze --help`: the program has no help, it starts a second publisher.

## Verified here

- Both patches apply cleanly, without offset, to a local copy of the upstream vrsfov source
  (`patch -p1`, and `git apply --check` for the full patch); `integrate.py` plus the null-instance patch produce exactly the same tree as the full
  patch.
- `test_psvr2_gaze.cpp` compiles and passes.
- The shell scripts pass `bash -n`, the Python files `python3 -m py_compile`.
- `tools/driverless_race.sh` is a trimmed version of the script used for the measurements (the
  original also captured screenshots of the game window); the trimmed version itself has not been
  run on the headset machine.
