#!/usr/bin/env python3
"""Builds the "TV onboard camera" post-processing filter from the stock Pure filter (pure.ini + pure.lua).
   usage: build.py [key=value ...]   -> NAME.ini / NAME.lua in the current directory
   pure.ini and pure.lua (script version 3.2) must be in the current directory; they are part of the
   Pure weather mod and are not shipped here. See README.txt."""
import sys, re, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/..")
from inilib import ini_set
P = dict(photo=0.70, sun_blinding=0.30, saturation=0.85, sky=0.90, glare=0.80, threshold=1.00, bloom=0.10, levels=4,
         displays=0.75, emissive=1.00, brightness=1.00, contrast=1.00, tonemap=2, temperature=1.00, grass=1.00,
         ambient=1.00, sky_level=1.00, pedestal=0.0, name="TV_CAM_V2", vr_exposure="stock")
for a in sys.argv[1:]:
    k, v = a.split("=", 1)
    assert k in P, "unknown key: " + k
    P[k] = v if k in ("vr_exposure", "name") else float(v)
NAME = P["name"]

# ---------------------------------------------------------------- Lua script
s = open("pure.lua", newline="").read().replace("\r\n", "\n")
def rep(a, b, n=1):
    global s
    assert s.count(a) >= 1, "not found (different Pure version?): " + a[:60]
    s = s.replace(a, b, n)

rep('    pure.script.setVersion(3.2)\n    pure.script.setAuthor("Peter Boese")',
    '    pure.script.setVersion(1.0)\n    pure.script.setAuthor("TV_CAM - based on pure.lua 3.2 by Peter Boese")')
rep('local _l_current_tonemapping = 2 -- choose Uchimura as default', f'local _l_current_tonemapping = {int(P["tonemap"])}')
rep('pure.script.ui.addSliderFloat("photo-realistic", 0.5, 0.0, 1.0)',
    f'''pure.script.ui.addSliderFloat("photo-realistic", {P["photo"]}, 0.0, 1.0)
    -- "TV onboard camera" settings
    pure.script.ui.addSliderFloat("TV saturation", {P["saturation"]}, 0.4, 1.3, "Overall image saturation (1 = stock Pure)")
    pure.script.ui.addSliderFloat("TV sky", {P["sky"]}, 0.4, 1.3, "Sky saturation")
    pure.script.ui.addSliderFloat("TV glare", {P["glare"]}, 0.0, 4.0, "Strength of the glare around lights (stock Pure = 3)")
    pure.script.ui.addSliderFloat("TV displays", {P["displays"]}, 0.0, 2.0, "Brightness of cockpit displays and buttons")
    pure.script.ui.addSliderFloat("TV brightness", {P["brightness"]}, 0.5, 1.5, "Overall brightness")
    pure.script.ui.addSliderFloat("TV contrast", {P["contrast"]}, 0.7, 1.3, "Overall contrast")''')
rep('pure.script.ui.addSliderFloat("sun blinding", 0.5, 0, 1.0)', f'pure.script.ui.addSliderFloat("sun blinding", {P["sun_blinding"]}, 0, 1.0)')
if P["vr_exposure"] != "stock":
    rep('pure.script.tools.handleExposure(1, { autoexposure = 0.50, fordriving = false, fixedexposure = 0.25, superexposure = 0.35, fixedmixmulti = 1.0 })', P["vr_exposure"])
rep('    pure.config.set( "pp.contrast",\n                        1.00 - math.min(', '    pure.config.set( "pp.contrast",\n                        pure.script.ui.getValue("TV contrast") * (1.00 - math.min(')
rep('contrast_damp_day*_l_Exposure_lut[4] + contrast_damp_day*cloud_shadow_twilight + contrast_damp_night\n                                    ),',
    'contrast_damp_day*_l_Exposure_lut[4] + contrast_damp_day*cloud_shadow_twilight + contrast_damp_night\n                                    )),')
rep('    pure.config.set( "pp.brightness", 1.00, true )', f'''    pure.config.set( "pp.brightness", pure.script.ui.getValue("TV brightness"), true )
    pure.config.set( "pp.saturation", pure.script.ui.getValue("TV saturation"), true )
    pure.config.set( "pp.color_temperature", {P["temperature"]}, true )
    pure.config.set( "light.sky.saturation", pure.script.ui.getValue("TV sky"), true )
    pure.config.set( "light.grass_shading.saturation", {P["grass"]}, true )
    pure.config.set( "csp_lights.displays", pure.script.ui.getValue("TV displays"), true )''')
rep('    pure.config.set("light.ambient.level",          (1-0.25*cam_sun_face) * (1 - 0.5 * photo_realistic^3), true)',
    f'    pure.config.set("light.ambient.level",          {P["ambient"]} * (1-0.25*cam_sun_face) * (1 - 0.5 * photo_realistic^3), true)')
rep('    pure.config.set("light.sky.level",              1+0.75*cam_sun_face*pure.mod.sun(0), true)',
    f'    pure.config.set("light.sky.level",              {P["sky_level"]} * (1+0.75*cam_sun_face*pure.mod.sun(0)), true)')
rep('    pure.config.set("clouds2D.brightness",          1+0.75*cam_sun_face, true)',
    f'    pure.config.set("clouds2D.brightness",          {P["sky_level"]} * (1+0.75*cam_sun_face), true)')
rep('    local emissives = 1.00 + 0.15/pure.exposure.cbe.getValue()', f'    local emissives = {P["emissive"]} * (1.00 + 0.15/pure.exposure.cbe.getValue())')
rep('            pure.config.set("ppTonemapUchimura.gain", uchimura__gain, true)\n        elseif not _l_init then',
    f'            pure.config.set("ppTonemapUchimura.gain", uchimura__gain, true)\n            pure.config.set("ppTonemapUchimura.pedestal", {P["pedestal"]}, true)\n        elseif not _l_init then')
# "camera effects" block: a TV camera has no wide glare, no ghost reflections and no afterimage
a = s.index('    -- we want to gain bloom with photo realism'); b = s.index('    -- AUTO - EXPOSURE controlling')
s = s[:a] + f'''    -- TV camera: discreet glare, no ghost reflections, no afterimage
    pure.yebis.set("glareLuminance", pure.script.ui.getValue("TV glare"))
    pure.yebis.set("glareThreshold", {P["threshold"]})
    pure.yebis.set("glareBloomLevels", {int(P["levels"])})
    pure.yebis.set("glareBloomLuminanceGamma", 1.15)
    pure.yebis.set("glareShapeBloomLuminance", {P["bloom"]})
    pure.yebis.set("glareShapeGhostLuminance", 0.0)
    pure.yebis.set("glareShapeAfterimageLuminance", 0.0)
    pure.yebis.set("glareShapeAfterimageLength", 0.0)

''' + s[b:]
s = ('-- ' + NAME + '.lua - "TV onboard camera" look for Assetto Corsa in VR\n'
     '-- Generated by build.py from pure.lua 3.2 (Peter Boese). Do not edit by hand: regenerate.\n'
     f'-- Parameters: {P}\n\n') + s
open(NAME + ".lua", "w", newline="\r\n").write(s)

# ---------------------------------------------------------------- filter ini
import shutil; shutil.copy("pure.ini", NAME + ".ini")
ini_set(NAME + ".ini", {
    "ABOUT": {"AUTHOR": "TV_CAM (based on pure.ini by Peter Boese)", "VERSION": 1},
    "EXT_COLOR_GRADING": {"ENABLED": 0, "FILE": "", "STRENGTH": 0},
    "DOF": {"ENABLED": 0},
    "CHROMATIC_ABERRATION": {"ENABLED": 0},
    "GLARE": {"LUMINANCE": P["glare"], "THRESHOLD": P["threshold"], "GHOST": 0, "AFTER_IMAGE": 0, "BLOOM_NUM_LEVELS": int(P["levels"]),
              "SHAPE_BLOOM_LUMINANCE": P["bloom"], "SHAPE_GHOST_LUMINANCE": 0, "SHAPE_GHOST_HALO_LUMINANCE": 0},
    "VIGNETTING": {"STRENGTH": 0},
})
print("ok", NAME, P)
