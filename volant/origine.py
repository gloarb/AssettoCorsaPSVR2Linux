"""Moves SteamVR's "seated" origin: that is what the game uses to place the head in the car.
Assetto Corsa's seat adjustment is clamped fore and aft; SteamVR's origin has no such limit."""
import json
import numpy as np

DEMANDE = "/dev/shm/psvr2_demande.json"
MAX_M = 2.5            # SteamVR may recentre at launch while the headset is still held in the hand: more than a metre off
LACET_MAX = 0.6        # 34°
PIVOT_MAX_M = 0.5      # a rotation is only allowed around the measured wheel


def nouvelle_origine(Z, S, d_piece, lacet=0.0, pivot=None):
    """Z, S: 4x4 matrices seated origin -> raw and standing origin -> raw. d_piece: wanted displacement of the head,
    expressed in the room (standing frame). lacet: yaw (rad, around the vertical, counter-clockwise) of the game world
    relative to the room, around the room point `pivot`. Returns the new seated -> raw matrix."""
    Z2, S = np.array(Z, float), np.asarray(S, float)
    if lacet:
        c, s_ = np.cos(lacet), np.sin(lacet)
        R = np.eye(4); R[:3, :3] = [[c, 0, s_], [0, 1, 0], [-s_, 0, c]]
        P = np.eye(4); P[:3, 3] = (S @ np.append(np.asarray(pivot, float), 1.0))[:3]
        Pm = np.eye(4); Pm[:3, 3] = -P[:3, 3]
        Z2 = P @ R @ Pm @ Z2
    Z2[:3, 3] -= S[:3, :3] @ np.asarray(d_piece, float)
    return Z2


class Suivi:
    """Lets each request through only once, and rejects unreasonable moves."""

    def __init__(self, vu=None):
        self.vu = vu

    def a_appliquer(self, demande, detail=False, centre=None):
        if not demande or demande.get("n") == self.vu:
            return None
        self.vu = demande.get("n")
        d = np.array(demande.get("piece", [9, 9, 9]), float)
        lacet = float(demande.get("lacet", 0.0) or 0.0)
        if lacet != 0.0 and "pivot" not in demande:
            return None
        pivot = np.array(demande.get("pivot", [0, 0, 0]), float)
        if d.shape != (3,) or not np.isfinite(d).all() or np.abs(d).max() > MAX_M:
            return None
        if not np.isfinite(lacet) or abs(lacet) > LACET_MAX or pivot.shape != (3,) or not np.isfinite(pivot).all():
            return None
        # a rotation around a point far from the wheel would move the head by yaw x distance, beyond any limit
        if lacet != 0.0 and (centre is None or np.linalg.norm(pivot - np.asarray(centre, float)) > PIVOT_MAX_M):
            return None
        return dict(piece=d, lacet=lacet, pivot=pivot) if detail else d


def lis_demande(chemin=DEMANDE):
    try:
        return json.load(open(chemin))
    except (OSError, ValueError):
        return None


def _np(m):
    M = np.eye(4)
    for i in range(3):
        for j in range(4):
            M[i, j] = m[i][j]
    return M


def applique(openvr, d_piece, lacet=0.0, pivot=None):
    """Applies the move to the current seated origin (SteamVR live setting, not saved to disk)."""
    cs = openvr.VRChaperoneSetup()
    cs.revertWorkingCopy()
    z = cs.getWorkingSeatedZeroPoseToRawTrackingPose(); z = z[1] if isinstance(z, tuple) else z
    s = cs.getWorkingStandingZeroPoseToRawTrackingPose(); s = s[1] if isinstance(s, tuple) else s
    Z2 = nouvelle_origine(_np(z), _np(s), d_piece, lacet, pivot)
    for i in range(3):
        for j in range(4):
            z[i][j] = float(Z2[i, j])
    cs.setWorkingSeatedZeroPoseToRawTrackingPose(z)
    return cs.commitWorkingCopy(openvr.EChaperoneConfigFile_Live)
