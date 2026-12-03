# Troubleshooting

Every failure met while getting Assetto Corsa to run in VR on Linux with a PS VR2, as
**symptom → cause → fix**. Paths and script names are those of
[`01-running-the-game.md`](01-running-the-game.md) and [`setup/`](../setup/README.md).

Logs worth knowing:

| Log | Path |
|---|---|
| SteamVR server (includes the headset driver) | `~/.local/share/Steam/logs/vrserver.txt` |
| SteamVR compositor (refresh rate, "Cumulative stats", reprojection) | `~/.local/share/Steam/logs/vrcompositor.txt` |
| vrsfov layer | `~/.local/state/vrsfov/vrsfov.log` |
| vrsfov gaze publisher | `journalctl --user -u vrsfov-gaze` |
| Window focus service | `~/vr/monitor/focus.log` |
| Per-race measurements | `~/vr/monitor/race_*.csv`, `race_*.txt` |

Contents:

1. [Headset and tracking](#1-headset-and-tracking)
2. [SteamVR and Steam](#2-steamvr-and-steam)
3. [Game start and crashes](#3-game-start-and-crashes)
4. [Wheel, pedals, audio, controllers](#4-wheel-pedals-audio-controllers)
5. [Performance and foveated rendering](#5-performance-and-foveated-rendering)
6. [Profiles and tools](#6-profiles-and-tools)
7. [Working on the machine remotely](#7-working-on-the-machine-remotely)

---

## 1. Headset and tracking

### 1.1 Tracking drifts by 20–70 cm within seconds

**Symptom.** The player is under or outside the car. Aligning the real wheel with the in-game wheel
never converges: the measured position of a fixed object (the marker on the wheel) slides by 20–70 cm
in a few seconds. In `vrserver.txt`, the `Lost at p:` lines show positions far from 0.

**Cause.** The headset had been left **powered on for about 12 hours** (overnight).

**Fix.** **Switch the headset off and on again.** Try this first, before anything else, as soon as
tracking drifts. After the power cycle the fixed marker was back within 0.4 cm on average of the
position measured days earlier. (The headset's USB port then needs waking, see 1.5.)

**Do not** redo the play area while tracking is drifting (see 1.4).

Things that were tried that day and had **no effect**: the saved room map, the play area, the driver's
shared memory (`/dev/shm/*VRT2*`), the gaze reader, the lighting of the room. An hour was lost on
state files before trying the power cycle. The lesson recorded: measure raw tracking stability first,
and try simple physical remedies before touching state files.

### 1.2 The saved room map is ignored at start ("mapid:(-1")

**Symptom.** After a restart of SteamVR the headset behaves as if it had never seen the room; tracking
is unstable. The driver log contains a line of the form `loadFile ... mapid:(-1`. (The notes quote the
line but not the file; driver messages are in `vrserver.txt`.)

**Cause.** At shutdown the Sony driver sometimes writes the map id `ffffffff` ("no map") into bytes
8–11 of `sceBoundaryMeta.bin`. At the next start the saved map `sceMapDb.bin` is therefore ignored.

State files, in `~/.local/share/Steam/config/playstation_vr2/`:

| File | Content |
|---|---|
| `sceMapDb.bin` | the room map |
| `sceBoundaryMeta.bin` | 72 bytes, starts with `BM`; bytes 8–11 = id of the map it belongs to |
| `chaperone_info.vrchap` | SteamVR play area and universes |

Check:

```bash
xxd -s 8 -l 4 -p ~/.local/share/Steam/config/playstation_vr2/sceBoundaryMeta.bin   # ffffffff = no map
```

**Fix.** `play-ac-vr.sh` handles it at every launch: while the id is valid it copies
`sceBoundaryMeta.bin` and `chaperone_info.vrchap` to `~/vr/psvr2/room-good/`; when it finds
`ffffffff` it puts the saved `sceBoundaryMeta.bin` back and prints "headset room map put back". If
there is no saved copy yet, it tells you to redo the play area.

These files are inside the Steam directory. If your backups exclude Steam, they are not backed up;
`setup/psvr2/room_map.py backup DIR` makes a copy.

### 1.3 The room map is wiped when SteamVR is killed

**Symptom.** Unstable tracking after a relaunch; in one case the player ended up 125 m from the car.

**Cause.** When `vrserver` stops, the headset driver saves its room map (`sceMapDb.bin`). A `kill -9`
during that write destroys the map.

**Fix.** Stop SteamVR cleanly and wait: `pkill -INT -x vrmonitor`, then wait for `vrserver` to exit
(the launch script waits up to 30 s) before any `pkill -9`. The older scripts that sleep a fixed 6 s
(`relaunch_ac.sh`, `restore_config.sh`) do not have this protection.

### 1.4 Play area redone while tracking was drifting

**Symptom.** After running the PSVR2Toolkit Unity setup tool to redo the play area, things are worse:
the new universe is defined in a wrong frame of reference (origin 124 m away).

**Cause.** The play area was created while tracking was drifting (1.1).

**Fix.** Power-cycle the headset first. Then, with SteamVR stopped, put back a copy of the three state
files from a time when tracking was good (`setup/psvr2/room_map.py restore DIR`), or redo the play
area once tracking is stable. On the original machine the state was rebuilt by hand from older copies
of the files; that script was specific to one room and is not published.

### 1.5 Headset not detected on USB after being switched off

**Symptom.** `lsusb` no longer lists `054c:0cde` although the headset is on. SteamVR finds no headset.

**Cause.** On this machine the USB port of the PC adapter stays dead after every power-off of the
headset, and after a hot unplug.

**Fix.** Unbind and rebind the xHCI controller the adapter is on: `sudo ~/vr/psvr2/usb-wake.sh
<xhci-pci-address>`, or reboot. The launch script does it automatically when the headset is absent;
install the passwordless helper with `setup/install-usb-wake-root.sh`.

### 1.6 Asynchronous reprojection is off after a SteamVR update

**Symptom.** The launch script prints "cap_sys_nice capability lost".

**Cause.** A SteamVR update replaces `vrcompositor-launcher`, which loses its file capability.

**Fix.**

```bash
sudo setcap CAP_SYS_NICE+ep ~/.local/share/Steam/steamapps/common/SteamVR/bin/linux64/vrcompositor-launcher
```

### 1.7 The headset driver stops working after a Steam update of the PlayStation VR2 App

**Cause.** The update can overwrite `driver_playstation_vr2.dll`, which had been replaced by
PSVR2Toolkit's.

**Fix.** Rename the new Sony file to `driver_playstation_vr2_orig.dll` and copy the PSVR2Toolkit
`win64` files back into the driver's `bin/win64`.

---

## 2. SteamVR and Steam

### 2.1 Steam exits right after SteamVR is stopped

**Symptom.** A few seconds after SteamVR has been closed, the Steam client quits by itself. The next
`steam://run/...` then does nothing, or the launcher reports that Steam is not running.

**Cause.** Not identified. It happens sometimes, not always.

**Fix.** In `play-ac-vr.sh`: SteamVR is stopped cleanly and the script waits for `vrserver` to exit;
it then sleeps 6 s so that Steam has time to quit if it is going to, and only afterwards checks
whether Steam runs, starting it if not. While waiting for `vrcompositor` in the next step it checks
again and, if Steam has gone, restarts it and re-issues the SteamVR start.

### 2.2 SteamVR does not start: no `vrserver` process

**Cause.** A stale `vrmonitor` from a previous session is still there.

**Fix.**

```bash
pkill -9 -x vrmonitor; pkill -9 -f "vrwebhelpe[r]"
```

### 2.3 "critical error" after shutting Steam down

**Cause.** `steam -shutdown` was run while SteamVR was open. SteamVR is left half dead.

**Fix.** Never shut Steam down with SteamVR open. To clean up: `pkill -9 -x vrserver; pkill -9 -x
vrcompositor`, then start again.

### 2.4 After a crash, `steam://run/250820` does nothing

**Symptom.** Steam shows SteamVR as "Component In Use"; asking it to start SteamVR has no effect.

**Cause.** Steam still believes the crashed session is running.

**Fix.** Restart Steam (`steam -shutdown` once SteamVR processes are gone, then start it again), and
kill the leftover launcher processes: `pkill -9 -f "AppId=24421[0]"`.

### 2.5 Steam dies when the script that started it ends

**Symptom.** Steam was closed; `relaunch_ac.sh` was run without an argument through `systemd-run`;
Steam comes up and disappears when the script finishes.

**Cause.** Without an argument the script does not start Steam itself; `steam steam://run/...` then
launches the client inside the script's own transient unit, and it is killed with the unit.

**Fix.** When Steam is closed, always pass the launch options as an argument: the script then starts
Steam in a separate unit.

### 2.6 A Vulkan layer change has no effect

**Symptom.** Renaming or removing a manifest in `~/.local/share/vulkan/implicit_layer.d` changes
nothing in the game.

**Cause.** The Steam container (pressure-vessel) fixes the list of Vulkan layers when Content Manager
is started.

**Fix.** Restart Content Manager.

---

## 3. Game start and crashes

### 3.1 Black screen in the headset; `acs.exe` loads the session, then disappears

**Symptom.** The game log contains "CreateTexture2D depthStencilTexture failed".

**Cause.** Content Manager rewrote `cfg/video.ini` without `WIDTH` and `HEIGHT`; the game starts in
320x200.

**Fix.** Add `WIDTH=1920`, `HEIGHT=1080`, `REFRESH=60`, `FULLSCREEN=0` to the `[VIDEO]` section, and
set the resolution in Content Manager (Settings → Assetto Corsa → Video).

### 3.2 The game runs on the monitor instead of the headset

**Symptom.** "Unable to init VR runtime: Interface Not Found (105)".

**Cause.** Content Manager was started before SteamVR, or with the headset off.

**Fix.** Headset on, SteamVR running, then Content Manager. Use the launch script.

### 3.3 `acs.exe` dies half a second after connecting to SteamVR (CSP 0.3.x)

**Symptom.** With CSP 0.3.1-preview2 under GE-Proton9-20: the CSP log stops at "Sim initialization
started"; `vrcompositor` then goes down as well (watchdog).

**Cause.** That CSP version with that Proton version. CSP 0.2.11 works under GE-Proton9-20. The exact
mechanism was not established.

**Fix.** GE-Proton11-14, launch option `WINE_DBGHELP_OLD_PDB=1 %command%`, delete
`cache/memory_layout.bin` in the game directory. Or stay on CSP 0.2.11 with GE-Proton9-20.

### 3.4 Crash when the first frame is submitted (CSP 0.3.x, GE-Proton11-14)

**Symptom.** Crash in `vrclient_x64` → `d3d11`.

**Cause.** `SUBMIT_DEPTH=1` in `cfg/extension/vr_tweaks.ini`.

**Fix.** `[OPENVR_TWEAKS] SUBMIT_DEPTH=0`.

### 3.5 Upgrading the Proton prefix seems frozen (0 % CPU for minutes)

**Symptom.** After mapping the game to GE-Proton11-14, the first start hangs in `wineboot` /
`rundll32`, in an upgraded prefix as well as in a new one.

**Cause.** Two dialog boxes are waiting on the physical screen: "xalia.exe requires .NET 4.8" and
"rundll32 could not be started". They are invisible when the launch is driven remotely.

**Fix.** Click **No** in both. "Installing game specific fixes" then runs for a few minutes. When a
launch seems stuck, look at the actual screen (or take a screenshot of it) before killing anything.

### 3.6 "Race cancelled" one second after starting a race, with vrsfov enabled

**Symptom.** Proton log: `vkCreateDevice Exception 0xc0000005 in Unix call`.

**Cause.** Inside the Steam container the SteamVRLinuxFixes layer sits above vrsfov and asks it for
`vkCreateDevice` with a null instance; vrsfov answered NULL and the caller jumped to a null pointer.
Outside the container the layer order is different and the problem does not appear.

**Fix.** `setup/patches/vrsfov-null-instance.patch` (in `src/vulkan/vk_layer.cpp`), then rebuild and
reinstall vrsfov. Re-apply after updating vrsfov, unless upstream has fixed it.

### 3.7 Content Manager closes after every race

**Symptom.** Content Manager quits each time a race ends, or reports "Steam API has failed to
initialize".

**Cause.** `acs.exe` was started directly, outside Steam (for example by `render_test.sh` or a
measurement script built on it), while or after Content Manager was running. That breaks Content
Manager's link to Steam. Reopening Content Manager alone (`steam steam://rungameid/244210`) looked
sufficient at first; it is not.

**Fix.** Relaunch the whole chain: `play-ac-vr.sh`, or
`systemd-run --user --collect --wait --pipe bash ~/vr/relaunch_ac.sh "VRSFOV_ENABLE=1 WINE_DBGHELP_OLD_PDB=1 %command%"`.
Do it after every direct `acs.exe` run.

### 3.8 The setup script's CSP override is not applied (GE-Proton9-20)

**Symptom.** After the community setup script, CSP does not load.

**Cause.** The script adds the `dwrite` override with a `sed` anchored on a `*d3d11` line that does
not exist with GE-Proton9-20.

**Fix.** Add the DLL override `dwrite=native,builtin` by hand.

### 3.9 The setup script asks "Delete existing Wineprefix"

**Fix.** Answer **no**; answering yes discards the prefix and everything configured in it.

### 3.10 Content Manager opens on a screen nobody can see

**Symptom.** Content Manager seems not to start; it is in fact open at 3840x2160 on a second output
that has no real monitor (a dummy display plug in this case).

**Fix.** `ac_focus.py` moves any AC / Content Manager window that extends beyond the primary screen
back onto it (1600x900 at 120,80; at most five attempts per window). Set `PRIMARY_WIDTH` in the script.

---

## 4. Wheel, pedals, audio, controllers

### 4.1 The wheel does nothing in a race

**Cause.** The game window does not have focus (Steam or Content Manager is the active window).
DirectInput devices, including force feedback, are ignored without focus. The configuration was not
at fault.

**Fix.** `ac-focus.service`. Check `~/vr/monitor/focus.log`.

### 4.2 Pedals are mixed up or dead with a `controls.ini` from Windows

**Cause.** Axis numbers differ. Linux/Wine: steering 0, clutch 1, throttle 2, brake 3. The Windows file
had 1 / 5 / 6 for the pedals.

**Fix.** Throttle = 2, brake = 3, clutch = 1, or re-assign in Content Manager.

### 4.3 No sound in the headset

**Causes and fixes.**

- `audio.ini` names an output device that does not exist on this system → empty `DRIVER_NAME`.
- PipeWire is on the wrong profile of the GPU audio card. The headset is a specific DisplayPort audio
  stream (`output:hdmi-stereo-extra1`, index 2, sink "HDMI 2" here); the default profile is another
  output → `wpctl set-profile <card id> 2`, then `wpctl set-default <sink id>`.
- It worked and stopped: the profile falls back to the default after each SteamVR or Steam restart →
  set it again (the launch script does).

### 4.4 Sense controllers will not pair or reconnect

| Symptom | Cause | Fix |
|---|---|---|
| Pairing fails when using several `bluetoothctl ...` commands | the pairing agent is lost between commands | do everything in one session: `setup/psvr2/pair_sense.py` |
| "Authentication attempt without agent / Access denied" on reconnection | device not trusted | `bluetoothctl trust <MAC>` |
| `connect` from the PC does nothing | the controllers initiate the connection | press the PS button on each controller |
| "UpdateControllerPollRateHook Retries 8/8" in the log | BlueZ is unpatched; poll rate is limited | none applied |

---

## 5. Performance and foveated rendering

### 5.1 Stutter in corners; more than half the frames reprojected

**Symptom.** "Cumulative stats" in `vrcompositor.txt`: 55 % reprojected, GPU 8.9 ms for an 8.33 ms
budget (120 Hz).

**Cause.** SteamVR in automatic resolution chose 144 % (4080x4160 per eye).

**Fix.** Manual resolution, 109 % for the game: `setup/steamvr_res.sh`, or apply a profile.

### 5.2 CSP: "Failed to initialize VRS helper: -3"

**Cause.** CSP's VRS needs NVAPI functions that dxvk-nvapi does not implement (-3 =
`NVAPI_NO_IMPLEMENTATION`). It cannot work under Proton at present.

**Fix.** None in CSP. Use vrsfov. Other fallbacks considered: 2x MSAA, or 90 Hz.

### 5.3 vrsfov does not build

**Cause.** `cmake` and `ninja` missing; and the test targets do not link without `libvulkan-dev`.

**Fix.** Install them, or configure with `-DVRSFOV_BUILD_TESTS=OFF -DVRSFOV_BUILD_GPU_TESTS=OFF`.

### 5.4 The foveated zone stays in the centre and does not follow the gaze

**Symptom.** The layer warns "no usable eye size" (visible in the output of a direct `acs.exe` run).

**Cause.** The active profile's `vrsfov-settings.ini` has no `eye_size` line, or one that does not
correspond to the current SteamVR scale.

**Fix.** Set `eye_size` for the scale (table in section 6.3 of the main document) **in the profile**.

A second cause existed for a while: SteamVR's `GetEyeTrackedFoveationCenter` returned nothing at all
for days, then started returning data on the day an eye calibration was created with the PSVR2Toolkit
Unity setup tool and the headset was restarted. Which of the two mattered is unknown. With the headset
not worn, the debug marker (`paint_gaze`) sits in the centre whatever the publisher writes; this is
unexplained and proves nothing either way.

### 5.5 A second gaze publisher is running

**Cause.** `vrsfov-gaze --help` was run. The program has no help: it starts a second publisher.

**Fix.** Do not run it with `--help`. Inspect the service with `systemctl --user status vrsfov-gaze`
or its journal instead.

### 5.6 A lower GPU load that is not a gain

**Cause.** When the frame rate drops to half (45 frames/s at 90 Hz), GPU load goes down too.

**Fix.** Always record frames per second next to GPU load. Note also that a test race reuses the
weather of the last race stored in `race.ini`.

---

## 6. Profiles and tools

### 6.1 A vrsfov setting comes back to its old value at the next launch

**Cause.** `profile.py apply` copies the profile's `vrsfov-settings.ini` over
`~/.config/vrsfov/settings.ini` at every launch with a profile argument.

**Fix.** Make the change in every profile (`setup/ac/gaze_profiles.py` for the eye-tracking switch).

### 6.2 An edit made to the active profile's files is lost

**Cause.** `profile.py apply` first re-captures the active profile from the live files.

**Fix.** Edit the profile, then empty `~/vr/ac/profiles/.active` before relaunching.

### 6.3 The refresh-rate check fails in a locale with a decimal comma

**Cause.** In such a locale (French, for example), `printf '%.0f' 89.91` fails in the shell.

**Fix.** `LC_ALL=C printf` (already in the launch script).

---

## 7. Working on the machine remotely

### 7.1 `pkill -f` kills your own ssh session

**Symptom.** `ssh host 'pkill -f ignition_server'` ends with the connection dropped, and what followed
on the command line never ran.

**Cause.** `pkill -f` matches against full command lines, and the pattern appears in the command line
of the remote shell that is running the `pkill`.

**Fix.** Write the pattern so that it does not match itself: `pkill -f "ignition_serve[r]"`. With zsh
on either side, **quote** the bracketed pattern, or the shell fails with "no matches found". The same
applies to `pgrep -f`. For scripts that kill many things (`relaunch_ac.sh`, `restore_config.sh`,
`render_test.sh`), do not run them directly in the ssh session at all:

```bash
systemd-run --user --collect --wait --pipe bash ~/vr/relaunch_ac.sh "..."
```

### 7.2 Wine: "no driver could be loaded"; no window appears

**Cause.** Steam or the game was started from a remote shell without access to the graphical session.

**Fix.** Export `DISPLAY=:0` and `XAUTHORITY=/run/user/$(id -u)/.mutter-Xwaylandauth.*` (GNOME on
Wayland), plus `XDG_RUNTIME_DIR` and `DBUS_SESSION_BUS_ADDRESS`, as the scripts do.

### 7.3 A launch looks frozen

See 3.5: there is probably a dialog box on the physical screen.
