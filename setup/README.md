# setup/ — files for running Assetto Corsa in VR with a PS VR2 on Linux

These are the scripts, profiles and units described in
[`docs/01-running-the-game.md`](../docs/01-running-the-game.md). Read that document first: the files
here only automate a chain that has to be installed by hand once.

All scripts assume this layout, which is what the paths inside them point to:

| In this directory | Install to |
|---|---|
| `play-ac-vr.sh`, `relaunch_ac.sh`, `steamvr_res.sh`, `ac_focus.py`, `race_monitor.py` | `~/vr/` |
| `ac/` (everything in it) | `~/vr/ac/` |
| `psvr2/` (everything in it) | `~/vr/psvr2/` |
| `systemd/*.service` | `~/.config/systemd/user/` |
| `desktop/*.desktop` | `~/.local/share/applications/` and/or your desktop folder, after replacing `@HOME@` |
| `udev/99-logitech-wheel-perms.rules` | `/etc/udev/rules.d/` (done by `install-root.sh`) |
| `patches/vrsfov-null-instance.patch` | applied to a vrsfov source checkout |
| `install-root.sh`, `install-usb-wake-root.sh` | run from here with `sudo`, not installed |

Quick install of the user-level files:

```bash
mkdir -p ~/vr ~/.config/systemd/user ~/.local/share/applications
cp play-ac-vr.sh relaunch_ac.sh steamvr_res.sh ac_focus.py race_monitor.py ~/vr/
cp -r ac psvr2 ~/vr/
chmod +x ~/vr/*.sh ~/vr/*.py ~/vr/ac/*.sh ~/vr/psvr2/*
cp systemd/*.service ~/.config/systemd/user/
for f in desktop/*.desktop; do sed "s|@HOME@|$HOME|g" "$f" > ~/.local/share/applications/"$(basename "$f")"; done
systemctl --user daemon-reload
systemctl --user enable --now ac-focus.service race-monitor.service
```

Assumptions baked into the scripts (all true on the machine they were written on):

- Steam is the native package, installed in `~/.local/share/Steam`, started with `/usr/bin/steam`.
- GNOME on Wayland: X clients go through XWayland on `DISPLAY=:0` and the X authority file is
  `/run/user/<uid>/.mutter-Xwaylandauth.*`. On another desktop, set `DISPLAY`/`XAUTHORITY` yourself.
- PipeWire + WirePlumber (`wpctl`). `pactl` is not used.
- The launchers open a `ptyxis` terminal. Replace it in the `.desktop` files if you use another terminal.
- Packages: `python3-xlib`, `python3-pil`, `jq`, `xxd`, `rsync`, `libcap2-bin` (`getcap`), `usbutils`
  (`lsusb`), `speech-dispatcher` (`spd-say`, only for `relaunch_on_power_cycle.sh`), `nvidia-smi`.

## Machine-specific values you must set

| Value | Where | What it is | How to find yours |
|---|---|---|---|
| `PSVR2_XHCI` (placeholder `0000:XX:XX.X`) | top of `play-ac-vr.sh`; argument of `install-usb-wake-root.sh` and `psvr2/usb-wake.sh` | PCI address of the USB (xHCI) controller the PS VR2 adapter's USB cable is plugged into | see below |
| `AUDIO_CARD_MATCH` (default `GB203`) | top of `play-ac-vr.sh`, `relaunch_ac.sh`, `steamvr_res.sh` | text that identifies the GPU's HDMI/DisplayPort audio card in `wpctl status` (`GB203` is how the RTX 5070 Ti shows up) | `wpctl status` |
| `AUDIO_PROFILE_INDEX` (default `2`) | same | index of the card profile that sends audio to the DisplayPort output the headset is on | `pw-dump`, or try the profiles in the sound settings |
| `AUDIO_SINK_MATCH` (default `HDMI 2`) | same | text that identifies the resulting sink in `wpctl status` | `wpctl status` with the headset on |
| `GE_NAME` (default `GE-Proton11-14-x86_64`) | same, plus `ac/render_test.sh`, `ac/restore_config.sh` | directory name of the Proton build in `~/.local/share/Steam/compatibilitytools.d/` | `ls` that directory |
| `STEAM_USER_ID` (auto-detected) | `relaunch_ac.sh`, `ac/save_config.sh` | the numeric directory under `~/.local/share/Steam/userdata/` | only set it if you have several Steam accounts on the machine |
| `PRIMARY_WIDTH` (default `1920`) | `ac_focus.py` | width in pixels of your primary screen; `0` disables the "bring the window back" feature | your display settings |
| `HANDS_SCRIPT` | top of `play-ac-vr.sh` | start script of the optional wheel/hand tracking (rest of this repository); skipped when the file does not exist | — |

All of the shell values can also be given as environment variables.

### Finding the xHCI controller

With the headset on and detected (`lsusb | grep 054c:0cde`):

```bash
for d in /sys/bus/usb/devices/*; do
  [ "$(cat "$d/idVendor" 2>/dev/null):$(cat "$d/idProduct" 2>/dev/null)" = "054c:0cde" ] && readlink -f "$d"
done
```

The path contains several PCI addresses of the form `0000:0a:00.3`; the one you need is the last one
before `/usbN/`. Unbinding that controller disconnects every USB device plugged into it for a few
seconds, so put the headset on a controller that does not also carry your keyboard.

## Files

### Launching

| File | What it does |
|---|---|
| `play-ac-vr.sh [profile]` | The launcher. Five steps, each printed with OK / `!!`: (1) headset on USB, waking the port if needed; (2) clean stop of any previous SteamVR/Content Manager, restore of the headset room map if the driver invalidated it, graphics profile, Steam; (3) SteamVR, with a check of the refresh rate actually obtained, then the optional hand tracking; (4) audio to the headset; (5) Content Manager. Without an argument the current profile is kept. |
| `relaunch_ac.sh ["launch options"]` | Older, non-interactive relaunch of the same chain. With an argument it also restarts Steam and writes AC's Proton mapping and Steam launch options through `ac/set_ge.py`. Needed after `ac/render_test.sh`. Must be started through `systemd-run --user --collect --wait --pipe bash ~/vr/relaunch_ac.sh ...`. It waits a fixed 6 s after asking SteamVR to stop instead of waiting for `vrserver` to exit, so prefer `play-ac-vr.sh` for everyday use. |
| `steamvr_res.sh [scale]` | One-off: switches SteamVR from automatic to manual resolution (`supersampleManualOverride`, `supersampleScale` 1.0, motion smoothing off) and sets the per-application scale for AC (default 109 %), then relaunches. The profiles now set the scale themselves. |
| `desktop/*.desktop` | Seven launchers, one per profile plus one that keeps the current profile. They contain `@HOME@`, to be replaced by your home directory (see the install commands above). |

### Graphics profiles — `ac/`

| File | What it does |
|---|---|
| `ac/profile.py capture NAME \| apply NAME \| active` | Profile tool. A profile is a directory in `~/vr/ac/profiles/` with `video.ini`, all CSP `extension/*.ini` files, `steamvr.json` (refresh rate and per-app resolution scale) and `vrsfov-settings.ini`. `apply` first captures the live settings back into the profile being left, then copies the new one in. Run it only while SteamVR and Content Manager are closed. |
| `ac/profiles/120hz`, `gt7-90hz`, `tv1-90hz`, `tv2-90hz`, `tv2-120hz`, `tv2-rain-90hz` | The six profiles (table in the main document). The many empty `extension/*.ini` files are intentional: an empty file means "CSP defaults" for that module, and `apply` copies them over whatever is there. |
| `ac/gaze_profiles.py on\|off [paint]` | Switches vrsfov eye tracking on or off in every profile at once (and in the live settings). Keeps a `.before-gaze` copy of each file. |
| `ac/inilib.py` | Small `.ini` editing helper used by the filter generator. |
| `ac/set_ge.py` | Edits Steam's `config.vdf` / `localconfig.vdf` while Steam is closed: Proton build and launch options for AC. Used by `relaunch_ac.sh`. |
| `ac/save_config.sh NAME`, `ac/restore_config.sh NAME` | Frozen snapshot of the whole AC `cfg/` directory, `steamvr.vrsettings`, vrsfov settings, Content Manager presets, launch options and Proton build name, in `~/vr/ac/configs/NAME`; and its restore (which relaunches the chain). |
| `ac/render_test.sh NAME [wait] [count] [gap]` + `ac/capture_x.py` | Starts `acs.exe` directly with the race in `race.ini`, captures the VR mirror window to `~/vr/ac/shots/`, closes the game. For tuning a filter or measuring without wearing the headset. It breaks Content Manager's Steam link: see troubleshooting. |

Notes on the shipped profiles:

- The `120hz` profile originally used a private post-processing filter that is not part of this
  repository; its `video.ini` here says `FILTER=default` (the filter that ships with the game). Pick any
  filter you like in Content Manager and run `profile.py capture 120hz`.
- The `gt7-90hz` profile references the filter `VR2-Q4-GT7`, a third-party filter that is not included
  (its origin is not recorded in our notes). Install it or change the `FILTER=` line.
- The `tv*` profiles reference `TV_CAM_V1` / `TV_CAM_V2`, which you build with `ac/filter/build.py`.
- Every `vrsfov-settings.ini` has `eye_tracking = 1`. For fixed foveation run `gaze_profiles.py off`.
- `video.ini` contains `WIDTH=1920` / `HEIGHT=1080`: the size of the desktop mirror window, required.
- The `extension/` settings come from a personal CSP configuration (CSP 0.3.1-preview2, Pure as weather
  implementation). They overwrite your own CSP settings when a profile is applied; capture your current
  state first (`profile.py capture mine`) if you want to be able to go back.
- No `.active` marker is shipped, so the first `apply` does not capture anything.

### Post-processing filter — `ac/filter/`

| File | What it does |
|---|---|
| `ac/filter/build.py` | Generates `TV_CAM_Vn.ini` + `TV_CAM_Vn.lua` from **your** copy of Pure's `pure.ini` and `pure.lua` (script version 3.2). |
| `ac/filter/v1.args`, `v2.args` | The parameter sets of the two versions. |
| `ac/filter/README.txt` | Build and install commands, parameter list. |

The generated filters are not included because they are almost entirely Pure's own script.

### Headset helpers — `psvr2/`

| File | What it does |
|---|---|
| `psvr2/usb-wake.sh <xhci>` | Root. Unbinds/rebinds the xHCI controller so the headset is seen again after it was switched off. |
| `install-usb-wake-root.sh <xhci>` | Root, once. Installs `/usr/local/sbin/psvr2-usb-wake` (same action, address baked in, no argument) and a sudoers rule allowing your user to run exactly that script without a password, so the launcher does not prompt. Without it the launcher falls back to a `pkexec` prompt. |
| `psvr2/pair_sense.py <MAC right> <MAC left>` | Pairs, trusts and connects the two Sense controllers in a single `bluetoothctl` session. |
| `psvr2/room_map.py backup DIR \| restore DIR \| status` | Backup/restore of the driver's room map, play area and chaperone files. |
| `psvr2/relaunch_on_power_cycle.sh [profile]` | Waits for the headset to reappear on USB, then runs the launcher and says so aloud. |

### Background services — `systemd/`

| File | What it does |
|---|---|
| `systemd/ac-focus.service` → `ac_focus.py` | Every second, gives focus to the game window (`steam_app_244210`, title "Assetto Corsa"). Without focus the game ignores the wheel. Also moves AC/Content Manager windows back onto the primary screen. Log: `~/vr/monitor/focus.log`. |
| `systemd/race-monitor.service` → `race_monitor.py` | While `acs.exe` runs, logs GPU/CPU once per second to `~/vr/monitor/race_<date>.csv`; at the end writes `race_<date>.txt` with averages and the last "Cumulative stats" block of `vrcompositor.txt` (reprojected frames). |

### Root install and third-party pieces

| File | What it does |
|---|---|
| `install-root.sh <70-xrhardware.rules> <new-lg4ff dir>` | Root, once. Installs the headset udev rules (xr-hardware) and the wheel rules, `protontricks` and `winetricks` (apt), and builds the `new-lg4ff` wheel driver with DKMS. |
| `udev/99-logitech-wheel-perms.rules` | Wheel permission rules from the Oversteer project, unmodified apart from a header. |
| `patches/vrsfov-null-instance.patch` | Fix for vrsfov's Vulkan layer when it runs inside the Steam container under the SteamVRLinuxFixes layer. Apply with `patch -p0 < .../vrsfov-null-instance.patch` from the vrsfov source root, then rebuild. Written against vrsfov commit `5d99899`. |

## Not included

- Game files, Content Manager, Custom Shaders Patch, Pure, Sony's PS VR2 driver, PSVR2Toolkit, Ignition,
  the SteamVRLinuxFixes layer, Proton builds, `new-lg4ff`, xr-hardware rules, vrsfov: get them from their
  authors (sources in the main document).
- The generated `TV_CAM_*` filters and Pure's `pure.ini` / `pure.lua` (see above).
- The original `restore the room map` script: it contained one room's hard-coded play area and map id.
  `psvr2/room_map.py` is a generic replacement (backup first, restore later) and was written for this
  repository; unlike the other files it has not been used on the original machine.
- One-off scripts from the bring-up: the Proton 9-20 → 11-14 switch, the copy of settings from a
  Windows install, the stable-config rollback, the direct `acs.exe` diagnostics launchers, the scripts
  that created the `tv*` and rain profiles, the answering wrapper for the community AC setup script,
  the first (multi-command) Bluetooth pairing script, the GPU measurement loop.
- Anything for other games.
- The eye-tracking source for vrsfov's gaze publisher and the wheel/hand tracking: see the rest of this
  repository.
