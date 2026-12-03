#!/usr/bin/env python3
"""Keeps the headset camera stream open for DURATION seconds (without a client, the driver sends no frames).
   usage: tenir_flux.py [duration_s=60]"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.expanduser(os.environ.get("PSVR2_VOLANT_DOSSIER", "~/vr/mains")), "lib"))
import openvr
openvr.init(openvr.VRApplication_Background)
cam = openvr.VRTrackedCamera(); h = cam.acquireVideoStreamingService(openvr.k_unTrackedDeviceIndex_Hmd)
time.sleep(float(sys.argv[1]) if len(sys.argv) > 1 else 60)
cam.releaseVideoStreamingService(h); openvr.shutdown()
