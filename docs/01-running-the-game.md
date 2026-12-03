# Running Assetto Corsa in VR on Linux with a PlayStation VR2

This document describes one working installation, step by step, with the versions that worked, the
versions that did not, and the measurements taken along the way. It is a record of what was done on
one machine, not a general compatibility guide. Where the working notes it is based on are silent or
ambiguous, the text says so instead of guessing.

The scripts and configuration files referred to are in [`setup/`](../setup/README.md).
Failures and their fixes are collected in [`troubleshooting.md`](troubleshooting.md).

## 1. What was used

### Hardware

| Part | Model | Notes |
|---|---|---|
| GPU | NVIDIA GeForce RTX 5070 Ti (16 GB) | proprietary NVIDIA driver; driver version not recorded |
| CPU | AMD Ryzen 7 9800X3D | |
| Headset | PlayStation VR2 with Sony's PC adapter | adapter on a DisplayPort output of the GPU + one USB port; headset firmware already updated (see 3.1) |
| Controllers | PS VR2 Sense (pair) | Bluetooth, through a TP-Link UB500 USB adapter (USB id `2357:0604`) |
| Wheel | Logitech G29 | mode switch on **PS3** (USB id `046d:c24f`) |

### Software

| Component | Version that worked | Notes |
|---|---|---|
| OS | Ubuntu 26.04 | kernel `7.0.0-1019-oem` at install time; GNOME on Wayland; PipeWire + WirePlumber |
| Steam | native package | library in `~/.local/share/Steam` |
| SteamVR | Steam app `250820` | version not recorded |
| PlayStation VR2 App | Steam app `2580190` | contains Sony's SteamVR driver (a Windows DLL) |
| Ignition | v1.1.1 | runs Sony's Windows SteamVR driver on Linux through Proton |
| PSVR2Toolkit | `exp-4` | complements Sony's driver |
| SteamVRLinuxFixes | not recorded | Vulkan layer (`VK_LAYER_BNUUY_steamvr_linux_fixes`) |
| Assetto Corsa | Steam app `244210` | |
| Proton for AC | **GE-Proton11-14** (`GE-Proton11-14-x86_64`) | see the version table in 4.5 |
| Content Manager | latest at the time | installed in place of `AssettoCorsa.exe` |
| Custom Shaders Patch (CSP) | **0.3.1-preview2** (build 4295) | see 4.5 |
| Pure (weather / post-processing) | filter script version 3.2 | part of the imported CSP setup |
| vrsfov | commit `5d99899` + one local patch | foveated rendering through Vulkan VRS |
| new-lg4ff | 0.5.0 (DKMS) | Logitech force-feedback driver |
| Oversteer | 0.8.3 (Flatpak, user install) | wheel settings GUI |

There is no Sony driver for Linux. The route used is the community one: **Ignition** hosts Sony's
Windows SteamVR driver under Proton and **PSVR2Toolkit** adds what that driver lacks.

## 2. Overview of the chain

```
PS VR2 ──DisplayPort──> GPU          SteamVR (native Linux)
   └────USB──> PC adapter ──>          └─ PS VR2 driver = Sony's Windows DLL + PSVR2Toolkit,
                                           hosted by Ignition (Proton Experimental)
Assetto Corsa (Windows, GE-Proton11-14, DXVK)
   └─ Content Manager ─> acs.exe + CSP ─OpenVR─> SteamVR
        └─ vrsfov (Vulkan layer): variable-rate shading, optional eye tracking
```

Order of operations for every session, enforced by the launch script (section 9):

1. headset switched on and visible on USB,
2. Steam,
3. SteamVR,
4. audio output switched to the headset,
5. Content Manager, then the race.

## 3. Headset: SteamVR, Sony driver, Ignition, PSVR2Toolkit

The working notes record what was installed and where, but not every command and not the download
URLs. The file names that were downloaded are listed so you can recognise them; follow each project's
own instructions (PSVR2Toolkit ships a Linux support document, saved here as `Linux-support.md`).

### 3.1 Before starting: firmware

The headset firmware must be at least **v5.00**. Here it had already been updated by Sony's official
PlayStation VR2 App under Windows. The notes explicitly advise against unofficial updater tools unless
there is a proven need, because of the risk of bricking the headset.

### 3.2 Install

1. In Steam, install **SteamVR** (`250820`) and the **PlayStation VR2 App** (`2580190`).
   Check: `ls ~/.local/share/Steam/steamapps/appmanifest_{250820,2580190,244210}.acf`.
2. In the PlayStation VR2 App's driver directory, rename Sony's driver
   `driver_playstation_vr2.dll` to `driver_playstation_vr2_orig.dll`, then copy the PSVR2Toolkit
   `win64` files (archive `PSVR2TK-win64-Ignition.zip`, release `exp-4`) into the driver's `bin/win64`.
   Keep a checksum of the original DLL so you can tell when Steam replaces it.
3. Install **Ignition v1.1.1** (archive `Ignition-Linux-Windows.zip`). Here it lives in `~/ignition`,
   a `bin/linux64/` directory had to be created (the notes do not say more than that), and the driver
   is declared in `~/.config/openvr/openvrpaths.vrpath`. Ignition uses **Proton Experimental** with its own prefix,
   `~/.proton` — not the Proton build used for the game.
4. Install the **SteamVRLinuxFixes** Vulkan layer (archive `VK_LAYER_BNUUY_steamvr_linux_fixes.zip`).
5. Install the **xr-hardware** udev rules (`70-xrhardware.rules`) so your user can open the headset's
   USB devices. `setup/install-root.sh` does this together with the wheel driver (section 4.3).
6. In `~/.local/share/Steam/config/steamvr.vrsettings`, the following were set: `enableLinuxVulkanAsync`,
   `useFacetRenderer`, `enableHomeApp` = false, and a 120 Hz refresh rate
   (`steamvr.preferredRefreshRate`). The notes give the key names but not the JSON section of the
   first three.
7. Give the compositor launcher the right to raise its priority (this is what turns asynchronous
   reprojection on):

   ```bash
   sudo setcap CAP_SYS_NICE+ep ~/.local/share/Steam/steamapps/common/SteamVR/bin/linux64/vrcompositor-launcher
   ```

   **This is lost at every SteamVR update** and must be redone. The launch script warns when it is missing.
8. Plug the adapter (DisplayPort to the GPU, USB to the PC), switch the headset on, start SteamVR.
   Logs: `~/.local/share/Steam/logs/vrserver.txt` and `vrcompositor.txt`.
9. Define the play area with PSVR2Toolkit's Unity setup tool
   (archive `PSVR2Toolkit.UnitySetup-Linux.zip`, binary `PSVR2Toolkit.UnitySetup.x86_64`).

Result recorded at this point: sharp image, direct mode, 120 Hz, asynchronous reprojection on.

A Steam update of the PlayStation VR2 App can overwrite `driver_playstation_vr2.dll`. When that
happens, rename the new file to `_orig` again and copy the PSVR2Toolkit `win64` files back.

### 3.3 Sense controllers

The controllers pair over ordinary Bluetooth, with three pitfalls:

- Pair in **one** `bluetoothctl` session. Separate `bluetoothctl ...` commands lose the pairing agent.
- `trust` each controller after pairing; otherwise reconnection fails with
  "Authentication attempt without agent / Access denied".
- Afterwards it is the controller that connects to the PC (press its PS button), not the PC that
  connects to the controller.

`setup/psvr2/pair_sense.py <MAC right> <MAC left>` does the whole sequence. The log line
"UpdateControllerPollRateHook Retries 8/8" appears because BlueZ is unpatched; the controller poll
rate is limited as a result. This was left as is.

### 3.4 The headset's USB port

On this machine the USB port used by the adapter stops working **every time the headset is switched
off** (and after a hot unplug). The headset then never reappears in `lsusb` (id `054c:0cde`) until the
xHCI controller is unbound and rebound, or the PC is rebooted:

```bash
sudo ~/vr/psvr2/usb-wake.sh <xhci-pci-address>
```

`<xhci-pci-address>` is machine-specific; `setup/README.md` explains how to find it. To let the launch
script do this without a password prompt, run once:

```bash
sudo bash setup/install-usb-wake-root.sh <xhci-pci-address>
```

## 4. Assetto Corsa, Content Manager, CSP

### 4.1 Base install (community script)

The base was installed with the community script
[sihawido/assettocorsa-linux-setup](https://github.com/sihawido/assettocorsa-linux-setup). The version
used installs **GE-Proton9-20** and **CSP 0.2.11**, replaces `AssettoCorsa.exe` by Content Manager
(the original becomes `AssettoCorsa_original.exe`), and installs the fonts Content Manager needs.

Points recorded while running it:

- When it asks **"Delete existing Wineprefix"**, answer **no**.
- With GE-Proton9-20 the script's `sed` that adds the `dwrite` DLL override did nothing (the `*d3d11`
  line it looks for was absent), so the override `dwrite=native,builtin` was added by hand. CSP is
  loaded through `dwrite.dll`; without the override it does not load.
- The Proton mapping is the `CompatToolMapping` entry for `244210` in
  `~/.local/share/Steam/config/config.vdf`. Back that file up before editing it.
- Content Manager asks for the game's root directory. Give it through Wine's `Z:` drive, which maps
  the Linux root: `Z:` followed by the absolute Linux path of
  `~/.local/share/Steam/steamapps/common/assettocorsa`.

### 4.2 First VR start: the black screen

In Content Manager: Settings → Assetto Corsa → Video → rendering mode **OpenVR**.

The first VR launch gave a black screen. Cause: Content Manager had rewritten
`Documents/Assetto Corsa/cfg/video.ini` (inside the Proton prefix) **without `WIDTH` and `HEIGHT`**.
`acs.exe` then starts in 320x200, logs "CreateTexture2D depthStencilTexture failed", loads the session
and disappears. Fix, in the `[VIDEO]` section of

`~/.local/share/Steam/steamapps/compatdata/244210/pfx/drive_c/users/steamuser/Documents/Assetto Corsa/cfg/video.ini`:

```ini
[VIDEO]
WIDTH=1920
HEIGHT=1080
REFRESH=60
FULLSCREEN=0
```

Also set the resolution in Content Manager (Settings → Assetto Corsa → Video) so it stops removing
it. With this, AC ran in VR.

### 4.3 Wheel and pedals

1. Put the G29 in PS3 mode. Install `new-lg4ff` 0.5.0 with DKMS (the module shows up as
   `hid_logitech_new`) and the wheel udev rules: `sudo bash setup/install-root.sh ...`. The DKMS module
   is active after the next reboot.
2. Axis numbers differ from Windows. Under Linux/Wine the G29 reports X = steering (0), Y = clutch (1),
   Z = throttle (2), RZ = brake (seen by AC as 3). A `controls.ini` made on Windows had 1 / 5 / 6
   for the pedals. Set throttle = 2, brake = 3, clutch = 1 (or simply re-assign the pedals in Content
   Manager). Validated in a race.
3. The game ignores the wheel whenever its window does not have focus (Steam or Content Manager in
   front). The `ac-focus` user service (`setup/ac_focus.py`) re-activates the game window every second.

### 4.4 Audio

Earphones plugged into the PS VR2 are the GPU's DisplayPort audio. Two things had to be right:

- AC's `audio.ini` named an output device from another system; `DRIVER_NAME` was emptied so AC uses
  the default output.
- PipeWire has to route to the right DisplayPort stream. On this machine the headset is the NVIDIA
  card's `output:hdmi-stereo-extra1` profile (profile index 2; the sink is listed as "HDMI 2"), while
  the default `hdmi-stereo` profile is another output:

  ```bash
  wpctl status                      # find the card id and, afterwards, the sink id
  wpctl set-profile <card id> 2
  wpctl set-default <sink id>
  ```

  The profile **falls back to the default after every SteamVR or Steam restart**, so the launch script
  sets it each time. `pactl` was not installed; `wpctl` and `pw-dump` were used.

### 4.5 Proton and CSP versions

| Proton | CSP | Result |
|---|---|---|
| GE-Proton9-20 | 0.2.11 | **Works in VR**, wheel OK. AC shows its old interface (not the CSP 0.3.x one). Kept as the fallback. |
| GE-Proton9-20 | 0.3.1-preview2 | **Crashes.** `acs.exe` dies 0.5 s after connecting to SteamVR; the CSP log stops at "Sim initialization started"; `vrcompositor` then goes down (watchdog). Tested with stock content (Porsche Cayman GT4 Clubsport, Red Bull Ring). |
| GE-Proton11-14 | 0.3.1-preview2 | **Works in VR** with the four changes below. This is the configuration in use. |

Other candidates mentioned in the notes (GE-Proton11-12, Proton Experimental for the game) were not
tested.

Where CSP 0.3.1-preview2 came from: it was copied from an existing Windows installation of the game
(the `extension/` directory and `dwrite.dll` in the game root), together with that installation's
`apps/`, `system/`, `content/` (without cars and tracks at first), the whole `Documents/Assetto Corsa`
directory and Content Manager's data directory. Installing that CSP version from Content Manager on
Linux was not tried.

Switching to GE-Proton11-14 + CSP 0.3.1-preview2:

1. Close everything. Install `GE-Proton11-14-x86_64` into
   `~/.local/share/Steam/compatibilitytools.d/` (from
   [GloriousEggroll/proton-ge-custom](https://github.com/GloriousEggroll/proton-ge-custom); verify the
   published sha512) and map AC to it (Steam UI, or `setup/ac/set_ge.py` with Steam closed).
2. Set AC's Steam launch options to

   ```
   WINE_DBGHELP_OLD_PDB=1 %command%
   ```

   and delete `cache/memory_layout.bin` in the game directory. Both come from issue #89 of the setup
   script's repository, which reports CSP 0.3.x working with GE-Proton 11-12/11-14 this way.
3. Start Content Manager once **while sitting in front of the screen**. Upgrading the 9-20 prefix shows
   two dialog boxes ("xalia.exe requires .NET 4.8" and "rundll32 could not be started"): click **No**.
   Then "Installing game specific fixes" (protonfixes/winetricks) runs for a few minutes. Started
   remotely, these dialogs are invisible and the upgrade looks frozen at 0 % CPU; a first attempt was
   abandoned after 8 minutes for exactly that reason. The headset being plugged in had nothing to do
   with it.
4. In `cfg/extension/vr_tweaks.ini` set

   ```ini
   [OPENVR_TWEAKS]
   SUBMIT_DEPTH=0
   ```

   With `SUBMIT_DEPTH=1` the game crashes in `vrclient_x64` → `d3d11` when it submits a frame.
   `SINGLE_PASS_STEREO` stays enabled.
5. Always start SteamVR, with the headset on, **before** Content Manager. Otherwise the game reports
   "Unable to init VR runtime: Interface Not Found (105)" and runs on the flat screen.

## 5. Why the launch order matters

| Rule | Reason recorded |
|---|---|
| Headset on and on USB before SteamVR | SteamVR has no headset otherwise; the USB port may need waking (3.4). |
| SteamVR before Content Manager | otherwise "Interface Not Found (105)" and a flat-screen game. |
| Stop SteamVR cleanly (SIGINT to `vrmonitor`, wait for `vrserver` to exit) before any `kill -9` | when it stops, the headset driver saves its room map; killing it during the write loses the map. |
| Never `steam -shutdown` while SteamVR is open | leaves SteamVR half dead ("critical error"). |
| Kill leftovers before starting (`vrmonitor`, `vrserver`, `vrcompositor`, `vrwebhelper`, `ignition_server`, `SteamLaunch AppId=244210`) | a stale `vrmonitor` prevents SteamVR from starting at all; after a crash Steam keeps SteamVR as "Component In Use". |
| Apply a graphics profile only while SteamVR and Content Manager are closed | both rewrite their configuration files when they quit. |
| Set the audio profile after SteamVR is up | restarting SteamVR/Steam resets it. |
| The Vulkan layer list is fixed when Content Manager starts | the Steam container snapshots implicit layers at launch; enabling/disabling a layer needs a Content Manager restart. |

## 6. Performance: resolution and foveated rendering

### 6.1 SteamVR resolution

First races at 120 Hz stuttered in corners. `vrcompositor.txt` showed 55 % reprojected frames and a GPU
frame time of 8.9 ms for a budget of 8.33 ms. SteamVR on Linux was in automatic resolution and had
chosen 144 % (4080x4160 per eye); the same hardware under Windows had been used in manual mode with
109 % for AC and motion smoothing off. SteamVR's own GPU benchmark value (`gpuSpeedHorsepower`) was
3151 on Linux against 4084 on Windows.

Fix (`setup/steamvr_res.sh`): in `steamvr.vrsettings` set `steamvr.supersampleManualOverride` = true,
`steamvr.supersampleScale` = 1.0, `steamvr.motionSmoothing` = false, and
`"steam.app.244210".resolutionScale` = 109. 109 % is 3548x3620 per eye.

At 109 % the GPU was still the limit: 92 % average load, 94–97 % while driving; CPU 10 %, VRAM
7.8 of 16 GB, 66 °C.

### 6.2 CSP's VRS does not work under Proton

CSP logs "Failed to initialize VRS helper: -3". CSP's variable-rate shading uses NVIDIA's NVAPI
(`NvAPI_D3D_InitializeVRSHelper`); dxvk-nvapi (v0.9.3 was checked) implements no D3D11 VRS function,
and -3 is `NVAPI_NO_IMPLEMENTATION`. There is an open request
([jp7677/dxvk-nvapi#321](https://github.com/jp7677/dxvk-nvapi/issues/321)); the maintainer rates the
chances as very small because the work would have to happen in DXVK.

### 6.3 vrsfov

[wakira/vrsfov](https://github.com/wakira/vrsfov) is a Vulkan layer that applies
`VK_KHR_fragment_shading_rate` to the game's eye buffers: fixed foveation, or gaze-following through
OpenVR's `IVRSystem::GetEyeTrackedFoveationCenter`. It handles OpenVR games under Proton with DXVK
D3D11 and side-by-side targets, which is what CSP's single-pass stereo produces. It was a very new
project when installed; its source was read before use.

Install:

1. Needs `cmake`, `ninja` and a C++ compiler.
2. Check out commit `5d99899`, apply `setup/patches/vrsfov-null-instance.patch` (without it every race
   is cancelled one second after launch; see troubleshooting), then build with the tests off (they do
   not link without `libvulkan-dev`):

   ```bash
   cmake -DVRSFOV_BUILD_TESTS=OFF -DVRSFOV_BUILD_GPU_TESTS=OFF ...
   ```

   The notes record these two options only, not the full command line.
3. `./install.sh` installs into `~/.local/share/vrsfov/`, registers an implicit Vulkan layer that is
   active only when `VRSFOV_ENABLE=1` is set, and installs the user service `vrsfov-gaze`.
   Uninstall: `./install.sh --uninstall` and remove `VRSFOV_ENABLE` from the launch options.
4. Final Steam launch options for AC:

   ```
   VRSFOV_ENABLE=1 WINE_DBGHELP_OLD_PDB=1 %command%
   ```

5. Settings: `~/.config/vrsfov/settings.ini`, hot-reloaded every second. Log:
   `~/.local/state/vrsfov/vrsfov.log` (look for "ACTIVE" / "attaching rate image").

Limits on this GPU/driver: rate image attachment is supported, the coarsest rate is 4x4, but with
4x MSAA the highest useful rate is **2x2**.

`eye_size` must match the per-eye size AC actually renders at the current SteamVR scale. Without that
line the sharp zone stays in the centre of the image and does not follow the gaze. The values used are
3400x3468 × √(scale), rounded down to a multiple of 4; AC caps the width of both eyes together at
8192 pixels, which gives 4096 at 150 %. The layer tolerates a small mismatch.

| SteamVR scale | `eye_size` |
|---|---|
| 109 % | 3548x3620 |
| 120 % | 3724x3796 |
| 125 % | 3800x3876 |
| 130 % | 3876x3952 |
| 150 % | 4096x4244 |

### 6.4 Measurements

Same race both times (Porsche Cayman GT4 Clubsport, Red Bull Ring, 120 Hz, 109 %), recorded by
`race_monitor.py`:

| | Without vrsfov (147 s) | vrsfov, fixed foveation 1x1 / 2x2, radii 0.45 / 0.95 (156 s) |
|---|---|---|
| GPU load, average | 88 % | 74 % (max 88 %) |
| Seconds at ≥ 97 % GPU | 99 | 0 |
| Reprojected frames | 23 % | 0.6 % (114 of 18667) |
| GPU time per frame | 7.7 ms | 6.4 ms |

Later measurements, taken without a driver (car alone, static or driverless scene, via
`render_test.sh`), 4x MSAA. "Gaze a / b" means eye-tracked zones with `inner_radius` a and
`outer_radius` b, three zones 1x1 / 2x1 / 2x2:

| Mode | Scale | No foveation | Fixed 0.45 | Gaze 0.20 / 0.45 | Other |
|---|---|---|---|---|---|
| 90 Hz, dry | 130 % | 84 % | 72 % | 64 % | gaze 0.15 / 0.35: 63 % |
| 90 Hz, dry | 150 % | 93 % | 80 % | 72 % | gaze 0.15 / 0.35: 71 % |
| 120 Hz, dry | 109 % | 91 % | 78 % | 69 % | gaze 0.15 / 0.35: 67 % |
| 120 Hz, dry | 125 % | 99 % (118.8 frames/s) | 84 % | 75 % | gaze 0.15 / 0.35: 74 % |

All four rows come from one measurement campaign (one car, Brands Hatch, dry weather, frame rate held
unless stated). The full tables, including hurricane weather and 8x MSAA, are in
[chapter 5](05-eye-tracked-foveated-rendering.md).

Conclusions recorded with these numbers:

- Shrinking the zones further gains 1–2 points: not worth it. 2x2 is the ceiling with 4x MSAA.
- 8x MSAA costs 26 points in the dry (90 %) and falls to 45 frames/s in a thunderstorm: rejected.
- In hurricane weather at 90 Hz / 130 %: without foveation the game cannot hold 90 and drops to 45
  frames/s; fixed foveation holds 90 at 97 % load; gaze-following foveation holds 90 at 85 % (83 % with
  smaller zones).
- GPU load alone is misleading: when the frame rate halves to 45, the load goes down. Record frames per
  second as well.
- One early figure (54 % for two zones at 0.20, 120 Hz) was wrong and is retracted.

The headroom was spent on resolution: `tv2-90hz` went from 130 % to 150 % and `tv2-120hz` from 109 %
to 125 %, to reduce aliasing.

Eye tracking itself (how the gaze reaches vrsfov) is outside this document. For what matters here:
the shipped profiles have `eye_tracking = 1` with zones 0.20 / 0.45; `setup/ac/gaze_profiles.py off`
switches every profile back to fixed foveation (0.45 / 0.95).

## 7. Graphics profiles

A profile is a named set of four things, switched together by `setup/ac/profile.py`:

| File in the profile | Goes to | Content |
|---|---|---|
| `video.ini` | AC `cfg/video.ini` | AC video settings, including the post-processing filter name |
| `extension/*.ini` | AC `cfg/extension/` | all CSP module settings |
| `steamvr.json` | merged into `steamvr.vrsettings` | `preferredRefreshRate` and AC's `resolutionScale`; also forces `supersampleManualOverride` |
| `vrsfov-settings.ini` | `~/.config/vrsfov/settings.ini` | foveation zones and `eye_size` |

```bash
python3 ~/vr/ac/profile.py apply tv2-90hz     # SteamVR and Content Manager must be closed
python3 ~/vr/ac/profile.py capture my-profile
python3 ~/vr/ac/profile.py active
```

`apply` first captures the live files back into the profile you are leaving, so tweaks made in game
or in Content Manager are kept in that profile. Two consequences:

- A vrsfov setting changed only in `~/.config/vrsfov/settings.ini` is overwritten at the next profile
  switch. Change it in the profiles (`gaze_profiles.py` does this for eye tracking).
- To edit the files of the profile that is currently active, edit them, then empty
  `~/vr/ac/profiles/.active` before the next launch; otherwise your edit is overwritten by the capture.

### The six profiles

| Profile | Refresh | SteamVR scale | Filter | Shadows | Cubemap (size / faces per frame) | Other differences |
|---|---|---|---|---|---|---|
| `120hz` | 120 Hz | 109 % | see note | 1024 | 512 / 2 | PP quality 4, glare 3, no heat shimmer, 3D grass off, 5 cars with lights, car LOD distance ×0.7 and LOD B forced |
| `tv2-120hz` | 120 Hz | 125 % | `TV_CAM_V2` | 1024 | 512 / 2 | as `120hz` |
| `gt7-90hz` | 90 Hz | 130 % | `VR2-Q4-GT7` | 4096 | 1024 / 3 | PP quality 5, glare 4, heat shimmer, 3D grass quality 3, 10 cars with lights, reflection light on, full car LODs, smoke downscaled ×0.7, main cubemap 1024 |
| `tv1-90hz` | 90 Hz | 130 % | `TV_CAM_V1` | 4096 | 1024 / 3 | as `gt7-90hz` |
| `tv2-90hz` | 90 Hz | 150 % | `TV_CAM_V2` | 4096 | 1024 / 3 | as `gt7-90hz` |
| `tv2-rain-90hz` | 90 Hz | 120 % | `TV_CAM_V2` | 2048 | 1024 / 3 | as `tv2-90hz` but 4 cars with lights, reflection light off, smoke ×0.5 — for rain with opponents |

Common to all: OpenVR camera mode, 4x MSAA, 16x anisotropic filtering, mirror window 1920x1080,
single-pass stereo, `SUBMIT_DEPTH=0`, Pure as weather implementation, mirrors in high quality (512 at
120 Hz, 1024 at 90 Hz).

Notes:

- **90 Hz or 120 Hz.** At 120 Hz the frame budget is 8.33 ms; at 90 Hz it is 11.1 ms. The 120 Hz
  profiles spend the budget on smoothness and keep quality settings moderate. The 90 Hz profiles spend
  it on resolution, shadows and reflections.
- **Resolution scale** is SteamVR's per-application supersampling for app `244210`, with the global
  scale fixed at 100 % and manual override on. Each profile carries the matching `eye_size` for vrsfov.
- `120hz` is the first profile that was validated in races. Its original filter is a private one that
  is not published; the shipped `video.ini` uses `FILTER=default`.
- `gt7-90hz` was built to a brief of "like Gran Turismo 7 on a PS5". Its filter `VR2-Q4-GT7` is a
  third-party filter (not included; the notes do not say where it came from). It loads Pure's "Candy"
  script: vivid colours, strong bloom, boosted emissives, an embedded LUT, glare luminance 8. On the
  headset it was judged too saturated, with too much glow around lit cockpit buttons. That is what led
  to the TV filters.
- The script header of the original launcher still described `gt7-90hz` only as "130 %"; no race
  measurement of that profile is recorded.
- The 150 % and 125 % scales of `tv2-90hz` / `tv2-120hz` were applied on the strength of the driverless
  measurements above; a verdict from an actual session with the headset on is not recorded. The same
  goes for the comparison between `TV_CAM_V1` and `TV_CAM_V2`.

## 8. The post-processing filter ("TV onboard camera")

Goal: an image like a broadcast onboard camera rather than a game. The reference was four photos of
real onboard shots (single-seater and endurance prototype): pale, almost white sky; dark asphalt; dark
cockpit; low saturation; neutral to cool tint; no glow around lights.

How it is done:

- With Pure active, a filter's look is set mainly by a **Lua script with the same name as the filter**,
  in `system/cfg/ppfilters/pure_scripts/NAME.lua`, not by the filter's `.ini`. The API is documented in
  the Pure installation under `extension/weather/pure/sdk/`. `pure.config.set(key, value, true)` is
  relative: a multiplier for `pp.*`, `light.*`, `csp_lights.*`, an offset for `ppTonemapUchimura.*`.
- `setup/ac/filter/build.py` takes Pure's stock `pure.ini` / `pure.lua` and produces the filter:
  it adds six sliders, replaces Pure's "camera effects" block (bloom boost, ghosts, afterimage) with a
  fixed discreet glare, disables colour grading LUT, depth of field, chromatic aberration and
  vignetting in the `.ini`, and applies the parameters below.

| Parameter | `TV_CAM_V1` | `TV_CAM_V2` |
|---|---|---|
| Basis | stock Pure look | matched to the reference photos |
| Pure "photo-realistic" default | 0.70 | 0.78 |
| Saturation | 0.85 | 0.78 |
| Sky saturation | 0.90 | 0.50 |
| Sky and cloud brightness | ×1 | ×2 |
| Contrast | 1.00 | 1.05 |
| Colour temperature multiplier | 1.00 | 1.03 |
| Tone-mapping pedestal | 0 | 0.008 |
| Glare luminance (stock Pure: 3) | 0.8 | 0.8 |
| Bloom levels (stock Pure .ini: 8) | 4 | 4 |
| Cockpit displays brightness | 0.75 | 0.75 |
| VR exposure | Pure's stock call | `handleExposure(2, { method = 5, target = 3.6, mix = 0.15, fixedexposure = 0.20, ... })` |

Build and install: see `setup/ac/filter/README.txt`. In game, the "Pure Config" app (PP tab) shows the
sliders "TV saturation", "TV sky", "TV glare", "TV displays", "TV brightness", "TV contrast"; Pure
remembers them per filter (in `extension/config-ext/Pure/scriptsettings/`).

Tuning without wearing the headset: `setup/ac/render_test.sh NAME` starts the race described in
`race.ini`, waits, and saves screenshots of the VR mirror window. To get past the pit menu
automatically, a temporary Lua app with `[CORE] LAZY = NONE` that calls `ac.tryToStart(true)` in
`script.update` was used (not included). Brightness depends strongly on the track surface — pale
concrete versus dark asphalt — so check at least two scenes. Running `render_test.sh` has a side
effect on Content Manager described in troubleshooting.

## 9. Using the launch script

```bash
bash ~/vr/play-ac-vr.sh              # keep the current profile
bash ~/vr/play-ac-vr.sh tv2-90hz     # apply a profile, then launch
```

or one of the desktop launchers in `setup/desktop/`, which open a terminal showing each step.

What it does, in order:

1. **Headset.** Looks for USB id `054c:0cde`. If absent, asks you to switch the headset on and wakes
   the USB port (up to three attempts), using the root helper if installed, `pkexec` otherwise.
2. **Cleanup, room map, profile, Steam.** Stops AC's wineserver. Sends SIGINT to `vrmonitor` and waits
   up to 30 s for `vrserver` to exit before killing leftovers. Checks bytes 8–11 of
   `~/.local/share/Steam/config/playstation_vr2/sceBoundaryMeta.bin`: if they hold a real map id, the
   file and `chaperone_info.vrchap` are copied to `~/vr/psvr2/room-good/`; if they are `ffffffff`, the
   saved copy is put back. Applies the profile if one was given. Waits 6 s, then starts Steam
   (`steam -silent`, in its own transient systemd unit) if it is not running.
3. **SteamVR.** Warns if `vrcompositor-launcher` lost `cap_sys_nice`. Starts SteamVR
   (`steam://run/250820`) and waits for `vrcompositor`; if Steam exits meanwhile, restarts it and asks
   again. Reads the refresh rate actually reached from `vrcompositor.txt` and compares it with the
   requested one. Starts the optional wheel/hand tracking if it is installed.
4. **Audio.** Sets the GPU audio card's profile, makes its sink the default, volume 60 %.
5. **Content Manager.** `steam://rungameid/244210`, waits for the process.

On failure the window stays open with the reason. Edit the machine-specific block at the top of the
script first (`setup/README.md`).

Related tools:

- `relaunch_ac.sh "VRSFOV_ENABLE=1 WINE_DBGHELP_OLD_PDB=1 %command%"` — full relaunch including Steam,
  rewriting the launch options. Run through `systemd-run --user --collect --wait --pipe bash ...`.
- `race-monitor.service` — per-race CSV and summary in `~/vr/monitor/`.
- `save_config.sh` / `restore_config.sh` — frozen snapshots, independent of profiles. Take one as soon
  as something works.

## 10. What is not established

- Download URLs and exact install commands for Ignition, PSVR2Toolkit and SteamVRLinuxFixes are not in
  the notes; only archive names and resulting locations are.
- SteamVR, NVIDIA driver and Content Manager versions are not recorded.
- Why CSP 0.3.1-preview2 crashes under GE-Proton9-20 was not investigated further once GE-Proton11-14
  worked.
- Whether `WINE_DBGHELP_OLD_PDB=1`, the deletion of `memory_layout.bin` and `SUBMIT_DEPTH=0` are each
  individually required was not tested; they were applied together.
- The brake axis number (3) was deduced, then confirmed by driving, not read from a device dump.
- The CSP settings in the profiles come from a configuration that was tuned on Windows first; only the
  differences listed in section 7 were chosen deliberately for this setup.
