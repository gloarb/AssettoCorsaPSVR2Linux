"""Synchronised reading: camera frames (Ignition shared memory), headset pose in the room (OpenVR),
steering wheel angle (Linux input device)."""
import array, fcntl, glob, mmap, os, sys, time
import numpy as np

SHM = "/dev/shm/ignition_bq__lighthouse_camera_raw_frames_shm"
LARGEUR, HAUTEUR = 2032, 1016
OCTETS = LARGEUR * HAUTEUR
from . import reglages
EVIOCGABS_X = 0x80184540


def matrice_pose(m34):
    """OpenVR HmdMatrix34 -> 4x4 numpy matrix."""
    T = np.eye(4)
    for i in range(3):
        for j in range(4):
            T[i, j] = m34[i][j]
    return T


def angle_deg(brut, mini, maxi, course=900.0):
    """Raw value of the wheel axis -> angle in degrees, 0 at centre."""
    return (brut - (mini + maxi) / 2.0) / (maxi - mini) * course


def trouve_volant(nom=None, racine="/sys/class/input"):
    nom = nom or reglages.charge()["nom_volant"]
    for d in sorted(glob.glob(racine + "/event*")):
        try:
            if open(d + "/device/name").read().strip() == nom:
                return "/dev/input/" + os.path.basename(d)
        except OSError:
            pass
    return None


class LecteurImages:
    """Returns each new complete frame exactly once (two identical reads = frame not torn)."""

    def __init__(self, chemin=SHM, pause=lambda: time.sleep(0.002)):
        self._f = open(chemin, "rb")
        self._m = mmap.mmap(self._f.fileno(), OCTETS, prot=mmap.PROT_READ)
        self._pause = pause
        self._prec = None

    def lire(self):
        a = self._m[0:OCTETS]
        if a == self._prec:
            return None
        self._pause()
        if self._m[0:OCTETS] != a:
            return None
        self._prec = a
        return np.frombuffer(a, np.uint8).reshape(HAUTEUR, LARGEUR)

    def fermer(self):
        self._m.close(); self._f.close()


class Source:
    """Frames + headset pose + wheel angle. Keeps the SteamVR camera stream open for as long as it exists."""

    def __init__(self, chemin=SHM):
        sys.path.insert(0, os.path.join(reglages.DOSSIER, "lib"))
        import openvr
        self._vr = openvr
        openvr.init(openvr.VRApplication_Background)
        self._sys = openvr.VRSystem()
        self._cam = openvr.VRTrackedCamera()
        self._flux = self._cam.acquireVideoStreamingService(openvr.k_unTrackedDeviceIndex_Hmd)
        time.sleep(1.5)
        self._images = LecteurImages(chemin)
        r = reglages.charge(); self._course = r["course_deg"]
        v = trouve_volant(r["nom_volant"])
        self._volant = open(v, "rb") if v else None

    def pose(self):
        vr = self._vr
        p = self._sys.getDeviceToAbsoluteTrackingPose(vr.TrackingUniverseStanding, 0, vr.k_unMaxTrackedDeviceCount)[0]
        if not p.bPoseIsValid or p.eTrackingResult != vr.TrackingResult_Running_OK:
            return None
        return matrice_pose(p.mDeviceToAbsoluteTracking)

    def angle(self):
        if not self._volant:
            return None
        b = array.array("i", [0] * 6)
        try:
            fcntl.ioctl(self._volant, EVIOCGABS_X, b)
        except OSError:
            return None
        return angle_deg(b[0], b[1], b[2], self._course) if b[2] > b[1] else None

    def lire(self):
        img = self._images.lire()
        if img is None:
            return None
        return dict(t=time.monotonic(), image=img, T_piece_tete=self.pose(), angle_deg=self.angle())

    def fermer(self):
        self._images.fermer()
        if self._volant:
            self._volant.close()
        self._cam.releaseVideoStreamingService(self._flux)
        self._vr.shutdown()


if __name__ == "__main__":
    duree = float(sys.argv[1]) if len(sys.argv) > 1 else 5
    s = Source(); t0 = time.monotonic(); n = poses = 0; angles = []
    while time.monotonic() - t0 < duree:
        r = s.lire()
        if r is None:
            time.sleep(0.001); continue
        n += 1; poses += r["T_piece_tete"] is not None
        if r["angle_deg"] is not None: angles.append(r["angle_deg"])
    print(f"{n / duree:.1f} frames/s; valid pose on {poses}/{n}; wheel: {trouve_volant()}; "
          f"angle from {min(angles):+.0f}° to {max(angles):+.0f}°" if angles else f"{n / duree:.1f} frames/s; pose {poses}/{n}; wheel not found")
    sys.stdout.flush(); s.fermer(); os._exit(0)
