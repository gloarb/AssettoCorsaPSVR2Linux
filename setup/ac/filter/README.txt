"TV onboard camera" post-processing filters for Assetto Corsa VR

  TV_CAM_V1 : first version (stock Pure base, saturation 0.85, reduced glare, stock VR exposure)
  TV_CAM_V2 : matched to four photos of real onboard cameras (pale sky, dark asphalt, saturation 0.78,
              slightly cool tint, camera-style exposure)

The filters are not shipped ready-made: they are the stock filter of the Pure weather mod (pure.ini +
pure.lua, by Peter Boese) with a set of edits, and Pure is not ours to redistribute. build.py applies
the edits to your own copy.

Build (needs Pure installed; build.py was written against pure.lua script version 3.2 and stops with
"not found" if your pure.lua differs where it patches):

  cd ~/vr/ac/filter
  AC=~/.local/share/Steam/steamapps/common/assettocorsa
  cp "$AC/system/cfg/ppfilters/pure.ini" "$AC/system/cfg/ppfilters/pure_scripts/pure.lua" .
  bash -c 'mapfile -t A < v2.args; python3 build.py "${A[@]}"'      # or v1.args

Install:

  cp TV_CAM_V2.ini "$AC/system/cfg/ppfilters/"
  cp TV_CAM_V2.lua "$AC/system/cfg/ppfilters/pure_scripts/"

With Pure, a filter's look is mostly set by the Lua script that has the same name as the filter, not by
the .ini.

Fine tuning in game: "Pure Config" app, PP tab: sliders "TV saturation", "TV sky", "TV glare",
"TV displays", "TV brightness", "TV contrast" (remembered per filter).

Judging the result without the headset on: ~/vr/ac/render_test.sh (captures in ~/vr/ac/shots), see the
script header. Brightness depends a lot on the track (pale concrete vs dark asphalt): tune on two scenes.

Parameters accepted by build.py (key=value), defaults in brackets:
  name [TV_CAM_V2]        filter name
  photo [0.70]            default of Pure's "photo-realistic" slider
  sun_blinding [0.30]     default of Pure's "sun blinding" slider
  saturation [0.85]       overall saturation        sky [0.90]       sky saturation
  glare [0.80]            glare luminance           threshold [1.00] glare threshold
  bloom [0.10]            bloom luminance           levels [4]       bloom levels
  displays [0.75]         cockpit displays          emissive [1.00]  emissive multiplier
  brightness [1.00]       contrast [1.00]           tonemap [2]      tone mapping function index
  temperature [1.00]      colour temperature multiplier
  grass [1.00]            grass saturation          ambient [1.00]   ambient light multiplier
  sky_level [1.00]        sky and cloud brightness multiplier
  pedestal [0.0]          Uchimura tone-mapping pedestal offset
  vr_exposure [stock]     replacement for Pure's VR handleExposure(...) call
