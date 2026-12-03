# Assetto Corsa in VR on Linux with a PlayStation VR2

A complete, tested recipe for sim racing on Linux with a PS VR2: getting the game to run, then using the
headset's own cameras and eye tracking to do three things that are not available out of the box:

1. **The in-game steering wheel sits exactly where your real wheel is**, for any car, with nothing to click and
   without letting go of the wheel.
2. **Your hands are tracked by the headset cameras** and shown on the wheel, either as skeletons or by animating
   the game's own driver hands.
3. **Foveated rendering follows your eyes**, and the GPU time it frees is spent on a higher resolution.

Everything here was built and measured on one machine. It is a record of what works, with the numbers, the files
and the mistakes, so that someone else can redo it.

## How-to, in order

| # | Chapter | What you get |
|---|---|---|
| 1 | [Running the game](docs/01-running-the-game.md) | Assetto Corsa + Content Manager + Custom Shaders Patch under Proton, SteamVR with the PS VR2, one-click launch script, graphics profiles for 90 Hz and 120 Hz |
| 2 | [Headset cameras](docs/02-headset-cameras.md) | The PS VR2 tracking-camera images on Linux: stream format, calibration, keeping the stream alive |
| 3 | [Wheel alignment](docs/03-wheel-alignment.md) | A printed label on the wheel hub, a measurement, and the game wheel lands on the real one automatically |
| 4 | [Hands](docs/04-hands.md) | Monado's Mercury hand tracking on the PS VR2 cameras, hands glued to the rim, virtual controllers for the driver model |
| 5 | [Eye-tracked foveated rendering](docs/05-eye-tracked-foveated-rendering.md) | PS VR2 gaze fed to the `vrsfov` Vulkan layer, zone settings, full GPU measurements |
| – | [Troubleshooting](docs/troubleshooting.md) | Every failure met on the way: symptom, cause, fix |

Each chapter depends on the ones before it, except chapter 5, which only needs chapter 1.

## Results in short

Measured on the machine below; details and method are in the chapters.

| What | Result |
|---|---|
| Wheel alignment | residual under 1 mm, reached 9 s after the start of a race in a recorded session; wheel re-measured in the background in 5 s when the tracking frame has moved |
| Tracking-frame shift between SteamVR restarts | 1 to 23 cm observed (cause unknown); absorbed automatically |
| Hand tracking | both hands seen on 600 of 600 frames per 10 s with front lighting; less reliable against a bright window |
| Gaze-following foveation, 90 Hz, 130 % | GPU load 84 % without foveation, 72 % with fixed foveation, 64 % with gaze |
| Same, hurricane weather | without foveation the game drops to 45 frames/s; with gaze it holds 90 at 85 % |
| What the freed GPU time bought | resolution raised from 130 % to 150 % at 90 Hz and from 109 % to 125 % at 120 Hz, at the same load as before |
| 8x MSAA instead | costs about 26 points of GPU load; not sustainable |

Not everything was confirmed in the headset; each chapter says what was and what was not.

## Hardware and software used

| Part | Used here |
|---|---|
| Headset | PlayStation VR2 with Sony's PC adapter |
| Wheel | Logitech G29 |
| GPU / CPU | NVIDIA GeForce RTX 5070 Ti (16 GB) / AMD Ryzen 7 9800X3D |
| OS | Ubuntu 26.04, GNOME on Wayland, proprietary NVIDIA driver |
| Game | Assetto Corsa (Steam), Content Manager, Custom Shaders Patch 0.3.1, GE-Proton |
| VR runtime | SteamVR with Sony's PS VR2 driver and PSVR2 Toolkit |

Exact versions, including the ones that did not work, are in chapter 1. Only this combination was tried: one
headset, one wheel, one GPU. The camera calibration constants in particular come from a single headset.

## What is in this repository

| Path | Contents |
|---|---|
| `docs/` | The how-to chapters |
| `setup/` | Launch script, graphics profiles (video settings, CSP settings, SteamVR resolution, foveation settings), post-processing filter generator, systemd units, desktop launchers, headset helper scripts |
| `volant/` | Python package: label detection, wheel measurement, pose publisher, SteamVR origin shift, with its tests |
| `lua/PSVR2Mains/` | The in-game app (Custom Shaders Patch Lua API): alignment logic, hand drawing and gluing |
| `psvr2_mains/` | C++ front end running Monado's Mercury hand tracker on the PS VR2 camera stream, and the Monado patch |
| `manettes_steamvr/` | Small SteamVR driver exposing the tracked hands as two virtual controllers |
| `outils/`, `outils_essai/` | Camera on/off and stream keep-alive; offline replay and tuning tools |
| `eye-tracking/` | Patches for `vrsfov`, the PS VR2 gaze reader, example settings, measurement tools |
| `installe.sh`, `mains.sh` | Installer and service control for the wheel and hand parts |
| `etiquette-volant.pdf` | The label to print and stick on the wheel hub |

No game files, no Sony software, no model weights and no third-party binaries are included; the chapters say where
to get them.

### A note on names

The code was written in French. Documentation, comments and messages are in English, but file names, identifiers
and JSON keys were kept so that the code stays the code that was tested. A short glossary:

| French | English | | French | English |
|---|---|---|---|---|
| volant | steering wheel | | regard | gaze |
| mains | hands | | pièce | room |
| jante | rim | | voiture | car |
| étiquette | label (fiducial marker) | | casque | headset |
| calage | alignment | | passage | transform (room → car) |
| collage / coller | gluing (hand onto the rim) | | écart | offset, residual |
| mesure | measurement | | graines | seeds (hand-tracking hints) |
| publie | publish (pose service) | | manettes | controllers |
| outils | tools | | essai | test, trial |
| gauche / droite | left / right | | repère | reference frame, marker |

## Tests

```bash
uv run pytest -q      # 81 tests; the gluing formula is written once, in Lua, and tested as is
```

The tests cover the geometry, the measurement, the publisher and the hand-gluing rules. They do not need a
headset or the game.

## Status and limits

- One headset, one wheel, one GPU, one distribution.
- The hands drawn by the app are skeletons, not meshes; the animated driver hands are "a good base, to be improved".
- Hand tracking is weaker against strong backlight and assumes a 9-and-3 grip when it has to guess.
- Why the tracking frame shifts between SteamVR restarts is not understood; the alignment compensates for it.
- A headset left powered on for many hours can start drifting; power-cycle it before suspecting anything else.

## Licence and credits

The code and documentation in this repository are under the MIT licence (see `LICENSE`), with these exceptions,
which keep the licence of the project they belong to:

- `eye-tracking/*.patch` and `setup/patches/` modify [vrsfov](https://github.com/wakira/vrsfov) (MIT).
- `psvr2_mains/mercury.patch` modifies [Monado](https://gitlab.freedesktop.org/monado/monado) (BSL-1.0).
- `setup/udev/99-logitech-wheel-perms.rules` comes from [Oversteer](https://github.com/berarma/oversteer) (GPL-3.0).

This work stands on Assetto Corsa (Kunos Simulazioni), Content Manager and Custom Shaders Patch, Proton and
GE-Proton, SteamVR, PSVR2 Toolkit, Monado and vrsfov. It is not affiliated with or endorsed by any of them, nor by
Sony Interactive Entertainment.
