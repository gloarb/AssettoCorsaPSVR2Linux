"""Calibration of the two bottom cameras of the PS VR2 (single source for this package).
Values published by PSVR2Toolkit (in SteamVR's vrserver.txt log) and by SteamVR (Prop_CameraToHeadTransforms).
They were read from ONE headset: check them against yours, the accuracy of everything else depends on them."""
import numpy as np

TAILLE = 1016  # each view is TAILLE x TAILLE pixels; the full frame holds two of them side by side
# f (px), cx, cy, Kannala-Brandt fisheye coefficients k1..k4
CAMS = [dict(f=382.2428, cx=508.9839, cy=506.8507, k=(0.021025, -0.004324, 0.000132, -0.000573)),
        dict(f=383.94388, cx=502.85754, cy=507.32803, k=(0.022998, -0.007550, 0.002658, -0.001483))]
# camera (OpenGL frame: x right, y up, -z forward) -> head, 3x4 matrices
EXT = [np.array([[0.9655, 0.0032, 0.2605, -0.04], [-0.1335, 0.8648, 0.4841, -0.0392], [-0.2237, -0.5021, 0.8354, -0.0809]]),
       np.array([[0.9661, 0.0112, -0.2579, 0.039], [0.1187, 0.8677, 0.4827, -0.04], [0.2292, -0.4969, 0.837, -0.0804]])]
